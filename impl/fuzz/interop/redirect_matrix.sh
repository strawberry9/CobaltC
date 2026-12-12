#!/usr/bin/env bash
# The redirect matrix for std::http's client (plan item H1): 301/302/303/307/308, to the same
# origin, to another https origin, and from https down to plain http, with a request that
# carries credentials and a body. It starts peers/redir (loopback), runs the client once per
# cell, and reads the server's LANDED lines to see what reached where.
#
#   usage: REDIR=/path/to/redir CLIENT=/path/to/httpcli CERTS=/path/to/certs \
#          redirect_matrix.sh [std|observe] [RESULTS.md]
#
# CLIENT is called as `CLIENT URL ROOTS.pem [--allow-insecure-redirect]` and prints
# `status N ...` or `error TEXT`. With `std` the outcomes std::http must give after Update 221
# are checked:
#   same origin      301/302/303 followed as GET without the body, the program's headers kept
#                    (Content-Type dropped with the body); 307/308 followed with method, body
#                    and headers
#   other https      301/302/303 followed as GET with NONE of the program's headers; 307/308 not
#                    followed: the 3xx response itself is the result and nothing lands, EXCEPT
#                    for a GET (or HEAD) without a body, which is followed as GET with none of
#                    the program's headers (the cells with --get: nothing but the URL crosses)
#   https to plain   refused (`InsecureRedirect`): the plaintext listener receives nothing;
#                    with --allow-insecure-redirect it behaves as "other origin"
# `observe` (the default) prints what happens without judging it.
set -u
H="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=lib.sh
. "$H/lib.sh"
MODE=observe
RESULTS=""
for a in "$@"
do
    case "$a" in
        std|observe) MODE=$a ;;
        *.md) RESULTS=$a ;;
        *) echo "redirect_matrix: unknown argument $a"; exit 2 ;;
    esac
done
[ -x "${REDIR:-}" ] && [ -x "${CLIENT:-}" ] && [ -d "${CERTS:-}" ] || { echo "redirect_matrix: set REDIR, CLIENT and CERTS"; exit 2; }
cd "$W" || exit 2
timeout -k 2 300 "$REDIR" -cert "$CERTS/p256/full.pem" -key "$CERTS/p256/leaf.key" -timeout 290 > redir.log 2>&1 &
SERVER_PID=$!
PIDS="$PIDS $SERVER_PID"
wait_line redir.log '^PORTS' || { echo "redirect_matrix: the server did not start: $(cat redir.log)"; exit 1; }
TLS=$(sed -n 's/^PORTS tls=\([0-9]*\) .*/\1/p' redir.log)

# judge CODE TARGET OPTION CLIENT_OUTPUT LANDED_LINE: prints "ok" or "FAIL: why" for std.
judge()
{
    local code=$1 target=$2 opt=$3 out=$4 landed=$5
    local cross=1 keep_method=0 get=0
    case "$opt" in *--get*) get=1 ;; esac
    [ "$target" = same ] && cross=0
    [ "$code" = 307 ] || [ "$code" = 308 ] && keep_method=1
    if [ "$target" = plain ] && [ "${opt#*--allow}" = "$opt" ]
    then
        [ -z "$landed" ] || { echo "FAIL: the plaintext listener received a request"; return; }
        case "$out" in error*) echo ok ;; *) echo "FAIL: want an error (InsecureRedirect), got $out" ;; esac
        return
    fi
    if [ $cross = 1 ] && [ $keep_method = 1 ] && [ $get = 0 ]
    then
        [ -z "$landed" ] || { echo "FAIL: a cross-origin $code was followed"; return; }
        case "$out" in "status $code"*) echo ok ;; *) echo "FAIL: want status $code, got $out" ;; esac
        return
    fi
    [ -n "$landed" ] || { echo "FAIL: nothing landed ($out)"; return; }
    if [ $keep_method = 1 ] && [ $get = 0 ]
    then
        case "$landed" in *"method=POST"*"secret-body"*) ;; *) echo "FAIL: method or body not kept"; return ;; esac
    else
        case "$landed" in *"method=GET"*'body=""') ;; *) echo "FAIL: want GET without a body"; return ;; esac
    fi
    if [ $cross = 1 ]
    then
        case "$landed" in *secret*|*custom-value*) echo "FAIL: a program header crossed origins"; return ;; esac
    else
        case "$landed" in *'authorization="Bearer secret-token"'*'x-custom="custom-value"'*) ;; *) echo "FAIL: same-origin headers lost"; return ;; esac
    fi
    echo ok
}

echo "== std::http client against the redirect server ($MODE)"
for code in 301 302 303 307 308
do
    for cell in same: tls2: plain: plain:--allow-insecure-redirect
    do
        target=${cell%%:*}
        opt=${cell#*:}
        before=$(grep -c '^LANDED' redir.log)
        # shellcheck disable=SC2086
        out=$(timeout -k 2 30 "$CLIENT" "https://localhost:$TLS/r/$code/$target" "$CERTS/p256/root.pem" $opt 2>&1 | head -n 1)
        sleep 0.1
        landed=$(tail -n +2 redir.log | grep '^LANDED' | tail -n +$((before + 1)) | head -n 1)
        label="$code to $target${opt:+ with $opt}"
        detail="client: $out; ${landed:-nothing landed}"
        if [ "$MODE" = std ]
        then
            verdict=$(judge "$code" "$target" "$opt" "$out" "$landed")
            if [ "$verdict" = ok ]; then ok redirect "$label" "$detail"; else bad redirect "$label" "$verdict; $detail"; fi
        else
            PASS=$((PASS + 1))
            row redirect "$label" seen "$detail"
        fi
    done
done
# The body-less GET: a cross-origin 307/308 is followed (the POST cells above are returned).
for code in 307 308
do
    for cell in same:--get tls2:--get plain:--get "plain:--get --allow-insecure-redirect"
    do
        target=${cell%%:*}
        opt=${cell#*:}
        before=$(grep -c '^LANDED' redir.log)
        # shellcheck disable=SC2086
        out=$(timeout -k 2 30 "$CLIENT" "https://localhost:$TLS/r/$code/$target" "$CERTS/p256/root.pem" $opt 2>&1 | head -n 1)
        sleep 0.1
        landed=$(tail -n +2 redir.log | grep '^LANDED' | tail -n +$((before + 1)) | head -n 1)
        label="$code to $target with $opt"
        detail="client: $out; ${landed:-nothing landed}"
        if [ "$MODE" = std ]
        then
            verdict=$(judge "$code" "$target" "$opt" "$out" "$landed")
            if [ "$verdict" = ok ]; then ok redirect "$label" "$detail"; else bad redirect "$label" "$verdict; $detail"; fi
        else
            PASS=$((PASS + 1))
            row redirect "$label" seen "$detail"
        fi
    done
done
stop_server
echo "redirect_matrix: $PASS passed or seen, $FAIL failed"
[ -n "$RESULTS" ] && write_results "$RESULTS" "redirect_matrix.sh $MODE"
[ $FAIL -eq 0 ]
