#!/bin/bash
# std::http and the Postgres client over the new std::tls, with one C compiler: the loopback
# cases (h1loop.cb), the redirect matrix, the fake PostgreSQL server, the CRL fetch (http,
# https against a stalling server, fetch_crls with a real CRL).
#   S=DIR check_http.sh CC      (CC: gcc or clang)
# S is the directory prepare.sh filled. Programs and logs go to $S/run.
set -u
here=$(cd "$(dirname "$0")" && pwd)
: "${S:?S is the directory prepare.sh filled (certs, extra, the Go peers)}"
COBC="${COBC:-$here/../../target/release/cobc}"
OPENSSL="${OPENSSL:-"$OPENSSL"}"
cc=$1
mkdir -p "$S/run" && cd "$S/run" || exit 1
cb()    # cb SECONDS cobc-args...: the compiler, bounded
{
    local n=$1
    shift
    (ulimit -t "$n"; nice -n 10 timeout "$n" "$COBC" "$@" < /dev/null)
}
fail=0
note() { echo "== $cc: $*"; }
for prog in h1loop httpcli2 pgcli2 crlget
do
    [ -z "${SKIP_BUILD:-}" ] || break
    cb 400 --cc "$cc" -o "$prog.$cc" "$here/$prog.cb" > "build.$prog.$cc.log" 2>&1 || { note "BUILD FAILED $prog"; tail -8 "build.$prog.$cc.log"; exit 1; }
done
nice -n 10 timeout 120 "./h1loop.$cc" "$S/certs" > "h1loop.$cc.log" 2>&1 || fail=1
note "$(tail -1 "h1loop.$cc.log")"
/usr/bin/grep '^FAIL' "h1loop.$cc.log"

REDIR="$S/redir" CLIENT="$S/run/httpcli2.$cc" CERTS="$S/certs" nice -n 10 timeout 300 "$here/redirect_matrix.sh" std > "redirect.$cc.log" 2>&1 || fail=1
note "$(tail -1 "redirect.$cc.log")"
/usr/bin/grep 'FAIL' "redirect.$cc.log"

# The fake PostgreSQL server: one connection per case.
pg()    # pg NAME WANT-REGEX SERVER-GROUPS PROFILE
{
    rm -f pg.srv.log
    nice -n 10 timeout 40 "$S/fakepg" -cert "$S/certs/$5/full.pem" -key "$S/certs/$5/leaf.key" -count 1 -groups "$3" -timeout 30 > pg.srv.log 2>&1 &
    local pid=$!
    for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do /usr/bin/grep -qs '^port ' pg.srv.log && break; sleep 0.2; done
    local port
    port=$(sed -n 's/^port //p' pg.srv.log)
    local got
    got=$(nice -n 10 timeout 30 "./pgcli2.$cc" "postgres://app:secret@localhost:$port/db?sslmode=verify-full" "$S/certs/$5/root.pem" "$4" 2>&1 | head -1)
    kill "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    if echo "$got" | /usr/bin/grep -Eq "$2"; then pgok=$((pgok + 1)); echo "  ok   pg: $1 ($got)"; else pgbad=$((pgbad + 1)); fail=1; echo "  FAIL pg: $1 ($got) [want $2]"; fi
}
pgok=0
pgbad=0
{
pg "standard, the server's default groups" '^OK tls group=X25519MLKEM768 .*\| client tls=x25519mlkem768 pq=true$' X25519MLKEM768,X25519,P-256,P-384 standard p256
pg "standard, a classical-only server" '^OK tls group=X25519 .*\| client tls=x25519 pq=false$' X25519 standard p256
pg "standard, a P-256 hybrid server" '^OK tls group=SecP256r1MLKEM768 .*\| client tls=secp256r1mlkem768 pq=true$' SecP256r1MLKEM768 standard p256
pg "cnsa1, a P-384 server" '^OK tls group=P-384 .*\| client tls=p384 pq=false$' X25519,P-384 cnsa1 p384
pg "cnsa1, an X25519-only server: refused" '^ERR the peer refused the handshake \(alert 40\)' X25519 cnsa1 p384
pg "cnsa1, a server with a P-256 key: no scheme in common" '^ERR the peer refused the handshake \(alert 40\)' P-384 cnsa1 p256
} > "pg.$cc.log" 2>&1
note "fakepg: $pgok ok, $pgbad FAIL"
/usr/bin/grep 'FAIL' "pg.$cc.log"

# The CRL fetch: bounded in size and in time.
rm -f crl.srv.log
timeout 160 python3 "$here/crlsrv.py" 150 "$S/certs/p384/crl.der" > crl.srv.log 2>&1 &
crlpid=$!
for i in 1 2 3 4 5 6 7 8 9 10; do /usr/bin/grep -qs '^port ' crl.srv.log && break; sleep 0.2; done
cport=$(sed -n 's/^port //p' crl.srv.log)
crlok=0
crlbad=0
crl()   # crl NAME WANT-REGEX MAX-MS-ELAPSED PATH MAX-BYTES MAX-MS [extra...]
{
    local name=$1 want=$2 within=$3 path=$4
    shift 4
    local got
    case "$path" in /*) path="http://127.0.0.1:$cport$path" ;; esac
    got=$(nice -n 10 timeout 30 "./crlget.$cc" "$path" "$@" 2>&1 | head -1)
    local ms
    ms=$(echo "$got" | sed -n 's/.* in \([0-9]*\) ms$/\1/p')
    if echo "$got" | /usr/bin/grep -Eq "$want" && [ -n "$ms" ] && [ "$ms" -le "$within" ]; then crlok=$((crlok + 1)); echo "  ok   crl: $name ($got)"; else crlbad=$((crlbad + 1)); fail=1; echo "  FAIL crl: $name ($got) [want $want within $within ms]"; fi
}
{
crl "a list within the bounds" '^ok 1000 bytes first=30 last=7f ' 2000 /crl.der 65536 5000
crl "exactly at the size bound" '^ok 1000 bytes ' 2000 /crl.der 1000 5000
crl "one byte over the size bound" '^error the HTTP message is larger than the limit ' 2000 /crl.der 999 5000
crl "a declared 5 MB against 64 KiB" '^error the HTTP message is larger than the limit ' 2000 /big 65536 5000
crl "an endless chunked body against 1 MiB" '^error the HTTP message is larger than the limit ' 5000 /endless 1048576 20000
crl "a body that trickles: the time bound" '^error timed out ' 2500 /slow 65536 1500
crl "a server that never answers: the time bound" '^error timed out ' 2500 /stall 65536 1500
crl "a redirect on the same origin" '^ok 1000 bytes ' 2000 /redirect 65536 5000
crl "a 404" '^error the server answered with a status other than 200 ' 2000 /missing 65536 5000
crl "https_only does not stop the fetch" '^ok 1000 bytes ' 2000 /crl.der 65536 5000 --https-only
# Over https the handshake is bounded as a whole: a server that says nothing, and one that
# sends a byte every 0.2 s (each read gets something; the client's own timeout is 60 s).
for mode in silent trickle
do
    rm -f stall.srv.log
    timeout 40 python3 "$here/tlsstall.py" "$mode" 30 > stall.srv.log 2>&1 &
    stallpid=$!
    for i in 1 2 3 4 5 6 7 8 9 10; do /usr/bin/grep -qs '^port ' stall.srv.log && break; sleep 0.2; done
    crl "https, a server that stalls the handshake ($mode): the time bound" '^error timed out ' 2500 "https://localhost:$(sed -n 's/^port //p' stall.srv.log)/crl.der" 65536 1500 "$S/certs/p384/root.pem"
    sleep 0.5
    kill "$stallpid" 2>/dev/null
    wait "$stallpid" 2>/dev/null
    echo "  ($mode server: $(/usr/bin/grep '^CONN' stall.srv.log | head -1))"
done
# fetch_crls: a leaf minted now whose distribution points are a 404, a body that is not a CRL,
# and the issuer's real CRL, in that order; then one whose only point gives no list.
mint()  # mint NAME URI...
{
    local name=$1
    shift
    local uris=""
    for u in "$@"; do uris="$uris${uris:+,}URI:http://127.0.0.1:$cport$u"; done
    "$OPENSSL" req -new -newkey ec -pkeyopt ec_paramgen_curve:P-384 -nodes -keyout "crlleaf.key" -subj "/O=CobaltC interop/CN=$name" -out crlleaf.csr > /dev/null 2>&1
    printf 'subjectAltName=DNS:localhost\ncrlDistributionPoints=%s\n' "$uris" > crlleaf.ext
    "$OPENSSL" x509 -req -in crlleaf.csr -CA "$S/certs/p384/root.pem" -CAkey "$S/certs/p384/root.key" -days 2 -extfile crlleaf.ext -out "$name.pem" > /dev/null 2>&1
}
chain() # chain NAME WANT CERT
{
    local got
    got=$(nice -n 10 timeout 60 "./crlget.$cc" --chain "$3" "$S/certs/p384/root.pem" 2>&1 | head -1)
    if [ "$got" = "$2" ]; then crlok=$((crlok + 1)); echo "  ok   crl: $1 ($got)"; else crlbad=$((crlbad + 1)); fail=1; echo "  FAIL crl: $1 ($got) [want $2]"; fi
}
mint crlleaf_a /missing /crl.der /real.der
mint crlleaf_b /missing
chain "fetch_crls: the third distribution point gives the issuer's list" "added 1; with the store: status=true; without: err certificate status could not be established" crlleaf_a.pem
chain "fetch_crls: no point gives a list" "added 0; with the store: err certificate status could not be established; without: err certificate status could not be established" crlleaf_b.pem
chain "fetch_crls: a certificate without distribution points" "added 0; with the store: err certificate status could not be established; without: err certificate status could not be established" "$S/certs/p384/leaf.pem"
} > "crl.$cc.log" 2>&1
sleep 0.3
kill "$crlpid" 2>/dev/null
wait "$crlpid" 2>/dev/null
# No request carried the program's Authorization header, and the oversize bodies were not read to the end.
if /usr/bin/grep -q 'authorization=Bearer' crl.srv.log; then echo "  FAIL crl: a request carried the program's header" >> "crl.$cc.log"; crlbad=$((crlbad + 1)); fail=1; fi
big=$(sed -n 's|^REQ /endless .* sent=||p' crl.srv.log | head -1)
if [ -z "$big" ] || [ "$big" -gt 8388608 ]; then echo "  FAIL crl: the endless body was read for ${big:-?} bytes" >> "crl.$cc.log"; crlbad=$((crlbad + 1)); fail=1; fi
note "crl fetch: $crlok ok, $crlbad FAIL (the endless body: ${big:-?} bytes sent before the client left)"
/usr/bin/grep 'FAIL' "crl.$cc.log"
exit $fail
