# CHG-0503 — A conformance case that printed the path it was run by

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.121901); Update 229
Implements: none (a correction to a case of D-0355)
Affects: `spec/conformance.md` 3.342.1; one case. No rule changes, and no change to the compiler, the
runtime or `std`.

## What changed

1. **`conf.contained-fault-deep-message-type`** printed the whole text of the contained fault, which holds
   the path the program was compiled by: the file's name where the case is run in its own directory, the
   whole path where the runner gives one. Its recorded output matched only the first. It prints now whether
   the text names `diag.div-by-zero`, which is what the case is about (the fault is contained and the
   program goes on), and the recorded output is the same however the case is run.

## Found by

GitHub's bootstrap workflow on Update 228 (GCC and Clang on Linux, GCC on Windows), whose runner
(`impl/conformance/run.py`) gives each case by its whole path; the gate's runner (`cbtest`) runs a case in
its own directory, and passed it.

## Evidence

The rapid profile on the commit (the run is named in the commit message); the case under
`impl/conformance/run.py` by its whole path, GCC and Clang.
