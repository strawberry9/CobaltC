# CHG-0500 — `boot` makes the compiled std

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.121402); Update 226
Implements: D-0352 (its §1: the library is made when the compiler is built)
Affects: `impl/bootstrap/boot.c`, `impl/bootstrap/README.md`, `README.md`. No rule changes; no specification
file changes.

## What changed

1. **`boot` runs `cobc --build-std`** after the proof and before it builds the formatter, as `impl/build.sh`
   has done since `CHG-0498`. Until now only `impl/build.sh` made the compiled std, so a first build from a
   fresh clone (`README.md`, "Building"; the three machines of `.github/workflows/bootstrap.yml`) had none in
   `impl/target/release/std`, and every program it built compiled `std` again as part of itself. The step
   writes the C only; a build compiles the objects it needs the first time, for its C compiler and flags.
2. **`README.md`** ("Building") says so, and names `cobc --build-std --objects` as the way to compile every
   object at once for one C compiler and level, which is never needed. Its sentence that `boot` builds "the
   formatter and the model" is corrected: the model left in Update 220 (D-0347) and `boot` has no such step.
3. **`impl/bootstrap/README.md`** gains the step by hand (step 6; the formatter and the first program are steps
   7 and 8).

## Evidence

Pushed on the owner's word without a gate and without `boot` having been run with the change. Since then: the
bootstrap workflow of Update 226 was green on Linux (GCC, Clang) and on Windows (MinGW-w64), and the owner ran
the new `boot` on Windows 7 and on Linux, where it made the compiled std correctly.
