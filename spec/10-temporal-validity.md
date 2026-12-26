# CobaltC Temporal Validity

Status: normative artifact
Version: 1.12.2
Conforms to: `spec/02-schema.md` (Kind: Rule, `rule.temporal.*`)
Governed by: `CobaltC_Master_Instructions.md` §17 (Temporal Validity),
§23
Realizes: D-0005 (two-layer checking), D-0011 (elision), D-0018, D-0312 (the
`from` clause)

## 1. Dynamic baseline (already in force)

`inv.temporal-validity` is fully enforced by rules defined elsewhere;
this artifact adds static refinements only.

- Every access through a path checks `temporally-valid(a, Σ)`
  (`rule.value-object.read`/`write`, `rule.alias.borrow`,
  `rule.resauth.*`).
- A path is invalidated by: its object ending
  (`rule.value-object.object-end`); the last object holding it ending
  or overwriting it (`object-end`, `rule.value-object.write`); the end
  of the statement that formed it, if nothing holds it and it is not
  the statement's result (`rule.control.stmt`); transfer or
  relocation of its object (`rule.resauth.transfer`/`relocate-in`).
- A binding's object ends when its frame exits
  (`rule.control.block`); a local reference, slice or `StringView`
  binding's, after its last use (`[Ref-Binding-Last-Use]`, D-0111).
- A static's object, and an addressed constant's (`spec/17` §1a′, §1a,
  D-0258), never ends: a path to it is invalidated by nothing, and a
  reference to it escapes nothing (§2's `referent-block` is the program).

## 2. Static refinement: lexical escape

### `rule.temporal.ref-escape`
**Status:** ACCEPTED

Definitions over program text (all decidable without execution):
- `decl-block(x)`: the block (or function body) whose statement list
  declares binding `x` (a parameter's `decl-block` is its function's
  body).
- `referent-block(e)` for a borrow expression `e = &_m e'`: if `e'`'s
  place root is a binding `x` of non-reference type, `decl-block(x)`;
  if `e'`'s place root is `*r` or a projection through a reference-
  typed binding `r`, `referent-block(e) = referent-block(the
  expression that initialized r)` when that is a syntactically visible
  borrow in the same function, else `unknown`.
- A reference-valued expression `e` **escapes** to block `B` if its
  value is stored by a local declaration or assignment into a binding whose
  `decl-block` is `B`, stored into a field of an aggregate whose own
  value escapes to `B`, or is the result of the function body (then
  `B = caller`, treated as enclosing every block of the function).
- A closure without `move` is such an aggregate: `[Closure-Form-Borrow]`
  (`spec/15`) stores `&_{m_i} x_i` for each capture `x_i` in a field, so
  each capture of non-reference type is a borrow expression with
  `referent-block = decl-block(x_i)`, escaping wherever the closure's
  value does (`CHG-0113`). That is also into a container: a closure
  without `move` that is a field of a struct or array literal, a
  variant's payload or a `Box`'s content, or that is pushed or inserted
  into a local `Vec`, `HashMap` or `Queue`, escapes with that value or
  container; one that so reaches the function's result is
  `diag.reference-escapes-scope` (`B = caller`), a capture of a
  reference-typed parameter included, since the closure borrows the
  parameter's own binding, not its referent.
- A store *through* a reference whose referent is a syntactically visible
  borrow (`ref<…, exclusive> r = &mut g; *r = e;`) stores into the
  referent's binding: `e` escapes to `decl-block(g)`. `swap(&mut a, &mut b)`
  stores each value into the other's binding, `replace(&mut a, e)` stores `e`
  into `a`'s (D-0346 §1).
- Inside a closure's body each capture is declared in a block of its own
  that strictly encloses the body's: a view of a local or of a by-value
  parameter of the body stored into a capture escapes (D-0346 §1).
- The value of a block, or of an `if`'s or a `match`'s branch, escapes to
  the block that holds the expression: a closure that is such a value and
  captures without `move` a binding of that block, or captures by `move` a
  borrow that the block made of one of its own values and does not write
  after, holds a reference to a binding that ends with the block. Where the
  closure's binding is used after the block, it is ill-formed
  (`diag.destroy-while-aliased`; a certain fault on that path, `[Certain-
  Fault-Refused]`).

    [Ref-Escape-Rejected]   disposition: rejected
        e = &_m e' with referent-block(e) = B_r ≠ unknown
        e escapes to B with B strictly lexically enclosing B_r, or B = caller
            and the referent's root binding is not a reference-typed parameter
        ────────────────────────────────────────────
        ill-formed; diag.reference-escapes-scope

    [Ref-Escape-Through-Facts]   disposition: rejected   (reports 382, 394, 395, 414; D-0340)
        e the result of the function body (or of a `return`), a reference, slice, `StringView`,
        holder of them or `handle<τ>`, or a closure without `move` bound to a local;
        on some path to e, e (or what it is bound to, the captures of the closure, the borrows its
        `spawn` lent) holds a loan of a binding of this frame (rule.control.flow-analysis), and not
        of a reference-typed parameter's referent
        ────────────────────────────────────────────
        ill-formed; diag.reference-escapes-scope
        -- `[Certain-Fault-Refused]` (spec/18): returned through a binding or an `if` as directly; and
        -- a holder of references that surely holds a loan of a binding when that binding's block
        -- ends, and is used after it, is diag.destroy-while-aliased at the block's end; one that
        -- only may hold it is the run's (spec/14 §6, "A block's end")

Where `referent-block` is `unknown` (the reference flows through a
non-visible path — a call other than the elided case in §3, a value
read out of an aggregate, a `match` binding), and the loans analysis finds
no loan of a binding of the frame in it either (a reference chosen from a container by
a run-time value), no static rule applies and §1's dynamic baseline is the
enforcement (`disposition: checked`
at the use). This boundary is language-defined: it is exactly the
syntactic visibility stated above, not implementation quality
(Master Instructions §12; `spec/AUDIT-2.md` B-10 for the general
mechanism).

### `rule.temporal.drop-reads` (D-0346 §2)
**Status:** ACCEPTED

A binding whose end *reads* what it refers to -- its type has a user
destructor (`spec/07`), or holds a thread handle (the end joins), a guard
(the end unlocks through it) or such a value in a part -- must not refer to
a binding that ends before it. Bindings of one block end in reverse
declaration order (`[Block-Exit]`, D-0233), so a reference from such a
binding to a binding declared *after* it is read after its referent has
ended:

    [Drop-Reads]   disposition: rejected
        x and y bindings of one block, y declared after x
        x's end reads (a user destructor, a handle, a guard, in x or a part)
        on some path, x holds a loan of y when the block ends (rule.control.flow-analysis)
        ────────────────────────────────────────────
        ill-formed; diag.destroy-while-aliased

    [Drop-Reads-Self]   disposition: rejected
        x's end reads, and x holds a view of one of its own parts
        ────────────────────────────────────────────
        ill-formed; diag.destroy-while-aliased
        -- x's parts end in turn: one part's end may read another already destroyed

The same holds at a function body's end. A binding whose type ends quietly
(no user destructor, no handle, no guard) keeps bug 265's permissive rule:
its end reads nothing, so a dangling reference in it is harmless until
used. The loan of the later binding need be held on one path only: the
binding's end comes on every path, so the read is certain once that path
is taken (`[Certain-Fault-Refused]`). A write that makes such a binding's views stale is not refused on the ground
that nothing reads them after it: its end does (the run checks, D-0346 §2).

**Depends on:** inv.temporal-validity, type.ref, D-0005,
rule.control.flow-analysis

## 3. Interprocedural refinement: elision and the result's sources (D-0011, D-0312, D-0318, D-0319)

### `rule.temporal.elision`
**Status:** ACCEPTED

    [Call-Elided-Lifetime]
        v_f has signature (…, ref<τ,m>, …) -> τ_r, where τ_r is a reference
            type or may hold a reference (D-0088, D-0319), and its source
            parameters are at positions K: the parameters its `from` clause
            names (D-0312, D-0318), else its one reference-typed parameter
        for each k in K, the call's k-th argument expression is e_k, and
            b_k is referent-block(e_k) (if e_k is itself `&_m e'`) or
            decl-block(x) (if e_k is a binding x of reference type
            initialized by a visible borrow), else unknown
        ────────────────────────────────────────────
        for rule.temporal.ref-escape, the call expression is treated as a
        borrow expression whose referent-block is the innermost of the
        known b_k (they nest: every e_k is visible at the call), else
        unknown; for rule.control.flow-analysis, as a borrow of each e_k
        -- A source argument whose referent the result only reads references out of (spec/14
        -- §6's call row: a cursor's take, `Cur::word(&mut c)` of `struct Cur { slice<u8, shared>
        -- rest; }`, a view of the bytes `c.rest` views) has no b_k: the result refers to what
        -- the holder keeps, which `[Ref-Escape-Through-Facts]` follows, not to the holder
        -- (D-0355). Returned, or assigned outward from the cursor's block, the take is
        -- well-formed when the bytes outlive that place; a cursor over a local buffer is not.

    [Call-Multi-Ref-Return-Rejected]   disposition: rejected
        v_f has no `from` clause, and either
            v_f's return type is a reference type and v_f has 0 or ≥ 2
            reference-typed parameters, or
            v_f's return type may hold a reference without being one and
            v_f has ≥ 2 reference-typed parameters (D-0319)
        ────────────────────────────────────────────
        ill-formed; diag.lifetime-elision-ambiguous

    [Result-Source-Form]   disposition: rejected
        v_f is declared `fn f(…) : τ from p_1, …, p_n`
        some p_i is not a parameter of v_f whose declared type is a
            reference type or may hold a reference (D-0355), or
            p_i = p_j for some j < i, or τ may hold no reference
        ────────────────────────────────────────────
        ill-formed; diag.result-source-invalid

    [Result-Source-Probe-Only]   disposition: rejected
        v_f is declared `fn f(…) : τ from p_1, …, p_n`
        q ∉ {p_1, …, p_n} is a parameter of v_f whose type (in the
            instantiation checked; a type parameter counts) may hold a
            reference
        an occurrence of q in v_f's body is not probed
        ────────────────────────────────────────────
        ill-formed; diag.result-source-kept

Here a *reference type* is a `ref`, a slice or a `StringView` (D-0047,
D-0053), and a type *may hold a reference* when it is one or holds one
in a field, an element, a payload, a type argument or a closure's
captures (`Vec<StringView>`, `Option<ref<T, shared>>`).

**The `from` clause** (D-0312, D-0318). `fn f(…) : τ from p` names the
parameter the result's references come from, and `from p, q, …` the
parameters they may come from, any of them, as the run decides. It is
the one way to return a reference from a function with several
reference parameters: `[Call-Elided-Lifetime]` uses the named
parameters where it would use the one, so the call borrows each named
argument while the result lives, and the result lives no longer than
the innermost of them. So is it for a result that holds references
without being one (an `Option<ref<T, shared>>`, a `Vec<StringView>`, a
struct with a reference field): with several reference parameters it
names its sources too (D-0319), and its call borrows them. A
parameter taken by value whose type may hold a reference (a struct with
a view field, an `Option<StringView>`, a `fn` value) is named as a
reference parameter is: the result may keep what it holds, so the call
gives the result that argument's facts (`fn renamed(R r, StringView d)
: R from r, d`, a by-value builder step; `fn mk(StringView t, fn(u64) :
u64 f) : Handler from t, f`; D-0355). Every
parameter the clause does not name whose
type may hold a reference (a type parameter counts, in every
instantiation) may only be *probed*, read for a value that holds no
reference of it:

- An occurrence of q is *derived* by the smallest expression around it
  when that expression is `(e)`, `e.f`, `e[i]`, `*e`, a borrow `&e` or
  `&e[lo .. hi]` of a place under it, or a call taking it as an argument
  whose result's type may hold a reference; and the derived expression is
  derived in turn. An occurrence is *probed* when the first expression
  around it that is not a derivation is a *probe*: the operand of an
  operator; a field, element or referent read whose type holds no
  reference; or an argument of a call of a named function whose result's
  type (in the type arguments the call writes, where it writes them:
  `StringView::parse<usize>(q)`) holds no reference, or whose own `from`
  clause does not name that parameter, and none of whose parameters
  other than the argument's own can receive one (the one that may
  receive references is given them, and does not keep q: `Vec::push(q,
  i)`; CHG-0439). A parameter the callee's own `from` clause does not
  name is only probed there, so no other parameter receives it
  (`HashMap::get_mut_ref(m, key)` keeps `key` nowhere). And where the
  callee is a function of the program with no type parameter and no
  `unsafe` block, a parameter that can receive one does not count when
  the callee's body, judged by these rules with its result not kept,
  keeps the argument's parameter nowhere (a call met again while it is
  judged adds nothing; past six calls deep it counts).
- A parameter *can receive* a reference when its type holds an exclusive
  reference or slice to a type that may hold one; a raw pointer to one,
  by value or behind an exclusive reference; a `mutex`, a guard, a
  `Channel` or an `AtomicPtr` whose content may hold one, behind any
  reference; or a `fn` value or a closure, which may be called with it
  (but not a closure written at the call with no capture, or each of
  whose captures has a type that can receive no reference (a number, a
  shared view), and no `unsafe` block, given for a `fn` parameter whose
  result holds no reference:
  `Vec::binary_search_by(v, k, [](ref<u32, shared> a, ref<u32, shared> b)
  : bool { *a < *b })` and `Vec::retain(v, [lim](ref<u32, shared> r) :
  bool { *r >= lim })` keep `k` and `v` nowhere, D-0355). A `fn` value or
  closure given for such a `fn` parameter (called with what can receive
  no reference, returning none) is itself received only by a parameter
  whose type can hold it: one holding a `fn` value, or mentioning a type
  parameter the `fn` type does not (`Vec::retain(v, [gone](..) : bool {
  .. })` keeps `gone` nowhere: a `Vec<T>` holds no `fn(ref<T, shared>) :
  bool`; D-0355).
- A binding declared with a value made from q (a copy, `StringView c =
  q;`, or a `foreach`'s hidden holders of `StringView::as_bytes(q)` and
  its elements) is followed as q from its declaration to the end of its
  block: its occurrences are classified as q's would be, and it keeps q
  only where one of them is kept (report 183). A closure given where
  nothing keeps it keeps only what its body's occurrences keep, not its
  captures (report 183). A `match` whose scrutinee is made from q
  (`if (Some(rest) = StringView::strip_prefix(q, "x."))`, which is such a
  `match`) keeps q only where its arms' binders are kept: each binder is
  followed through its arm as such a binding is, every part read through
  it counting as kept, and the scrutinee is otherwise classified as a
  probe would be (report 183 after Update 208). A binding *assigned* such
  a value later is not followed: the assignment keeps q.
- A value whose type holds no reference keeps nothing, wherever it goes
  (`port = d.port;` of a `u16`, `Ok(*p)` of a `u32`, `Option<i64> top =
  Vec::pop(st);`): what making it does is classified as a probe's would
  be (D-0355). The types are the body's as it is checked, in the
  instantiation judged, a text literal where a `StringView` is declared
  included (`Err("stack empty")`). A borrow or a range of a part of q
  (`&d.code`, `&d.code[0 .. 2]` of an `array<u8, 4>` field) keeps q,
  though the part's own value is plain.
- An argument of a call is kept by another argument only where that
  argument's type, in the instantiation called, can receive it:
  `Shelf::remove(&mut t.cold, q)` with `fn Shelf::remove<V>(ref<Shelf<V>,
  exclusive> s, StringView key)` probes q where `t.cold` is a
  `Shelf<u64>`, whose parts can hold no view, though a `Shelf<V>` in
  general could (round 11, finding 223-1).
- Where the body does not type, its own error is reported and this rule
  is not judged (round 11, finding 237-1).
- Anything else keeps q: a binding's initializer (but for the bindings
  just followed, and for a binding whose written type is a number or
  `bool`, which holds no reference: its initializer is classified as a
  probe's would be), either side of an assignment, a `return` or a body's
  result, a part of an aggregate literal, the scrutinee of a `match`
  with no binder (or one named q) or of a `foreach`, a capture of a closure that is kept or called where its
  result is kept, a `spawn`'s argument, an argument of a call through a
  `fn` value, in a body none of whose closures captures anything and
  that has no `unsafe` block (the value was made elsewhere, so it can
  keep an argument only in its result, in another argument, or in what
  it captured where it was made, which the body's result does not
  reach): through a `fn` parameter that no binding of the body
  redeclares, an argument is kept only where another argument, not a
  literal, is given for a parameter of its type that can receive one, or
  where the result is kept and its type may hold one (`f(cfg, *a)` with
  `fn(ref<Cfg, exclusive>, StringView) : bool f` keeps `cfg` nowhere);
  through any other `fn` value, the one argument of a call whose result
  is not kept and whose other arguments are literals is probed
  (`if (!(r.ok)(v))`; D-0355). A guard bound to a local (`guard<u32> g =
  lock(tally);`) is followed as a binding made from q is: locking q and
  writing through the guard keeps q only where the guard is kept
  (D-0355). A kept occurrence is `[Result-Source-Probe-Only]`.

So no reference of q reaches the result, or anything the caller keeps,
and the caller may use q's argument as soon as the call returns. The
rule is a syntactic check of one body, in each instantiation, with no
lifetime to infer; it is deliberately conservative (a body that keeps
q in a local and then only probes the local is rejected, and so is a
generic body keeping a `T`, which may be a view). Without the
clause a function returning a reference takes exactly one reference
parameter, and one returning a value that holds references at most one
(D-0319). `StringView::split(StringView v, StringView sep)
: Vec<StringView> from v` is the standard library's use: the
separator is any text, and the parts are views of `v` alone. A clause
names each parameter once, and may name every reference parameter:
`fn longer(ref<String, shared> a, ref<String, shared> b) :
ref<String, shared> from a, b` returns either, and its caller can
change neither argument while the result is used.

Inside such a function the returned reference is an ordinary path
derived (through the parameter's reference) from the caller's object;
D-0018's use-time checking already makes every later use sound. The
elision rule adds only the *static* escape diagnostic at the call
site, by naming which argument the result's validity depends on. It
no longer suspends anything (`spec/AUDIT-2.md`: D-0015's suspend
layering is gone). Functions with zero reference parameters may not return a
reference, and functions with several only with a `from` clause:
`feat.explicit-lifetime-parameters` (`spec/registry/features.md`),
lifetime parameters relating several inputs to a result, stays
`REJECTED` (`CHG-0022`); the clause names one set of sources for the
whole result and needs no lifetime (`feat.result-source-clause`,
D-0312, D-0318). A result whose parts come from different sources (a
pair of references, one from each argument) is not expressible; a
caller needing that shape composes single-source helpers. A slice (`slice<τ, m>`, `spec/16` §3a, D-0047) is a borrow
here as a reference is: it counts as a reference parameter and as a
reference result, and a slice of a local may not escape its scope.

**A confirmed trade, not a gap.** What a call's result refers to is what
the caller's loans analysis (`rule.control.flow-analysis`) takes it to
hold: the loans of its source arguments, as the callee's summary gives
them within the bound of the elision or the `from` clause. So a reference
a function gives out of its argument is, in the caller, a loan of that
argument, as if a visible `&` or `&mut` had formed it there: with
`fn first(ref<Vec<i32>, shared> v) : ref<i32, shared> { &(*v)[0] }`, a
`Vec::push(&mut v, 8)` between `auto r = first(&v);` and a use of `*r` is
refused before the run, whether or not that `push` would move the
storage. This is intended: `&(*v)[0]` is a borrow of the vector itself,
the run would stop at the `push` too, and refusing the shape early costs
the programmer less than a fault found late. A reference `std` itself
gives out of its storage (`Vec::index_shared`, `HashMap::get`) is another
matter: it refers to an element, and whether a later `push` or `insert`
moves that element depends on the values. That conflict is not certain
(`spec/14` §6, *Certain*), so the program is accepted, its body keeps a
record of references, and a use after the element has moved is
`diag.stale-binding` (`conf.e2e-vec-realloc-stale-ref`). No sharper static
rule is proposed: refusing exactly where a reallocation occurs would
require value-range reasoning (`rule.control.flow-analysis`'s own stated
scope excludes it beyond literals and stable names) for no safety gain,
at real cost to the conceptual economy the analysis keeps (Master
Instructions §9).

**Depends on:** D-0011, D-0018, D-0088, D-0312, D-0318, D-0319, rule.temporal.ref-escape, rule.fn.call

## Change Log

- 1.12.2 — `CHG-0510` (D-0356, decision 136): two items under `[Result-Source-Probe-Only]`'s probing forms: an argument is kept by another only where that one's type, as called, can receive it.
- 1.12.1 — `CHG-0508` (D-0356): `[Ref-Escape-Through-Facts]`, `[Drop-Reads]` and the prose of `rule.temporal.elision` are stated by loans, as `spec/14` §6 now is. What a result holds is read from the callee's summary; a reference `std` gives out of its storage, held across a call that may move the storage, is the run's; a holder that only may refer to a binding whose block ends is the run's.
- 1.12.0 — `CHG-0502` (D-0355): `rule.temporal.ref-escape`: a closure without `move` escapes with the struct, variant, `Box` or local collection it is kept in. The `from` clause's probes: a parameter the callee's `from` clause does not name is only probed; a callee of the program without a type parameter or `unsafe` has its body read for whether it keeps a parameter; a binding whose written type is a number or `bool` holds no reference. `[Result-Source-Form]`: a `from` clause may name a parameter passed by value whose type may hold a reference. Fifth review: a guard of a mutex parameter, a capture-free closure given to a function whose result holds no reference, and a call through a `fn` parameter (per parameter) are probes; a user struct or enum gives its field and payload types to the `from` rule. Sixth review: a plain value out of an unnamed parameter keeps nothing; a tail `match` on a local `Option` of plain data refers to what its arms name; a closure given a shared element reference and returning a plain value stores nothing; a cursor's take may be returned or assigned outward. Seventh and eighth reviews: a range or borrow of a field of a parameter the `from` clause does not name keeps it; a path that gives a text literal keeps nothing; a reference to an inner local carried out of its block by a reborrow is `diag.destroy-while-aliased`.
- 1.11.0 — `CHG-0492` (D-0346): `rule.temporal.ref-escape` follows a store through a reference with a visible referent, `swap` and `replace`, a store into a closure's captures, and a closure that is a block's or a branch's value (reports A04, A07, A10); `rule.temporal.drop-reads` (`[Drop-Reads]`, `[Drop-Reads-Self]`): a binding whose end reads may not refer to a binding declared after it, nor view its own parts (A09, A18, M01). Restrictive.
- 1.10.0 — `CHG-0483` (D-0340): `[Ref-Escape-Through-Facts]`: a reference, view, holder, handle or closure returned through a binding, an `if` or a `spawn` whose facts on some path reach a binding of the frame is refused (382, 395, 414; D-0284's dynamic case withdrawn); a holder that may refer to a binding ending in its block and is used later is refused (394).
- 1.9.0 — `CHG-0481` (D-0338): `[Result-Source-Probe-Only]`: a `match` (or `if (Some(b) = …)`) whose scrutinee is made from a probe-only parameter keeps it only where its binders are kept (183).
- 1.8.0 — `CHG-0479` (D-0336): `[Result-Source-Probe-Only]`: a binding declared with a value made from the parameter is followed as it through its block, and a closure given where nothing keeps it keeps only what its body does (report 183).
- 1.7.0 — `CHG-0439` (D-0319): `[Call-Multi-Ref-Return-Rejected]` applies
  to a result that holds references without being one, from two or more
  reference parameters; `[Call-Elided-Lifetime]` reads such a result's
  clause (it took the first reference argument, whatever the clause
  named). `[Result-Source-Probe-Only]`'s probe reads a call's written
  type arguments, and the parameter that may receive references does
  not keep the argument given it. Restrictive for a holder result with
  no clause; additive otherwise.
- 1.6.0 — `CHG-0437` (D-0318): a `from` clause may name several
  parameters: `[Call-Elided-Lifetime]` borrows each named argument and
  takes the innermost referent-block, `[Result-Source-Form]` rejects a
  name given twice, `[Result-Source-Probe-Only]` probes the parameters
  it does not name. Additive.
- 1.5.0 — `CHG-0413` (D-0312): the `from` clause names a result's source
  parameter: `[Call-Elided-Lifetime]` uses it, `[Call-Multi-Ref-Return-Rejected]`
  does not apply, `[Result-Source-Form]` and `[Result-Source-Probe-Only]`.
- 1.4.0 — `CHG-0320` (D-0258): §1 a static's object never ends.
- 1.3.0 — `CHG-0131` (D-0111): a local reference binding's object ends
  after its last use.
- 1.2.0 — `CHG-0113`: `rule.temporal.ref-escape` states that a closure
  without `move` stores a borrow of each capture (clarification; the
  rule already covered it through `[Closure-Form-Borrow]`).
- 1.1.0 — `CHG-0055` (D-0047): `rule.temporal.elision` counts slices
  as references.

- 1.0.3 — Non-normative (`CHG-0022` §"Hygiene"): `rule.temporal.elision`'s
  closing note updated — `feat.explicit-lifetime-parameters` is now
  `REJECTED`, not merely recorded/undesigned; no rule changed.
- 1.0.2 — Non-normative (`CHG-0016` §"Hygiene"): §3 gains a paragraph
  confirming that `conf.vec-ref-then-push-tracked`'s static rejection
  of the same-function shape, ahead of the dynamic `diag.stale-binding`
  a differently-shaped access gets, is an intended conservative trade;
  no rule semantics changed.
- 1.0.1 — Non-normative (consistency pass, `CHG-0009` §"Hygiene"): one
  reference to the retired `let` keyword in §2's definition of
  "escapes" re-worded (`CHG-0001` missed this file).
- 1.0.0 — Rewritten per D-0018 (`spec/AUDIT-2.md` B-03, B-10):
  `[Ref-Escape-Rejected]` stated over defined syntactic functions
  (`decl-block`, `referent-block`, escapes); `[Call-Elided-Lifetime]`
  reduced to its static role. All entities `ACCEPTED`.
- 0.3.0 and earlier — superseded.
