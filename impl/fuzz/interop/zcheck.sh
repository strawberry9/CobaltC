#!/bin/bash
# The clearing of secrets in std::tls, tested: after a loopback handshake, data and close, no
# traffic secret, record key or IV, key-schedule secret or ephemeral private key is anywhere
# in the process's writable memory; with the stream still open the scan finds the live record
# keys and nothing of the handshake (which also shows that the scan finds what is there).
#   S=DIR zcheck.sh CC      (CC: gcc or clang)
# The program is built over a copy of impl/std/tls.cb with witnesses added (tls_witness.py:
# test build only, mounted as a module beside zrun.cb's copy in $S/run). There is no control
# build with the clearing switched off: `secure_zero` is std's own and cannot be replaced
# from a program.
set -u
here=$(cd "$(dirname "$0")" && pwd)
: "${S:?S is the directory prepare.sh filled}"
COBC="${COBC:-$here/../../target/release/cobc}"
cc=$1
mkdir -p "$S/run" && cd "$S/run" || exit 1
python3 -I "$here/tls_witness.py" "$here/../../std/tls.cb" tlszw.cb > /dev/null || exit 1
cp "$here/zrun.cb" zrun.cb || exit 1
(ulimit -t 900; nice -n 10 timeout 900 "$COBC" --cc "$cc" -o "zrun.$cc" zrun.cb < /dev/null) > "build.zrun.$cc.log" 2>&1 || { echo "== $cc: BUILD FAILED (zrun)"; tail -8 "build.zrun.$cc.log"; exit 1; }
fail=0
run()   # run EXPECT FAMILY PROFILE [hold]
{
    local expect=$1
    shift
    echo "== $cc: $* : expect $expect"
    nice -n 10 timeout 120 python3 -I -u "$here/zscan.py" "./zrun.$cc" "$expect" "$S/certs" "$@" || fail=1
}
for case in "p256 standard" "p256 x25519" "p384 p384" "mldsa87 cnsa2"
do
    # shellcheck disable=SC2086
    run none $case
done
run live p256 standard hold
[ $fail = 0 ] && echo "== $cc: zcheck PASS" || echo "== $cc: zcheck FAIL"
exit $fail
