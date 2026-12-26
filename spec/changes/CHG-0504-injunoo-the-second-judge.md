# CHG-0504 — Injunoo, the second judge of references (D-0356)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.121902); Update 230
Implements: D-0356
Affects: `spec/14` 1.59.0 (§6, the loans analysis; evaluation order, the formatting intrinsics), `spec/conformance.md` 3.344.0; the checker; the lowering of the formatting intrinsics; `impl/STATUS.md`

## What changed

The numbers in brackets are D-0356's decisions.

### The checker (`impl/front`)

1. **Three new modules** [1–13, 15–41]:
   - `injunoo_form.cb`: the form (locals, parts, places, points, calls) and what the checker records per
     body;
   - `injunoo_lower.cb`: the lowering of one checked body instance to the form;
   - `injunoo.cb`: liveness, the flow of loans, the one rule, the summaries and their fixed point, the
     verdicts, and the shadow report.

   They import nothing from the code generator, and the generator imports nothing from them.
2. **The type check records what Injunoo needs** (`typecheck.cb`, about 120 lines, at the end of the file
   and in five hooks) [13]. The hooks are at the start and end of a body's walk (`ck_run`), at the typing
   of an expression (`check_expr`) and of a local (`gamma_set`), and at the resolution of a user call
   (`check_named_call`, `check_user_call`). The record is a body's expression types, its locals' types and
   its calls' resolved callees; it is lowered and dropped at the body's end. Nothing is recorded unless
   the judge or the shadow report is on.
3. **The judgement** (`check.cb`, after the rewrite rounds and before the static asserts) [14, 42]:
   - for each body the checker decided, a certain fault refuses the program with the first such fault in
     source order;
   - a doubt adds the body to `Items::tracking_needed`, with the reason `Injunoo: …`;
   - bodies the checker left or point-checked are untouched.
4. **The switch `COBALTC_INJUNOO`** takes parts separated by commas:
   - `off` turns the judge off (`inj_judge()`: on unless a part is `off`);
   - `judge` turns it on, which is the default when the variable is unset;
   - `shadow:FILE` writes, for each body, where Injunoo's verdict differs from the checker's, and a
     `#summary` line of counts and times. It works with the judge on or off.
5. **Cost on large bodies** [18]: the flow takes a point again only when its state
   changed, filters a point's state by liveness only where a slot may die there, and sorts only the pairs
   a point adds. Found by `check_scales_with_nesting_and_references.case` (4,000 references live at once),
   whose `--check` the first build of this change did not finish within its CPU limit.
6. **Module lines** for the three modules in `impl/cobc/main.cb`, `impl/cobfmt/main.cb` and
   `impl/cbparse/main.cb`, which share `check.cb`.

6a. **The right side first, through a computed index** [33]: `place_names` (`injunoo_lower.cb`) reads the
   names of an index computed from them (`Vec::len(&v) - 1`), so that
   `*Vec::index_exclusive(&mut v, Vec::len(&v) - 1) = e` evaluates `e` first as with a plain index.

### The formatting intrinsics (`impl/back/gen.cb`)

6b. **A reference argument is read again at the call** [45]: `lower_fmt`, in a body that keeps its record
   (`x.tracked`), repeats the read check of every argument that reads through a reference and is not the
   last, once all arguments have run and before the output is put together. A reference to a number keeps
   its reference in a temporary for that. The C of a decided body is unchanged byte for byte.

### What programs see

7. A program the checker decides and Injunoo finds a certain fault in is refused at compile time
   (`diag.aliasing-conflict`, `diag.destroy-while-aliased`, `diag.reference-escapes-scope` or
   `diag.move-while-aliased`; a `from` clause the computed row exceeds is a doubt, not a refusal). The message names the loan, where it was made, the access, and a later
   use, ending with "(Injunoo, D-0356)".
8. A body the checker decides and Injunoo cannot prove keeps the record at run time.
   `--report-tracking` names it with the reason `Injunoo: <why>`. `--all-checks` is unchanged.
9. No program the checker refuses is accepted. No body the checker left is decided.

### Tests

10. Conformance cases for the fuzzer's holes, each with its row in `spec/conformance.md` and its recorded run:
   - refused: `conf.nested-vec-range-beside-element-ref` (U2), `conf.nested-vec-range-call-beside-element-ref`
     (U2b), `conf.struct-view-through-exclusive-ref-text-grown` (U4), `conf.closure-in-field-local-written-before-call`
     (a closure stored in a field);
   - stopped at run time: `conf.element-ref-two-source-from-push` (U1), `conf.element-ref-two-source-from-write`
     (U1b), `conf.closure-view-of-exclusive-param-written` (U3), `conf.question-mark-error-carries-param-data`
     (the `find_entry(d, …)?` shape).
11. `objectless_strings_by_binding_rejected.cb` (`spec/21`) reads the `HashMap` value where it is evaluated
    (`*Option::unwrap_or(…)`), so that it stays decided. Its run and its record are unchanged.
12. `conf.closure-holders-end-with-owner`: a holder of closures ended at the block's close with the
    closures' owner is accepted, and the judge finds no conflict in it (D-0356 decision 31). The program
    keeps its record for its type (`Vec<fn() : usize>`) either way, so the case is not a cost case;
    `injunoo_switch.case` checks that `--report-tracking` names no `Injunoo:` reason for it.
13. `impl/tests/cases/cobc/injunoo_switch.case`: U2 refused with the variable unset and with `judge`, and
    decided with `off`; `off,shadow:FILE` writes a `#summary` line; `--report-tracking` of U1 prints the
    `Injunoo:` reason (none with `off`), and its run stops at the fault.
14. `impl/tests/fragment/three-p000373.cb` (`two(r1, r1)`) is refused before the run; its header says so.
15. The formatting intrinsics: `conf.printf-ref-arg-later-clear-dynamic` (a `&String` that may be `&v[0]`,
    `v` cleared by a later argument: stops at run time, where the text had been read from freed memory),
    `conf.printf-ref-arg-later-clear-other-ok` (the same call, the `if` giving another binding: runs),
    `conf.fmt-number-ref-arg-later-remove-dynamic` (`sprintf` of a reference into a `HashMap` whose entry
    a later argument removes: stops at run time).

## Found by

The survey of the reference checker's 92 findings by cause (D-0356, Problem). The differential fuzzer,
which builds each generated program in the default form and with `--all-checks` (U1 to U4, F1 to F4).
The probes of the reviews of Updates 220 to 228. The hundred programs of D-0355.

## Evidence

The corpora were measured with the implementation before it was brought onto Update 228 (D-0356, Evidence;
the oracle is `--all-checks` of the final compiler of Update 228):

- 3,589 programs (2,302 accepted): 8 bodies moved from decided to keeping a record, each listed with its
  cause. There were 4 new refusals, each a fault the full record shows, and none of a correct program.
  13 of the 16 decided-and-faulting programs are caught.

On Update 228 with this change, the judge on by default:

- `cobc --report-tracking impl/cobc/main.cb` says "no run-time tracking" (10,233 bodies, all agree), and
  `--prelude-summary impl/std` is `impl/front/prelude.cb`.
- The decided set of `showcase`, `bench` and `impl/tests/programs` is unchanged line for line.
- The lowering sweep, judge on against off, over every tracked program with `fn main` in
  `impl/conformance`, `showcase`, `book/examples`, `bench`, `impl/tests/programs` and `impl/tests/fragment`,
  and the performance guide's programs (3,069 files):
  - 1,681 decided both ways, 243 not decided both ways, 1,144 refused both ways;
  - one newly refused: `impl/tests/fragment/three-p000373.cb`, `two(r1, r1)`, a fault by
    `[Excl-Copy-Twice]` that its header expects;
  - the `printf` case of item 11 moves from decided to not decided unrepaired, and is decided both ways
    repaired.
- `cbtest conformance` (GCC, Clang) and `cbtest cases` pass with no failure; the new conformance cases
  pass by their whole paths (`impl/conformance/run.py`), GCC and Clang. With the judge off, the four
  refused ones are accepted (the closure stored in a field then
  stops at run time with `diag.stale-binding`), and the four run-faulting ones run to the end with a wrong
  or freed value.
- `cobc --emit-c impl/cobc/main.cb` at `-O2` on an idle machine, judge off and on alternately, three runs
  each, medians, final build: 12.3 % more wall time (185.0 s to 207.8 s), 12.8 % more CPU time, 5.5 % more
  peak memory (1,082,564 KB to 1,142,052 KB); the first build: 8.1 % more wall time (190.0 s to
  205.4 s), 5.7 % more memory; the six pairs together, 10.0 % more wall time.
- `check_scales_with_nesting_and_references.case`: `--check` of 4,000 references live at once, 25.3 s of
  CPU time on the first build (over its limit of 20 s), 13.8 s on the final one (10.1 s with the judge
  off).
- The gate's own sweep, which also reads the local stress programs: thirteen decided before and not with
  the first build of the judge. Twelve (generated seeds writing `*Vec::index_exclusive(&mut v,
  Vec::len(&v) - 1) = e`) are decided again with item 6a. The thirteenth, `stress/d0196/case_obj.cb`, holds
  the `printf` line of decision 45, a use after a removal: its old decision was wrong, it keeps its record
  now, and the sweep's baseline says so.
- The formatting intrinsics (item 6b): ten probes (`printf`, `sprintf`, `eprintf`, `String::appendf`; a
  `&String`, a view's range, a number, an enum) stop with `diag.stale-binding` in the default form, with
  `--all-checks` and with the whole record, GCC and Clang, where six of them read freed memory or printed
  a stale value before (AddressSanitizer: heap-use-after-free before, no report after); the same calls
  whose `if` takes the other branch run; the same arguments given to a function behave the same way; the
  emitted C of 35 decided programs that use the intrinsics is the same byte for byte.
- The standard gate on the commit (the run is named in the commit message).
