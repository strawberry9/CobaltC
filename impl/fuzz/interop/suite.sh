#!/bin/bash
# The interop suite of std::tls, std::http, std::x509 and the Postgres client (D-0348), on the
# loopback only, one job at a time:
#   x509      x509_checks.cb on the minted material
#   tls       check_tls.sh: loopback cases, raw cases both ways, the OpenSSL and Go matrix
#   http      check_http.sh: http loopback, redirect matrix, fake PostgreSQL server, CRL fetch
#   zcheck    zcheck.sh: no secret left in memory after close
#   usage: suite.sh [CC...] [-- PART...]     (default: gcc clang; every part)
# S names a directory prepare.sh filled; without it a new one is made under ${TMPDIR:-/tmp} and
# kept (its path is printed). Needs OpenSSL with ML-DSA and ML-KEM (OPENSSL, default
# /home/opt/openssl/bin/openssl), go and python3; exit status 2 when one is missing.
# run.sh is the earlier suite (the system's openssl s_server and s_client, curl), kept as it was.
set -u
here=$(cd "$(dirname "$0")" && pwd)
export OPENSSL="${OPENSSL:-/home/opt/openssl/bin/openssl}"
export COBC="${COBC:-$here/../../target/release/cobc}"
[ -x "$OPENSSL" ] || { echo "interop: $OPENSSL not found"; exit 2; }
for t in go python3; do command -v $t > /dev/null || { echo "interop: $t not found"; exit 2; }; done
ccs=""
parts=""
seen=0
for a in "$@"
do
    if [ "$a" = -- ]; then seen=1; elif [ $seen = 0 ]; then ccs="$ccs $a"; else parts="$parts $a"; fi
done
[ -n "$ccs" ] || ccs="gcc clang"
[ -n "$parts" ] || parts="x509 tls http zcheck"
if [ -z "${S:-}" ]
then
    S="${TMPDIR:-/tmp}/cobaltc-interop-$$"
    "$here/prepare.sh" "$S" || exit 1
fi
export S
echo "interop: material in $S"
status=0
for cc in $ccs
do
    for part in $parts
    do
        case $part in
            x509)
                mkdir -p "$S/run"
                # The "stale" OCSP responses are minted with a next update one minute ahead, and the
                # checks that use them read the clock: wait until the newest of them is past it.
                newest=0
                for f in "$S"/certs/*/ocsp_stale.minted
                do
                    [ -f "$f" ] || continue
                    t=$(cat "$f")
                    [ "$t" -gt "$newest" ] && newest=$t
                done
                left=$((newest + 75 - $(date -u +%s)))
                [ "$left" -gt 0 ] && sleep "$left"
                (ulimit -t 900; nice -n 10 timeout 900 "$COBC" --cc "$cc" -o "$S/run/x509_checks.$cc" "$here/x509_checks.cb" < /dev/null) > "$S/run/build.x509.$cc.log" 2>&1 || { echo "== $cc: BUILD FAILED x509_checks"; status=1; continue; }
                out=$( (ulimit -t 600; nice -n 10 timeout 600 "$S/run/x509_checks.$cc" "$S/certs" "$S/extra" < /dev/null 2>&1) | tail -3)
                echo "== $cc: $(echo "$out" | tail -1)"
                case "$out" in *", 0 failed"*) ;; *) echo "$out"; status=1 ;; esac
                ;;
            tls) "$here/check_tls.sh" "$cc" t2 t3 t6 t4 t5 x || status=1 ;;
            http) "$here/check_http.sh" "$cc" || status=1 ;;
            zcheck) "$here/zcheck.sh" "$cc" || status=1 ;;
            *) echo "interop: no part $part"; exit 2 ;;
        esac
    done
done
[ $status = 0 ] && echo "interop: PASS" || echo "interop: FAIL"
exit $status
