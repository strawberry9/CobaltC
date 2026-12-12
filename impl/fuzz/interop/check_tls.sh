#!/bin/bash
# std::tls checked against itself and against other implementations, with one C compiler:
# the loopback cases (loop.cb), the raw cases in both directions (rawtls.py), and the peer
# matrix against OpenSSL and Go (stdmatrix.sh).
#   S=DIR check_tls.sh CC ITEM...     (CC: gcc or clang; ITEM: t2 t3 t6 t4 t5 x)
# S is the directory prepare.sh filled. Programs and logs go to $S/run.
set -u
here=$(cd "$(dirname "$0")" && pwd)
: "${S:?S is the directory prepare.sh filled (certs, extra, the Go peers)}"
COBC="${COBC:-$here/../../target/release/cobc}"
OPENSSL="${OPENSSL:-"$OPENSSL"}"
cc=$1
shift
mkdir -p "$S/run" && cd "$S/run" || exit 1
cb()    # cb SECONDS cobc-args...: the compiler, bounded
{
    local n=$1
    shift
    (ulimit -t "$n"; nice -n 10 timeout "$n" "$COBC" "$@" < /dev/null)
}
fail=0
note() { echo "== $cc: $*"; }
for prog in tpeer loop
do
    cb 400 --cc "$cc" -o "$prog.$cc" "$here/$prog.cb" > "build.$prog.$cc.log" 2>&1 || { note "BUILD FAILED $prog"; tail -5 "build.$prog.$cc.log"; exit 1; }
done
nice -n 10 timeout 300 "./loop.$cc" "$S/certs" "$@" > "loop.$cc.log" 2>&1 || fail=1
note "$(tail -1 "loop.$cc.log")"
/usr/bin/grep '^FAIL' "loop.$cc.log"
# Raw cases against the server (classical family; ML-KEM keys for the hybrid negatives).
rm -f raw.srv.log
nice -n 10 timeout 200 "./tpeer.$cc" server "$S/certs/p256/leaf.key" "$S/certs/p256/full.pem" 80 standard > raw.srv.log 2>&1 &
pid=$!
for i in 1 2 3 4 5 6 7 8 9 10; do /usr/bin/grep -qs '^port ' raw.srv.log && break; sleep 0.2; done
port=$(sed -n 's/^port //p' raw.srv.log)
nice -n 10 timeout 180 python3 "$here/rawtls.py" client "$port" --expect std --echo --pid "$pid" --mlkem768 "$S/k768.pub" --mlkem1024 "$S/k1024.pub" > "rawc.$cc.log" 2>&1 || fail=1
kill "$pid" 2>/dev/null
wait "$pid" 2>/dev/null
note "$(tail -1 "rawc.$cc.log")"
/usr/bin/grep 'FAIL ' "rawc.$cc.log"
# Raw cases against the client.
rs=0
rf=0
for c in $(python3 "$here/rawtls.py" server list | awk '{print $1}')
do
    rm -f raws.one.log
    extra=""
    root="$S/certs/p256/root.pem"
    [ "$c" = unsolicited-status ] && extra="status=0"
    [ "$c" = verify-scheme-pkcs1 ] && root="$S/certs/rsa2048/root.pem"
    timeout 30 python3 "$here/rawtls.py" server "$c" --expect std --cert "$S/certs/p256/leaf.pem" --chain "$S/certs/rsa2048/full.pem" --key "$S/certs/rsa2048/leaf.key" --openssl "$OPENSSL" > raws.one.log 2>&1 &
    rp=$!
    for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do /usr/bin/grep -qs '^port ' raws.one.log && break; sleep 0.1; done
    nice -n 10 timeout 20 "./tpeer.$cc" client "$(sed -n 's/^port //p' raws.one.log)" "$root" localhost standard $extra > /dev/null 2>&1
    if wait "$rp"; then rs=$((rs + 1)); else rf=$((rf + 1)); fail=1; /usr/bin/grep -v '^port' raws.one.log; fi
done
note "rawtls server cases: $rs ok, $rf FAIL"
# A server that asks for a client certificate: the CertificateVerify under PKCS#1 (alert 47);
# then a client that sends its hello and an alert and closes at once, so that the server's
# writes fail: the server must report the alert, not the failed write.
rm -f raw.srv.log
nice -n 10 timeout 60 "./tpeer.$cc" server "$S/certs/rsa2048/leaf.key" "$S/certs/rsa2048/full.pem" 2 standard "client_roots=$S/certs/rsa2048/root.pem" > raw.srv.log 2>&1 &
pid=$!
for i in 1 2 3 4 5 6 7 8 9 10; do /usr/bin/grep -qs '^port ' raw.srv.log && break; sleep 0.2; done
port=$(sed -n 's/^port //p' raw.srv.log)
got=$(timeout 30 python3 "$here/rawtls.py" client "$port" --expect std --chain "$S/certs/rsa2048/client_full.pem" --key "$S/certs/rsa2048/client.key" --openssl "$OPENSSL" 2>&1)
case "$got" in *"ok "*) note "client CertificateVerify under PKCS#1: ok";; *) note "FAIL client CertificateVerify under PKCS#1: $got"; fail=1;; esac
timeout 30 python3 "$here/alertclose.py" "$port" 47
wait "$pid" 2>/dev/null
if /usr/bin/grep -q 'handshake failed: the peer refused a handshake parameter (alert 47)' raw.srv.log; then note "alert read after a failed write: ok"; else note "FAIL alert read after a failed write: $(tail -1 raw.srv.log)"; fail=1; fi
OPENSSL="$OPENSSL" GOPEER="$S/gopeer" CERTS="$S/certs" TPEER="$S/run/tpeer.$cc" timeout 900 "$here/stdmatrix.sh" "$@" > "matrix.$cc.log" 2>&1 || fail=1
note "$(tail -1 "matrix.$cc.log")"
/usr/bin/grep '^  FAIL' "matrix.$cc.log"
exit $fail
