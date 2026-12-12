# D-0347 — The executable model removed

Status: decided by the owner, 2026-12-06 ("drop it from the project and remove references to it"). Implemented by
`CHG-0492`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0219, D-0241, D-0270, D-0299, D-0300, D-0307, D-0346
Supersedes: D-0219's tool (`cobmodel`, `impl/model`) and its comparison, D-0241's `--as-licensed` reading,
D-0270's replay of the model's runs, D-0299's `cobmodel certify`, and the *modelled* word of an edition's tier
(`CHG-0263`). Their findings stand; the text they repaired is unchanged.
Affects: `impl/model` (removed), `impl/tests/fragment` (new, the model's sample), `impl/tools` (`gate.py`,
`manifest.py`, `assurance.py`, `battery_stages.sh`; `certify_model.py` and `replay_model.py` removed), `impl/build.sh`,
`impl/bootstrap/boot.c`, `impl/cobc` (the help text and the certificate's header), `spec/OVERVIEW.md` §11,
`spec/ASSURANCE.md`, `spec/STABILITY.md` §4, `spec/README.md`, `spec/22`, `proofs/README.md`, the guide, the book

## Problem

`cobmodel` was a second program written from the specification alone that ran a small fragment of the language
(integers, references, two fixed structs, threads, mutexes, channels, vectors of references) over every
interleaving, compared with the compiler on generated programs (D-0219). Three things were true of it by Update 220.

- **The defects found since were outside it.** The second memory-safety reports' summary (§2.7) found that the
  model reached almost nothing of the 101 reports: it had no text, no user destructor, no destructor fault and no
  `exit`. The reports came from stress programs and review, as did those of Updates 208 to 219.
- **Each rule had to be written twice.** Extending it to D-0346's rules was done in this Update's work (a resource
  with a faulting destructor, `Vec` of it, text in a `let`, `drop`, `exit`, `[Drop-Reads]`, a guard holding its
  mutex). The one disagreement the comparison then showed was a gap in the model (an uncontained deadlock's unwind),
  not a defect of the compiler.
- **Its comparison was the slowest check the project had.** The enumeration of programs of three statements over
  the extended alphabet was 280,815 programs, each explored over every interleaving before a sample was taken.

The owner does not use the tool, and asked for it to be removed.

## Decision

1. **`cobmodel` and `impl/model` are removed**, with `impl/tools/certify_model.py`, `impl/tools/replay_model.py`,
   the gate's unit `model`, the battery's `model sample` step and the *modelled* word of the manifest's tier.
   Editions before 2026.121101 keep the word they were published with.
2. **Its sample is kept as programs**: `impl/tests/fragment`, the hand-written cases and every program the
   compiler once disagreed with the rules on, the 22 written from the second memory-safety reports among them.
   Each file's `// OUTCOME:` lines record the outcomes the rules allow it; no tool reads them.
3. **The gate's unit `fragment`** runs what did not depend on the model: `lake build` of `proofs/` with no `sorry`,
   the runtime's runs replayed through the mechanised rules (`impl/tools/replay_runtime.py`), the certificate's
   second reading (`impl/tools/factcheck.py`) and the validator of the decided C (`impl/tools/validate_c.py`), over
   `impl/tests/fragment` and the showcase.
4. **The evidence kind *exhaustive* leaves `spec/ASSURANCE.md`.** Nothing enumerates every interleaving of a
   program now. What stands about threads: the conformance suite, `cobc --explore N` (a sample of schedules, each
   replayable), the proofs over their own fragment, and the runtime's replay.
5. **No language rule changes.** The specification gaps the model found (D-0219, D-0221, D-0222, D-0246) were
   repaired in the text, and their conformance cases remain.

## What is given up

An independent derivation of the alias and thread rules for the fragment, and a statement, for a small threaded
program, of every outcome the rules allow. A user who wants more than `--explore`'s sample has no tool for it.

## Alternatives considered

- **Keep it, with the comparison reduced to a stride of the enumeration.** Implemented for an hour of this Update
  and set aside on the owner's word: the cost of writing each rule twice stays.
- **Keep the tool but take it out of the gate.** A tool no check runs goes stale with the first rule change.

## What is left

Nothing. The model's source as it stood (Update 219's, and this Update's extension) is not in the tree.
