# CHG-0499 — A program that keeps its record pays only where the static pass left something (D-0353)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.121401); Update 225
Implements: D-0353
Affects: `spec/conformance.md` 3.340.0; `impl/front/typecheck.cb`, `impl/back/gen.cb`, `impl/back/refs4.cb`,
`impl/back/state.cb`, `impl/cobc/driver.cb`, `impl/cbrt/include/cbrt.h`, `impl/cbrt/src/rt_objs.c`,
`impl/cbrt/tools/exports.txt`, `impl/back/header.cb` and `impl/cir/rt.cb` (generated), `impl/back/passes.cb`,
`impl/tools/validate_c.py`,
`spec/IMPLEMENTATION-NOTES.md` (the runtime's contract); seven new cases. No rule changes.

## What changed

1. **`spawn` given a temporary** (`typecheck::tier_spawn_rule`): a reference a call returns, passed straight
   to `spawn`, is lent whole to the thread, as one bound by `let` first is.
2. **Literal spans** (`typecheck::span_lit`, `outside_span`, `spans_apart`, used where two spans of one root
   are compared): two ranges their literal bounds put apart, or a range and a literal index outside it, share
   no element.
3. **Light frames of a program that keeps its record** (`gen.cb`, `refs4.cb`; none of it in a decided program,
   whose forms these already are, nor where every check is asked for):
   - `refs4::light_elem_ref_lets`: a `let` of an element reference used only as reader and writer, the vector
     a parameter, a referent or a local; lowered by `lower_elem_ref_let` as the element's address.
   - `refs4::light_slice_lets`: a `let` of a slice of plain data from a range, used only directly; its
     accesses are direct (`Fx::direct_refs`), the slice still recorded when formed.
   - the fused element write (`stateless_or_elem_read`, `elem_chain_base`): `v[i] = v[i] op e` and
     `m[i][j] op= e` with stateless indices read and write the element in one access.
   - the step (`Fx::elem_step`, `Fx::step_pending`): the inner vector of `m[i][j]` is reached without a
     recorded borrow; the level that asked for the step writes `cb_elem_step(…)` with its own index.
4. **The runtime**: `cb_elem_step` (inline: nothing where no object can lie over the element) and
   `cb_elem_step_slow` (the element borrowed, the access checked through it, the path ended at once), in the
   runtime's contract table and in the passes' lists of entries that record nothing (`passes::FREE_NAMES`,
   `cir/rt.cb` regenerated), so a statement that only steps keeps no scope. `cb_borrow_check_i` (the inline
   test before `cb_borrow_check`) takes the body's `cb_lf` and its `cb_seen` (four tokens, which
   `ppass.cb` declares beside `cb_lf` at the start of a decided body) and, in a decided body, makes the
   check of a recorded reference once in a mode and returns for it afterwards; under
   `COBALTC_RECORD=full|check` (`cb_inline_off`) every check is made as before. The first form of this rule
   returned without any check, and the gate's `reports_update220_l` case showed what that lost: a reference
   passed stale was read with no fault in a default build.
5. **The note** (`driver.cb`): `note: the program keeps a record of references as it runs (WHY); \`cobc
   --report-tracking FILE\` lists what the run checks`, on a build without `--run`, for a reason that is the
   program's own.
6. **A `Vec` inside an element of another** (`typecheck::vec_element_root`): where the vector expression has
   no place of its own, the element is reached in the outer element, and the access is one to it. Programs
   that wrote `m[i].xs[j]` or `m[i][j]` while a reference to `m[i]` was live and used afterwards are now
   refused (`diag.aliasing-conflict`), before the run where the indices are literals and equal, at the run
   where only values decide.

## Verification

The seven cases under GCC and Clang; the report's four programs and its `galaxies` pair (D-0353, Measured);
the programs that keep paths under `COBALTC_RECORD=full` and `=check` (the phase-3 gate); the compiler's own
source still decided under the changed static pass (`cobc --report-tracking impl/cobc/main.cb`); the sweep of
decided programs (none lost); Update 225's gate profile.
