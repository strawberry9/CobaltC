# CHG-0509 — A slice had through a channel is checked at each read; the generated C is what current compilers take

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.122501); Update 234
Implements: D-0356 (decision 135)
Affects: the checker (`impl/front`), the code generator (`impl/back`), the gate (`impl/tools/gate.py`), `bench/`,
`spec/conformance.md` 3.348.0. No rule of the language changes.

## Why

Update 233 did not build from its seed on GitHub, with GCC or Clang, on Linux or Windows. The C of a program that
keeps a record of references gave a pointer where a number is taken: an error to GCC 14 and Clang 16, and to the
compilers the project is tested with a warning that `cobc` turns off. The line was a test that had never worked.

## What changed

1. **A slice had through a channel or a lock is checked at each read** [135] (`impl/back/direct.cb`,
   `impl/front/injunoo.cb`). A thread could read, without a fault, the elements of an array whose block had ended,
   where the slice came through a channel, in a struct through a channel, or from behind a mutex. `--all-checks`
   stopped it. Update 232 has this fault too. Slices a `spawn` lent are as fast as they were.
2. **The generated C has no error under GCC 14 and Clang 16** (`impl/back/bodies.cb`).
3. **The gate reads the generated C as those compilers do** (`impl/tests/checks/strict_c.py`): the seed's in every
   profile (the unit `strict-c`), and every conformance program's in the gate profile (`strict-c-corpus`).
4. **The gate builds with the compilers GitHub has** (`impl/tools/gate.py`, the unit `bootstrap`): GCC 15.2 and
   Clang 21.1 are installed on the gating machine beside its own GCC 12 and Clang 14. Each of the four builds a
   clone from the seed and proves the seed again; the two newer ones then run the conformance suite with the
   compiler they made, which is what GitHub's job does. A machine without them passes them over.
5. **The benchmarks are measured with GCC 15.2 and Clang 21.1** (`bench/RESULTS.md`, `bench/README.md`).

## Checked

- The two new conformance cases, and their forms with a struct and with a second slice, under both C compilers, in
  the default form and with `--all-checks`.
- The C of every conformance program and of the seed, read with those errors: none.
- Update 233's seed fails under GCC 15.2 and Clang 21.1 here as it did on GitHub; this one builds, byte for byte the
  same, and the suite passes with each compiler's own build.
- The gate profile, on the commit pushed; the commit message names its run.
