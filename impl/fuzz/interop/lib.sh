# Shared helpers for the peer scripts (sourced). Loopback only; every server is started in the
# background, its PID recorded, and killed by that PID; every client runs under `timeout`.
#
# Variables a caller may set first:
#   OPENSSL   the openssl binary (default: openssl from PATH)
#   GOPEER    the built Go peer (default: none; Go checks are skipped)
#   CERTS     the directory mkcerts.sh made
#   W         a scratch directory for logs (default: a fresh temporary one, removed at exit)
O="${OPENSSL:-openssl}"
GOPEER="${GOPEER:-}"
PASS=0
FAIL=0
SKIP=0
ROWS=""
SERVER_PID=""
PIDS=""

if [ -z "${W:-}" ]
then
    W="$(mktemp -d "${TMPDIR:-/tmp}/cobaltc-peers.XXXXXX")"
    W_MADE=1
fi

cleanup()
{
    local p
    for p in $PIDS
    do
        kill "$p" 2>/dev/null
    done
    wait 2>/dev/null
    [ "${W_MADE:-0}" = 1 ] && rm -rf "${W:?}"
}
trap cleanup EXIT

# row SECTION CASE RESULT DETAIL: one line on stdout and one row of the results table.
row()
{
    printf '  %-5s %s: %s (%s)\n' "$3" "$1" "$2" "$4"
    ROWS="$ROWS| $1 | $2 | $3 | $4 |
"
}
ok()   { PASS=$((PASS + 1)); row "$1" "$2" ok "$3"; }
bad()  { FAIL=$((FAIL + 1)); row "$1" "$2" FAIL "$3"; }
skip() { SKIP=$((SKIP + 1)); row "$1" "$2" skip "$3"; }

# A free loopback port (bound and released; the server binds it straight after).
port()
{
    python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()'
}

# wait_port PORT: until something listens there (15 s at most: the machine is shared).
wait_port()
{
    local i
    for i in $(seq 150)
    do
        (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null && return 0
        sleep 0.1
    done
    return 1
}

# wait_line FILE PATTERN [TENTHS]: until FILE has a line matching PATTERN (10 s at most, or
# TENTHS tenths of a second).
wait_line()
{
    local i
    for i in $(seq "${3:-100}")
    do
        grep -q "$2" "$1" 2>/dev/null && return 0
        sleep 0.1
    done
    return 1
}

# stop_server: kills the server started last, by its PID.
stop_server()
{
    if [ -n "$SERVER_PID" ]
    then
        kill "$SERVER_PID" 2>/dev/null
        wait "$SERVER_PID" 2>/dev/null
        SERVER_PID=""
    fi
}

# start_s_server LOG FAMILYDIR [s_server options...]: `openssl s_server -www` for one connection
# with the family's leaf and (when it has any) its intermediates; sets PORT and SERVER_PID. The
# server is bounded by `timeout` as well.
start_s_server()
{
    local log=$1 d=$2
    shift 2
    local chain=()
    [ -s "$d/chain.pem" ] && chain=(-cert_chain "$d/chain.pem")
    # The port is found free and then bound by s_server: on a shared machine another process can
    # take it in between, and a loaded one can be slow to start. Up to three starts, 20 s each;
    # a start that did not come up is noted on stdout with what s_server said.
    local try
    START_NOTE=""
    for try in 1 2 3
    do
        PORT=$(port)
        timeout -k 2 90 "$O" s_server -accept "127.0.0.1:$PORT" -cert "$d/leaf.pem" -key "$d/leaf.key" "${chain[@]}" -www -naccept 1 "$@" > "$log" 2>&1 &
        SERVER_PID=$!
        PIDS="$PIDS $SERVER_PID"
        wait_line "$log" ACCEPT 200 && return 0
        START_NOTE="start $try on port $PORT: $(tail -n 2 "$log" | tr '\n' ' ')"
        echo "  note  s_server did not come up ($START_NOTE)"
        stop_server
    done
    return 1
}

# run_s_client LOG PORT ROOTS [s_client options...]: a handshake, the summary and the trace of
# message names in LOG. Standard input is INPUT (default: nothing).
run_s_client()
{
    local log=$1 p=$2 roots=$3
    shift 3
    if [ -n "${INPUT:-}" ]
    then
        (printf '%s\n' "$INPUT"; sleep 1) | timeout -k 2 30 "$O" s_client -connect "127.0.0.1:$p" -servername localhost -CAfile "$roots" \
            -verify_return_error -msg "$@" > "$log" 2>&1
    else
        timeout -k 2 30 "$O" s_client -connect "127.0.0.1:$p" -servername localhost -CAfile "$roots" \
            -verify_return_error -msg "$@" < /dev/null > "$log" 2>&1
    fi
}

# client_cert_opts FAMILYDIR: s_client's options to present the family's client certificate.
client_cert_opts()
{
    if [ -s "$1/chain.pem" ]
    then
        echo "-cert $1/client.pem -key $1/client.key -cert_chain $1/chain.pem"
    else
        echo "-cert $1/client.pem -key $1/client.key"
    fi
}

# s_client_summary LOG: "group=G sig=S suite=C verify=N hrr=yes|no status=yes|no" from s_client's output.
s_client_summary()
{
    local g s c v h st
    g=$(sed -n 's/^Negotiated TLS1.3 group: //p' "$1" | head -n 1)
    # A classical group is reported as "Peer Temp Key: ECDH, secp384r1, 384 bits" or
    # "Peer Temp Key: X25519, 253 bits" instead ("Server Temp Key" in OpenSSL 3.0).
    [ -n "$g" ] || g=$(sed -n 's/^\(Peer\|Server\) Temp Key: \(ECDH, \)\{0,1\}\([A-Za-z0-9]*\),.*/\3/p' "$1" | head -n 1 | tr 'A-Z' 'a-z')
    s=$(sed -n 's/^Peer signature type: //p' "$1" | head -n 1)
    # OpenSSL 3.0 names the key type and the digest apart ("ECDSA", "SHA384").
    local dg
    dg=$(sed -n 's/^Peer signing digest: //p' "$1" | head -n 1 | tr 'A-Z' 'a-z')
    case "$s:$dg" in
        ECDSA:sha256) s=ecdsa_secp256r1_sha256 ;;
        ECDSA:sha384) s=ecdsa_secp384r1_sha384 ;;
        RSA-PSS:sha*) s=rsa_pss_rsae_$dg ;;
        Ed25519:*)    s=ed25519 ;;
    esac
    c=$(sed -n 's/^New, TLSv1.3, Cipher is //p' "$1" | head -n 1)
    v=$(sed -n 's/^Verify return code: \([0-9]*\).*/\1/p' "$1" | head -n 1)
    h=no
    [ "$(grep -c '^>>> .*ClientHello' "$1")" -ge 2 ] && h=yes
    st=no
    grep -q 'OCSP Response Status: successful' "$1" && st=yes
    echo "group=${g:-none} sig=${s:-none} suite=${c:-none} verify=${v:-none} hrr=$h status=$st"
}

# start_go_server LOG [gopeer options...]: sets PORT and SERVER_PID.
start_go_server()
{
    local log=$1
    shift
    timeout -k 2 60 "$GOPEER" -mode server -addr 127.0.0.1:0 "$@" > "$log" 2>&1 &
    SERVER_PID=$!
    PIDS="$PIDS $SERVER_PID"
    wait_line "$log" '^port \|^FATAL'
    PORT=$(sed -n 's/^port //p' "$log")
    [ -n "$PORT" ]
}

# write_results FILE TITLE: the rows gathered so far as a Markdown table.
write_results()
{
    {
        echo "### $2"
        echo
        echo "| Pair | Case | Result | Detail |"
        echo "|---|---|---|---|"
        printf '%s' "$ROWS"
        echo
        echo "$PASS passed, $FAIL failed, $SKIP skipped."
        echo
    } >> "$1"
}
