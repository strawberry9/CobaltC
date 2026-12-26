#!/bin/bash
# The constant-time harness: builds ct_targets.cb (with ct_driver.c) under gcc
# and clang with debug information, runs each target under valgrind's
# memcheck with its secrets marked, and sorts the reports with ct_check.py.
# One line per target and compiler:
#   PASS  <target> <cc>: 0 leak, ...        nothing depends on the secret
#   PASS  <toy> <cc>: detected (...)        a toy that leaks was reported
#   KNOWN <target> <cc>: ...                a finding already recorded below
#   FAIL  <target> <cc>: ...                a new finding, or a toy not detected
#   SKIP  ...                               valgrind is not installed
# then "ct: PASS" or "ct: FAIL (n)". Status 0 unless something FAILed. A
# valgrind that did not run is a FAIL, never a PASS.
#
# SKIP IS A FAILURE FOR THE GATE. Without valgrind the script prints SKIP and
# exits 77, and the gate counts status 77 as a failed check unless
# COBALTC_CT_SKIP_OK=1 is set in its environment; the SKIP line says which of
# the two applies.
#
# run.sh --recheck sorts the reports of the last run again (the programs and
# valgrind logs in WORK) without building or running anything: for a change
# to ct_check.py or to a marker comment only. It says so in its last line.
#
# COBC names the compiler (default impl/target/release/cobc). WORK is where
# programs and logs go (default: ${TMPDIR:-/tmp}/cobaltc-ct, kept for
# --recheck). SRC lists the directories whose sources carry the
# `// ct-public:` and `// ct-known:` markers (README.md), default: impl/std
# and this directory.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
COBC="${COBC:-$HERE/../../target/release/cobc}"
WORK="${WORK:-${TMPDIR:-/tmp}/cobaltc-ct}"
mkdir -p "$WORK" || exit 2
SRC="${SRC:-$HERE/../../std $HERE}"
# The C compiler each program is built with: the real one, which first keeps a copy of every C file it is given
# (the program's own C without the functions linked from the compiled std, and that std's files the first time),
# so that ct_check.py finds the function a report's line is in. clang writes DWARF 4: valgrind 3.18.1 cannot
# read its DWARF 5. The extra line of --version keeps the std objects built this way apart from other builds'.
wrapper()
{
    mkdir -p "$WORK/cc" "$WORK/c_$1" || exit 2
    {
        echo '#!/bin/sh'
        # A file is named on the command line or in a response file (`@FILE`, one name a line, perhaps quoted).
        echo "for a in \"\$@\"; do case \"\$a\" in @*) tr -d '\"' < \"\${a#@}\" ;; *) printf '%s\\n' \"\$a\" ;; esac; done |"
        echo "while IFS= read -r f; do case \"\$f\" in *.c) cp -f \"\$f\" \"$WORK/c_$1/\" ;; esac; done"
        echo "$1 \"\$@\" $2 || exit \$?"
        echo "if [ \"\$1\" = --version ]; then echo 'CobaltC constant-time harness'; fi"
    } > "$WORK/cc/$1"
    chmod +x "$WORK/cc/$1"
}
STD_C="${COBALTC_STD_DIR:-$(dirname "$COBC")/std}"
if ! command -v valgrind > /dev/null
then
    if [ "${COBALTC_CT_SKIP_OK:-}" = 1 ]
    then
        echo "SKIP ct: valgrind is not installed; NOTHING WAS CHECKED. COBALTC_CT_SKIP_OK=1 is set, so the gate accepts this skip (status 77)."
    else
        echo "SKIP ct: valgrind is not installed; NOTHING WAS CHECKED. The gate treats this skip (status 77) as a FAILURE: install valgrind, or set COBALTC_CT_SKIP_OK=1 to accept an unchecked run."
    fi
    exit 77
fi

# program, target, expectation:
#   strict   0 leak, 0 guard, nothing recorded as known: constant-time by
#            construction (lines marked `// ct-public:` may be reported)
#   clean    0 leak (guards that are never taken are allowed)
#   leak     a toy: must be reported
#   marked   0 leak, 0 guard, and at least one report on a line the source
#            marks `// ct-known:` or in a function ct_std_markers.txt lists
#            as known (printed as KNOWN; when none is left it FAILs, to be
#            changed to strict)
#   known    leaks, recorded below (printed as KNOWN; FAILs when clean)
# ML-KEM: the matrix is expanded from rho, which the key publishes
# (`// ct-public-fn:` on sample_ntt in kem.cb).
# ML-DSA: key generation and signing may report only where FIPS 204 itself
# decides by a secret-derived value that it then discards or publishes; the
# functions are listed, with the reason for each, in ct_std_markers.txt
# (README.md, "In the tree"). Key generation's one is `known`, not public:
# the rejection sampling of s1 and s2, so key generation is `marked`; its
# arithmetic, like signing's, wraps and leaves no guard (Update 222), and
# signing is strict.
TARGETS="
ct_targets leak-branch leak
ct_targets leak-index leak
ct_targets leak-random leak
ct_targets digest-eq clean
ct_targets secretbytes-eq clean
ct_targets mlkem768-keygen clean
ct_targets mlkem768-encaps clean
ct_targets mlkem768-decaps clean
ct_targets mlkem1024-keygen clean
ct_targets mlkem1024-encaps clean
ct_targets mlkem1024-decaps clean
ct_targets mldsa44-keygen marked
ct_targets mldsa44-sign strict
ct_targets mldsa44-sign-det strict
ct_targets mldsa65-keygen marked
ct_targets mldsa65-sign strict
ct_targets mldsa65-sign-det strict
ct_targets mldsa87-keygen marked
ct_targets mldsa87-sign strict
ct_targets mldsa87-sign-det strict
ct_std_targets x25519 strict
ct_std_targets ed25519-sign strict
ct_std_targets chacha-seal strict
ct_std_targets chacha-open strict
ct_std_targets aes128-gcm strict
ct_std_targets aes256-gcm strict
ct_std_targets aes-gcm-open strict
ct_std_targets hmac-sha256 strict
ct_std_targets hmac-sha384 strict
ct_std_targets hkdf strict
ct_std_targets pbkdf2 strict
ct_std_targets p256-ecdh strict
ct_std_targets p384-ecdh strict
ct_std_targets p256-sign strict
ct_std_targets p384-sign strict
ct_std_targets rsa-pkcs1 strict
ct_std_targets rsa-pss strict
"
# X25519 (was KNOWN until Z2): the field arithmetic is now wrapping and
# widening, so no overflow check stands on a secret operand: strict.
# P-256/P-384 (marked until Update 222): the secret-scalar ladder uses the
# complete formulas of Renes-Costello-Batina (pk.cb, proj_double,
# proj_add_affine), so the branch on equal or opposite operands is gone:
# strict.
# RSA (known until Update 222): the private operation works on fixed-length
# limbs with Montgomery contexts made once in the key, reduces without
# division and picks the exponent's windows by masks: strict.
# KNOWN findings: ML-DSA key generation's rejection sampling (above).
recheck=0
[ "${1:-}" = --recheck ] && recheck=1
bad=0
for cc in gcc clang
do
    if [ $cc = clang ]; then wrapper clang -gdwarf-4; else wrapper gcc ""; fi
    for prog in ct_targets ct_std_targets
    do
        [ $recheck = 1 ] && [ -x "$WORK/${prog}_$cc" ] && continue
        out=$( (ulimit -t 600; nice -n 10 timeout 600 "$COBC" --cc "$WORK/cc/$cc" -g -o "$WORK/${prog}_$cc" "$HERE/$prog.cb") 2>&1 )
        if [ $? != 0 ]
        then
            echo "FAIL build $prog $cc: $(printf '%s' "$out" | head -n 1)"
            bad=$((bad + 1))
            rm -f "$WORK/${prog}_$cc"
        fi
    done
    while read -r prog target expect
    do
        [ -z "$prog" ] && continue
        exe="$WORK/${prog}_$cc"
        if [ ! -x "$exe" ]
        then
            echo "FAIL  $target $cc: $prog was not built"
            bad=$((bad + 1))
            continue
        fi
        log="$WORK/vg_${target}_$cc.log"
        rc=0
        if [ $recheck = 0 ] || [ ! -f "$log" ] || [ "$log" -ot "$exe" ]
        then
            rm -f "$log"
            (cd "$WORK" && ulimit -t 900 && nice -n 10 timeout 900 valgrind --error-limit=no --log-file="$log" "$exe" "$target" > "$log.out" 2>&1)
            rc=$?
        fi
        if [ $rc != 0 ] || ! grep -q 'ERROR SUMMARY' "$log" 2>/dev/null
        then
            echo "FAIL  $target $cc: valgrind did not run the target to its end (status $rc)"
            bad=$((bad + 1))
            continue
        fi
        opts="--c $WORK/c_$cc --c $STD_C"
        for d in $SRC
        do
            opts="$opts --src $d"
        done
        [ "$expect" = leak ] && opts="$opts --must-leak"
        [ "$expect" = strict ] && opts="$opts --strict"
        res=$(python3 -I "$HERE/ct_check.py" "$exe" "$log" $opts)
        crc=$?
        first=$(printf '%s' "$res" | head -n 1)
        nknown=$(printf '%s' "$first" | sed -n 's/.* \([0-9]*\) known.*/\1/p')
        nguard=$(printf '%s' "$first" | sed -n 's/.* \([0-9]*\) guard.*/\1/p')
        case "$expect:$crc" in
            clean:0 | strict:0) echo "PASS  $target $cc: $first" ;;
            leak:0) echo "PASS  $target $cc: detected ($first)" ;;
            marked:0)
                if [ "$nguard" != 0 ]
                then
                    echo "FAIL  $target $cc: a guard on a secret ($first)"; bad=$((bad + 1))
                elif [ "$nknown" = 0 ]
                then
                    echo "FAIL  $target $cc: recorded as marked but nothing known is reported now ($first): change it to strict in run.sh"; bad=$((bad + 1))
                else
                    echo "KNOWN $target $cc: $first"
                fi
                ;;
            known:0) echo "FAIL  $target $cc: recorded as a known finding but now clean ($first): change it to strict in run.sh"; bad=$((bad + 1)) ;;
            known:*) echo "KNOWN $target $cc: $first" ;;
            leak:*) echo "FAIL  $target $cc: the toy's leak was not reported ($first)"; bad=$((bad + 1)) ;;
            *)
                echo "FAIL  $target $cc: $first"
                printf '%s\n' "$res" | tail -n +2
                bad=$((bad + 1))
                ;;
        esac
    done <<EOF2
$TARGETS
EOF2
done
note=""
[ $recheck = 1 ] && note=" (--recheck: the last run's programs and valgrind logs, sorted again)"
if [ $bad = 0 ]
then
    echo "ct: PASS$note"
else
    echo "ct: FAIL ($bad)$note"
    exit 1
fi
