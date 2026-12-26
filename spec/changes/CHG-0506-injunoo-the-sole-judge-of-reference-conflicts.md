# CHG-0506 — Injunoo, the sole judge of reference conflicts (D-0356)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.122101); Update 232
Implements: D-0356 (decisions 70 to 92)
Affects: the checker (`impl/front`), one place in the lowering (`impl/back/gen.cb`), `spec/conformance.md`,
`impl/STATUS.md`, the guide and the book. No rule of the language changes. Programs the checker refused
without cause are accepted, one program that was stopped at run time is refused before it, and
`COBALTC_INJUNOO` unset now means what `sole,raw` meant.

## What changed

The numbers in brackets are D-0356's decisions.

### The sole judge (`impl/front/check.cb`, `typecheck.cb`, `items.cb`)

1. **The default** [83]. With `COBALTC_INJUNOO` unset or empty, a program the first judge refuses for a
   conflict of an access with a live reference is read again with those refusals kept back, and is
   accepted where Injunoo decides every body one was kept in, twice (the second time with every holder
   living to its end). `judge` is the second judge alone, which lifts nothing; `off`, `why`,
   `shadow:FILE`, `nolex`, `stmt`, `only`, `nocert` and `certbreak` are for diagnosis and measuring.
2. **What stays the first judge's own**: a struct's views of its own field [81], references that
   escape their source, reads of an uninitialised place, the overwrite of a live resource, moves out of
   a field or of `*r`, `[Drop-Reads]`, and the rule for a `fn` value called in place [92]. Injunoo lifts
   no refusal of these.
3. **A waiting binding ends with the one it waits on** [90]: `nest_parked` adds a binding parked in the
   statement loop's queue to the names an `if`'s branch ends at its start, when its blocker is among
   them and nothing else is rooted in it.
4. **The certificate of a refused program** names the refused body: with `--certificate`, a refusal
   that stands makes the first reading once more.

### Injunoo (`impl/front/injunoo.cb`, `injunoo_lower.cb`, `injunoo_form.cb`)

5. **What made it sound for this family** [70 to 82]: copies and captures of values that hold an
   exclusive reference reborrow; a referent's views of itself in summaries, by field; what a call's
   result surely holds; loans carried round a loop; ends within a statement; the run's end tables read
   as lapse points [75]; guards [76]; zero-sized elements [77]; `fn` values called in place [78]; held
   comparison operands [79]; closure twins [80]; a block-like value whole before its place is
   written [82].
6. **Stores through references** [87, 88, 89, 91]: a store through a reference the referent holds
   reaches its referent; a call's value is whole before the place it is assigned to is written; a store
   stays in the referent where the callee's declared type shows it no reference to store through, which
   is not read so where a parameter's type has a mutex, a guard or a handle.
7. **The certificate's check** [91]: an accepting verdict stands only where the body's solution (the
   slots that live, the pairs held on some path and on every path) checks point by point and edge by
   edge, and each function's summary is within what its checked solution gives. A body that does not
   check is left to the run.
8. **A compound assignment through a call** (`*lock(m) += 1;`) keeps what its place was reached through
   to the end of the statement in Injunoo's form [92]; the body was left to the run.

### The lowering (`impl/back/gen.cb`)

9. `g.f` with `g` a guard of a reference stopped the compiler ("field access on a non-struct"); the
   place is now read through the guard and then the reference.

## Conformance

`spec/conformance.md` 3.345.0: `conf.closure-view-of-exclusive-param-written` is refused before the run
(its case renamed `…_rejected.cb`). New row `conf.guard-of-reference-auto-deref`:
`impl/conformance/19-concurrency/guard_of_reference_auto_deref_ok.cb`.
`impl/tests/cases/cobc/injunoo_sole.case` reads the default.

## What was measured

On the conformance cases, the rows, the program corpus, the tools' cases, the guide's and the book's
examples, 45 probe programs, the refused and accepted programs of earlier rounds (each built in the
default form and with every check kept, against Update 231) and about fifteen thousand programs of the
fuzzer: no program accepted that then faults with every check kept; five refusals lifted, each running
the same both ways, of which one (`(m.step)(kill(&mut m))`) was against the rule of [92] and is refused
again; the compiler's own source stays decided.

## Not done

- The proof (D-0356 decision 43) is not written. Of the validator (decision 44) only the check of the
  solution exists; the rules themselves rest on measurement.
- The first judge still runs first, still writes the end tables the run and Injunoo read, and none of
  its code is removed. The rule families of item 2 are not in Injunoo's model.
- Two correct programs of the fuzzer's list (F3, F3b) are still refused.
- Under `COBALTC_INJUNOO=only` (measuring) one body of the compiler, `gen::lower_slice_expr`, is left to
  the run.
