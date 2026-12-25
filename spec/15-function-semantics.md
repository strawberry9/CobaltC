# CobaltC Function Semantics

Status: normative artifact
Version: 1.25.2
Conforms to: `spec/02-schema.md` (Kind: Rule, `rule.fn.*`; Kind: Type
`type.fn`)
Governed by: `CobaltC_Master_Instructions.md` §17 (Function
Interfaces), §23
Realizes: D-0007, D-0010, D-0012, D-0013, D-0019, D-0077, D-0309, D-0317

## 1. Function types

### `type.fn`
**Status:** ACCEPTED

`type.fn<(τ1,…,τn) : τr>`: the type of a named function item
(`fn` declaration, `spec/22` §3) and of a closure that captures
nothing. `is-resource = false`. Its values are item paths
(`spec/06` §7 `[Repr-Fn]`). A closure that captures is an anonymous
struct type (§6), not a `type.fn`; `callable` (§6) is what call
position and `fn`-typed parameters actually require.

**Depends on:** term.function, rule.type.kind

## 2. Call

### `rule.fn.call`
**Status:** ACCEPTED

    [Call]
        ⟨e_f, Σ⟩ →* ⟨r_f, Σ_0⟩;  callable(type-of(r_f), (τ1,…,τn) -> τr)            -- §6
        ⟨e_i, Σ_{i-1}⟩ →* ⟨r_i, Σ_i⟩  for i = 1..n, left to right                     -- D-0007;
            e_i in place position iff is-resource(τi) (spec/13 §1)
        f ∉ any frame stack;  Σ' = Σ_n[ frame-stack(ℓ) := f :: Σ_n.frame-stack(ℓ) ]
        ⟨store(binding(p_i), r_i), Σ'_{i-1}⟩ →^ℓ ⟨(), Σ'_i⟩  for i = 1..n              -- §3 (Σ'_0 = Σ')
        (closures: additionally bind `self` per §6)
        ⟨body(r_f), Σ'_n⟩ →* ⟨r_b, Σ_b⟩                                             -- the body block (spec/14 §1);
                                                                                    -- r_b is in result form
        ⟨block'(f, r_b), Σ_b⟩ →^ℓ ⟨r_b, Σ''⟩                                          -- [Block-Exit] of the parameter frame
        ────────────────────────────────────────────
        ⟨e_f(e1,…,en), Σ⟩ →^ℓ ⟨r_b, Σ''⟩
        side-conditions:
            ⟦ callable(…) ∧ r_i : τi ⟧ discharge: static (rule.type.typing)

**Argument borrows** (D-0107). A path an argument `e_i` forms (`&x`,
`&mut v.f`, a slice) is *pending* from its formation until `store`
binds it to its parameter: `clash` (`spec/04`) does not count a pending
path, so `put(&mut x, read(&x) + 1)` and `overwrite(&mut g, step(&g))`
evaluate their later arguments freely. Once bound, the parameter holds
the path like any other, and a conflict between two parameters —
`two(&mut v, &mut v)` — is found where one of them is used (D-0022);
`swap(&mut a, &mut a)` uses neither (`[Swap-Places]`). A path held by a *value*
an argument computes — the view `&s` gives where a `StringView` is declared, a struct
holding a reference — is not pending: it was formed and stored by the
call or literal that made the value, and it counts like any held path,
so `f(&s, &mut s)`, `f`'s first parameter a `StringView`, meets it when `&mut s` is formed
(D-0179).

**The callee is held** (D-0346 §5). A `fn` value called in place through a
field or an element (`(h.f)(…)`, `(fs[0])(…)`) is in use for the whole
call: an argument whose exclusive borrow, or exclusive reference binding,
reaches that place could replace or destroy the closure that is running.

    [Call-Callee-Held]   disposition: rejected
        e_f a place reached through a field or element, of a `fn` type
        some e_i forms, or is a binding holding, an exclusive path whose place overlaps e_f's
        ────────────────────────────────────────────
        ill-formed; diag.aliasing-conflict
        -- copy the value to a local first: `auto f = h.f; f(&mut h);`

**The callee is read when the call is made** (D-0346 §12). A callee that is
a place holding a `fn` value or a closure (a binding, a field, an element,
a dereference) is evaluated, and its value read, after the arguments, at
the moment of the call: nothing an argument does comes between the read and
the call. An argument that moves the callee, or what holds it, leaves a
place with no value; one that gives the place a new value makes the call a
call of that value. Any other callee expression (a call's result, a closure
written in place) is evaluated before the arguments, in D-0007's order.

    [Call-Callee-Read]
        e_f a place of a `fn` type or a closure type
        e_1 .. e_n evaluated left to right; then e_f evaluated, and read
        ────────────────────────────────────────────
        the call is of the value e_f's place holds then
        -- `f(take(f))`, `(g.f)(release(g))`, `g` a guard: the place holds no value, diag.stale-binding
        --   (refused where the binding itself was moved; a part of it, at the run)
        -- `(s.f)({ s.f = h; 1 })` calls `h`

A `fn` value that the callee expression *makes* (`mk(1)()`, a branch each
of whose results is a call) is a temporary of the call's statement,
destroyed after the call with its result taken first (report A12).

An earlier argument that is or holds a reference is formed before the
later ones run; a later argument that certainly borrows an overlapping
place exclusively, or passes on whole an exclusive reference to a callee
whose access summary certainly writes that place, makes the call fault on
every run and is refused (`diag.aliasing-conflict`, `[Certain-Fault-
Refused]`). The same order holds for format intrinsics, text comparisons
and struct literals' fields (D-0346 §6; reports B05–B08, C05, H02–H04).
Where the overlap or the borrow is only possible, the run checks.

A call evaluates callee then arguments left to right (a callee that is a
place, after them: `[Call-Callee-Read]`), pushes a
*parameter frame* `f`, binds each parameter by `store` (§3), evaluates
the body block in its own frame nested inside `f`, and finally exits
`f`, which ends the parameter objects. `return` inside the body folds
frames only up to the body's frame (§4); `[Call]` alone exits `f`, so
no frame is exited twice (`spec/AUDIT-2.md` B-06). The result `r_b`
— a value or a temporary — flows to the caller's enclosing
construct, which stores it or lets it end at its statement's exit.
Recursion needs nothing further.

    [Call-Stack-Exhausted]   disposition: checked                          -- D-0077
        the implementation cannot give the call a frame (its calls are nested deeper than the
        stack it provides)
        ────────────────────────────────────────────
        ⟨e_f(e1,…,en), Σ⟩ ↛ diag.stack-exhausted     (at the call; the program terminates as for
                                                    any checked fault, spec/18)

How deep calls may nest is implementation-defined, and every conforming
implementation supports at least 10 000 nested calls whose frames each
hold at most 1 KiB of locals. Beyond its limit a call faults: it never
overflows into a host crash (D-0077). `cobc` runs a program
and each of its threads on a large stack, so the depth reached for small
frames is over a hundred thousand.

    [Call-Self-Tail]                                                       -- D-0309
        e_f(e1,…,en) is a self tail call of f (§2a)
        ────────────────────────────────────────────
        as [Call]; the call is not a level of nesting for [Call-Stack-Exhausted]

A self tail call evaluates its arguments, pushes the callee's frame,
runs the body and exits the frames in [Call]'s order: the callee's
first, then the caller's, with nothing between, since the call is the
caller's result. It only does not count toward the depth
`[Call-Stack-Exhausted]` limits, so a function that recurses only that
way runs to any depth (D-0309).

### 2a. Self tail calls

A call `f(e1, …, en)` in the body of `fn f` is a *self tail call* when:

1. its callee is the path naming `f` itself: not a `fn` value, a closure
   or another function, and not written inside a closure's body;
2. `f` has no type parameters;
3. it is in a tail position of `f`'s body: the body's tail expression or
   the operand of a `return`, or, inside a tail position, the tail of a
   block, a branch of an `if` that has an `else`, an arm of a `match`, or
   parentheses; where `f` returns `()`, also a branch of an `if` without
   `else` and a block's last statement when the block has no tail;
4. no parameter of `f`, and no binding `f` declares outside a closure's
   body, has a type that is a resource or holds a `fn` value or a
   closure;
5. no borrow in `f`'s body, `&p`, `&mut p` or `&p[lo..hi]`, has a place
   rooted in the frame: the binding itself, or a place in a binding whose
   type is not a reference reached without a `*`. A place through a
   reference parameter (`&mut n.left` for `n : ref<Node, exclusive>`) is
   the referent's. And the body makes no closure;
6. the static pass leaves nothing in `f`'s body to the run (spec/14 §6,
   D-0281) and places no point check in it (D-0283): every access in it
   is proven.

Conditions 4 and 5 leave the frame nothing to destroy and nothing that
refers to it. Condition 6 means no check in the body can fail. Together
they make the order in which the frame's paths end, before the callee
runs or after it returns, unobservable, which lets an implementation
reuse the caller's storage for the callee.

**Depends on:** type.fn, D-0007, D-0019, rule.fn.closure,
rule.fn.bind-param, rule.control.block, rule.type.typing
**Affects:** state.frame-stack, state.bindings

## 2b. Requirements

### `rule.fn.requires`
**Status:** ACCEPTED

A function may state, in a `requires` block between its signature and its
body (`spec/22` §3), what its caller must establish. Each *requirement*
is a condition `c_k`, optionally the name `d_k` of a run-time diagnostic
(as `fault`'s first argument, `spec/21` §0), and optionally a message
(a format and its arguments, as `assert`'s, `spec/18` §1a). A function
with requirements r1 … rn behaves as the same function whose body begins
with, for each k in order,

    if (!(c_k)) { fault(d_k, message_k) }

with `d_k` `precondition_failed` where none is named, and, where neither
a diagnostic nor a message is given, the message naming the function.

    [Requires]
        the body of f begins with the requirements' statements above, in order;
        each is evaluated once per call, after [Call] binds the parameters
        ────────────────────────────────────────────
        a call of f is [Call] of that body

    [Requires-Fail]   disposition: checked
        ⟨c_k, Σ⟩ →* ⟨false, Σ1⟩, every c_j (j < k) having been true
        ────────────────────────────────────────────
        ⟨e_f(e1,…,en), Σ⟩ ↛ diag.d_k (diag.precondition-failed where none is named),
            located at the call: the call the program wrote (for a call through a
            `fn` value, that call; for a function `std` calls back, the program's
            call of `std`; for `spawn(f, …)`, the `spawn`; for a self tail call
            (§2a), that tail call)

    [Requires-Place]   disposition: rejected
        a `requires` block on `main`, on a type's `drop`, or on a function C
        calls (`extern fn` with a body)
        ────────────────────────────────────────────
        ↛ diag.requires-misplaced (static)

So a fault raised while a requirement is evaluated (an overflow, an index
out of bounds) is that fault, where it happens; a generic function's
requirements are checked for each instantiation, as its body is; a call
through a `fn` value checks them, since the check is the function's; and
a self tail call stays one (§2a's conditions are unchanged), each
iteration checking them. A requirement is no part of `type.fn`. A call
whose known arguments make a requirement false is rejected before the
run (`spec/14` §6, the requirement row).

A requirement states a programming error: data from outside the program
is validated into a `Result`, not guarded by a requirement. A condition
a function believes of its own state part-way through stays an `assert`.

**Depends on:** rule.fn.call, rule.fail.assert, rule.stdlib.prelude (`[Fault]`),
rule.control.flow-analysis, D-0317
**Affects:** state.frame-stack

## 3. Parameter binding

### `rule.fn.bind-param`
**Status:** ACCEPTED

Parameter `p_i : τi` is bound by `rule.value-object.store` into
`binding(p_i)` in the parameter frame:

| Declared `τi` | Argument result | Effect (`spec/05` `store`) |
|---|---|---|
| non-resource, not `ref` | value `v` | fresh object written with `v` (copy) |
| non-resource, not `ref` | place `a` | read, then as above (copy) |
| `ref<τ,m>` | value `a` (the caller formed the borrow) | fresh object holding the reference; `held-by ∋` that object; no new borrow |
| `ref<τ,shared>` (`slice<τ,shared>`) | value `a` of type `ref<τ,exclusive>` (`slice<τ,exclusive>`) | D-0049: first `[Borrow]` shared through `a` (`&*a`, `a` its ancestor), then as above with that reference |
| resource | place `a` | `[Store-Binding-Place-Transfer]`: moves authority; caller's binding invalidated |
| resource | temp `o` | `[Store-Binding-Temp]`: adopted |

The interface therefore states the whole agreement (Master
Instructions §17): a by-value resource parameter *takes* the resource;
a `ref<τ,shared>` parameter can only read; a `ref<τ,exclusive>`
parameter can mutate but not destroy or move; a plain parameter is a
copy. When the parameter frame exits, the parameter object holding a
reference ends and the reference is released from it
(`rule.value-object.object-end`); the reference itself remains valid
for whoever else holds it.

**Depends on:** rule.value-object.store, type.ref, D-0003, D-0006,
D-0018

## 4. `return`

### `rule.fn.return`
**Status:** ACCEPTED

    [Return]
        ⟨e, Σ⟩ →* ⟨r, Σ_0⟩;  ⟨store(result, r), Σ_0⟩ →^ℓ ⟨r', Σ_1⟩      -- result form (spec/05)
        f_b = the frame of the enclosing function's body block
        Σ_2 = unwind-to(f_b, r', Σ_1)                                    -- rule.control.unwind
        ────────────────────────────────────────────
        ⟨E_body[return e], Σ⟩ →^ℓ ⟨r', Σ_2⟩
            where E_body is the context from the body block's root down to the return

    [Return-Unit]   ⟨return, Σ⟩ → ⟨return (), Σ⟩

`return e` puts `e`'s result in result form (a resource binding is
released into a temporary, its obligation exempt from every sweep
that follows), unwinds every statement scope and frame inside the
function body, and makes `r'` the body's result; `[Call]` then exits
the parameter frame. A body's trailing expression reaches the same
state through `[Stmt-Exit]` and `[Block-Exit]` without unwinding —
the two forms are equivalent (`spec/AUDIT-2.md` B-06). `return` is
ill-formed outside a function body (`diag.return-outside-fn`,
static) and is `never`-typed.

**Depends on:** D-0008, D-0019, rule.value-object.store,
rule.control.unwind

## 5. Generic functions

### `rule.fn.generic-call`
**Status:** ACCEPTED

A generic item `fn name<T1..Tn>(τ1 p1, …) : τr` is instantiated by
substitution before `[Call]` applies (D-0010):

    [Generic-Call-Explicit]      name<σ1..σn>(e1..em)                     substitute σi for Ti
    [Generic-Call-Inferred]      name(e1..em); each Ti occurs as exactly the declared type of
                                 some parameter pk whose argument synthesizes σk (all such
                                 parameters agreeing)                        substitute σk for Ti   (D-0012 §3c)
    [Generic-Call-Expected-Type] the remaining Ti are solved by matching τr[known Ti] against
                                 the expected type at the call (rule.type.expected), one
                                 top-level constructor match                 (D-0013)
    [Generic-Call-Uninferable]   disposition: rejected   some Ti determined by none of the above
                                 ill-formed; diag.cannot-infer-type-parameter
    [Generic-Call-Arity]         disposition: rejected   name<σ1..σk>(…) with k > n (a function that
                                 is not generic has n = 0)
                                 ill-formed; diag.type-mismatch             (CHG-0100)
    [Generic-Instantiation-Unbounded]   disposition: rejected   the instantiations the program
                                 needs (from `main`, every function and every call in an
                                 instantiation's body) include one whose type argument nests more
                                 than 64 type constructors or has more than 4,096 in all, or number
                                 more than 100,000
                                 ill-formed; diag.instantiation-unbounded   (CHG-0357)

An unsuffixed numeric literal argument (possibly negated or
parenthesized) is not such evidence while any other remains (D-0079).
`[Generic-Call-Inferred]` uses the other arguments, then
`[Generic-Call-Expected-Type]` applies, and then each literal argument
is typed by its parameter's type under the parameters solved so far
(`rule.type.expected`), as a literal operand takes the other operand's
type (D-0037). A `Ti` that nothing else determines takes a literal
argument's default type (`i32`, `f64`). Arguments are still evaluated
left to right; a literal has no effect, so the order in which evidence
is considered is not observable.

Type arguments a function does not take are rejected, not ignored: a
program's own non-generic `parse` (which hid `std::parse` until D-0134
made that `String::parse`) is what `parse<i64>(&s)` names, so it is an
error whose message points at the generic function meant.

`identity(5: i32)` infers `T := i32` from the argument; `Vec<i32> v
= Vec::new();` from the annotation; `auto v = Vec::new();` is rejected.
With `i64 x`, `max(0, x)` infers `T := i64` from `x`, and the `0` is an
`i64`; `max(3, 4)` infers `T := i32` from the literals' default.
The set of instantiations a program needs is finite or the program is
rejected (`[Generic-Instantiation-Unbounded]`): `fn deep<T>(T x, u32 n)`
calling `deep(Box::new(x), n - 1)` needs `deep<Box<T>>`, which needs
`deep<Box<Box<T>>>`, without end, whatever `n` is at run time. A type
argument that doubles at each call (`f(Two { .a = x, .b = x })`, with
`struct Two<A, B>`) grows exponentially in size while it is still shallow,
so its size is bounded as well as its depth. The limits make the test
decidable; no program is accepted with part of it unchecked. A generic
struct or enum whose own fields need ever larger instantiations of it is
rejected where it is declared (`spec/16` `[Type-Recursion-Expanding]`).

After substitution the body is type-checked as a concrete function
(`rule.type.typing`); `rule.type.kind`'s restriction on how `T` may
be used inside the body makes every instantiation well-typed iff the
generic body is.

**Depends on:** D-0010, D-0012, D-0013, rule.type.expected,
rule.type.typing

## 6. Closures

### `rule.fn.closure`
**Status:** ACCEPTED

    closure-lit ::= 'move'? '[' captures? ']' '(' params? ')' (':' type)? block   -- spec/22 §2; ': type' D-0081
    captures    ::= identifier (',' identifier)*                      -- spec/22 §2

A written result type (D-0081) is the type the body is checked against
(`[T-Closure]`, `spec/12` §5), as a function's declared result type is;
without one, the body's type is taken from the body, or from the
`fn(…) : τ` the closure is used at, and each `return` and `?` in the body
is checked against the type so taken, as against a written one
(`[T-Return]`, `[Propagate]`; CHG-0439: a `?` in a body giving `()` or an
`i32` returned `None` from it).

Let `x1..xk` be the free variables of the closure body (names bound
outside it and used inside; the diagnostic name a `fault(d, …)` call
names is no variable, `CHG-0324`, and an item of the program — a
function, a constant, a `static` — is none either). The written capture list must name
exactly this set, in any order — `[Closure-Capture-List-Rejected]`
otherwise. `m_i` is the *capture mode* of `x_i`: `exclusive` iff the
body contains a write, exclusive borrow, `drop`, or move whose place
root is `x_i`, else `shared` (a syntactic scan of the body's AST —
D-0017); the capture list plays no part in deciding mode, only in
confirming the written set matches the derived one.

    [Closure-Capture-List-Rejected]   disposition: rejected
        {x1,…,xk} (the written capture list, as a set) ≠ the closure body's free variables
        ────────────────────────────────────────────
        ill-formed; diag.capture-list-mismatch

    [Closure-Form-Borrow]
        no 'move';  {x1,…,xk} = the (validated) capture list
        c = the anonymous struct type { f1: ref<τ1,m1>, …, fk: ref<τk,mk> }
        ⟨c{ .f1 = &_{m1} x1, …, .fk = &_{mk} xk }, Σ⟩ →* ⟨temp o, Σ'⟩     -- rule.agg.struct-construct
        ────────────────────────────────────────────
        ⟨[x1,…,xk](params) body, Σ⟩ →^ℓ ⟨temp o, Σ'⟩

        -- inside the body each x_i is the place *self.f_i, reached through the closure's borrow
        -- of x_i, which is live while the body runs: a resource there, or a part of one, is not
        -- moved out or destroyed (diag.move-while-aliased, diag.destroy-while-aliased, before the
        -- run; CHG-0439: it was accepted, and the call faulted); `move [x]` moves it in instead

    [Closure-Form-Move]
        'move';  {x1,…,xk} = the (validated) capture list;  c = { f1: τ1, …, fk: τk }
        ⟨c{ .f1 = x1, …, .fk = xk }, Σ⟩ →* ⟨temp o, Σ'⟩                   -- fields stored per store:
                                                                            -- resources transferred/relocated, plain copied
        ────────────────────────────────────────────
        ⟨move [x1,…,xk](params) body, Σ⟩ →^ℓ ⟨temp o, Σ'⟩

    [Callable-Fn]        callable(type.fn<(τ1..τn) : τr>, (τ1..τn) -> τr)
    [Callable-Closure]   c formed for a closure with parameter types τ1..τn and body type τr
                         ─────────────────────────────────────
                         callable(c, (τ1..τn) -> τr)

    [Closure-Call]   (D-0221, D-0239)
        r_f = place a_c (a binding, field, element or `*r` holding the closure, or the `fn` value
              naming it) or temp o_c
        writes-self(c) ≝ c is a `move` closure whose body writes a capture (some m_i = exclusive)
        m_self = exclusive if writes-self(c), else shared                               -- D-0239
        ⟨borrow(a_c, m_self), Σ⟩ →^ℓ ⟨a_self, Σ_1⟩          -- for temp o_c: from a fresh root path of o_c
        proceeds as [Call] with `self` bound to the reference value a_self
            (a fresh parameter object holding it) and body' = body in which each free x_i
            denotes its capture path:
              a borrow capture: the place *a_i, a_i the reference stored in self.f_i, used as
                it is stored (mode m_i) -- reading the field is not [Read-Ref-Through-Shared]'s
                shared borrow of a_i (D-0239);
              a move capture: the field f_i of the closure object, reached through a_self
        ────────────────────────────────────────────
        ⟨r_f(e1..en), Σ⟩ →^ℓ ⟨r_b, Σ''⟩   as [Call]; a_self invalidated after [Block-Exit] of the parameter frame

A closure is a struct holding its captures (references, or moved
values) plus a call operation; construction, destruction, and
`is-resource` are exactly `spec/16` §1's struct rules — a closure that
moved a resource in owns it (destroyed at its owner's block exit) and
a borrow-capturing closure holds references that live as long as the
closure object does (D-0018; `spec/AUDIT-2.md` B-08). The capture list
is documentation the language holds you to, not a selection mechanism:
it cannot narrow, widen, or override which variables are captured or
how — that is exactly the auto-derived `x1..xk`/`m_i` facts above,
unchanged by this artifact's 2.0.0-era surface-syntax revision. Calling
a closure borrows it shared for the duration of the call (D-0221): the
call reads the closure's captures, and a write the body makes goes
through an exclusive capture, whose own path is checked as any
reference's is. So a closure may be called while a shared borrow of it
lives, and through a shared reference when it holds no exclusive
capture; one that holds an exclusive capture cannot be called through a
shared reference (`[Read-Fn-Through-Shared]`, spec/08, D-0218), and a
call while an exclusive borrow of it lives is `diag.aliasing-conflict`.
Inside the call a borrow capture is the capture's own path, as stored:
the shared `self` does not make it shared (D-0239; read by the letter of
`[Read-Ref-Through-Shared]`, every closure that writes a borrow capture
would have been rejected). This opens nothing: the only way to use a
closure's captures is to call it, and a call through a shared reference
to a closure holding an exclusive capture faults. A `move` closure whose
body writes a capture changes the closure's own storage, so it is
borrowed exclusively for the call (D-0239): called while a shared borrow
of it lives it is `diag.aliasing-conflict` — static when that
conflict is certain (`spec/14` §6 "A closure call", D-0245), dynamic
otherwise — and called through a shared
reference it is `[Read-Fn-Through-Shared]`'s `diag.borrow-exceeds-source`
(`conf.move-closure-writing-capture-through-shared`); before D-0239 both
calls ran, and a shared reference saw the closure's state change. A `fn`-typed parameter accepts any argument
whose type satisfies `callable` with the same signature (a closure
value is passed like any struct — by move).

    [Fn-Value-Read]   (D-0089)
        a place holding a fn value v (directly, or in a field, element or payload)
        is read by value (`[Read]`)
        ────────────────────────────────────────────
        v's closure owns a resource   ⇒ the closure moves to the result; the
                                         place's fn value is left empty
        otherwise                      ⇒ the result holds a copy of the closure
                                         (captures copied as a struct is)

    [Fn-Value-Empty-Call]   disposition: checked
        the called fn value is empty (its closure moved out)
        ────────────────────────────────────────────
        ↛ diag.stale-binding

A `fn` value owns the closure it holds (`[Callable-Closure]`): it is
destroyed, captures included, when that value ends — its binding's block
exit, the destruction of the struct, element or payload holding it, an
`overwrite` or `drop` of it — once. A `fn` type does not say whether its
closure owns a resource, so a read decides at run time: a copy, as for
any plain value, unless the closure owns a resource, in which case the
closure moves as a resource would and the source is left empty. The
result refers to what the closure captured, not to the place it was read
from: `auto f = h.before;` through a reference parameter `h` holds
`h.before`'s captures, not `*h`, so `*h`'s other fields stay free while
`f` lives. A `fn`
value reached through a shared reference, read or called, must hold no
closure with an exclusive capture — a borrow capture its body writes, or
a moved exclusive reference — or the step is `diag.borrow-exceeds-source`
(`spec/08` `[Read-Fn-Through-Shared]`, D-0218): its body would write what
the shared reference reaches. A callee that is a reference to a `fn`
value, or a chain of references ending in one — a `match` arm's binder
over `&e`, a `foreach` binding over `&v`, a `ref<fn(…) : R, _>` binding or
parameter, what `HashMap::get` or `Rc::get` gives — is called through it,
`g(x)` as `(*g)(x)`, and through a shared reference the same check is
made at the call. Where the checker knows the closure (`g` is `&f` of a
local closure whose body writes a capture) the call is refused, the same
`diag.borrow-exceeds-source`.

**Depends on:** rule.agg.struct-construct, rule.alias.borrow,
rule.fn.call, rule.value-object.store, D-0003, D-0017, D-0018

## 7. Programs and `main`

### `rule.fn.program`
**Status:** ACCEPTED

A **program** is a finite set of items (`spec/22` §3) in one root
module. It is well-formed iff every item is well-typed
(`rule.type.typing`), every static `disposition: rejected` rule in
this specification is satisfied, and it declares exactly one
`main` at the root: `fn main() : void` (or `fn main()`) or
`fn main() : u8`, with no parameters, not generic, not `extern`.

    [Program]
        Σ_0 = { items := the program's declarations, frame-stack(ℓ_0) := [], temp-scope-stack(ℓ_0) := [],
                threads := { ℓ_0 ↦ {expr: main(), handle: None, value: None} },
                objects := one object per static item, storage-kind static, holding its first value
                           (spec/17 §1a′, D-0258),
                every other component := ∅ }
        ────────────────────────────────────────────
        execution is the (possibly interleaved, spec/19 §1) reduction sequence from
        ⟨main(), Σ_0⟩ in thread ℓ_0

    [Program-No-Main]   disposition: rejected   no `main` at the root, or it has parameters, a return type other than `void` or `u8`, type parameters, or is `extern`   ill-formed; diag.no-main

    [Terminate-Ok]
        ⟨main(), Σ_0⟩ →* ⟨v, Σ⟩ in ℓ_0
        s = v if main's return type is u8;  s = 0 otherwise (v = ())
        ────────────────────────────────────────────
        ⟨program, Σ_0⟩ ↛↛ terminate(ok(s), Σ)
            -- every handle is a resource owned by some frame or value, and destroying a handle
            -- joins its thread (rule.conc.join), so main's final [Block-Exit] has joined every
            -- thread whose handle main's frames owned, and run every destructor (D-0008); a
            -- thread still running then (its handle held by the thread itself, through an `Arc`,
            -- or kept in a value that is never destroyed) is waited for before s is reported,
            -- and its failure is the outcome (D-0336 §2.16); what main wrote to standard output
            -- is written out before that wait (spec/21 [Print-Buffer]). A thread that never ends
            -- keeps the program running; `exit(s)` ends it at once ([Terminate-Exit]).

    [Terminate-Exit]   (D-0150)
        ⟨exit(s), Σ⟩ in thread ℓ                        -- std::process::exit, s : u8
        f_0 = the bottom frame of Σ.frame-stack(ℓ)
        Σ' = unwind-to(f_0, (), Σ)                       -- rule.control.unwind, thread ℓ only: its
                                                        -- destructors run, as [Fault-Unwind]'s do
        ────────────────────────────────────────────
        ⟨program, Σ⟩ ↛↛ terminate(ok(s), Σ')
            -- other threads take no further steps and their frames are not unwound, as under
            -- [Fault-Unwind]; a value another thread still holds a reference to is left as it
            -- is, not destroyed (its storage is the process's until it ends), and while a thread
            -- that was given references runs so may any value be that a borrow of was given to
            -- `spawn`, to a function that may spawn or to a `fn` value (D-0356, decision 132:
            -- a decided program keeps no record of which of them the thread holds); a destructor that
            -- faults during this unwind does not stop it: its fault is reported, the unwind goes
            -- on with the next destructor (spec/18 §1, D-0336 §2.15), and the outcome is that
            -- fault, terminate(d, Σ''), not ok(s)

`[Fault-Unwind]` (`spec/18` §1) gives the other outcome,
`terminate(d, Σ')`. `[Terminate-Exit]` is `ok(s)` from anywhere in the
program: `exit(s)` has type `never`, so it may stand where any value is
expected. `s` is the program's **exit status** (D-0031).
The **observable behavior** of a program is: the termination outcome
(`ok(s)` or `d`), and the sequence of `extern` calls it performs
(`spec/20` §3) with their arguments — nothing else. A conforming
implementation must produce a termination outcome and extern-call
sequence that some reduction sequence of these rules produces, must
report `ok(s)` to an environment that has exit statuses as status `s`,
must make each `d` distinguishable from every `ok(s)` and from every
other `d` (the form — exit status, message — is not a language
concern), and must not perform an extern call no reduction sequence
performs. The program's arguments, which `rule.stdlib.args` reads, are
part of its environment: fixed before `main` begins, and unchanged
while it runs.

**Depends on:** term.program, term.conformance, rule.fn.call,
rule.fail.fault-unwind, rule.conc.join, D-0019, D-0031

## Change Log

- 1.25.2 — `CHG-0508` (D-0356, decision 132): `[Terminate-Exit]`: what may be lent to a thread still running is left too.
- 1.25.1 — `CHG-0508` (D-0356): §6: a self-writing closure called beside a live shared borrow is refused where the loans analysis finds the conflict certain, in `spec/14` §6's words. No rule changed.
- 1.25.0 — `CHG-0502` (D-0355): `[Fn-Value-Read]`: the copy refers to what the closure captured, not to the place it was read from. §6: a reference to a `fn` value, or a chain of them, is called as the `fn` it refers to; through a shared link the call is `[Read-Fn-Through-Shared]`'s, checked in every form of build, and refused where the closure is a known local that writes what it captured.
- 1.24.0 — `CHG-0492` (D-0346): `[Call-Callee-Held]`: an argument's exclusive borrow reaching the place of a `fn` value called in place is refused (E04); a `fn` value the callee expression makes is a temporary destroyed after the call (A12); a later argument's certain exclusive overlap with an earlier argument's reference is refused, for calls, format intrinsics, text comparisons and struct literals (B05–B08, C05, H02–H04). Restrictive; `[Call-Callee-Read]`: a callee that is a place holding a `fn` value or a closure is evaluated and read after the arguments, when the call is made (an argument that moved or replaced it left a call of a freed closure).
- 1.23.0 — `CHG-0480` (D-0337): `[Terminate-Ok]`: main's output is written before the wait for threads still running (317); `[Terminate-Exit]`: a value another thread still holds a reference to is left, not destroyed (319); a destructor fault during the unwind is reported and the unwind goes on (277).
- 1.22.0 — `CHG-0475` (D-0332): `[Generic-Instantiation-Unbounded]`: a type argument of more than 4,096 type constructors is unbounded.
- 1.21.2 — `CHG-0459` (D-0326): an aside named the retired interpreter `coby` beside `cobc`; it names `cobc` alone. Editorial.
- 1.21.1 — `CHG-0439`: §6 says a `return` and a `?` in a closure body whose type is taken from the body are checked against that type, and that a capture without `move` is not moved out of or destroyed in the body; the rules (`[T-Return]`, `[Propagate]`, `[Closure-Form-Borrow]`) already said so, and both front ends now check it. Clarification.
- 1.21.0 — `CHG-0435` (D-0317): §2b `rule.fn.requires` (`[Requires]`, `[Requires-Fail]`, `[Requires-Place]`): a function's `requires` block, its checks the body's first statements, a failure located at the call. Additive.
- 1.20.0 — `CHG-0410` (D-0309): `[Call-Self-Tail]` and §2a: a self tail call is not a level of nesting for
  `[Call-Stack-Exhausted]`.
- 1.19.1 — `CHG-0404` (D-0306): §2's example of a value an argument computes is the view `&s` gives where a `StringView` is declared, not `String::as_view(&s)`; no rule changes.
- 1.19.0 — `CHG-0357`: §5 `[Generic-Instantiation-Unbounded]`: a program whose generic instantiations do not end is rejected.
- 1.18.0 — `CHG-0324`: §6 a `fault` call's diagnostic name is no free variable of a closure.
- 1.17.0 — `CHG-0320` (D-0258): `[Program]`'s `Σ_0` establishes the statics' objects.
- 1.16.0 — `CHG-0297` (D-0245): a self-writing closure called beside a live shared borrow is rejected statically where the flow facts show the borrow.
- 1.15.0 — `CHG-0288` (D-0239): `[Closure-Call]`: `writes-self`, an exclusive `self` for a `move` closure that writes a capture, and the capture paths; prose.
- 1.14.0 — `CHG-0260` (D-0221): `[Closure-Call]` borrows the closure shared, not exclusively;
  §6's prose says what that permits (D-0219 finding 7).
- 1.13.0 — `CHG-0257` (D-0218): §6 notes `[Read-Fn-Through-Shared]` for a
  `fn` value reached through a shared reference.
- 1.12.1 — `CHG-0207` (D-0179): `rule.fn.call`'s argument borrows: a path held
  by a value an argument computes is not pending. Clarification; both
  implementations already did this.
- 1.12.0 — `CHG-0178` (D-0150): `rule.fn.program` gains `[Terminate-Exit]`:
  `std::process::exit(s)` unwinds the calling thread as a fault does and
  terminates `ok(s)`.
- 1.11.1 — `CHG-0158` (D-0134): the note on type arguments names
  `String::parse` (was `parse`).
- 1.11.0 — `CHG-0126` (D-0107): an argument's borrow is pending until
  `[Call]` binds its parameter.
- 1.10.0 — `CHG-0104` (D-0089): `[Fn-Value-Read]`, `[Fn-Value-Empty-Call]`;
  a `fn` value owns its closure and ends it.
- 1.9.0 — `CHG-0100`: `[Generic-Call-Arity]`: type arguments beyond a
  function's own are rejected.
- 1.8.0 — `CHG-0097` (D-0081): a closure's result type may be written.
- 1.7.0 — `CHG-0095` (D-0079): a literal argument is typed by its
  parameter after the other evidence (`rule.fn.generic-call`).
- 1.6.0 — `CHG-0091` (D-0077): `[Call-Stack-Exhausted]`.
- 1.5.0 — `CHG-0057` (D-0049): `rule.fn.bind-param` binds an
  exclusive reference or slice argument to a shared parameter as a
  shared reborrow of it.

- 1.4.0 — `CHG-0040` (D-0031): `rule.fn.program` allows
  `fn main() : u8`, whose value is the exit status (`[Terminate-Ok]`:
  `terminate(ok(s), Σ)`); `[Program-No-Main]` also rejects a root
  `main` with parameters or another return type; the program's
  arguments belong to its environment.
- 1.3.0 — `CHG-0028`: `rule.fn.program` gains `[Program-No-Main]`,
  the `disposition: rejected` form of the well-formedness sentence
  that already required `main` at the root; it names `diag.no-main`
  (new, `spec/registry/diagnostics.md` 1.6.0). No other change.
- 1.2.1 — Non-normative (consistency pass, `CHG-0009` §"Hygiene"): §5's
  generic-item illustration and §7's `main` signature re-spelled to
  the current surface syntax (`τ p` parameters, `: void`); `fn main()
  : unit` was not a spelling `spec/22` 2.6.0 admits.
- 1.2.0 — `CHG-0002`: closure surface syntax changed from
  `move? |params| expr` to `move? [captures](params) block`
  (`spec/22` 2.1.0). `rule.fn.closure` gains `[Closure-Capture-List-
  Rejected]`: the written capture list must name exactly the body's
  derived free-variable set (`diag.capture-list-mismatch`, new). This
  is the one new rejection case; capture-mode inference (D-0017),
  ownership/move behavior, borrowing, lifetimes, resource handling,
  and type inference are all unchanged — the list documents an
  already-derived fact and is checked against it, never selects it.
  `type.fn`'s own illustration (§1) and `[Callable-Fn]`'s first
  argument re-spelled to `:` for the same reason as `CHG-0001`'s other
  fixes; `callable(...)`'s bare `(τ1..τn) -> τr` signature argument is
  unaffected (never literal surface syntax).
- 1.1.0 — `CHG-0001`: illustrative fragments and `main`'s signature
  re-spelled to `spec/22` 2.0.0 syntax; no rule semantics changed.
- 1.0.0 — Rewritten per D-0018/D-0019 (`spec/AUDIT-2.md` B-06, B-07,
  B-08, B-17, B-18): `[Call]` exits only the parameter frame and takes
  a result-form body value; `[Return]` uses `rule.control.unwind` to
  the body frame; parameter binding is `store`; closures construct a
  struct temporary and are called through an exclusive self-borrow;
  `rule.fn.program` defines `Σ_0`, `main`, termination, and observable
  behavior. All entities `ACCEPTED`.
- 0.4.0 and earlier — superseded.
