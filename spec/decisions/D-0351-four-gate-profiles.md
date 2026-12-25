# D-0351 — Four gate profiles: rapid, gate, extended, release

Status: decided by the implementer on the owner's request of 2026-12-12 ("at least two gate profiles … one for
rapid fixes that need to go out as soon as possible, one for when I have a lot of time to spare, and possibly
intermediary ones"; the details left to the implementer). Implemented by `CHG-0496`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0307
Revisits: D-0307's two profiles, and what its *gate* profile runs on every tree
Affects: `spec/README.md` (the evidence tiers); no rule of the language

## Problem

D-0307's gate had two profiles: *gate*, which a push needs, and *release*. Update 223 changed one mapping in
the PostgreSQL client and one conformance case, and its gate profile ran 2 hours 45 minutes; the release
profile takes about ten hours. Nothing lay below the first for a fix that must go out, and nothing between the
two. Where the 165 minutes went (run `20261212_014207`):

- 37 minutes in `build` and `bootstrap`, whose inputs were the whole tree: a commit of records alone ran both
  again (run `20261211_103434`: 38 minutes for nothing else);
- 49 minutes in `premises` and `lowering`, which are about the compiler's elisions and the lowering's cost, for
  a change that touched neither;
- 18 minutes in `bootstrap` for what `build` had shown in part (the new compiler writes the seed) and what
  GitHub's workflow shows after every push under GCC, Clang and on Windows;
- the red verdicts the records of earlier Updates name were mostly a stale expectation, a stale baseline, a
  time limit on a loaded machine or a table of names in a reader (`lowering`, `fragment`), not a fault in the
  change.

## Decision

1. **Four profiles, each holding the one before it.** A verdict is kept across them: a unit green on its inputs
   is not run again by a larger profile.

   | Profile | For | Units it adds |
   |---|---|---|
   | `rapid` | an urgent fix | `build`, `format`, `formatter`, `records`, `portable`, `sweep-check`, `std-tests`, `corpus-gcc` |
   | `gate` | an ordinary Update | `corpus` (GCC and Clang, in `corpus-gcc`'s place), `tests`, `guide`, `book`, `showcase`, `differential`; `premises`, `bootstrap`, `lowering` on their narrow inputs |
   | `extended` | an evening | `premises`, `bootstrap`, `lowering` on all their inputs; `fragment`, `all-checks`, `slow-cases`, `verify` |
   | `release` | all the time there is | `fixpoint`, `runtime`, `programs`, `proofs-kernels`, `external` |

   `rapid` and `gate` run freely; `extended` and `release` on the owner's word.
2. **Narrow inputs.** `premises`, `bootstrap` and `lowering` each name, beside their inputs, the narrow ones:
   the compiler and the runtime as written, without `std` and without what is generated from `std` (its
   summary, its function values, the registry's copy, the seed). Below the extended profile a verdict on the
   narrow inputs keeps the unit; a run writes a verdict for both.
3. **The build's inputs are what it builds.** `build` and `bootstrap` read the tools' sources and the registry,
   not the texts, the corpus or the gate's own tools. The snapshot records the inputs its programs were built
   from, and a later run builds again only when they differ.
4. **What rapid leaves, and to whom.** Clang and Windows: GitHub's workflow after the push. The tools' own
   cases, the guide's and the book's examples, the showcases, the sanitizers, the lowering's numbers: the next
   push, which must be of the gate profile or a larger one. A rapid push is for a change outside the compiler
   and the runtime; for one inside them it is refused unless asked for by name.
5. **The tiers.** A rapid push is *reviewed*; *tested* is the gate profile, *battery* the extended and release
   profiles' units too. The manifest lists every unit's verdict as before.

## Not decided here

A compiled program kept and reused by the test runners when its C, the runtime and the C compiler are unchanged
(about three quarters of a case's time is the C compiler) would shorten every profile. It is a cache of
compiles, which the owner ruled out for `cobc` after reports 262 and 263; it is not done, and waits for the
owner's word. `cbtest` does not print a case's time; the suite's 1,704 cases take three times as long as the
2,420 rows, and which cases those minutes are is not yet measured.
