#!/bin/bash
# Builds pqfuzz.cb and tlsfuzz.cb with one C compiler and runs each round for a short time.
#   S=DIR pq.sh CC [SECONDS-PER-ROUND] [ROUND...]     (default 30 s; every round)
# CC is gcc, clang, or a C compiler command (a sanitizer wrapper: run the whole script under
# `setarch x86_64 -R` then). S is a directory interop/prepare.sh filled (certs, extra).
# pqfuzz rounds: mlkem mldsa lms crl ocsp der pem status. tlsfuzz rounds: shares certificate
# request staple; they call probes appended to a copy of impl/std/tls.cb, made here
# (tls_probe.py) and never committed: std::tls exports no probes.
# Programs and logs go to $S/fuzz. Exit status 1 when a round saw a fault or did not finish.
set -u
here=$(cd "$(dirname "$0")" && pwd)
: "${S:?S is the directory interop/prepare.sh filled}"
COBC="${COBC:-$here/../target/release/cobc}"
cc=$1
secs=${2:-30}
shift
[ $# -gt 0 ] && shift
rounds="$*"
[ -n "$rounds" ] || rounds="mlkem mldsa lms crl ocsp der pem status shares certificate request staple"
tag=$(basename "$cc")
mkdir -p "$S/fuzz/$tag" && cd "$S/fuzz/$tag" || exit 1
python3 -I "$here/tls_probe.py" "$here/../std/tls.cb" tls_probe.cb > /dev/null || exit 1
cp "$here/tlsfuzz.cb" tlsfuzz.cb || exit 1
for prog in pqfuzz tlsfuzz
do
    src="$here/$prog.cb"
    [ $prog = tlsfuzz ] && src=tlsfuzz.cb
    (ulimit -t 1800; nice -n 10 timeout 1800 "$COBC" --cc "$cc" -o "$prog" "$src" < /dev/null) > "build.$prog.log" 2>&1 || { echo "== $tag: BUILD FAILED $prog"; tail -8 "build.$prog.log"; exit 1; }
done
fail=0
for round in $rounds
do
    case $round in
        shares|certificate|request|staple)
            # Batches of a fixed count with a new seed each, until the time is up.
            end=$(( $(date +%s) + secs ))
            seed=20261210
            ok=0; err=0; fault=0; batches=0
            count=50000
            [ "$round" = shares ] && count=2000
            [ "$round" = request ] && count=100000
            while [ "$(date +%s)" -lt "$end" ]
            do
                out=$( (ulimit -t 900; nice -n 10 timeout 300 ./tlsfuzz "$round" "$count" "$seed" "$S/certs" < /dev/null 2>&1) | tail -1)
                case "$out" in
                    tally:*) ;;
                    *) echo "== $tag: $round: seed $seed did not finish: $out"; fail=1; break ;;
                esac
                # shellcheck disable=SC2046
                set -- $(echo "$out" | tr -d ',')
                ok=$((ok + $3)); err=$((err + $5)); fault=$((fault + $7))
                batches=$((batches + 1))
                seed=$((seed + 1))
            done
            echo "== $tag: $round: $batches batches of $count, ok $ok, err $err, fault $fault"
            [ "$fault" -eq 0 ] || fail=1
            ;;
        *)
            out=$( (ulimit -t $((secs * 8 + 120)); nice -n 10 timeout $((secs + 120)) ./pqfuzz "$round" "$secs" 20261210 "$S/certs" "$S/extra" < /dev/null 2>&1; echo "status $?") | tail -4 | tr '\n' ' ')
            echo "== $tag: $round: $out"
            case "$out" in *"status 0"*) ;; *) fail=1 ;; esac
            ;;
    esac
done
exit $fail
