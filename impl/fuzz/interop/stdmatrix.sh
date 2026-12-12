#!/bin/bash
# std::tls against the peers: each case is one handshake on the loopback between the std peer
# (work/out/tpeer, later impl/fuzz/interop's programs) and OpenSSL or Go, with a regular
# expression the combined report of both sides must match.
#
#   OPENSSL=... GOPEER=... CERTS=... TPEER=... stdmatrix.sh ITEM... [-o RESULTS.md]
#
# ITEM: t2 t3 t6 t4 t5 x (the plan items whose cases to run). Loopback only; every server is
# killed by its recorded PID.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
: "${CERTS:?CERTS is the directory mkcerts.sh made}" "${TPEER:?TPEER is the std peer}"
OUT=""
ITEMS=""
while [ $# -gt 0 ]
do
    case "$1" in
        -o) OUT=$2; shift ;;
        *) ITEMS="$ITEMS $1" ;;
    esac
    shift
done

check()
{
    # check PAIR NAME REGEX TEXT
    local text
    text=$(printf '%s' "$4" | tr '\n' ' ' | tr -s ' ')
    if printf '%s' "$text" | /usr/bin/grep -Eqi -- "$3"
    then
        ok "$1" "$2" "$(printf '%s' "$text" | cut -c1-150)"
    else
        bad "$1" "$2" "want /$3/ got: $(printf '%s' "$text" | cut -c1-300)"
    fi
}

alerts()
{
    /usr/bin/grep -aoE 'alert [a-z ]+|SSL alert number [0-9]+|peer did not return a certificate|remote error: tls: [a-z ]+|tls: [a-z ,0-9-]+' "$1" | sort -u | head -4
}

# The private key a family's leaf is served with by a peer that is not OpenSSL (Go reads only
# seed-only ML-DSA keys).
seed_key()
{
    if [ -f "$1/leaf.seed.key" ]; then echo "$1/leaf.seed.key"; else echo "$1/leaf.key"; fi
}

start_std_server()
{
    # start_std_server FAMILYDIR STD-ARGS...
    local d=$1
    shift
    : > "$W/std.log"
    nice -n 10 timeout -k 2 60 "$TPEER" server "$(seed_key "$d")" "$d/full.pem" 1 "$@" > "$W/std.log" 2>&1 &
    SERVER_PID=$!
    PIDS="$PIDS $SERVER_PID"
    wait_line "$W/std.log" '^port '
    PORT=$(sed -n 's/^port //p' "$W/std.log")
}

# openssl s_client -> std server
os()
{
    local name=$1 fam=$CERTS/$2 sargs=$3 cargs=$4 want=$5
    start_std_server "$fam" $sargs
    INPUT=hello run_s_client "$W/c.log" "$PORT" "$fam/root.pem" $cargs
    wait "$SERVER_PID" 2>/dev/null
    check "openssl -> std" "$name" "$want" "$(s_client_summary "$W/c.log") $(/usr/bin/grep -a '^echo' "$W/c.log") $(alerts "$W/c.log") || $(tail -n +2 "$W/std.log")"
}

# std client -> openssl s_server
so()
{
    local name=$1 fam=$CERTS/$2 sargs=$3 cargs=$4 want=$5 out
    start_s_server "$W/s.log" "$fam" $sargs || { bad "std -> openssl" "$name" "harness: openssl s_server did not start ($START_NOTE)"; return; }
    out=$(nice -n 10 timeout -k 2 30 "$TPEER" client "$PORT" "${ROOT:-$fam/root.pem}" localhost $cargs 2>&1)
    if [ "$out" = "ERR cannot connect" ]
    then
        # No TCP connection at all: s_server serves one connection, and on a shared machine a
        # stray one (another harness probing a port number) can use it up. Not std's doing: the
        # case is run once more, and the first try is noted.
        echo "  note  no TCP connection to s_server on port $PORT ($(tail -n 1 "$W/s.log" | cut -c1-80)); the case is run again"
        stop_server
        start_s_server "$W/s.log" "$fam" $sargs || { bad "std -> openssl" "$name" "harness: openssl s_server did not start ($START_NOTE)"; return; }
        out=$(nice -n 10 timeout -k 2 30 "$TPEER" client "$PORT" "${ROOT:-$fam/root.pem}" localhost $cargs 2>&1)
    fi
    # s_server serves one connection and exits; give it the time to report what it read.
    for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20
    do
        kill -0 "$SERVER_PID" 2>/dev/null || break
        sleep 0.1
    done
    stop_server
    check "std -> openssl" "$name" "$want" "$out || $(alerts "$W/s.log")"
}

# go client -> std server
gs()
{
    local name=$1 fam=$CERTS/$2 sargs=$3 cargs=$4 want=$5 out
    [ -n "$GOPEER" ] || { skip "go -> std" "$name" "no Go peer"; return; }
    start_std_server "$fam" $sargs
    out=$(timeout -k 2 30 "$GOPEER" -mode client -addr "127.0.0.1:$PORT" -ca "$fam/root.pem" $cargs 2>&1)
    wait "$SERVER_PID" 2>/dev/null
    check "go -> std" "$name" "$want" "$out || $(tail -n +2 "$W/std.log")"
}

# std client -> go server
sg()
{
    local name=$1 fam=$CERTS/$2 sargs=$3 cargs=$4 want=$5 out
    [ -n "$GOPEER" ] || { skip "std -> go" "$name" "no Go peer"; return; }
    start_go_server "$W/s.log" -cert "$fam/full.pem" -key "$(seed_key "$fam")" -count 1 $sargs
    out=$(nice -n 10 timeout -k 2 30 "$TPEER" client "$PORT" "${ROOT:-$fam/root.pem}" localhost $cargs 2>&1)
    sleep 0.3
    stop_server
    check "std -> go" "$name" "$want" "$out || $(tail -n +2 "$W/s.log")"
}

# The ClientHello of the std client under some arguments.
wire()
{
    local name=$1 cargs=$2 out
    shift 2
    python3 "$here/chcap.py" "$@" > "$W/cap.log" 2>&1 &
    local cap=$!
    PIDS="$PIDS $cap"
    wait_line "$W/cap.log" '^port '
    nice -n 10 timeout -k 2 30 "$TPEER" client "$(sed -n 's/^port //p' "$W/cap.log")" "$CERTS/p384/root.pem" localhost $cargs > /dev/null 2>&1
    if wait "$cap"
    then
        ok "std wire" "$name" "$(/usr/bin/grep -v '^hex\|^port' "$W/cap.log" | tr '\n' ' ')"
    else
        bad "std wire" "$name" "$(/usr/bin/grep -v '^hex\|^port' "$W/cap.log" | tr '\n' ' ')"
    fi
}

for item in $ITEMS
do
    . "$here/stdcases_$item.sh"
done

echo "stdmatrix: $PASS passed, $FAIL failed, $SKIP skipped"
[ -n "$OUT" ] && write_results "$OUT" "std::tls against the peers:$ITEMS"
[ "$FAIL" = 0 ]
