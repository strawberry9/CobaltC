# CHG-0507 — Injunoo: kept doubts, renamed binders, containers of exclusive references (D-0356)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.122401); Update 233
Implements: D-0356 (decisions 93 to 95)
Affects: the checker (`impl/front`), the certificate (`impl/cobc/certificate.cb`), `spec/14-control-flow.md`
§6, `spec/conformance.md`, the guide and the book. One rule of the language changes: a memory-only
container of exclusive references holds them to its last use, not to its block's end.

## Why

Two reports from users of Update 232, each with programs that reproduce it: a set of false "perhaps"
verdicts in a C compiler written in CobaltC, and a parallel sort that lost its decision and ran up to
190 times slower with the record kept. Each was checked against Update 232 before anything was changed.

## What changed

The numbers in brackets are D-0356's decisions.

1. **Injunoo's doubt is no longer dropped** [93] (`impl/front/check.cb`). A body in which the first
   judge placed a point check (D-0283) kept the first judge's word whatever Injunoo found: a body
   Injunoo left to the run was built with no record. Only Injunoo's own point-check verdict now leaves
   such a body as it is. This was a hole, not a loss of precision: a conflict Injunoo could not rule
   out went unchecked in such a body.
2. **The certificate carries Injunoo's word** [93] (`impl/front/check.cb`, `impl/cobc/certificate.cb`):
   a body Injunoo leaves to the run is written `left`, with the reason `Injunoo: …`; it was written
   `decided` from the first judge's records alone.
3. **A store through an exclusive reference inside an argument** [94] (`impl/front/injunoo_lower.cb`,
   `ty_excl_deep`): possible only where what the reference refers to may hold a loan. An
   `Option<ref<Vec<i64>, exclusive>>` argument no longer leaves its callers to the run.
4. **A struct pattern that renames a field** [94] (`impl/front/injunoo_lower.cb`): in
   `Ctx { alignment: a, .. } = ctx;` the binder `a` is bound to the field `alignment`. The lowering had
   the two the wrong way round, so a later `a = …;` was an assignment to no place it knew and the body
   was not modelled.
5. **A memory-only container of exclusive references** [95] (`impl/front/injunoo_lower.cb`;
   `impl/front/typecheck.cb`, `quiet_holder`): a `Vec<slice<u64, exclusive>>` or
   `Vec<ref<T, exclusive>>` holds what it holds to its last use, as a `Vec` of shared references does,
   in both judges and in the run (the holder ends after the last statement of its block that names
   it). The first judge's refusal "is not used again, but holds its references until its block ends"
   is gone for such a holder.

## Conformance

`spec/conformance.md` 3.346.0: `conf.vec-of-exclusive-refs-kept-to-block-end-rejected` becomes
`conf.vec-of-exclusive-refs-end-at-last-use` (accepted); new rows
`conf.vec-of-lent-slices-emptied-then-whole`, `conf.destructure-renamed-binder-assigned` and
`conf.option-of-exclusive-reference-argument-decided`.

## Not done

- Injunoo still judges one family of rules alone (an access against a live reference). The first
  judge keeps the others and still says, for threads, escapes and `fn` values behind shared
  references, which bodies keep a record: measured on the suites with Update 232, it leaves 88
  bodies to the run that Injunoo decides. Injunoo must hold each of those reasons before the first
  judge's code can go.
- The gate profile ran for this Update; what the rapid profile of Update 232 skipped is covered by it.
