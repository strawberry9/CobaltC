#!/bin/bash
# The vector harness: builds each driver and runs each vector set, under gcc
# and clang, one job at a time, each bounded. Prints one line per set and
# compiler,
#   PASS <set> <compiler>: <the driver's summary>
#   FAIL <set> <compiler>: ...
# then "vectors: PASS" or "vectors: FAIL (n)"; status 0 when all passed.
#
#   run.sh               the vendored trimmed sets (data/)
#   run.sh --full DIR    every vector, made first by trim.py --full from the
#                        publishers' files in DIR (see MANIFEST)
#
# COBC names the compiler (default impl/target/release/cobc). WORK is where
# programs are built (default a directory under ${TMPDIR:-/tmp}).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
COBC="${COBC:-$HERE/../../target/release/cobc}"
WORK="${WORK:-${TMPDIR:-/tmp}/cobaltc-vectors-$$}"
DATA="$HERE/data"
mkdir -p "$WORK" || exit 2
if [ "${1:-}" = --full ]
then
    DATA="$WORK/full"
    python3 -I "$HERE/trim.py" --full "$2" "$DATA" > /dev/null || exit 2
    cp "$HERE/data/lms_self.txt" "$DATA/lms_self.txt"
fi
bad=0

# The sets: name, driver, vector file, seconds allowed for the run.
SETS="
sha3 sha3_vectors sha3.txt 600
ml-kem ml_kem_vectors ml_kem.txt 600
lms lms_vectors lms.txt 900
lms-self-signed lms_vectors lms_self.txt 1800
x25519 x25519_vectors x25519.txt 300
ml-dsa-acvp ml_dsa_vectors ml_dsa_acvp.txt 900
ml-dsa-wycheproof ml_dsa_vectors ml_dsa_wycheproof.txt 1800
"

for cc in gcc clang
do
    built=""
    while read -r name driver file limit
    do
        [ -z "$name" ] && continue
        exe="$WORK/${driver}_$cc"
        case " $built " in
            *" $driver "*) ;;
            *)
                out=$( (ulimit -t 600; nice -n 10 timeout 600 "$COBC" --cc $cc -o "$exe" "$HERE/$driver.cb") 2>&1 )
                if [ $? != 0 ]
                then
                    echo "FAIL $name $cc: $driver.cb did not build: $(printf '%s' "$out" | head -n 1)"
                    bad=$((bad + 1))
                    continue
                fi
                built="$built $driver"
                ;;
        esac
        # Programs run in the work directory, never in the source tree.
        out=$( (cd "$WORK" && ulimit -t "$limit" && nice -n 10 timeout "$limit" "$exe" "$DATA/$file") 2>&1 )
        rc=$?
        summary=$(printf '%s' "$out" | tail -n 1 | sed "s|$DATA/||")
        if [ $rc = 0 ]
        then
            echo "PASS $name $cc: $summary"
        else
            echo "FAIL $name $cc (status $rc): $summary"
            printf '%s\n' "$out" | grep '^FAIL' | head -n 5
            bad=$((bad + 1))
        fi
    done <<EOF2
$SETS
EOF2
done
case "$WORK" in
    */cobaltc-vectors-*)
        rm -f "$WORK"/*_gcc "$WORK"/*_clang "$WORK"/full/*.txt
        rmdir "$WORK/full" 2>/dev/null
        rmdir "$WORK" 2>/dev/null
        ;;
esac
if [ $bad = 0 ]
then
    echo "vectors: PASS"
else
    echo "vectors: FAIL ($bad)"
    exit 1
fi
