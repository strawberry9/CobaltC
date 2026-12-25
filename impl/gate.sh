#!/usr/bin/env bash
# The gate (D-0307): every check the project runs, as units with declared
# inputs, on a snapshot of the tree; a unit's green verdict is kept under
# the hash of its inputs and never run again on the same inputs.
#
#   impl/gate.sh                  # the gate profile on HEAD: what an ordinary push needs
#   impl/gate.sh rapid            # the least an urgent fix needs: build, records, std's tests, the corpus under GCC
#   impl/gate.sh extended         # the gate, and the units of an evening (the owner says when)
#   impl/gate.sh release          # every unit, the slowest too (the owner says when)
#   impl/gate.sh all              # every unit, the kept verdicts ignored
#   impl/gate.sh UNIT...          # those units only
#   impl/gate.sh --dirty ...      # the working tree as it is, not HEAD
#   impl/gate.sh --list [PROFILE] # the units and whether a green verdict is kept for this tree
#
# impl/tools/gate.py has the unit table and says where the snapshot, the
# store and the runs are.
exec python3 "$(cd "$(dirname "$0")" && pwd)/tools/gate.py" "$@"
