# CobaltC Control Flow

Status: normative artifact
Version: 1.59.0
Conforms to: `spec/02-schema.md` (Kind: Rule, `rule.control.*`)
Governed by: `CobaltC_Master_Instructions.md` §12, §23
Realizes: D-0008 (scope-end destruction), D-0018, D-0019

## Purpose

Defines blocks and frames, statement scopes, `if`, `while`, `break`,
`continue`, the unwinding fold that `return`/`break`/`continue`/fault
termination reuse, and the one static analysis
(`rule.control.flow-analysis`) every "`discharge: static` where
provable" side-condition in this specification refers to.

## 1. Blocks and frames

### `rule.control.block`
**Status:** ACCEPTED

    block ::= '{' statement* expr? '}'          -- spec/22 §2

    [Block-Enter]
        f ∉ any Σ.frame-stack(·)
        body = stmt-scoped(s1, discard) ; … ; stmt-scoped(sn, discard) ; stmt-scoped(e, keep)
                                                                            -- e absent ⇒ stmt-scoped((), keep)
        ────────────────────────────────────────────
        ⟨{ s1 … sn e }, Σ⟩ →^ℓ ⟨block'(f, body), Σ[ frame-stack(ℓ) := f :: Σ.frame-stack(ℓ) ]⟩

    [Block-Step]   via [Context] with E = block'(f, □)

    [Block-Exit]
        head(Σ.frame-stack(ℓ)) = f;  r ∈ {v, temp o}      -- the body's result, already in result form (§1a)
        Owned = { o | owned-by-frame(o, f, Σ) } \ objs-in(r)
        o_1, …, o_n = Owned ordered by descending formed-at of holder(o_i, Σ)
                                          -- last bound first: reverse declaration order, an object moved
                                          -- into a later binding ending with it (D-0008, D-0233)
        ────────────────────────────────────────────
        ⟨block'(f, r), Σ⟩ →^ℓ ⟨r, Σ_n[ frame-stack(ℓ) := tail(Σ.frame-stack(ℓ)),
                                       bindings := Σ_n.bindings restricted to frames ≠ f ]⟩
        where Σ_0 = Σ and
            Σ_i = result of ⟨destroy(holder(o_i, Σ)), Σ_{i-1}⟩      if o_i ∈ Σ_{i-1}.destruction-obligations
                                                                        and init-state(o_i, Σ_{i-1}) = valid
                                                                        -- rule.resauth.destroy
            Σ_i = result of ⟨end-object(o_i), Σ_{i-1}'⟩               if o_i ∈ Σ_{i-1}.destruction-obligations
                                                                        and init-state(o_i, Σ_{i-1}) = uninitialized,
                                                                        Σ_{i-1}' = Σ_{i-1} with o_i's obligation removed
                                                                        and authority(ℓ, destroy, o_i) consumed
                                                                        -- D-0327: an object never written
                                                                        -- ([Let-Uninit]'s, before its first
                                                                        -- assignment) holds no value: no
                                                                        -- destructor runs and nothing in it
                                                                        -- is destroyed
            Σ_i = result of ⟨end-object(o_i), Σ_{i-1}⟩                otherwise
                                                                        -- rule.value-object.object-end
            -- each end-object and destroy here takes E = refs-in(r): a reference
            -- the block's result holds is not invalidated by the end of the object
            -- that held it, here or in a destructor's own ends (D-0219)
            -- Update 220 (put off): where o_i's turn comes while an object o_j of Owned, j > i,
            -- still holds a reference into it (a `Vec<StringView>` declared before the `String`
            -- it views and not used again; a handle declared before what its thread is lent),
            -- o_i is put off once, behind o_n, and ends there: o_j ends first. An object still
            -- referred to at its second turn, or from outside Owned, faults `diag.destroy-while-aliased`
            -- as before. Not in the unwind of a fault, whose order is `[Fault-Unwind]`'s.
            -- A fault these ends raise without a location of their own (the stack running out
            -- while a deep value is destroyed, a handle's wait that deadlocks, a reference still
            -- live at the end) is located at the block's closing `}`, not at its last statement
            -- (D-0355, finding 011-1); a loop's condition, evaluated again after its body's end, at
            -- the condition.

    [Ref-Binding-Last-Use]   (D-0111, D-0221)
        x declared by a `let` among s1 … sn, at s_d, of a type that holds a reference (ref<τ, m>,
        slice<τ, m>, StringView, or an aggregate, option or array holding one) and holds no
        resource and no fn value (D-0133);
        s_k (k ≥ d) the last of s_d … sn that mentions x, k < n or e present; e does not mention x;
        no closure in the block captures x, but a `move` closure bound whole, `auto c = move […]…`
        or `c = move […]…` (it holds a copy of x, and c the facts x held: the closure row below,
        D-0288); x declared once in the block;
        s_j (j ≥ k) the first statement after which no binding that may hold a reference, other
        than x, and mentioned in a statement with x since s_d (or declared by s_d), is mentioned
        again in s_{j+1} … sn or e;  j < n or e present;
        (D-0275: a binding y of type ref<τ, m>, slice<τ, m> or StringView, τ holding no reference
        and no fn value, counts through a statement s_i only if s_i declares y, assigns y whole,
        borrows y whole exclusively (&mut y), or has a closure that captures y)
        (D-0288: y mentioned in s_i counts only until a later s_l assigns y whole, `y = e` with e
        not mentioning y, none of s_i … s_l holding a `break`, `continue`, `return` or `?`: what
        y got in s_i ends there, so y mentioned only after s_l does not count)
        after s_j, rule.control.flow-analysis's facts root no other binding's reference in x:
        deriv(y, x.π, m) = F and deriv(y, *x.π, m) = F for every y ≠ x, π, m
        (x passed whole to `spawn` is borrowed through: the lend is a borrow of *x the handle
        holds, §6, D-0219)
        ────────────────────────────────────────────
        after stmt-scoped(s_j, discard):  ⟨end-object(o_x), Σ⟩ as in [Block-Exit], and x is unbound
        -- o_x is the object x holds after s_j: where x was moved out of (pushed, inserted,
        -- returned, passed, sent, bound by another `let`) and not assigned again, it holds
        -- none and nothing ends; the value moved on is ended by its new holder alone
        -- (D-0355, review 3: the end reached the moved value in its new place)
        -- the path x held is held no more (`held-by`); nothing a resource owns ends earlier
        -- bindings ending after the same s_j end one at a time, in the order of their
        -- declarations, each judged after the ends before it; one passed over is judged
        -- again after a later one ends, until none more ends (CHG-0439: `q = &h`, both
        -- last mentioned in s_j, end together); one whose facts still root another
        -- binding's reference after that waits, and ends after the first later
        -- statement after which they no longer do (D-0288), or at its block's exit
        -- (D-0336, report 114) when s_j is `if (c) …` and x is mentioned in c and in
        -- neither branch, a use in the condition ends at the condition when it is the
        -- reference's last use: x ends right after c is evaluated, before either branch;
        -- likewise when s_j is `match (e) { … }` with e of an integer type or `bool`, and x
        -- is mentioned in e and in no arm (report 114 after Update 208): x ends once e's
        -- value is read, before any arm is tried;
        -- likewise when s_j is `p = v`, p a local or fields and one element (at a literal or
        -- local index) of one that v does not name, p of plain data, and x is mentioned in v
        -- and not in p: x ends once v is made, before p is written (p's bounds are checked
        -- before v, as the place comes first, D-0007); and when p is such a place that holds
        -- no reference, a resource too (`l = String::copy(v);`, `rs[i].name = String::copy(v);`):
        -- x ends once v is made, before p's old value ends (D-0355, reviews 6 and 7). A value that names the binding p is, or is a
        -- field of, and holds no reference (`l = String::copy(<a view of l>)`), is made in a
        -- statement scope of its own: its temporaries end before p's old value does (a field or
        -- an element of the binding too, `v[i] = String::copy(<a view of v[i]>)`, review 7)
        -- (D-0337, reports 265, 268, 292) likewise for an `if … else if …` chain whose
        -- conditions are x's last mentions: x ends after the last condition that names it;
        -- when s_j is an `if` statement or a `match` (a statement or the block's tail e)
        -- and x is named in one or more of its branch blocks or arms, x ends in each
        -- branch block or arm block that names it after its last mention there, and at
        -- the start of each branch or arm that does not name it (an arm after its binder
        -- is bound; an arm whose binder is named x is left alone) (D-0355, review 5: the
        -- condition or scrutinee may name x too, it is evaluated first); and on a path
        -- that leaves the block from a branch: when s_i is an `if` or a `match` statement
        -- and a branch block or arm block of it ends with `return`, `break` or `continue`,
        -- each binding x of the block (declared once before s_i, or given to the block by
        -- one of these rules or as an arm's binder) that is mentioned after s_i ends in
        -- that branch after its last mention there, or at its start when it names x not:
        -- x's mentions on that path are over, as those after s_i are on the other path
        -- (D-0355, review 5; a `break` or `continue` there leaves a loop the block is
        -- inside, so x is the loop body's, or a block's inside it); and at any depth
        -- (D-0355, review 6): a branch or arm of an `if` or `match` (a statement or a
        -- block's tail e, an `else if` of a chain, inside other branches, arms, plain blocks
        -- or loop bodies) that ends with `return` ends, as above, each binding of an
        -- enclosing block mentioned after the statement holding it there; one that ends with
        -- `break` or `continue` those of the blocks inside the loop it leaves; a binding a
        -- branch declares again, or that an inner binding has shadowed, is left alone; a holder of
        -- references whose end only frees memory (a `Vec<StringView>`, a `Vec` of shared
        -- references) and that the block declares ends after its last mention as x does
        -- (D-0355, review 5), and in any case after its block's last statement, before
        -- the text it points into is destroyed, and, when that last statement is
        -- `return e;` that does not name it, before e is evaluated, as before a tail e;
        -- when s_j is a plain block `{ … }`, `return { … };`, or the block's tail e is a
        -- plain block, and x's last mention is in that block, x ends in it after its last
        -- mention there, as a binding of that block would (D-0355, review); a closure
        -- bound by a `let` of such a block holds what it captures (§6's closure row) and
        -- ends with the block, so its captures of x pin x no longer than that (D-0355,
        -- review 5); so does a closure bound by a `let` of a loop's body, which ends with
        -- each round (D-0355).
        -- The run (`--all-checks`) ends x at these points too.
        -- x ends after s_j, never inside it: a place x borrows, read or written later in s_j
        -- than x's last mention (`printf("%v %v", slice_len(rest), b[1])`), meets x's loan,
        -- and is refused when certain (D-0355, review 5; the run ends x at the same point).

    [Ref-Reassign-Releases]   (D-0341, report 418)
        x a binding of type ref<τ, m> (τ holding no reference, no resource, no fn value), declared in this
        block or an enclosing one; s_k a statement of a block mentioning x; s_l (l > k) the next statement
        of that block mentioning x, and s_l is `x = e` with e not mentioning x; none of s_k+1 … s_l may leave
        the block (`break`, `continue`, `return`, `?`); no closure captures x; after s_k no other binding's
        facts root in x
        ────────────────────────────────────────────
        after s_k: deriv(x, ·) := F (the loan x held ends; x stays bound, and s_l gives it a new one)
        -- assigning a reference whole is no use of the loan it held: x's last use before s_l is s_k, the
        -- last statement that reads it. The run (`--all-checks` and the default build) ends the loan there
        -- too.

        x a local binding of type ref<τ, m> or slice<τ, m>, or of a plain type holding exclusive
        references or slices (an `Option`, a `Result`, an array, a struct with no destructor and no
        `fn` value), or x.f₁…fₙ a field of a local struct binding x that is, at each step, the only
        field of its struct that may hold a reference and is itself such a type; or x.f a field of
        type ref<τ, m> beside others that may hold references, none of which can refer to a τ or a
        slice of τ, through any number of references (then only the facts of x whose place is of type
        τ end: those are the field's); s_j a statement of a block; s_l (l ≥ j) the first statement
        from s_j on mentioning x, and s_l is `x = e` (or `x.f₁…fₙ = e`) with e not mentioning x; or,
        s_j's block the body of a loop, x last mentioned in s_{j-1}, first in the body by s_l, the
        loop's condition and step not mentioning x and nothing after the loop reading it (x's next
        mention is s_l on the next round); none of s_j … s_l may leave the block; no closure captures
        x; no other binding's facts root in x, other than bindings whose loans end at s_j too
        ────────────────────────────────────────────
        before s_j: deriv(x, ·) := F (the loan the old value held ends before s_j runs, so before e is
        evaluated)
        -- the last read may be on a loop's previous round or before the block: `r = h[i];` first in a
        -- loop's body, a branch, a `match` arm or a nested block lets the old copy go before `h[i]` is
        -- copied again, so a copy of the same element on the next round is no second copy while the
        -- first lives (spec/08 `[Excl-Copy-Twice]`). The run empties the slot (token 0) at the same
        -- point (D-0355 (review R2-4)), each slot of an aggregate (D-0355 (review 3)). A field
        -- x.f of type ref<τ, m> or slice<τ, m> beside another that can refer to a τ (`Ctx { cur, log }`
        -- of one referent type) has its slot emptied by the run at the same point, while the
        -- static pass keeps x's facts (D-0355, review 4); in s_j those facts, unsure, are the run's
        -- to decide, not refused because x's element is read later (§6, report 392): the read
        -- after s_l goes through the new value (`c.cur = &mut a; c.cur[k] = 1;` beside a second
        -- slice field `c.other`, D-0355, review 5). `q = h[1];
        -- *q += 1; q = h[2]; *q += 1; r = h[2];` in a loop's body lets `q` go before `r = h[2]`;
        -- `r = h[0]; q = r;` each round lets both go together.
        -- When x is given a new referent while another binding's facts root in it (`a = &mut *r;
        -- r = &mut y;`), those facts are restated first at what x referred to (`a` still borrows
        -- `x`'s old referent), never carried to the new one (D-0355, review 4, O3).

The end is deferred, never early: a binding `x` that shares a
statement with another binding that may hold a reference — a struct
built from it, an `Option` made of it, a second reference formed
beside it — waits until that other binding is no longer mentioned,
because the other binding may hold `x`'s path. A reference, slice or
`StringView` that reaches only reference-free storage (`ref<Vec<i32>,
exclusive>`, `slice<u8, shared>`) can come to hold it only by being
rebound, so it waits for `x` only through a statement that may rebind it
(D-0275). A binding given a value read out of a place of the other
binding, and naming it nowhere else in that statement (`ref r = h[0];`,
`ref o = c.r;`, `r = h[i].f;`), does not wait for it: a read gives the
other binding nothing of `x`'s, and the copy's hold on the place is
`x`'s own fact, which ends with `x` (D-0355, review 3). So does a
binding declared as a borrow or a range of a place of the other binding
whose bounds and indices are literals, `$` or other names (`slice<u8,
shared> p = &w.rest[0 .. 2];`, `auto q = &w.items[i];`), or reassigned
whole as a borrow of all of it or of such a place (`keep = &mut h0;`):
a borrow gives the other binding nothing (D-0355). So does a value
a call of a named function gives out of the other binding (`ref r =
get(&mut h, 0);`, `*Option::unwrap(HashMap::get_mut(&mut h, k))`) when
its other arguments are values holding no reference and the other
binding's type cannot keep a reference into its own parts: what the
callee may store there comes from that binding alone. And so does an
`if` or a `match` whose conditions do not name the other binding and
whose values are such reads or values naming no binding that may hold a
reference (`W b = match (i) { 0 : h[0], _ : W { .r = &mut z }, };`).
Nor does `x` wait for a binding named in `x`'s own declaration, when the
initializer does not name `x` and assigns no binding (one it assigns, `q =
&w;` in a branch, still defers `x`, D-0275) (`ref<A, exclusive> d =
Option::unwrap(HashMap::get_mut(&mut m, k));`, `ref<N, shared> r =
&a;`): `x` is made last there, so nothing there takes its path; for a
binding the statement only reads (`*t += jobs[i].weight;`,
`show(jobs[i].name, *t);`: its places read as values, shared borrows of
places holding no lock or handle, a vector measured (`Vec::len(&jobs)`), the binding copied when it is not a
reference, a slice or a `fn` value; never written, borrowed or sliced
`mut`, called, or named by a closure); or for a binding declared there
as a shared view, a shared reference or slice, or a value holding no
reference, read out of `x`'s referent (`StringView nm = s.name;`, `k =
(*r).key;`), which refers where that value does, not through `x`
(D-0355, review 4). When `x` ends while such a copy still holds a shared
path through `x`'s referent, the path is restated at what `x` refers to
(`nm` then holds `v[i].name` shared, as `s` referred to `v[i]`), so a
read of `v` stays allowed and a write of it stays refused. A write into
a part of a binding, or through it (`*t += …`, `s.n = …`), is a use of
that binding after the right-hand side is evaluated. Whether the other binding does hold `x`'s path is then read
from the flow facts, which see exactly which borrows were formed through
`x`. So

    auto r1 = &mut y;
    Hold h1 = Hold { .r = r1 };
    *h1.r = *h1.r + 1;
    printf("%v\n", y);

ends `r1`, last mentioned in the second statement, after the third: it
shares the second with `h1`, a struct holding a reference, which is
mentioned in the third. `h1` ends after the third as well, and the
program runs; `h1`'s copy of `r1`'s path is ended before `y` is read.
(D-0219 finding 8: the text before D-0221 ended `x` at `s_k` or at its
block's exit; the implementations always deferred as above. Before
D-0275 the example was `*r1 = *r1 + 1` in the third statement, with `h1`
waiting for `r1`; a reference to an `i32` no longer holds anything past
its last mention.)
The facts the end clears are forgotten, not denied (§6 "Forgetting",
D-0236): the referent becomes `escaped`, so an access to it after the
end is checked dynamically. A copy of `x`'s value the flow facts do not
see — `Hold h1 = Hold { .r = r1 }` reached later through `&h1`, or `r1`
pushed into a `Vec` — keeps the path valid after `x` ends, and the check
finds it.

A block pushes a frame, evaluates its statements each in a statement
scope (§1a), and on exit ends every object its frame owns — resources
by `destroy` (D-0008: automatic, deterministic, reverse order), plain
objects by `end-object` — except the block's own result, which is a
value or a temporary that flows to the enclosing construct (D-0019).
Ending the owned objects is what invalidates the frame's bindings and
every reference they held (`rule.value-object.object-end`);
`destroy`'s `solitary` precondition holds for each `o_i` because every
path to it other than its owner is either a temporary already ended
at its statement's exit (§1a), a reference held by an object of this
frame ended earlier in this same fold (last-bound-first order ends
holders before what they hold whenever the holder was bound
later — a reference cannot be stored into an object bound
before the referent's binding without `rule.temporal.ref-escape`
rejecting it or `[Block-Exit]` of the referent's own inner frame having
already ended it), or a reference held by an outer object, which
`rule.temporal.ref-escape` rejects statically and
`[Destroy-Not-Solitary]` catches dynamically.

`unsafe { … }` is a block with `spec/20` §1's additional static
permission; `spec/22` §2.

**Depends on:** inv.resource-authority, inv.temporal-validity, D-0008,
D-0016, D-0018, D-0019, rule.resauth.destroy,
rule.value-object.object-end
**Affects:** state.frame-stack, state.bindings, state.objects

## 1a. Statement scopes

### `rule.control.stmt`
**Status:** ACCEPTED

    [Stmt-Enter]
        t fresh;  k ∈ {keep, discard}
        ────────────────────────────────────────────
        ⟨stmt-scoped(e, k), Σ⟩ →^ℓ ⟨stmt-scoped'(t, k, e), Σ[ temp-scope-stack(ℓ) := (t, current-frame(ℓ,Σ)) :: … ]⟩

    [Stmt-Step]   via [Context] with E = stmt-scoped'(t, k, □)

    [Stmt-Exit]
        current-scope(ℓ, Σ) = t
        k = keep:     ⟨store(result, r), Σ⟩ →^ℓ ⟨r', Σ_0⟩       -- rule.value-object.store: place → value/temp
        k = discard:  r' = (),  Σ_0 = Σ                           -- the statement's value is dropped; a resource place
                                                                    -- is left owned by its binding, a temporary is destroyed below
        Unheld = { a | Σ_0.access-paths(a).temp-scope = t ∧ Σ_0.access-paths(a).held-by = ∅
                     ∧ Σ_0.access-paths(a).valid ∧ a ∉ ran(Σ_0.holder) } \ refs-in(r')
                 -- an owner path (a binding's root) is never a temporary of its own declaration statement
        Temps = { o | temporary(o, Σ_0) ∧ Σ_0.objects(o).temp-scope = t } \ objs-in(r')
        o_1, …, o_n = Temps ordered by descending origin
        t_parent = the scope beneath t in Σ.temp-scope-stack(ℓ), or ⊥ if none
        ────────────────────────────────────────────
        ⟨stmt-scoped'(t, k, r), Σ⟩ →^ℓ
            ⟨r', Σ_n[ temp-scope-stack(ℓ) := tail(…),
                     objects(o).temp-scope := t_parent          for o ∈ objs-in(r'),
                     access-paths(a).temp-scope := t_parent     for a ∈ refs-in(r') with held-by = ∅ ]⟩
        where Σ_1' = Σ_0[ access-paths(a).valid := false  for a ∈ Unheld ]
              and Σ_i (i = 1..n) = destroy/end o_i from Σ_{i-1} (Σ_0 read as Σ_1') exactly as in [Block-Exit]

At the end of every statement (and of a block's trailing
expression): the result is put in result form (a plain place is read;
a resource place is released into a temporary); every reference formed
during the statement that nothing holds and that is not the result is
invalidated; every temporary created during the statement that is
not the result is destroyed or ended; and the result's own temporary
or unheld reference is re-stamped to the parent scope so that, if the
enclosing statement does not store it either, that statement's exit
ends it. This is what makes `push(&mut v, 1); push(&mut v, 2);`
well-formed (the first borrow dies at `;`), `make();` leak-free (the
temporary dies at `;`), and `auto r = &v;` durable (the borrow is held
by `r`'s object).

**Depends on:** D-0018, D-0019, rule.value-object.store,
rule.resauth.destroy, rule.value-object.object-end
**Affects:** state.temp-scope-stack, state.access-paths, state.objects

## 2. Unwinding

### `rule.control.unwind`
**Status:** ACCEPTED

    unwind-to(f_target, r, Σ):        -- exits every scope and frame pushed at or above f_target
        while true:
            (t, f_t) = head(Σ.temp-scope-stack(ℓ)) or ⊥;   f = current-frame(ℓ, Σ)
            if t ≠ ⊥ and f_t = f:      Σ := result of [Stmt-Exit] on (t, keep, r) with r' := r (no re-store)
            else if f = f_target:      Σ := result of [Block-Exit] on (f, r);  return Σ
            else:                       Σ := result of [Block-Exit] on (f, r)

A LIFO fold over the interleaved statement scopes and frames of the
current thread, exempting `r` from every cleanup, down to and
including `f_target`. Used by `[Return]` (`spec/15` §4), `[Break]`/
`[Continue]` (§5), and `[Fault-Unwind]` (`spec/18` §1). `r` has
already been put in result form by whichever rule invokes the fold.

**Depends on:** rule.control.block, rule.control.stmt

## 3. `if`

### `rule.control.if`
**Status:** ACCEPTED

    [If-True]     ⟨if (true) b1 else b2, Σ⟩ → ⟨b1, Σ⟩
    [If-False]    ⟨if (false) b1 else b2, Σ⟩ → ⟨b2, Σ⟩
    [If-No-Else]  ⟨if (c) b, Σ⟩ → ⟨if (c) b else {()}, Σ⟩

    [If-Pattern]   (D-0115)
        p a pattern whose top is a variant with a payload pattern, a qualified variant, or a literal
        ────────────────────────────────────────────
        ⟨if (p = e) b1 else b2, Σ⟩ ≡ ⟨match (e) { p : b1, _ : b2 }, Σ⟩       -- `else b2` absent: b2 = {()}

The condition reduces first (`E ::= if (E) b1 else b2`); the chosen
branch is an ordinary block. Type: `rule.type.typing` `[T-If]`.

`[If-Pattern]` is sugar: `if (Some(v) = o) b1 else b2` is the `match`
shown, with every rule of `rule.agg.match` — the binders of `p` are in
scope in `b1` only, `e` is consumed exactly as that `match` consumes it
(a resource payload moved out by `p`, D-0049), the value is the chosen
block's, and `else if` chains as `b2`. A bare name on the left of `=`
is not a pattern here but the assignment it is everywhere
(`diag.type-mismatch`: the condition is `unit`, `[T-If]`), so `if (x =
e)` never silently tests anything; `None` or another payload-less
variant is written through `match`, `Option::is_none`, or `==`. A `_`
arm that `[Match-Unreachable]` rejects (a pattern that always matches)
is reported at the `if`.

**Depends on:** type.bool, rule.control.block

## 4. `while`, `break`, `continue`

### `rule.control.while`
**Status:** ACCEPTED

    [While-Test]
        ⟨c, Σ⟩ →* ⟨v, Σ1⟩     -- c evaluated in a statement scope of its own: stmt-scoped(c)
        ────────────────────────────────────────────
        ⟨while (c) b, Σ⟩ →^ℓ ⟨while'(v, c, b), Σ1⟩

    [While-True]    ⟨while'(true, c, b), Σ⟩ → ⟨loop-body(b, c) ; while (c) b, Σ⟩
    [While-False]   ⟨while'(false, c, b), Σ⟩ → ⟨(), Σ⟩

`loop-body(b, c)` is the block `b` evaluated as a block (§1), whose
frame is tagged as a *loop frame* for `[Break]`/`[Continue]`; when it
finishes normally, `[Seq-Value]` discards its `()` and the loop
re-tests `c` (`spec/AUDIT-2.md` B-09: the body's frame is exited
before the next iteration starts; nothing nests). `c` is re-evaluated
from its syntax each iteration.

`while (true) b`, with the literal `true` and no `break` in `b` that
leaves this loop, has no normal completion: `[While-False]` never
applies, so it ends only by `return`, a fault or `exit`. Its type is
`never` (`spec/12` `[T-While-Forever]`, D-0175); the code after it is
unreachable, and the static pass's flow facts there assert nothing, as
after `return`.

    [While-Pattern]   (D-0115)
        p as in [If-Pattern]
        ────────────────────────────────────────────
        ⟨while (p = e) b, Σ⟩ ≡ ⟨while (true) { match (e) { p : b, _ : break } }, Σ⟩

`e` is re-evaluated each iteration inside the loop frame, and its
first value `p` does not match ends the loop — for a `Result`, an
`Err` as much as an `Ok` of the wrong shape: the `while` form is the
written decision to stop on every other case, as a `_ : break` arm
is, so a loop that must tell `Err` from the end of its input writes the
`match`. `break` and `continue` in `b` belong to this loop; `b`'s
binders are `p`'s.

A `break` inside a `match` arm leaves the loop around the `match` (an
arm never runs on into the next, so no arm needs one). `--check` warns
when an arm whose pattern is a literal does something and then ends
with the statement `break;` (an arm `{ break; }` alone never, nor a
variant's arm), which is C's `switch` written
in a loop (`diag.match-arm-break`, D-0337); `break` as the block's value
(`{ …; break }`) or as the arm's value (`p : break,`) does not warn.

    [Break]
        f_w = the innermost loop frame in Σ.frame-stack(ℓ)          -- a static syntactic fact:
                                                                     -- break must be lexically inside a while
        Σ' = unwind-to(f_w, (), Σ)
        ────────────────────────────────────────────
        ⟨E_w[ loop-body(E_b[break], c) ; while (c) b ], Σ⟩ →^ℓ ⟨E_w[()], Σ'⟩
            where E_b contains no loop-body(…) and E_w is any context

    [Continue]
        f_w, Σ' as in [Break]
        ────────────────────────────────────────────
        ⟨E_w[ loop-body(E_b[continue], c) ; while (c) b ], Σ⟩ →^ℓ ⟨E_w[while (c) b], Σ'⟩

`break` exits every scope and frame up to and including the loop body
and replaces the whole loop with `()`; `continue` does the same and
replaces it with a fresh test of the loop. Both are `never`-typed
(`spec/12` §5) and are ill-formed outside a `while`
(`diag.break-outside-loop`, static).

**Depends on:** D-0008, rule.control.block, rule.control.unwind,
type.bool

### `rule.control.for`
**Status:** ACCEPTED

    [For]
        ⟨for (i; c; s) b, Σ⟩ ≡ ⟨{ i; while (c) b }, Σ⟩ with the step s:
            s runs after each loop-body(b, c) that finishes normally or by [Continue],
            evaluated in a statement scope of its own (stmt-scoped(s)), before c is tested again;
        a missing i is nothing, a missing c is `true`, a missing s is nothing

    [For-Continue]
        f_w, Σ' as in [Break]
        ────────────────────────────────────────────
        ⟨E_w[ loop-body(E_b[continue], c) ; while (c) b with step s ], Σ⟩ →^ℓ ⟨E_w[s ; while (c) b with step s], Σ'⟩

`for (i; c; s) b` (D-0035) is C's loop. `i` is a declaration or an
expression statement; a binding it declares belongs to the `for`'s
own block, so it is out of scope after the loop. It governs `b`
(`spec/05` `[Binding-Form-Redeclared]`, D-0131): `b` may not declare the
same name again, though a block nested in `b` may. `continue`
in `b` runs `s` (`[For-Continue]`), and `break` leaves without it.
The flow analysis (§6) reaches the loop head from the body's end and
from every `continue` through `s`.

**Depends on:** rule.control.while, rule.control.stmt, D-0035

### `rule.control.foreach`
**Status:** ACCEPTED

`foreach (x in c) b` visits the elements of a collection `c` — a
`Vec<T>`, an `array<T, N>`, a slice `slice<T, m>` (`spec/16` §3a,
D-0047), a `HashSet<K>` or a `HashMap<K, V>` (`spec/21`) — in order
(a slice is already a borrow, and is looped over in its own mode): index order for a `Vec` or an array, insertion
order (`rule.stdlib.hashmap`) for a set or a map. How the loop holds
the collection is written, not inferred:

| Written | The loop holds | Each element is | After the loop |
|---|---|---|---|
| `foreach (x in c)` | `c`, moved into it | the element, moved out: `T` | `c` is moved-from |
| `foreach (x in &c)` | `&c` | `ref<T, shared>` | `c` is usable |
| `foreach (x in &mut c)` | `&mut c` | `ref<T, exclusive>` | `c` is usable |

A `c` that is itself a reference (`ref<C, m>`) is looped over as `&`
(`m` shared) or `&mut` (`m` exclusive) of what it refers to. With two
names, `foreach (k, x in c)`, `k` is the element's position (`usize`)
for a `Vec`, array or set, and the key for a map — a `ref<K, shared>`,
or the key itself when the map is consumed; a map must be looped over
with two names, and the value is `x`. A map also takes three,
`foreach (i, k, v in m)`: `i` is the entry's position (D-0044).

    [Foreach-Borrowed]   ⟨foreach (k, x in &m c) b, Σ⟩ ≡
        ⟨{ auto $c = &m c; for (usize $i = 0; $i < len($c); $i += 1)
             { auto k = key($c, $i); auto x = at_m($c, $i); b } }, Σ⟩

    [Foreach-Borrowed-Entry]   ⟨foreach (k, x in &mut c) b, Σ⟩, c a HashMap ≡                  (D-0331)
        ⟨{ auto $c = &mut c; for (usize $i = 0; $i < len($c); $i += 1)
             { auto $p = entry($c, $i); auto k = &$p.key; auto x = &mut $p.value; b } }, Σ⟩

    [Foreach-Consumed]   ⟨foreach (k, x in c) b, Σ⟩ ≡
        ⟨{ auto $d = drain(c); for (usize $i = 0; $i < total($d); $i += 1)
             { auto k = take_key($d, $i); auto x = take($d, $i); b } }, Σ⟩

    [Foreach-Not-Iterable]   disposition: rejected
        c's type is none of the four collections (or a reference to one); or `&mut` of a HashSet
        (its keys are not changed in place); or a HashMap with one name; or three names, not a HashMap
        ────────────────────────────────────────────
        ill-formed; diag.type-mismatch (static)

(with one name, drop `auto k = …`). `$c`, `$d`, `$i` and `$p` are bindings
no program can name. `len`, `key`, `at_m`, `drain`, `total`,
`take_key` and `take` are, for each collection, the functions of
`spec/21` that do what their names say: `Vec::len`,
`Vec::index_shared`/`Vec::index_exclusive`, an array's `&c[i]`,
`HashSet::key_at`; for a map, whose entries are a key and a value side
by side (`spec/21` §2g, D-0331), the `key` and the `value` of
`Vec::index_shared(&$c.entries, $i)`. A map looped over through `&mut`
gives a shared reference to the key and an exclusive one to the value of
the same entry, so the entry is borrowed once, exclusively
(`[Foreach-Borrowed-Entry]`: `entry` is `Vec::index_exclusive(&mut
$c.entries, $i)`, held by a hidden `$p`), and the two references are to
its two fields; the same holds for a map that is itself an exclusive
reference. For a consumed `Vec`,
set or map, a `std`-private holder (`Drain`, `SetDrain`, `HashDrain`,
`spec/21` §2g) that owns the collection, moves element `$i` out when it
is taken, and destroys the elements not yet taken when it is
destroyed. A consumed array is the array itself, element `$i` read
from it by value (so an array of resources is looped over by
reference).

- **Nothing new underneath.** Every step is a rule that already
  exists: the loop's borrow of `c` lasts the whole loop, so changing
  `c` in `b` (`Vec::push(&mut c, …)` in a `foreach (x in &c)`) is the
  aliasing conflict it would be anywhere (`rule.alias.*`); using `c`
  after a consuming loop is `diag.stale-binding`.
- **Leaving early.** `break`, `return`, `?` or a fault leave the
  consuming loop's holder to be destroyed at its block's end, which
  destroys the elements not yet taken exactly once; the ones already
  taken belong to the body.
- **`continue`** runs the step `$i += 1`, as a `for`'s does
  (`[For-Continue]`).

**Depends on:** rule.control.for, rule.stdlib.vec, rule.stdlib.hashmap,
rule.type.expected, D-0042

### `rule.control.foreach-parts`
**Status:** ACCEPTED (D-0287)

A consuming `foreach` whose collection is written as a call of a text
splitter — `StringView::split`, `StringView::lines`,
`StringView::split_whitespace`, `StringView::chars`, or the `String`
function of the same name (`spec/21`, `rule.stdlib.stringview`,
`rule.stdlib.string`) — visits the
parts that call's `Vec<StringView>` would hold, in its order, each found
when the loop reaches it. The `Vec` is not made:

    [Foreach-Parts]   ⟨foreach (k, x in f(a1, …, an)) b, Σ⟩ ≡
        ⟨{ auto $d = parts_f(a1, …, an); for (usize $i = 0; $i < bound($d); $i += 1)
             { auto k = $i; auto x = { $d = next($d); part($d) }; b } }, Σ⟩

(with one name, drop `auto k = …`). `parts_f` makes a `std`-private
cursor, `Parts`, that holds a view of the text `a1` (of the `String`'s
text, borrowed shared, for a `String` function), where the next part
starts, the part last found and how many it has given; `bound($d)`
is one more than the parts given while one is left, and the number
given once none is; `next($d)` is the cursor with the next part found
and moved past, and `part($d)` that part, a view of the text. The
cursor goes by value: the loop never borrows it. The arguments are
evaluated once, in order, before the first step.

- **Nothing observable changes.** The parts, their number and their
  order are the `Vec`'s, and each is a view of the same text, valid as
  long as the text is, inside the loop or after it. The text is
  borrowed for the whole loop, so changing it in `b` is the aliasing
  conflict it would be under `[Foreach-Consumed]` with the `Vec` bound
  first.
- **A frame-held cursor.** `Parts` holds a view and is held by the loop
  as a view is (`rule.control.frame-references`): each part inherits
  the facts of the text, so a program looping over a splitter's parts
  in this form is tier S (D-0281).
- **Only this form.** A borrowed loop (`foreach (x in &f(…))`), a call
  written through a `fn` value or with type arguments, a `split` whose
  separator is not written as a text literal (a `StringView` or `&s`
  separator: the cursor keeps a `str`), and a `Vec`
  bound first and looped over later keep `[Foreach-Consumed]` and the
  `Vec`.

**Depends on:** rule.control.foreach, rule.stdlib.stringview, rule.stdlib.string, D-0128,
D-0181, D-0281, D-0287

### `rule.control.foreach-range`
**Status:** ACCEPTED

`foreach (x in lo .. hi) b` visits the integers from `lo` up to, not
including, `hi` — the same half-open reading `..` has in a slice
(`&a[lo .. hi]`, `spec/16` §3a). With two names,
`foreach (k, x in lo .. hi)`, `k` is the position (`usize`, from 0).
`lo` and `hi` are evaluated once, `lo` first, before the first step.
They have one integer type `T`, the type of `x`: a bound that is a
literal expression (D-0037) takes the other's type, as it would across
`<`; when both are literal expressions, `T` is `usize` (a range most
often counts positions or indexes), except that when both are byte
literals (`b'a' ..= b'z'`), each written to mean a `u8`, `T` is `u8`
(D-0336). A range is written only
here: it is not a value (`auto r = 0 .. 3;` does not parse), is not
borrowed, and `$` has no length to name in it.

    [Foreach-Range]   ⟨foreach (k, x in lo .. hi) b, Σ⟩ ≡
        ⟨{ T $v = lo; T $h = hi; usize $i = 0;
           for (; $v < $h; { $v += 1; $i += 1; }) { usize k = $i; T x = $v; b } }, Σ⟩

    [Foreach-Range-Ill-Typed]   disposition: rejected
        lo and hi have no one integer type (either is not an integer, or they are of two types;
        or both are literal expressions and one is negative, so not a usize); or three names
        ────────────────────────────────────────────
        ill-formed; diag.type-mismatch (static)

(with one name, drop `k`, `$i` and its step). `$v`, `$h` and `$i` are
bindings no program can name.

`foreach (x in lo ..= hi) b` visits the integers from `lo` up to and
including `hi`, so a loop can reach `T`'s largest value
(`foreach (b in 0 ..= 255: u8)` visits all 256 bytes). Its bounds are
typed, evaluated and named as `[Foreach-Range]`'s, and
`[Foreach-Range-Ill-Typed]` applies to it as written; `$v` is never
stepped past `$h`: a hidden `$f` ends the loop after the turn at `$h`.

    [Foreach-Range-Inclusive]   ⟨foreach (k, x in lo ..= hi) b, Σ⟩ ≡
        ⟨{ T $v = lo; T $h = hi; bool $f = $v > $h; usize $i = 0;
           for (; !$f; { if ($v == $h) { $f = true; } else { $v += 1; } $i += 1; })
           { usize k = $i; T x = $v; b } }, Σ⟩

- **No overflow.** `$v` stops at `$h`, which is a value of `T`, so
  `$v += 1` never leaves `T`: `foreach (b in 0 .. top)` with
  `u8 top = 255` visits 0 to 254, and `foreach (b in 0 ..= top)` 0 to
  255 (`$v` is not stepped once it is `$h`).
- **Empty.** When `hi ≤ lo` (`hi < lo` for `..=`) the body never runs;
  nothing faults.
- **A copy.** `x` is a copy of `$v`: assigning to `x` in `b` does not
  change which values the loop visits.
- **`continue`** runs the step; `break` leaves without it
  (`[For-Continue]`).
- **Not added:** a step or a reverse range, or `..=` in a slice
  (`&a[lo .. hi + 1]` includes `hi`); a counted `for` writes them.

**Depends on:** rule.control.for, rule.control.foreach,
rule.type.expected, D-0037, D-0097

## 5. Static reasoning: lexical facts

`decl-block`, lexical enclosure, and the syntactic control-flow graph
used below are all functions of program text: block `B1` lexically
encloses `B2` iff `B2`'s text is nested in `B1`'s braces; a *program
point* is a position between two statements of a block, or the entry
or exit of a block; the CFG of a function body has an edge from each
point to its syntactic successor, two successors at `if`, a back edge
from the end of a `while` body to its test, and edges from
`return`/`break`/`continue` to the function exit / loop exit / loop
test respectively.

## 6. The static/dynamic boundary

### `rule.control.flow-analysis`
**Status:** ACCEPTED

Every side-condition elsewhere written "`discharge: static`
(rule.control.flow-analysis; dynamic where unknown)" is discharged by
exactly this analysis, so that the set of programs rejected at compile
time is the same for every conforming implementation (Master
Instructions §12; `spec/AUDIT.md` A-07, `spec/AUDIT-2.md` B-10).

**This analysis defines the language; any other only optimizes**
(D-0206). Its facts, lattice, CFG and transfer functions fix the set of
accepted programs. An implementation may run any further analysis to
discharge a check statically (`discharge: static`, `spec/03`;
`[Conc-Checks-Omitted]`, `spec/19` §4; `spec/08` §4) and leave the
check out where it has proved it cannot fail, but no further analysis
accepts a program this rule rejects or rejects one it accepts. Where
two static diagnostics apply to one program, the first in source order
is the one reported (D-0110). `cobc --check` is
the executable form of this rule (`spec/IMPLEMENTATION-NOTES.md` §4).

**The loans analysis (D-0356)** is part of this rule, and its findings
are among the static facts `[Certain-Fault-Refused]` (`spec/18`) reads.
Each body is lowered once to a small form over its control-flow graph:
borrows of places in a mode, copies and moves, calls, reads, writes,
and the end of each local's storage, in the order of evaluation. Each
borrow makes a loan of its place; a value holds the loans it was made
from, per part of the value, and what a call's result or what it
stores comes to hold is read from the callee's summary. A loan is live
at a point if something that holds it may still be used on a path from
that point. An access of a place is a conflict with a live loan whose
place is not apart from it and whose mode does not permit the access:
where the two places are the same or nested and the loan is held on
every path to the access, the fault is certain and the program is
rejected (static); any other conflict leaves the body to the run,
which keeps its record and stops at the fault. A body is decided only
where both the facts below and the loans analysis decide it, so the
loans analysis accepts no program the facts below reject. Rejected by
it, for example (each was decided by the facts below alone):
`ref<u32, shared> b = &g[1][0]; slice<u32, exclusive> s = &mut g[1][0 .. 4]; s[0] = 50; *b`
of a `Vec<Vec<u32>>`, or the same range given to a call that writes
it (`spec/08`); a struct's view field of text reached through an
exclusive reference, read after the text has grown (`spec/16`); a
closure holding `&mut a`, stored in a struct's field and called after
`a` is written (`spec/15`). A conforming implementation rejects these.
`cobc` leaves the loans analysis out under `COBALTC_INJUNOO=off`, for
diagnosis only: it then accepts programs this rule rejects.

**Facts.** For a function body, the finite family `Φ` contains, for
every binding `x` declared in it (parameters included) and every
reference-typed binding `r`:

    valid(x)        -- x's path is temporally valid (not moved-from; object not ended)
    init(x)         -- x's object has init = valid
    deriv(r, x.π, m) -- r currently holds a reference derived from x's object at syntactic
                       projection path π (ε for &x, f for &x.f, f.g for &x.f.g, [i] for a
                       literal index into an array) with mode m (formed by a visible borrow of that place,
                       or a D-0011-elided call on such); two paths π1, π2 "overlap" iff one is
                       a prefix of the other, with literal indices compared by value and a
                       non-literal index overlapping every index; a slice's step is its range
                       [lo, hi) (D-0070), which meets a literal index inside it or a literal
                       range it intersects when lo and hi are literals, and otherwise meets no
                       index or range here (the dynamic check decides); an element of a slice
                       held in a field (`w.rest[i]` of `slice<u8, exclusive> rest`) is the place
                       `w.rest[i]`, which a range of that field (`&w.rest[0 .. 2]`, the fact on
                       `w.rest[0, 2)`) meets, whether it is read, written, compound-assigned or
                       borrowed (D-0355)
                       (D-0071: r is also a match-by-reference binder, or a binding holding
                       a spawn's handle or (CHG-0100) a closure without `move`; and x may be the referent root *q of a tracked
                       binding q of reference or guard type, whose places are *q, (*q).f,
                       q.f, q[i] and their projections)
                       (D-0221: a `Vec`'s elements are not places here: a borrow of an element
                       `&_m v[k]` — or a reference from `Vec::index_shared`/`index_exclusive` —
                       forms deriv(r, v, m), a borrow of the whole container, so a later borrow
                       or a call taking `&v`/`&mut v` meets it; an element access `v[k]` itself — a
                       read, a write or an element borrow — is not checked against these facts:
                       the dynamic check of `spec/16` `[Index-Vec]` decides it, at the element)
    escaped(x)      -- a reference to x's object has been stored somewhere the analysis
                       does not track (an aggregate field, a spawn argument, a call
                       argument other than the elided case, an assignment through *e),
                       or a deriv fact rooted in x was forgotten while the reference it
                       described may still be held (D-0236, "Forgetting", below)

**Lattice.** Each fact takes a value in `{T, F, ?}` with `?` the top
(join of `T` and `F` is `?`); a state is a map `Φ → {T, F, ?}`; the
analysis is a forward dataflow over §5's CFG from the body's entry
state (parameters: `valid = T`, `init = T`; every other binding `F`
until declared; every `deriv`/`escaped` `F`), joining pointwise at
merge points and iterating loops to the least fixed point (finite
lattice, monotone transfer functions).

**Transfer functions** (per statement/expression kind, applied in
evaluation order within the statement):

| Construct | Effect on state |
|---|---|
| `τ x = e;` / `auto x = e;` / `τ x;` | `valid(x) := T`; `init(x) := T` (with initializer) / `F` (without) |
| whole-object write `x = e` | `init(x) := T`; `valid(x) := T` (`spec/11` `[Assign-Reestablish]`: a gone value is re-established) |
| `auto r = &_m x.π;` or `r = &_m x.π` | `deriv(r, x.π, m) := T`; other `deriv(r, ·, ·) := F`, forgetting them (below) |
| `auto r = f(&_m x…)` (D-0011 elided) | as the line above |
| resource-typed whole binding `x` consumed: as an argument; as a local-declaration, field, element, or payload initializer (`auto y = x`, `Name { .f = x }`, `Vi(x)`); as `return x` or a trailing result; as a `move` capture; by a `match (x)` arm that binds a resource payload (D-0049: within that arm); as the source of `Name{f} = x`; or as the value of a raw write `*p = x` | `valid(x) := F`; every `deriv(·, x, ·) := F`; `deriv(x, ·, ·) := F`, forgetting them (below; D-0244: what `x` held goes on with it — a handle moved into a `Vec` or a struct keeps its thread's borrows) |
| `drop(x)` | `valid(x) := F`; every `deriv(·, x, ·) := F` |
| `&x…` / `&mut x…` in any position other than the two `deriv` lines | `escaped(x) := T` |
| `r = e` for reference-typed `r` from anything but a visible borrow | every `deriv(r, ·, ·) := F`, forgetting them (below); `escaped(x) := T` for the `x` the analysis cannot exclude |
| block exit | for every `r` declared in the block: `deriv(r, ·, ·) := F`, forgetting them (below); for every `x` declared in it: `valid(x) := F` |
| a binding `x` ended after `s_j` by `[Ref-Binding-Last-Use]` (D-0219, D-0221) | as block exit, for `x` alone: `deriv(x, ·, ·) := F`, forgetting them (below), `deriv(·, *x.·, ·) := F`, `valid(x) := F` |
| `spawn(…, &_m x …)`, its handle not bound whole by a `let` or an assignment (D-0289) | `escaped(x) := T` |
| `auto h = spawn(f, a1, …, an);` or `h = spawn(…)` (D-0071) | `deriv(h, x.π, m) := T` for each `ai` that is a visible borrow, slice or elided call forming `deriv(·, x.π, m)` by the lines above; `deriv(h, *r, m) := T` for each `ai` that is a tracked binding `r` of type `ref<τ, m>` or `slice<τ, m>`, in `r`'s own mode whatever `f`'s parameter takes (D-0213: the thread is lent `r`, `spec/19` `[Thread-Lend]`, which lends before the parameters are bound; a slice binding as a reference, D-0291); when `f` is a closure literal or a closure binding, the facts the closure row gives it (D-0289); other `deriv(h, ·, ·) := F` |
| `spawn(…, r …)` with `r` a tracked binding of reference or slice type (D-0213, D-0291) | the lend is a borrow of `*r` in `r`'s mode: `¬clash` against `deriv` facts, as `&_m *r` would be |
| `τ h = e;` / `auto h = e;` with `e` a `spawn` wrapped in the value it gives: `Some(spawn(…))`, or an `if`, a `match` or a block whose branches give one or none (D-0291) | `deriv(h, ·, ·)` the facts the spawn row gives each such spawn, each `?` unless there is one spawn and every branch that gives a value gives it; the facts are taken where the spawn is, and a spawn whose facts name a binding of a scope `h`'s declaration does not see is lent where no binding holds its handle (below); a `match (h)` arm's binder that takes the handle out holds them, as a handle taken out of a `Vec` of handles does |
| `join(h)` | `deriv(h, ·, ·) := F` (the thread has finished) |
| `auto o = e;` / `o = e;` / a `match (e)` arm's binder `o`, where `e` is a call `f(a1, …, an)` (or `Option::unwrap`/`expect`, `Result::unwrap`/`expect` of one) whose result holds a reference without being one (`Option<ref<V, m>>`, D-0088) | `deriv(o, x.π, m) := T` for each argument of a parameter its `from` clause names, else for the one reference-typed parameter's argument (D-0319: with several, the clause is required), when it is a visible borrow or slice forming `deriv(·, x.π, m)`; other `deriv(o, ·, ·) := F` |
| `auto c = [x1, …, xn](…) { … };` or `c = [x1, …](…) { … }` — a closure without `move` (CHG-0100) | `deriv(c, xi, m) := T` for each captured local `xi` not of reference type, `m` = `exclusive` when the body writes `xi` (spec/15 §6's capture mode) and `shared` otherwise; `deriv(c, r, m) := T` and `escaped(r) := T` for each captured local `r` of reference type (D-0243: the closure holds a borrow of `r` itself, `m` as for any capture; the fact since D-0288); and as for `move` below; other `deriv(c, ·, ·) := F` |
| `auto c = move [x1, …, xn](…) { … };` or `c = move [x1, …](…) { … }`, and the closure without `move` above (D-0288) | `deriv(c, *r, m) := T` for each captured local `r` of type `ref<τ, m>` or `slice<τ, m>` (a copy of `r`, D-0071); `deriv(c, y.π, m) := deriv(x, y.π, m)` for each other captured local `x` that may hold a reference (a `StringView`, an `Option` of a reference, a `fn` value); other `deriv(c, ·, ·) := F` |
| `auto c = e;` / `c = e;` for `c` of `fn` type, `e` no closure literal (D-0288) | `e` a binding `x`: `deriv(c, ·, ·) := deriv(x, ·, ·)` (a copy holds what `x` holds); `e` a call: `deriv(c, y.π, m) := ?` for every fact an argument that may hold a reference forms or holds (the closure returned may have kept it: the run decides); other `deriv(c, ·, ·) := F` |
| a closure without `move` in any other position (an argument, a callee, `spawn`'s first argument) | `escaped(xi) := T` for each captured local `xi` (D-0243) |
| the arm of `match (&_m e)` / `match (q)` (`q` a tracked reference binding, mode `m`) with binder `b` (D-0071) | in the arm: `deriv(b, e's place, m) := T` / `deriv(b, *q, m) := T`; where the arm is a block, `b` ends after the last statement of it that mentions `b`, as a `let` reference does (`[Ref-Binding-Last-Use]`, D-0336) |
| `q` assigned, moved, or ended at block exit (`q` of reference or guard type, D-0071) | every `deriv(·, *q.·, ·) := F`; a moved binding also `deriv(q, ·, ·) := F`, forgetting them (below); for a guard `q` dropped or ended at block exit, a `deriv(r, *q.·, ·) = T` whose `r` is used later is first refuted, `diag.destroy-while-aliased` (`spec/19` `[Guard-Drop]`: the lock is released) |
| anything else | no change |

**Forgetting** (D-0236). A row above that sets `deriv(r, x.π, m)` from
`T` or `?` to `F` "forgetting" it — because `r` ends (block exit,
`[Ref-Binding-Last-Use]`), is reassigned, or is moved — also sets
`escaped(x) := T` for the binding `x` at the fact's root (a root `*q`
needs nothing: an access there is never proven). The fact said that the
reference `r` held reaches `x`; `r`'s end does not end that reference,
which `r`'s value may have been copied into — a struct field, a `Vec`'s
element, a spawned thread's parameter, a handle stored in a container —
where it stays valid and held (`spec/04` `held-by`) after `r` is gone.
Without this, the next access to `x` would be *proven* clash-free while
`clash` is true of it (`conf.ref-copied-into-struct-then-binding-ended`,
`conf.ref-copied-into-vec-then-block-exit`). Escape changes no
acceptance: `escaped` decides only between *proven* and *unknown*, and
the dynamic check then decides. The rows that clear facts because their
subject is gone — `join(h)` (the thread has finished; what it was lent
was a borrow its spawn already marked, by `spawn(…, &_m x …)` or by the
lent binding's own facts), and the consumption or `drop` of `x` itself
— do not forget in this sense the facts rooted in `x`; the facts `x`
itself held, as a holder, are forgotten when it is consumed (D-0244).

**Handing over** (D-0291, D-0300). When a reference or slice binding `r`
that holds facts ends, or is assigned a new value, a fact `deriv(h, *r.π, m)` another binding `h` holds —
a thread's handle `r` was lent to, a closure that captured `r`, a copy —
becomes `deriv(h, x.π'.π, m ⊓ m')` for each fact `deriv(r, x.π', m')` `r`
held (`shared` if either is), `?` unless both were `T`: the thread or the
closure still holds the reference `r` held, and the fact now says where.
Without it a handle kept past `r`'s block (in a `Vec` of handles) held a
fact about nothing, and a later write to what `r` reached was *proven*
clash-free (`conf.ref-lent-in-loop-handle-kept-written`). An assignment
hands over first, each fact handed over `?`, and then clears the facts
rooted at `*r` (the row for `q` assigned): a copy `w = r` made before
`r = &z` still holds what the old `r` held, and the run decides an access
it may meet (D-0300, `conf.ref-copy-source-reassigned-in-loop`).

**Discharge.** A guarded side-condition `⟦ φ ⟧` at a program point,
where `φ` is one of the following, is resolved from the state there:

| Side-condition | `T` (proven) when | `F` (refuted) when |
|---|---|---|
| `temporally-valid(a_x)` | `valid(x) = T` | `valid(x) = F`, or (D-0087) `valid(x) = ?` for a use of the binding `x` |
| `init-state(o_x) = valid` | `init(x) = T` | `init(x) = F` |
| `authority(ℓ, destroy, o_x)` | `valid(x) = T` and `x` resource-typed | `valid(x) = F` |
| `¬clash(a, m)` for an access at place `x.π` | `escaped(x) = F` and every `deriv(r, x.π', m') = F` for which `π, π'` overlap and `¬permitted(m, m')` | some such `deriv(r, x.π', m') = T`, or `= ?` where `r` is a thread's handle or a `Vec` of them declared outside a loop the access is in, and neither path has a computed index or range (report 313: lent on an earlier round, the conflict would depend on whether that thread has ended, which is timing; a handle lending on some paths only is still the run's, `conf.spawn-join-in-branch-dynamic`) |
| `solitary(a_x)` | `escaped(x) = F` and every `deriv(·, x.·, ·) = F` | some `deriv(·, x.·, ·) = T` |
| `¬live-resource-at(a_x)` for a whole-object write to resource-typed `x` | `init(x) = F` | `valid(x) = T` and `init(x) = T`, and every value of `x`'s type owns something (`spec/05` `owns`; D-0049), or `x` (of a non-quiet enum other than `Option`) was last given, on every path to the write, a variant whose payload's every value owns something (`Val e = Val::Pair(Rc::new(5)); … e = n;`, or `Val::Str(s)` of a `String`) — otherwise the value decides, dynamically |
| `¬live-resource-at(a)` for a write to a part `x.π` of an object (D-0095) | never `T` | every value of the part's type owns something, every index step of `π` is a literal inside a fixed array's length, and either `x` is a binding with `valid(x) = T` and `init(x) = T`, or `x = *r` (written `*r.π` or `r.π`) for a reference binding `r` with `valid(r) = T` — a part of a valid object always holds its value: moving one out is rejected (`[Store-Binding-Place-Transfer-Sub]`), and `[Rawptr-Move-Out]`'s trusted side-condition forbids taking cells a live object claims; what could end the referent of a valid exclusive `r` would first clash with `r`'s borrow. A computed index (the part may not exist: `diag.index-out-of-bounds` comes first), a `Vec` element (reached through a call), and a raw pointer's cells are left to the value, dynamically |
| `¬clash` for an access at a place rooted at `*q` (D-0071) | never `T` (the caller may hold other paths to the referent, D-0022) | some overlapping, non-permitted `deriv(r, *q.π', m') = T` |
| `¬clash` / `solitary` for an access whose root is a temporary, or `*r` for `r` not a tracked reference or guard binding | never `T` | never `F` |
| a value-range condition (`v2 ≠ 0`, `0 ≤ i < N`, `r ∈ represented-domain`) | the operands are literals or literal-bound locals (below), and the condition holds of them | likewise, and it fails |
| requirement k of `f` (`rule.fn.requires`, D-0317) at a call that names `f` by its path, every requirement before it proven | the requirement is *foldable* (below), every parameter it names has an argument that is a literal or a literal-bound local, and it holds of them | likewise, and it fails: `diag.precondition-failed` (static), at the call, whatever diagnostic it names |

A requirement is **foldable** when it is built only from integer
literals, `true`, `false`, the function's by-value parameters of an
integer type, `+ - * / %`, unary `-`, the six comparisons, `&&`, `||`,
`!` and parentheses, and every step of it, with the arguments' values,
stays in its type and divides by no zero. Any other requirement, a call
through a `fn` value, and a requirement after one not proven, are left to
the run: not being foldable never makes a requirement invalid.

A binding `x` is **literal-bound** to `v` at a program point when its
declaration's initializer is an integer literal `v` (optionally
parenthesized or negated) and, on every path from the declaration to
the point, `x` is not written (assignment or compound assignment),
borrowed (`&x…` or `&mut x…`, whatever becomes of the reference),
or captured by a closure. At a join, `x` is literal-bound only if it
is literal-bound to the same `v` on every incoming path; a loop's
entry counts its back edges as incoming paths (CHG-0092).

**A closure call** (D-0245). `[Closure-Call]`'s borrow of the closure's
place (`spec/15` §6) is an access at that place in mode `m_self`:
`exclusive` when the call names a binding `c` initialized by a `move`
closure literal whose body writes a capture (writes-self, D-0239), and
`shared` when `c`'s literal does not; for any other callee (a `fn`
value, `(*f)(…)`, a binding the analysis did not see formed) `m_self`
is not known, and the call is refuted only as a shared access would be
and proven only as an exclusive one would be. So `auto s = &c; c();`
for a self-writing `c` is rejected statically, as both tools now reject
it (`conf.move-closure-writing-capture-while-shared`); before D-0245 the
table already refuted it, and both tools faulted at run time instead.

Outcome per result: **proven** → the condition is discharged
statically, no runtime check; **refuted** → the program is ill-formed
(`disposition: rejected` for that instance, with the rule's own
diagnostic marked *static*); **unknown** (`?`, or a shape the table
does not cover) → `discharge: dynamic`: the runtime check named by the
rule is performed and its `↛` diagnostic applies if it fails.
`rule.init.definite-assignment` (`spec/11` §3) and a use of a binding
that may have been moved or dropped (`temporally-valid(a_x)` with
`valid(x) = ?`, D-0087) are the two exceptions where `unknown` rejects. `rule.temporal.ref-escape` is a separate
lexical rule, not an instance of this analysis.

**Scope.** Intraprocedural and syntactic: a call is opaque except for
its declared signature and the D-0011 elision (`rule.control.frame-references`,
below, adds the callee's access summary, and its refutations to these); no value-range
reasoning beyond literals and literal-bound locals. A conforming implementation must reject
exactly the refuted instances and must not reject any proven or
unknown instance; it may report additional *warnings* from stronger
analyses but may not change acceptance.

**A confirmed trade, not a gap:** the "`&x…`/`&mut
x…` in any position other than the two `deriv` lines → `escaped(x) :=
T`" row fires for *any* call whose return type is not itself a
reference, including an ordinary library call like `Vec::push` — so
`escaped(nums)` becomes `T` after the very first `Vec::push(&mut nums,
…)` in a function, and every later access to `nums` can only ever be
*proven* safe when `escaped(x) = F`. This does not reject anything:
`conf.sequential-exclusive-borrows-ok` (two sequential `Vec::push`
calls, then a read) accepts the program, because nothing ever sets a
competing `deriv` fact to `T` either, so the outcome is `unknown` →
`discharge: dynamic`, not refuted. The cost is exclusively a lost
opportunity to prove the second and later accesses statically, in
exchange for a syntactic, intraprocedural analysis with no
value-range or call-graph reasoning (this section's own stated
`Scope`). No sharper rule is proposed: distinguishing "this call
definitely cannot have stored a reference to `x` anywhere" from
"might have" in general requires exactly the interprocedural or
alias-summary reasoning `rule.control.flow-analysis` is deliberately
not (Master Instructions §9's conceptual-economy priority over
`discharge: static`'s convenience, and this section's `Scope` already
rules out the alternative for other constructs).

**Depends on:** D-0018, rule.temporal.ref-escape,
rule.init.definite-assignment
**Affects:** rule.value-object.binding-lookup, rule.value-object.read,
rule.value-object.write, rule.alias.borrow, rule.resauth.transfer,
rule.resauth.destroy, rule.agg.index, rule.arith.checked,
rule.arith.div, rule.arith.shift, rule.arith.neg, rule.arith.convert

### `rule.control.frame-references`
**Status:** ACCEPTED (D-0282, D-0283, D-0284)

`rule.control.flow-analysis` refutes a conflict only when one function
body shows it, and leaves to the run every conflict that passes through a
call or through a reference the analysis gave no fact. This rule refutes,
before the program runs, the conflicts among **frame-held references**
(D-0281 tier S) that the program text decides, including those across
calls. It runs over the same CFG and state, after
`rule.control.flow-analysis`, and refutes: it proves nothing, and every
dynamic check stays as the rules that name it say, except that the
overlaps at a call it leaves to the run are checked when the call is
made (below, D-0283). A refuted
instance is ill-formed with the diagnostic named below, marked *static*.

**Holders.** A *frame-held reference* is a binding of a reference, slice
or `StringView` type, of `Option`/`Result` of one, or of a closure or
`fn` type (D-0281: a closure passed and called is tier S). The other
bindings §6 gives `deriv` facts, a spawn's handle among them, are holders
with those facts. A local of any other type that keeps references in
data, its elements' among them (a struct with a reference field, an
array, an enum other than `Option`/`Result` of a reference, a
`Vec<StringView>`, a `Vec<ref<T>>`), and holds no `fn` value, guard,
lock or thread handle, is a *holder of the frame* (D-0290): not a
parameter or a capture, it holds the facts of what is stored into it
(**Frame-held aggregates**, below). A `Vec<guard<T>>` whose `T` keeps no
reference is one too (D-0355): each guard stored into it (`lock(m)`)
holds the shared borrow of the mutex it locked, a call given the `Vec`
exclusively beside a reference to a mutex may store such a guard, and the
`Vec`'s end, which unlocks them, is a use of what it holds; a reference
reached through one of its guards (`&*v[0]`, `&v[i].x`) lives while that
guard does, so it borrows the `Vec` as well as the mutex. A guard binding
given to it by value moves in: the `Vec` keeps what the binding holds (the
shared borrow of its mutex, when its facts name it), not the binding; a
guard whose facts are not known (a `foreach` binder over another `Vec` of
guards) leaves what the `Vec` holds to the run. A guard local (not a
parameter) given exclusively to a call (`replace(&mut g, lock(&n))`,
`swap(&mut g, &mut h)`, a function storing a guard through a
`ref<guard<T>, exclusive>`) may come to hold any guard the call can make
or move: after the call it holds, each unsure, what it held and what the
other arguments give (a guard local's facts, a guard value's mutex
borrow, a reference's referent, which the callee may lock; a parameter
reaching a guard gives nothing, its guard and mutex being the caller's;
a guard local with no fact, or anything else not known: the run's).
`replace(&mut g, v)` gives `g`'s old guard, so its result holds what `g`
held and what `v` holds, not a borrow of `g`. A value of such a type
anywhere
else — a parameter's, a field's of data reached through a reference,
one holding a `fn` value — keeps its references inside data (tier D):
this rule gives it no facts and never refutes on its account; the run
checks it.

In a closure's body, a capture whose type holds no reference and no
guard is a place of the body, as a local is: a borrow of a part of it
(`&mut classes[slot(x)]`, which `classes[slot(x)] += 1` forms) has a known
origin (D-0355).

**Inherited facts.** Where a declaration, assignment or `match` binder of
a frame-held reference `r = e` forms no `deriv` fact by §6's rows, `r`
inherits the facts of `e`:

| `e` | facts of `e` |
|---|---|
| a frame-held reference `q` | `q`'s facts; for a reference or slice `q` with none, `*q` whole, in `q`'s mode |
| an owner `x` of this frame | `x` whole, shared |
| `*b`, and `b.f` for a frame-held `b` | the facts of `b`; for `*b` that is a reference, slice or view read through a reference binding `b` (not a parameter) whose facts, through the frame's references they are rooted at (`foreach (k in &all)`), all name holders of the frame: what those holders keep, each `?` (D-0355) |
| `&_m p` or a slice of `p` | the fact §6 forms for it (`p`'s place, literal indices and ranges included) where it forms one; otherwise the facts of `p`'s root, extended by `p`'s fields up to its first index, in mode `m`; when `p`'s root is the result of a call that is not a reference, holds none and is not a constant (the guard `lock(m)` gives among them: `&*lock(&m)`): the temporary of that statement |
| `&s[lo .. hi]` of a `String` or a `StringView` `s` (`String::part`, `StringView::part`, `[View-Form]`) | the facts of `s`, each extended by the range `[lo, hi)` |
| `&s[lo .. hi]` of a `slice<T, shared>` value `s` (a cursor re-pointed past what it read, `r.rest = &r.rest[n .. $]`; D-0355) | the facts of `s`, each extended by the range `[lo, hi)`: a range of what `s` reaches, not a borrow of the place holding `s` (an exclusive range of a slice reborrows through it, by the row above). It forms no fact of its own, as a view's range does not: after `head = &rest[0 .. 2];`, `rest = &rest[2 .. $];` re-points a binding `head` does not borrow; read through a reference parameter (`&r.rest[0 .. n]` of `ref<Reader, exclusive> r`), what `*r` keeps (D-0355). So also when it is a call's argument (`StringView::from_utf8(&b[i .. $])` of `slice<u8, shared> b = StringView::as_bytes(line)`): the call's result holds the facts of what `b` reaches, not a borrow of `b`, and outlives `b`'s block when the text does (D-0355) |
| `&mut p[lo .. hi]` stored back into the place `p` that holds a `slice<T, exclusive>` (`p = &mut p[lo .. hi];`, an exclusive cursor re-pointed past what it wrote: `w.rest = &mut w.rest[1 .. $];`, local, through a reference parameter, in a loop; review 3) | the facts of the slice `p` holds, each extended by the range `[lo, hi)`: the old slice is read only by the right side that replaces it, so after the store `p` holds the narrowed slice and no other binding holds the old one. The range is still an exclusive access of `p` when it is formed (a reborrow of `p`, or a copy of the old slice, still live afterwards is a conflict with the store) |
| `e?` (`[Propagate]`) | the facts of `e`: the `Option`'s or `Result`'s (D-0291) |
| a call `f(a1, …, an)` whose result is or holds a reference | with a `from` clause, the facts of each argument it names, in its parameter's mode (D-0312, D-0318, D-0319), but for a non-generic `f` and a named parameter `ref<τ, m>` whose `τ` keeps references, when the result's references can point only to types that hold no reference and that no part of a `τ` is (`Vec<ref<Element, shared>>` owns no `Element`; a view points to bytes, which a `String` owns and a view does not; a struct or an enum of the program's points where its fields and payloads do: `Result<StringView, Fail>` with `Fail::At(usize)` to bytes alone, D-0355), what the argument's storage keeps (below), each `?`, and nothing when it keeps nothing (D-0355); where moreover the result holds no exclusive reference and `τ` holds none, with or without a clause, the call forms no fact on that argument: it is not borrowed while the result lives (`l = Scanner::next_line(&mut sc)`, a view of the text `sc` views, leaves `sc` free to be read, re-pointed and lent again; D-0355); else the facts of the first argument whose parameter is or holds a reference (D-0011, D-0088), in the parameter's mode; through a `fn` value or a closure, the facts of every argument that may be a reference and what the closure holds, each `?` when there are several (CHG-0439); a block expression (an `if`'s `then` block among them) whose tail names a binding of the block, the tail's facts with each binding standing for its initializer's (CHG-0439); what the run decides (that binding has ended) when the tail names one the block writes after its initializer, one with no initializer or a destructured part, or borrows a place of the block; none when no parameter is, and none (static data) when that argument is static data; when the result keeps references in data, each `?` (it may hold none), and when several arguments are or hold references, the facts of all of them, each `?`; when the result holds a reference only through a type argument, or when that argument reaches storage that keeps references (a `Vec<ref<T>>`, a struct with a reference field: the result may be one of them), what that storage keeps (below), and tier D when that is not known; a call given no reference holds what its values hold (`Vec::new()`: nothing) |
| a hidden `foreach` binding | the facts of the collection it walks (a consuming `foreach`'s drain of a holder: the holder's, D-0291); over a `HashMap`, a key binder's are its entries' keys' and a value binder's their values', which do not overlap (D-0331); under `[Foreach-Parts]`, the facts of the text |
| `if`, a block, `match` | the facts of the results of the branches that complete (a `match` arm's binder stands for the scrutinee, but for a scrutinee of plain data, numbers and `bool`s and arrays, `Option`s and `Result`s of them, whose binder is a copy holding none: `match (h) { Some(v) : Ok(v), None : Err(tok), }` of an `Option<i64>` `h` holds only `tok`'s, D-0355; a borrow of such a binder or of a part of it, `&v`, `&a[1 .. 3]`, borrows the binder itself, a local of the arm that ends with it, whatever the scrutinee is (a local, a place reached through a reference, `*p`, `v[0]`, `s.opt`, or a call's result), so a result or a holder that keeps it past the arm is refuted, D-0355; only a match by reference, `match (p)` of a reference (`[Match-By-Ref]`), makes the binder a reference into the scrutinee's place); facts from two or more branches are `?`, except a temporary sure on its branch, which stays sure (on that path the value is gone) |
| `*r`, `**r2`, … whose value is a shared view (a `StringView`, a shared slice or reference, a value of shared views only), where `r` refers to a whole local binding `h` of the frame whose own type is such a view (`*h1` of `ref<StringView, shared> h1 = &h0`, down a chain of any depth) | the facts of `h`: the copy is the view, which refers where `h` does, not a borrow of `h`'s storage (D-0355); a reference to the binding kept itself (`keep = *h2` of a `ref<ref<StringView, shared>, shared> h2 = &h1`) is a copy of `h1`, which refers to `h0`. Where `r` is a reference parameter, what its referent keeps (`**r`); where `r` refers to an element or a field of a local holder of such views (`*m` of a `foreach` binder over a `Vec<M>` of records of views), what that holder keeps, each `?` |
| an element of a container, or a reference read out of a field of an aggregate that holds references | what that aggregate keeps (below), each `?`; tier D, no facts, when that is not known. A shared view (a `StringView`, a shared slice or reference, a value of shared views only) copied out of the one such field through a reference binding (`r.name` of `ref<P, shared> r = &p`, `s.name` of `ref<S, exclusive> s = &mut v[0]`) refers where the field does: what the roots `r` reaches keep, not the struct `r` refers to, and through a `foreach` binder over a container (`e.a` of `foreach (e in &es)`), what the container keeps (D-0355); where what they keep is only static text (records of literals, `Sym { .s = "I" }`), nothing that ends: the copy is static data, as an element read out of the container is (D-0355); a borrow of the field's own storage (`&r.text` of a `String` field) is a borrow of the struct by the first row. A reference or view read out of the one such field of a local holder of the frame that holds nothing (`l.text` of `Label l = Label { .text = "fixed" }`, records of literals only) is static data, as the holder is (D-0355). An exclusive reference or slice copied out of a field `f` of what a reference parameter `e` refers to (`ref<Vec<String>, exclusive> o = e.out;`) is a reborrow through that field: the place `(*e).f`, exclusive, not all of `*e`, so the other fields of `*e` may be read and written while the copy lives, and a use of `e.f` or of a borrow through it (`&e.s[0 .. 2]`) meets it (D-0355) |
| a literal (`S { .f = e, … }`, `[e, …]`) | the facts of its parts that are or hold references, together |
| a closure literal | what it holds (D-0288): a captured reference's or slice's referent, a captured view's, closure's or holder's facts, and, for a closure without `move`, each captured binding, exclusive where its body writes it; so a closure returned, passed through a call or left as a block's tail carries them |
| a range of a view's bytes (`&v.bytes[i .. j]`) | the facts of `v`, each extended by the range |
| a name of no local, a literal | none: static data |

A reference held past its block through a reborrow of a reference of
that block (`keep = h1;`, `Some(h1)`, `hd.r = h1`, `Vec::push(&mut keep,
h1)` with `h1 = &mut h0`) holds what that reference refers to: when that
is a binding of the block (`h0`) and the holder is used later, its end is
refuted, `diag.destroy-while-aliased`, as for `keep = &mut h0` (D-0355).

A binding whose inherited facts name a temporary, and which is live
after its statement, is refuted: `diag.destroy-while-aliased` (D-0135);
a `foreach`'s hidden holder is live after the statement that makes it,
since the loop walks it, so a loop over views of a header's temporary is
refuted (`foreach (t in StringView::split(&f(), " "))`; CHG-0412);
a holder of the frame, which may hold none of the temporary, is decided
by the run. In `r = e`, a fact of `e` rooted at `*r` stands for what `r`
held before the assignment (CHG-0384); where `r` held nothing, for
static data, or for a parameter `r` for what its caller gave, `*r`.

**Frame-held aggregates.** A holder `a` of the frame (D-0290) holds:
made from a literal, the facts of its parts; from a call, the call's
inherited facts above; copied from another holder, that one's (a holder
that owns no resource is copied, and keeps its own); a fact it would take
rooted at `*q`, for a reference binding `q` of the frame that holds facts,
is `q`'s facts, which it keeps after `q` ends. `Vec::push(&mut a,
e)` and `Vec::insert` add the facts of `e`; a field or element of `a`
assigned (`a.f = e`, `a[i] = e`) adds the facts of `e` and leaves the
old ones `?`; `a = e` replaces them. Any other call given `&mut a` (or
an exclusive reference to a part of it) may store into it what its other
arguments give and remove what it held: it adds those facts, each `?`,
and leaves `a`'s own `?`; what an argument gives is the reference it is,
and every reference the callee can form into a part of its referent (a
field, an element, a payload, a slice of its elements, a view of its
text: `*slot = &v[0]` given `&v`), when `a`'s type can keep a reference
of that type, and what the
references kept where it reaches reach, when `a`'s type can keep those
(`swap(v, &mut out)` gives `out`'s contents, not `&mut out`). Each
such reference is given at its depth: one kept in what the argument
refers to gives the roots the argument reaches; one kept only below
those, in what they refer to, gives what those roots hold, not the
roots, and where that is not known, the roots as before (D-0355, review
3: `Vec::push(&mut sinks, &mut b)`, `sinks` keeping `&mut a` of a
`Sink` that holds a view, can give `b` a view of what `a`'s view views,
never a reference to `a`). What can be stored only where the data keeps
shared references (a `ref<u64, shared>` field given `&v[0].items`) is
held shared. A variant's constructor (`Some(&mut a)`) stores nothing. An
argument given exclusively (`&mut v`, or an exclusive reference passed
on) gives references into the parts of its referent only where the
callee's *part-store summary* says it may store one where the argument
given `&mut a` reaches. The summary of a function with a body is the
set of pairs (`t`, `s`) of its parameters such that its body may store,
into what parameter `t` reaches, a reference into a part of what
parameter `s` refers to: a store through `t` (`*t = e`, `t.f = e`), or
a call given an exclusive reference to what `t` reaches, of a value
whose facts name `*s` (the parameter `s` stored whole is the reference
it is, not a part), or a call that by this paragraph gives references
into the parts of an argument formed from `s`. It is taken over every
body of the function (each instantiation of a generic one) and is the
least set closed under these rules, the calls a body makes included
(recursion among them). A callee that is not a function with a body (a
`fn` value, a closure, a C function) may store any; an intrinsic moves
values and forms no reference into a part of one. A store made inside
a closure literal, or a store the frame does not see given (a
reference to a local, a raw pointer moved along), is no pair: it is the
run's, below. A call judged by its argument's own type while the
callee's summary is not yet complete stands only if the complete
summary has no such pair; where it has one, the body that made the
call is left to the run, and its function is taken to store any. A
pair in a summary changes no program's meaning: it adds facts, or
leaves a conflict to the run. A holder
that owns no resource ends at its last use (`[Ref-Binding-Last-Use]`);
a `Vec` holds its facts to its scope's end, as the run holds the
references it keeps until they are removed or it is destroyed. A
holder whose end runs a destructor of the program's own (its type's,
or a part's: a field's, a payload's, an element's; a closure or a
thread's handle counts as one) and that holds an exclusive reference to
a binding that can keep references is the run's: the destructor may
store there a reference into the holder's own parts (Update 220, report
A08). A `std` type's destructor destroys its contents only, so a
`Vec<ref<Sink, exclusive>>` is the run's only where its elements' ends
would be (D-0355, review 3).

**Views of a referent's own fields** (report 392, Update 219). A function whose body stores into
what its reference parameter `p` refers to shared views of that referent's own fields
(`d.lines = StringView::lines(&d.text)`), and nothing else of its own, has a *self-view summary*
for `p`: the fields viewed; the fields it assigns whole before it names anything else of `*p`;
and the viewed fields it may write after storing the views, on some path to its return (a write
of a viewed field, or a call passing `p` to a function whose summary has such a field: on that
path the views `*p` holds when it returns are *stale*). The summary is read off the body path by
path (each branch, a loop to a fixed point, `return`, `break`, `continue` and `?`); a body that
does with `p` what that reading does not follow (passes it to a function with no summary, through
a `fn` value or a closure, or lends it whole elsewhere) has none, and its callers are the run's.
A call given `&mut d` of a holder of the frame, or `p` itself passed on, gives the holder the
facts of the views as storing them there would, each `?`, and the body stays decided. Where the
summary has stale fields, the call is then judged as a write of the viewed field at the call:
a view read later (an element of the holder) before the views are replaced is the fault certain
on the path that left them stale, refused at the check (`[Certain-Fault-Refused]`, `spec/18`;
`diag.aliasing-conflict`, the message naming the callee, the field it wrote and the repair); a
later use of the holder that reads no view is the run's.

*Replaced before read.* After a write of a viewed field of a local holder `d` (written there or
judged at a stale call), no view is read, and the write is no conflict, certain or undecided,
when no other holder reaches into `d` and either nothing after the write (in the order of the
statements, the write's own line included) names a field of `d` that may hold references, nor `d`
itself; or the next statement of the write's own block that
names `d`, on a later line, assigns each such field whole (`d.lines = …;`, `d = …;`, or a call
lending `d` to a function whose summary assigns them first) and reads none of them, with no
jump between. A statement between the two that names only fields of `d` holding no
references (`String::append(&mut d.text, …)` after `String::clear(&mut d.text)`) reads no view
and is passed over. A write to a field of `d` names that field only
(`d.count = 3` names `count`, after its right side, whose own uses are
read as written; D-0355).

*Held for sure* (Update 220, report B16). The summary also names the viewed fields whose views
`*p` holds on every path to the function's return, in a body that writes no viewed field: the
fact a call gives for such a field is a sure one, as storing the view there would give, and it
stays sure after the call. A write of the viewed field followed by a read of the view is then
refused (`diag.aliasing-conflict`), not left to the run. *Replaced before read* holds for sure
views as for undecided ones; a holder that surely holds such views, lent whole (`&mut d`), is
no conflict only when the callee's summary assigns each field that may hold them before it
names anything else of `*p`.

*Passed on* (report B14). A body that passes `p` on whole to a function with no self-view
summary (it stores no views) is read through that function's body, to a depth of six calls:
the viewed fields it writes there are written here.

*Through a reference parameter.* What a reference parameter `p` refers to is a holder as a
local is: the facts `*p` holds of its own fields are kept where paths join, are live wherever
`p` is used again, are given by a callee's summary on every round of a loop's analysis as on
the first, and are judged at a call that passes `p` on whole to a function that writes a
viewed field. A body that writes a viewed field of `*p` and then reaches a view `*p` holds is
refused where the read is certain (`diag.aliasing-conflict`) and is the run's otherwise
(`diag.stale-binding` at the read of a stale view).

*Views held at a call* (Update 220). A holder that holds views of its own fields when it is lent
whole (`&mut d`, or `p` passed on) to a function of the program is judged by that function's
body, read as a summary is for the viewed fields the holder holds, whether or not the function
has a summary of views it stores itself (which speaks only of those). The viewed fields the body
leaves written with the views not replaced, on some path to its return, are stale at the call
as a summary's are. Views are replaced there by assigning whole each field of `*p` that may hold
references, one after another with no branch between; a body that assigns only some of them
after its write is not followed (which views are stale is the run's). A body that reads a view (`p.lines[i]`, or
a field that is itself a view, taken as a value) after a write of a viewed field and before the
views are replaced, itself or in a function it passes `p` on to, reads a stale view on that
path: the call is refused (`diag.aliasing-conflict`, the message naming the callee and the
field). A body that only names such a field there (`Vec::len(&p.lines)`), and a body of the
program this reading does not follow, leave the call to the run: the caller records its
references, and a stale view read after all is `diag.stale-binding`.

*The referent of an exclusive reference parameter.* `*p` is read again, as a holder of views of
its own fields, where a field of it that may hold references is named later, or `p` itself
(passed on); a later use of its other fields reads no view. *Replaced before read* holds for it
by its second alternative alone (the next statement of the write's block that names `p`
assigns each such field whole, `p.lines = …;`, or passes `p` to a function whose summary
assigns them first): what it holds when the function returns is its caller's to judge.

*At the run.* Where a write is no conflict by *Replaced before read*, and where a holder ends
holding views of its own fields, a body that records its references tells the run: the views
the holder keeps of its own part become stale there instead of conflicting, and a stale view
read after all is `diag.stale-binding`. A reference binding not used again, which the static
pass takes for the path an access goes through, lets its loan go before that access.
A view, slice or reference that may be stale is validated where it is handed over out of the
place that keeps it (an argument, a comparison's operand, an `Option` taken apart), in the slot
itself and in the place it was read from, and a slice formed through a reference (`&r[a .. b]`)
validates the reference first: `diag.stale-binding` there, never a read of freed memory.
An exclusive loan of the whole holder (`&mut d`) leaves the views the holder keeps of its own
fields as they are, and a read of one by the thread that holds the loan is no conflict with it: what
is written through the loan makes the views it overlaps stale, as a write of the holder's own does.
Where a write is accepted because the holder that may hold a reference to the place written is not
read again (a struct a call gave, `P c = label(&mut q);`, with `c` not mentioned after), the run is
told as well: what that holder holds of the place becomes stale at the write.

**Slots** (Update 220, reports B10, A19). A reference or slice kept in a local holder that is
no reference itself (`a` of `Vec<slice<T, exclusive>> a`) is reached through a *slot*: the
fields and literal indices that name it (`a[0]`, `h.r`). A borrow through a slot (`&a[0][0]`,
`&mut a[0][1]`) holds, beside the facts of what `a` keeps (each `?`), a sure fact of the slot's
place, `a[0][0]`; an access through the same slot meets it as an access to a place of the frame
meets a borrow of that place, so a second access to an overlapping place of one slot, in a mode
that does not permit it, while the borrow is live, is refused (`diag.aliasing-conflict`).
Places of different slots, or with an index that is no literal, are the run's as before. An
exclusive access to `a` itself (a write, `&mut a`, a move, its end, a new binding of the name)
ends the slot facts: what the slots hold may have changed.

**An element cleared by a later argument** (Update 220, report B05). A call whose earlier
argument is a borrow of an element written in place (`show(&v[0], grow(v))`, D-0107), whose
later argument passes the same `Vec` on whole (the reference binding, or `&mut v`) to a
function whose first statement is `Vec::clear` of that parameter (or a call passing it on to
such a function), and whose own callee's first statement is a format call that prints the
earlier parameter, is refused (`diag.stale-binding`): the element is ended before the call is
made and read at once, on every run. Any other callee leaves the statement to the run, as
before (whether the element moved, and whether it is read, are the run's, D-0007).

What an aggregate keeps, read out of it (an element, a field, a result
of `Vec::pop` or `Vec::get`, a `foreach` binder over it): for a holder of
the frame, its facts, each `?`; through a reference parameter `q`, `**q`,
a root of its own, disjoint from the frame's places and from what the
other parameters reach, as `*q` is (`?` when it may be exclusive); in a
parameter `v` passed by value, `*v`, what its caller put there (D-0291:
`Vec::drain`'s `Drain { .v = v }` reaches only what the parameters do);
through another reference of the frame, what the roots its facts name
keep.

The run checks, and the program is not decided, when a holder holding
facts is moved where its facts do not follow (an argument, a field, a
capture); when a result that keeps references in data holds anything but
what the parameters reach (`*q`), which is what the caller takes it to
hold; and when a value holding references is stored through a reference
(`p.f = r`, `*(v.ptr + i) = x`, a call given an exclusive reference to
data that keeps references and is no holder of the frame, beside an
argument whose references that data can keep), unless what is stored is
static data, or reaches only what parameters reach (`*q`, `**q`) — what
the caller sees given, and adds to a holder it gives exclusively, as
above. An argument given for a parameter declared `probe<K>` of a generic
function, whose parameter for the data names no probe, gives that data
nothing when `K` holds no reference here (as the data's type binds it:
`HashMap<String, Vec<StringView>>` binds `K` to `String`; where it does
not, as the argument shows it: a view, so `K` is `String`, a shared
reference to a value holding none, a number, `bool` or `str`): the body
can put it there only as a `K` it makes of it, an owned copy
(`HashMap::entry(&mut m, &k, Vec::new())` with a `String` key keeps
nothing of `k`; D-0355). An argument given for a parameter of a named
function whose type is a `fn` type called with what can receive no
reference (shared references, plain values) and returning what holds
none (`Vec::retain`'s `fn(ref<T, shared>) : bool`, `sort_by`'s,
`HashMap::retain`'s) gives data that holds no `fn` value nothing: the
body can store the `fn` value nowhere in it, and calling it gives back
nothing to store, so a closure capturing a local of an inner block
(`Vec::retain(&mut v, [lim](ref<StringView, shared> s) : bool { … })`)
leaves `v` free of it (D-0355). A closure whose body stores what one of
its reference parameters refers to into a capture (`[last](ref<u32,
shared> x) : bool { last = x; … }`, `best = Some(x)`, `keep = *x`) keeps
it where its frame does not hold it: what its callers hand it is not
known where the store is written, so the capture's later uses are the
run's, as a push of the parameter into a captured container is (D-0355). A fact of what is stored rooted at `*r`, for a reference or slice
binding `r` of the frame that holds facts (`auto x = &src[i]`, a
`foreach` or `match` binder over one), is `r`'s facts, as a holder takes
it (D-0355). An access through a reference read out of an aggregate (`*s.inner
= e`, `*v[i]`) is the run's when, in a mode that does not permit it, a
live holder other than the aggregate holds a fact meeting what the
aggregate keeps, or rooted at the aggregate itself (`auto r =
&*s.inner`, `give(&s)` returning `s.inner`): the reference read may be any
of those kept. A holder whose referent the aggregate surely holds a
reborrow of (`r1` of `Hold h1 = Hold { .r = r1 }`, where `h1` keeps
`*r1`) is not in the way: the access is made through its own loan
(D-0355).

**Slices and copies** (D-0291). An element of a slice binding `s` (`s[i]`,
`s[i].f`) is no place §6 names. Reading or writing it, and reborrowing
`s` (`&_m s[a .. b]`, `&_m s[i]`, in the borrow's mode), is the run's when,
in a mode that does not permit it, a live binding other than `s` holds a
fact rooted at `*s` (a thread `s` was lent to, a closure that captured
it) or, for an element, a reborrow of `s` that meets it (D-0355, review
8: a borrow of the element handed to a call, `set(&mut s[0], 5)`, as
well). A reference or
slice binding `r` read whole — copied (`auto w = r`), wrapped (`Some(r)`),
stored in a literal — while a live binding other than `r` holds a fact
rooted at `*r` that does not permit `r`'s mode is the run's too: the copy
reaches `*r` under no fact. A copy passed to a reference or slice
parameter is the call-site rule's.

**A block's end.** When a block ends, a frame-held reference declared
outside it that holds a fact `T` rooted at a binding the block declares,
and that is live after the block, is refuted:
`diag.destroy-while-aliased` (D-0287), the owner being destroyed at the
block's exit (`[Block-Exit]`) while the reference still refers to it.
One that holds only a fact `?` rooted there is decided by the run, and
the program is not decided.

**Liveness.** A frame-held reference `h` is *live* at a point `P` when
the binding of that name in scope at `P` is mentioned (read, borrowed,
passed, captured or assigned) after `P` in the source, or anywhere in a loop that encloses `P` and that its declaration
precedes; also while another live binding holds a fact rooted at `*h`,
or at `h` itself (`auto hr = &h`: what `h` holds lives while `hr` does),
for every access the frame makes, an element's among them (D-0291: a
closure that captured a slice holds the slice's borrow while it lives).
A mention resolves to the binding in scope where it is written, so a
later binding of the same name does not keep `h` live. A holder that is not live has
ended (`[Ref-Binding-Last-Use]`, D-0111) and conflicts with nothing.

**Access summaries.** Each function `F` with a body has, for each of
its reference parameters `p` (a reference, a slice, a `StringView`), two
sets of *projections* (field paths from `p`'s referent, cut at the first
index or range; the empty path is the whole referent): `reads(F, p)` and
`writes(F, p)`. They are the least sets such that, in `F`'s body:

- a read of a place rooted in `p` at path `π`, or a shared borrow or
  slice of it, puts `π` in `reads`; a write, an exclusive borrow or an
  exclusive slice puts `π` in `writes`;
- a local reference bound from a `p`-rooted borrow, or from a call on
  one that returns a reference, is rooted where that is;
- passing a `p`-rooted reference at `π` to `G`'s reference parameter `q`
  puts `π·ρ` in `reads` for each `ρ` in `reads(G, q)`, and likewise for
  `writes`; to a function with no body, `π` in `reads`, and in `writes`
  when the parameter is exclusive; to a parameter of a type parameter's
  type, or to a call through a `fn` value, `π` in `reads`, and in
  `writes` unless the argument is a shared borrow or a shared binding;
- a closure that captures a `p`-rooted reference puts `π` in both.

A function of `std`, and one whose body contains `unsafe`, has
`reads(F, p) = {ε}` for every reference parameter and `writes(F, p) =
{ε}` for every exclusive one. The summaries are computed over the whole
program to a fixed point.

**The call-site rule.** At a call `F(a1, …, an)` to a named function,
for each argument `ai` whose parameter is or holds a reference, in the
parameter's mode `m`: its *reach* `W(ai)` is, for a frame-held
reference binding, its referent and its facts, and otherwise the facts
`ai` inherits (an argument of a type parameter's type counts, shared,
when its value is or holds a reference: a generic body can keep or copy
the value but not reach through it); its *effect* `E(ai)` is, when `F`
has a body (an empty one included) and the parameter is a reference or
slice, `W(ai)` extended by each
projection of `reads(F, pi)` (shared) and of `writes(F, pi)` (exclusive
for an exclusive parameter, shared for a shared one: a write through a
shared reference is interior mutability), and otherwise `W(ai)`. Both
include, unextended, what the references kept where a key of `W(ai)` is
rooted reach (a holder's facts, `**q` through a parameter `q`), in no
stronger mode than `m`, the holder they come from counting as one the
argument is formed through (D-0290) — for a parameter `ref<τ, m>` or
`slice<τ, m>` with `τ` no type parameter, only what a `τ` can keep: none
when `τ` keeps no reference, shared when it keeps no exclusive one
(D-0291). A call through a `fn` value (a parameter, a field, a closure
binding: `r.check(s, o)`) reaches each argument of a reference parameter
of the `fn` type in that parameter's mode the same way (D-0355). A
closure literal given as an argument, whatever its
parameter's type, has for its reach and its effect what it holds (the
inherited facts above), each key in its own mode: what it captures it
holds for the whole call (D-0288). Rule 2 below refutes a certain
overlap of it with another argument's keys; one that may overlap, or
holds through a fact `?`, is decided by the run at the access, with no
point check at the call. Two
keys *certainly overlap* when their roots are equal, their paths agree
step by step (fields equal; literal indices equal; a literal index
inside a literal range; literal ranges that intersect) and the longer
path's remainder holds no range that may be empty; they *may overlap*
when they meet only for some values (a computed index, a computed range
bound). Two ranges of which one ends where the other starts, by one
literal or one *stable* local (`[a .. m]`, `[m .. b]`), never overlap
(report 311): a stable local is declared once in the function, as a
parameter or by a `let` outside every loop and closure body, with no other
binding of its name anywhere in the function, and nothing in the function
assigns it, borrows it or captures it without `move`, so it has one value
wherever the frame names it. The call is refuted, `diag.aliasing-conflict`, when, for modes
not `permitted` together (`spec/08`):

1. a key of some `E(ai)` certainly overlaps a fact `T` of a live binding
   other than the arguments' own and other than a copy of a reference
   argument (a copy of a reference carries the same path): a binding
   passed whole as a reference argument, or one a reference argument is
   formed through
   (the root of its place, through fields, dereferences, indexes and the
   reference arguments of a call on it, as `r` in `&mut r.x` or
   `Vec::index_shared(&*r, 0)`); a binding named only in an index or in
   an argument passed by value is a holder like any other; or
   (D-0355, review 5) an exclusive slice — a binding, or a field of one —
   used whole as a value (an argument, a copy into a binding, a field or a
   `Vec`, `foreach`'s sequence, `slice_parts`' and `spawn`'s argument, a
   returned value; D-0355, reviews 6 and 7: a closure's capture of a place
   that holds an exclusive slice or reference, itself or inside a struct,
   tuple or `Option`, by `move`, or by a borrow its body writes through,
   in part too (`&mut rest[0 .. 2]`), or hands on: used where the closure
   is made, and held by the closure wherever it is called or kept) is an
   exclusive access of all of it, as the run's
   reborrow is: a live range or element of it another binding holds
   (`p = &rest[0 .. 2]`) refutes it when certain, the run decides it when
   on some paths only; (D-0355, review 8) so, for such a capture, is a
   live reborrow through an exclusive reference the place holds in a field
   or an element, at any depth and at any element (`p = &*k.r`,
   `p = &k.r.a`, `p = &*rs[0]` beside `move [k]() { *k.r = 9; }`), as the
   write `*k.r = 9;` written there would be; a reborrow ended before the
   closure is made, or a closure that only reads, meets nothing; given where a shared slice or reference is taken,
   or to an intrinsic that only reads it (`slice_len(rest)`), it is read;
   or
2. for `i ≠ j`, a key of `E(ai)` certainly overlaps a key of `W(aj)`,
   both from facts `T`: `aj`'s referent lives for the whole call. `swap`
   and `swap_places` of one place written the same way twice are not
   refuted (`[Swap-Places]`), nor (D-0355, review 8) are two elements of
   one slice place, `swap(&mut s[i], &mut s[j])` with `s` a slice binding,
   a slice field or `*r`, at any indices, as two elements of one `Vec`
   are not: one place or disjoint; nor is one reference binding passed
   twice, or beside a copy of itself: one path. (D-0355, review 8) Two
   arguments carved from one slice place (`&mut s[0 .. 2]`, `&mut s[1]`,
   `&s[i]`) are keyed by their ranges and elements of it, as two carved
   from one `Vec` are: a certain overlap with either exclusive is refuted,
   disjoint ones meet nothing, and at indices only the run knows the run
   decides.

**Point checks at the call.** A pair that may overlap, and a certain
overlap through a fact `?` (one that holds on some paths to the call
only), are decided by the run **when the call is made** (D-0283): once
the arguments are evaluated and bound to the parameters (an exclusive
argument for a shared parameter reborrowed, D-0049), and before the body
runs, each key of `E(ai)` such a pair names is checked as an access
through `ai`'s path at that projection, in that key's mode: `[Read]`'s
or `[Write]`'s `¬clash` premise (`spec/08`), `ai`'s own path and its
ancestors excluded, every live path counted, the other arguments'
included; for an argument that keeps references in data (a struct
holding a reference), each path it keeps is checked so, as a read
(D-0290). A clash faults there, `diag.aliasing-conflict`, located at the
call, whether or not the body would make the access: the callee's
summary decides, not the path its body takes on this run. A path whose
range is empty (`s[k .. k]`) reaches nothing and meets nothing here; the
two arguments of `swap` and `swap_places`, of one type, are one place or
disjoint, and are not checked against each other (`[Swap-Places]`). A conflict
the run finds otherwise (through a reference kept in data, tier D, or
through a `fn` value) is found where its rule says, at the access.

**Element accesses.** A read or borrow of a `Vec`'s element `v[k]`, and
a write to it (`v[k] = e`, `v[k].f = e`), is an access to `v` at element
`k`, exclusive for a write; so is one to a part of the element, a field or
an element of an array it is or holds (`v[k][0] = e`, `v[k].arr[i] = e`,
`&v[j][0]`, `&v[j].arr[0 .. 2]`, D-0355, review 6), whatever `k` or `j`: refuted, `diag.aliasing-conflict`, when a
live frame-held reference not used to reach it holds a fact `T` on `v`
that certainly overlaps it in a mode not `permitted`; decided by the run
at the access when they may overlap (D-0284). A `Vec` reached through a
reference (`v[k]` with `v` one, `(*r)[k]`, `r.f[k]`) is its referent `*r`
(and its fields), so the access is to `*r` at element `k` (CHG-0380).
Every element of a `Vec` of a zero-sized type is one place, the object
anchored at its buffer (`spec/04` `overlap`, D-0217): two of its elements
certainly overlap, whatever `k`; where the element type is a type
parameter, they may. The hidden reference of
`[Compound-Assign]` (`{ auto t = &mut p; *t = *t op e; }`, a target with
a call) is live while `e` is evaluated; which element it holds is a value,
so an access in `e` that meets its container is decided by the run.

**Evaluation order.** In an assignment whose place is reached through a
container's element (`v[0].x = e`, `*Vec::index_exclusive(&mut v, 0) =
e`), the place is found before `e` is evaluated (D-0007). When `e`
contains, anywhere (a field of a literal, a branch, a block's statement),
an exclusive borrow whose facts reach that container, the place may be
moved before it is written: refuted, `diag.stale-binding`. Likewise the
arguments of a call are evaluated left to right, and a reference argument
(one that is or may hold a reference; a value of a type that holds none
reaches nothing) is formed before the later ones (D-0007). When a later
argument, as it is evaluated, takes exclusively a place that overlaps
what an earlier reference argument's facts reach, assigns into the root
of those facts, or passes that root by value, what the earlier one
reaches may be moved before the call: decided by the run,
`diag.stale-binding` at the use (D-0284). The formatting intrinsics
(`printf`, `sprintf`, `eprintf`, `String::appendf`, `File::printf`,
`TcpStream::printf`) use a reference argument (a `&String`, a view, a
reference to a number) at the call, after every argument is evaluated,
as a function's body reading its parameter does (CHG-0504). A later argument that is itself
a borrow (`&mut (*v)[j]`, `&mut q.b`) is formed in place and moves
nothing: only what its operand evaluates first (an index, a call inside
it) counts, and the borrow itself meets the earlier argument at the call,
under the call-site rule above (CHG-0382). An exclusive range argument
(`&mut v[a .. b]`) whose source later arguments only read, copying a value
as they are evaluated (`f(&mut v[0 .. 2], v[1])`), is checked as it is
formed and holds its range from the call on, as `Vec::push(&mut v, v[0])`
holds `v` (D-0242; D-0355, review 7): accepted in every form. (D-0355,
review 8) So is a later argument, for a parameter whose type holds no
reference and owns nothing, that reads the source through calls and
shared borrows of its own (`widen<u64>(v[1])`, `neg(v[1])`,
`narrow<i64>(Vec::len(&v))`, `v[next(&mut i)]`, `(&v[1 .. 2])[0]`): it is
a plain value whose borrows have all ended when it is evaluated, before
the range is held. A later argument that writes the source (`&mut v`,
`Vec::pop(&mut v)`) or whose value is a reference, view or range of it
meets the range as before: refused when certain, a run-time fault in
every form otherwise; an exclusive range argument beside any other
argument naming its source is held through the call in every form. When a later argument assigns a frame-held reference that an
earlier argument read, the earlier argument's copy keeps the old facts
under no name: decided by the run.

**Decided programs.** A program none of whose conflicts this rule or
`rule.control.flow-analysis` leaves to the run is *decided*: every access
it makes through a reference has been shown not to conflict, or is a
check of a value (a bound, a resource's state) that needs no record of
other references. No reference of a decided program can be found by the
run in conflict, so an implementation may execute it keeping no record
of references (paths), with the same outcome (D-0284). A program is not
decided when one of its functions has a conflict left to the run (a may-
overlap, a fact `?`, a binding of unknown origin, a point check at a call),
when a type it uses keeps a `fn` value, a thread's handle or a lock's
guard in data (tier D, D-0281; one a frame holds is its facts, D-0288,
D-0289; an aggregate of references is checked where it is, D-0290), or
when it forms a reference
to a reclaimed object in its own code (`[Reclaim]`: the run checks it
against the record of raw storage). A `fn` value kept in data keeps
references only when a closure the program makes of its signature does
(D-0291: a named function captures nothing). The body of
`std::slice_parts` is decided by `[Slice-Parts]`: it pushes reborrows of
its slice into its result, which that rule makes disjoint, so none of its
point checks can fault, and none is made (D-0291).

**The cost contract** (D-0281 §14, D-0290). What a reference costs at run
time is promised as properties, not instruction counts; an
implementation may do better, not worse. A reference of a decided
program (tier S), held by a frame or kept in a holder of the frame:

| operation | promise |
|---|---|
| form, copy, pass, return, end | no run-time state; no allocation; no call into a runtime |
| an access through it | the access itself, and a bounds check where an index is involved |
| a call given two or more reference arguments into one root | at most one point check per pair of arguments whose overlap depends on values, O(1) each (D-0283) |
| a fault it can cause | decided before the run, or by a point check; its position from a static table |

A reference the run checks (tier D: kept in data the static pass does not
follow, lent where no binding holds the handle, in a function that leaves a
conflict to the run) has the record of references `spec/08` describes. In
such a program a reference formed in a function the static pass decided is
*light* (D-0292): formed with a check against the owner's recorded
references, which costs nothing when there are none, and recorded
nowhere — no access through it, and not its end, touches the record;
it is recorded where it is stored into data (a holder, made with the
place it refers to), and where it arrives in a function that leaves a
conflict to the run. An element reference formed in such a function is
light too when the element's object persists (one holding references or
a `fn` value, or one already established; D-0295), and recorded for a
plain element whose cells have no object; a slice, a view, a lock's guard
and what a thread is lent are recorded in every function. What the
record costs is promised as orders (D-0295): forming a recorded reference
into an owner is amortised O(1) and may allocate; copying an aggregate
that keeps k references is O(k), and so is moving one (its k slots are
re-keyed: a stored reference is 8 bytes, `[Repr-Ref]`, with no room for
metadata beside it); reading through a stored reference is one validity
compare and a scan of the owner's exclusive holders; writing to an owner
that has h holders, and destroying or moving it, is O(h); ending a holder
is O(1); and an element of raw storage reached with no base (`std`'s
raw-pointer code, an element borrow) is found by an address-keyed
lookup, one per heap (D-0202). Granularity is per element (D-0281 §16).
The conformance cases headed `decided: yes` (*cost cases*) are programs
whose compiled form must keep no record of references.

What a value of a decided program costs at its end (D-0315), for a value
the analysis follows; one it does not follow keeps a run-time object, and
`cobc --report-tracking` lists each frame, statement scope and object a
decided program's generated C still writes, by source line:

| value | promise |
|---|---|
| one whose destruction frees memory alone (no destructor of its own inside, no handle, guard, OS resource or `fn` value) | no run-time record: its end is the program's own code, where its scope ends or a jump leaves it, last bound first, under a moved flag where it may have been moved away |
| one whose type has a destructor of its own, or a `fn` value a function only calls | one entry in its function's table, registered while it is bound, which only a fault's unwind reads; its end as above |
| a statement's temporary of the first kind | none: its end is the statement's, in the program's own code |
| a frame, a statement scope | written only where a value it holds keeps a run-time object |

A call costs the stack check where D-0309 keeps it and, where something the
call runs may fault without a location of its own, one store of the
executing statement's location; nothing else of the call's own.

**Scoped lending.** What a spawn lends — its borrowed arguments, the
references it passes, what its closure captured — is held as `deriv`
facts by the handle a binding of the lending frame takes from it
(`auto h = spawn(…)`, `h = spawn(…)`) until `join(h)`, `drop(h)` or the
binding's end, and no thread outlives the frame that holds its handle
(`spec/19` `[Handle-Destructor]`): the lender's accesses meet the lend
before the run, as any other holder's (D-0289). The run checks it, and
the program is not decided, when a spawn that lends has no such binding
(its handle passed, stored or discarded), when a handle or a guard
holding facts is moved anywhere but `join` or `drop` (returned, passed,
captured), when a spawned thread runs a `fn` value whose captures are
not known before the run (any but a named function or a thread-run
parameter, below), and when a spawned closure captures a guard
or a thread is given one as an argument (a lock's path stays its
locking thread's, D-0240), and when a thread is lent, as an argument or
a closure's capture, a shared reference through which an exclusive one
is reached (`ref<ref<T, exclusive>, shared>`, a shared reference to a
struct keeping one): `[Thread-Lend]` lends only the exclusive paths in an
argument's own value, so that path stays the lender's, and the thread's
access through it faults while the lender runs (`spec/19`).

A `Vec` of handles a binding of the lending frame holds is such a
binding for every spawn pushed onto it (`Vec::push(&mut hs, spawn(…))`)
and every handle holding facts pushed there: it holds the union of
their facts until its end, since destroying it waits for every thread
it still holds. A handle taken out of it by a consuming `foreach`, by
`Vec::pop`, `Vec::remove` or `Vec::swap_remove` whose result is bound
(through `Option::unwrap` or a pattern) holds what the `Vec` holds; the
run checks, and the program is not decided, when the `Vec` is moved
anywhere but such a binding or reached by an exclusive reference other
than those operations' and `push`'s, `len`'s, `is_empty`'s, `clear`'s,
`truncate`'s and `reserve`'s (CHG-0384). A holder whose end waits or
releases — a handle, a guard, a `Vec` of handles — holds its facts to
the end of its scope, not to its last use: an access that may meet
them on some paths is the run's.

**Thread-run `fn` parameters** (D-0355). A `fn` parameter of a function
is *thread-run* when the function gives it to `spawn` (as the function the
thread runs, as an argument, or captured by a closure literal given to it)
or gives it by name to a thread-run parameter of a function it calls; the
marks are the least fixed point over the program. A spawn that runs a
thread-run parameter, not hidden by a binding of the same name, lends what
a named function's would, unless the body writes the parameter anywhere:
assigns it (in any branch, loop or arm), borrows it `mut` (a binding, a
callee taking `ref<fn…, exclusive>`, `swap`, `replace`), drops it, or
writes it inside a closure that captures it. Such a parameter holds,
there, a value no caller gave, so the body treats it as any other `fn`
value (its spawn, or giving it to a thread-run parameter, is the run's). Each call that gives a thread-run parameter its
argument checks the argument instead: a named function, a thread-run
parameter of the caller, or a closure literal written there none of whose
captures is an exclusive reference or slice, a value that may hold one, or
a `fn` value other than such a parameter, and that, without `move`, writes
none of its captures. Any other argument leaves the caller's conflicts to
the run, and so does a use of such a function as a value (its calls are not
known before the run). A handle a call takes at once (`join(spawn(…))`,
`try_join(spawn(…))`) is held by the frame for that call. A range of a view
lent to a thread (`spawn(f, &text[a .. b])`, `text` a `StringView`
parameter or binding) holds the facts the view inherited, as `text` itself
would; `None` given to a thread lends nothing.

Parts of a `std::slice_parts` result taken out of the `Vec` binding it
initialises by `Vec::pop`, `Vec::remove` or `Vec::swap_remove` at two
different places are disjoint (`[Slice-Parts]`): each part's facts end in a
step naming the place it was taken at, and steps naming different places do
not overlap; parts taken at one place (in a loop) may. The binding gives
such parts only while it is used by nothing but those calls.

**Facts that reach through what is kept** (D-0346 §7). The facts above
are followed wherever a reference can be kept, not only in bindings:

- An access whose place goes through a reference or slice kept in an
  aggregate (`*s.v`, `a[0][i]`, `s.r.f`) meets what that kept value's facts
  reach, as a call's argument does; through an element of an aggregate of
  references each such fact is `?` (the run's). An access through `*r`
  meets the holders rooted at `*e` of every copy `e` of `r` (B09, B10).
- A call's result takes, besides its elided argument's facts: the
  closure's facts when it calls a closure binding or a value that is no
  path (a literal, a call's result, a block); a closure argument's facts,
  as `?`, when the parameter's result may hold a reference; a `std`
  `clone`'s argument's facts, as `?`, when a user `clone` reached by it may
  give a view; the facts of the argument of a call through a reference to
  storage that holds references, as `?` (A02, A11, B01, F10). A `let` that
  copies a `fn` value takes its facts and its bookkeeping (A16).
- A guard holds, shared, the facts of its mutex (`lock(&m)`) or of the
  reference arguments of the function that made it (F09). Ending a guard
  (`drop`, the block's end, a move of it, `&mut g`) meets every binding that
  may hold a reference through it, following references transitively: a
  live certain holder is refused, an uncertain one is the run's, an
  unjoined thread handle is live (F03, F04, F07, I03).
- A `break` or `continue` leaves the scopes it crosses: an inner binding's
  state, under a shadowed name or not, does not reach the outer binding
  (F02, K01). `&mut i` of a loop variable in the body defeats the step's
  overflow proof (C01).
- `Vec::len` and `Vec::is_empty` measure only when their argument is
  `&d.f` itself (M02); `&v[0].f` reads a reference out of the data only when
  the field may hold references (M04); a call that passes a holder on whole
  makes its views stale when the callee's summary writes a viewed field
  (B14); a holder whose end reads (`rule.temporal.drop-reads`) reads its
  views at its end, so *Replaced before read* does not apply to it (M01).
- A borrow of a binder whose `match` scrutinee is a call's value holding no
  reference is a borrow of a temporary, which a function result may not
  hold (A17); `q?` keeps `q` for the `from` check when its error type may
  hold a reference (B17).
- There is no depth cut-off: the facts reached through references are
  followed with a visited set, and a type-depth cut-off answers "may hold"
  (J01–J04).

**Moving out through a reference.** `*r`, for a reference binding `r`,
used where its value is moved (a resource, an `Atomic`, a `Vec`, a
`String`: an argument, an initializer, an assigned value, a function's
result) is refuted, `diag.move-while-aliased`, at the `*r`: `r` still
refers to the place.

**Depends on:** rule.control.flow-analysis, D-0011, D-0018, D-0049,
D-0088, D-0111, D-0135, D-0281, D-0283, D-0284
**Affects:** rule.alias.borrow, rule.fn.call,
rule.agg.index, rule.resauth.transfer

## Change Log

- 1.59.0 — `CHG-0504`: §6 evaluation order: the formatting intrinsics use a reference argument at the call, after every argument is evaluated, as a function's body reading its parameter does; a later argument that ended what it may refer to is a fault at the run in every form.
- 1.58.0 — `CHG-0504` (D-0356): §6 `rule.control.flow-analysis`, the loans analysis: a second judge of references that a body must also satisfy to be decided; a conflict it finds certain is rejected (`[Certain-Fault-Refused]`), any other leaves the body to the run. It accepts nothing the facts reject.
- 1.57.0 — `CHG-0502` (D-0355): `[Ref-Binding-Last-Use]`: a quiet holder ends before a `return e;` that does not name it, as before a tail. §6: an overwrite of a local last given, on every path, an owning variant of a non-quiet enum is refused; the thread and `fn`-value facts (a literal `None` lent to `spawn`, ranges of a view parameter, a `fn` parameter a thread runs, parts of `slice_parts` taken at two places, a call through a `fn` value, `join(spawn(…))`); a `Vec<guard<T>>` is a holder whose guards hold their mutexes' borrows. `[Ref-Binding-Last-Use]`: an outer binding last mentioned in `return { … };` or in a plain block that is a tail ends there. `[Ref-Reassign-Releases]`, second form: a reference binding (or a field that alone may hold a reference) lets its old copy go before a whole reassignment whose right side does not read it, in a loop too. §6: a guard local given exclusively to a call (`replace`, `swap`, a function storing a guard through a `ref<guard<T>, exclusive>`) holds, each unsure, what it held and what the other arguments give; `replace(&mut g, v)`'s result holds what `g` held and what `v` holds; a guard moved into a `Vec` of guards moves. `[Ref-Reassign-Releases]`: aggregate types, the per-field form (a field whose referent type no other field can refer to), a loop's wrap-around, bindings released together; a read out of the other binding, a call's or a branch's copy does not defer. `[Block-Exit]`: a binding whose value was moved ends nothing of it, and the parts of a destructuring end in `spec/11`'s order whatever the type. §6: a view of a statement's temporary lent to a thread is refused where the frame holds the handle, else the run's; the inherited facts gain a shared range of a shared slice and `&mut p[lo .. hi]` stored back into the exclusive slice place `p` (cursors); frame-held aggregates: references given at their depth, shared slots, variant constructors, and destructors of parts. `[Ref-Binding-Last-Use]`: a binding does not wait for another that cannot take a path of its (its own declaration, a binding only read or measured in the statement, a shared view or plain value declared out of its referent), such copies are restated at what it refers to when it ends, a binding declared as a borrow or range of a struct's place ends at its last use, and an assignment through a binding uses it after its right side. `[Ref-Reassign-Releases]`: facts other bindings root at `*x` are restated at `x`'s old referent before `x` is re-pointed; a field's slot is emptied at the run though a second field has its type. §6: a call through a `fn` value whose result is not kept; a cursor's take. Fifth review: `[Ref-Binding-Last-Use]`: a reference ends on a path that leaves (`return`, `break`, `continue`) and per `match` arm; a closure bound in an inner block holds its captures to that block's end; a `Vec` of shared references or views ends at its last mention; the owner read in the statement that last mentions its exclusive slice conflicts; an exclusive slice used whole conflicts with a live range of it; a range given to a call, a view field read through a reference and a probe argument keep nothing of the binding they were reached through. Sixth review: a part of a `Vec` element is an access to the element, and a borrow at a computed index holds one element; a closure capturing an exclusive slice uses all of it; leaving paths at any depth, `break`/`continue` ending the loop's own references; an owner assigned from a view of itself; a field reborrowed alone through an exclusive parameter; a closure in a loop's body ends with the round. Seventh and eighth reviews: a borrow of a plain-data binder of a `match` by value refers to the binder; a closure that stores its reference argument in a capture is the run's; a closure over a place holding an exclusive slice or reference uses it whole; a reference to a local does not leave its block through a reborrow; a view copied through a reference or a `foreach` binder refers where the view refers, a literal's view to nothing that ends; an element assigned a copy of a view of itself; an exclusive range argument is active at the call when later arguments only read its source; arguments carved from one exclusive slice binding meet the call-site rule; `[Swap-Places]` for the elements of an exclusive slice.
- 1.56.0 — `CHG-0492` (D-0346): §6's facts reach through references kept in aggregates, closures called or passed, `clone`s, calls through references to storage holding references and guards; `break`/`continue` leave the scopes they cross; no depth cut-offs; *Replaced before read* in statement order, for sure views too, not for a holder whose end reads; views held for sure in a callee's summary, a parameter passed on read through its callee, slots of a holder of references, an element cleared by a later argument, what a reference parameter refers to held as a local holder is, a stale view validated where it is handed over, `[Block-Exit]` putting off once an object a frame's earlier object still refers to, and what the run is told of a holder's own views (A02, A11, A16, A17, A19, B01, B05, B09, B10, B14, B16, B17, C01, F02–F04, F07, F09, F10, I03, J01–J04, K01, M01, M02, M04). Restrictive; views a holder holds when it is lent whole are judged by the callee's body (*Views held at a call*: a view read there after a write is refused, a field only named is the run's); the referent of an exclusive reference parameter is read again only where a field that may hold views is named, and *Replaced before read* holds for it (D-0346 §14).
- 1.55.0 — `CHG-0491` (D-0345): §6, views of a referent's own fields: a callee that stores them has a summary its callers take; the viewed fields it may write after storing them make the views its caller holds stale, a later read before they are replaced refused on that path (392); views replaced before any read, or only measured, accepted.
- 1.54.0 — `CHG-0484` (D-0341): `[Ref-Reassign-Releases]`: a `ref` binding's loan ends at its last read before a whole reassignment (418).
- 1.53.0 — `CHG-0481` (D-0338): `[Ref-Binding-Last-Use]`: a reference mentioned only in an integer or `bool` `match` scrutinee ends once it is read (114); two ranges meeting at one literal or one stable local never overlap (311).
- 1.52.0 — `CHG-0480` (D-0337): `[Ref-Binding-Last-Use]`: the ends of an `else if` chain's conditions (268), of a binding last mentioned in one branch of a nested `if` (292) and of a reference holder after its block's last statement (265), in the checker and the run alike; the `¬clash` row refuses a `&mut` lent to `spawn` on each round of a loop while earlier handles are kept (313); `foreach` over `split` finds parts one at a time only for a literal separator (280).
- 1.51.0 — `CHG-0479` (D-0336): `[Ref-Binding-Last-Use]`: a reference whose last use is an `if`'s condition ends at the condition, and one whose last use is an assignment's value (of a plain-data place) ends once the value is made, in the checker and the run alike (114); a `match` arm's reference binder ends after its last use in the arm (052); a binder's view of a scrutinee temporary is free in its arm and not past the `match` or `if` (136).
- 1.50.0 — `CHG-0476` (D-0333): §6 `rule.control.frame-references`, frame-held aggregates: a callee given an argument exclusively is judged by the parts of what it refers to where its part-store summary says it may store into one, and a reference into a part of what an argument's referent keeps is judged by its parts (bug 014).
- 1.49.0 — `CHG-0475` (D-0332): §6 `rule.control.frame-references`: a closure literal holds what its captures reach; what an argument gives a holder includes references the callee can form into parts of its referent; a closure-literal argument at the call-site rule; two rows for an assigned `Option`/`Result` of a reference. `rule.control.foreach`: `[Foreach-Range-Inclusive]` (`lo ..= hi`).
- 1.48.0 — `CHG-0474` (D-0331): `rule.control.foreach`. A `HashMap`'s entries are a key and a value side by side, so `key` and `at_m` over a map are the two fields of one entry; `[Foreach-Borrowed-Entry]` (new) says how a loop over `&mut` of a map takes both from one exclusive borrow of the entry. §6's row for a hidden `foreach` binding names the entries' keys and values. No program's meaning changes.
- 1.47.0 — `CHG-0463` (D-0327): `[Block-Exit]` destroys an owned object under obligation only when it was written; one never written (`τ x;` before its first assignment) ends by `[Object-End]` with its obligation discharged and no destructor run. The rule's text had the obligation alone decide, which ran the destructor on an object with no value; every unwind that ends a frame "as `[Block-Exit]`" (a `return`, a fault, a contained fault) follows. Corrective.
- 1.46.0 — `CHG-0439` (D-0319): §6's rows for a call's result read its `from` clause (they took the first reference argument), a call through a `fn` value or a closure holds its reference arguments' and the closure's facts, a block expression giving its own binding holds what that binding's initializer does, or what the run decides when the block writes the binding, and a store of a value that may hold references in its cells (`Vec<ref<…>>`) follows what it held and is compared with the blocks it reaches. Restrictive where these were taken for static data. `[Ref-Binding-Last-Use]`: bindings ending after one statement are judged again until none more ends, so one that waited only for another ending there ends with it (permissive).
- 1.45.0 — `CHG-0435` (D-0317): §6's discharge table gains the requirement row, over *foldable* requirements. Additive.
- 1.44.0 — `CHG-0419` (D-0315): §6 "The cost contract": what a decided program's value costs at its end where the analysis follows it (no record where its destruction frees memory alone; one table entry, read only by a fault's unwind, where it runs a destructor of its own); frames and statement scopes only where a value keeps a run-time object, each listed by `--report-tracking`; a call's location stored only where what it runs may read it.
- 1.43.2 — `CHG-0412`: a `foreach`'s hidden holder is live after the statement that makes it (the refutation of a view of a temporary, D-0135, said for the loop).
- 1.43.1 — `CHG-0408` (D-0308): §6's table names the view form, whose functions are `std`'s unexported `String::part` and `StringView::part`.
- 1.43.0 — `CHG-0397` (D-0300): "Handing over" applies when a reference binding is assigned, not only when it ends (a copy made before the assignment held a fact about nothing, and a later access to what the copy reached was decided); the loop's iteration reaches the least fixed point however many rounds it takes (`conf.ref-copy-chain-longer-than-loop-rounds`); no program the text accepted is rejected, and two programs the implementations decided are now checked by the run as the text says.
- 1.42.0 — `CHG-0390` (D-0295): §6 "The cost contract": an element reference formed in a function the static pass decided is light when the element's object persists; the tier-D lines restated as this edition's promises (amortised O(1) formation that may allocate, O(k) copy and move, O(h) write to or end of an owner with h holders, an address-keyed lookup for raw storage), D-0281 §14's provisional marks withdrawn; granularity per element.
- 1.41.0 — `CHG-0387` (D-0292): §6 "The cost contract": in a program the run checks, a reference formed in a function the static pass decided is light (no record; recorded where it is stored into data or arrives in a function that leaves a conflict to the run); element references, slices, views, guards and lends stay recorded.
- 1.40.0 — `CHG-0386` (D-0291): §6 the spawn rows: a slice binding is lent as a reference, in its own mode whatever the parameter takes (D-0247's "forms no fact" withdrawn for `spawn`); a spawn wrapped in the value a binding takes (`Some(spawn(…))`, a branch); "Handing over" after "Forgetting"; inherited facts of `e?`, of a consuming `foreach`'s drain, of a by-value parameter (`*v`); "Slices and copies"; liveness through a holder for element accesses; the call-site rule's reach bounded by the parameter's referent type; decided programs: a `fn` value in data, `std::slice_parts`' body.
- 1.39.0 — `CHG-0385` (D-0290): §6 "The cost contract" (D-0281 §14, the tier-D lines provisional; cost cases); §6 holders: a local that keeps references in data is a holder of the frame; "Frame-held aggregates"; inherited facts of calls whose result keeps references in data, of reads out of an aggregate (`**q` through a parameter), of literals and of a view's bytes; `r = e` where `r` held nothing; what is the run's (a holder moved out, a result holding more than the parameters reach, a store through a reference); decided programs no longer exclude every type that keeps references in data; an access through a reference read out of an aggregate; liveness while a binding reaches a holder; a struct argument's kept paths at a point check; scoped lending of an exclusive reference through a shared one.
- 1.38.0 — `CHG-0384` (D-0289): §6 scoped lending: a guard given to a thread as an argument is the run's; a `Vec` of handles the frame holds holds what its threads were lent, and a handle taken out of it holds that too; a holder whose end waits or releases holds its facts to its scope's end.
- 1.37.0 — `CHG-0383` (D-0289): §6 decided programs: scoped lending, a thread's handle and a lock's guard held by a frame are its facts; the spawn rows (a bound spawn's handle holds its closure's facts and escapes nothing); the paragraph no longer lists closures (D-0288) or spawns.
- 1.36.0 — `CHG-0382`: §6 `rule.control.frame-references`, evaluation order: only an argument that is or may hold a reference is formed early; a later argument acts on it only through an exclusive borrow of an overlapping place evaluated before the call, an assignment or a move of its root, and a later argument that is itself a borrow is not one.
- 1.35.0 — `CHG-0381` (D-0288): `[Ref-Binding-Last-Use]`: a `move` closure's capture ends at its last use; a binding assigned whole stops counting for what it got before; a binding whose facts still root another's waits for them to end. Two `deriv` rows: a `move` closure holds what its captures reach, as one without `move` also does; a `fn` value copied or returned holds what its source holds.
- 1.34.0 — `CHG-0380`: §6 `rule.control.frame-references`, element accesses: a `Vec` reached through a reference is its referent; every element of a `Vec` of a zero-sized type is one place.
- 1.33.0 — `CHG-0378` (D-0287): `rule.control.foreach-parts`, a consuming `foreach` over a text splitter's call walks the text and makes no `Vec`. `CHG-0379` (D-0287): §6 `rule.control.frame-references`: a block's end refutes a live outer reference to what the block declares; a call's result inherits static data from a static first reference argument; the hidden binding of `[Foreach-Parts]` inherits the text's facts.
- 1.32.0 — `CHG-0375` (D-0284): §6 `rule.control.frame-references`: element writes are element accesses; the hidden reference of `[Compound-Assign]` is live through its value; evaluation order covers the whole of an assigned value and a call's later arguments; decided programs, which may run with no record of references.
- 1.31.0 — `CHG-0374` (D-0283): §6 `rule.control.frame-references`, point checks at the call: a value-dependent overlap at a call is checked when the call is made, from the callee's access summary, not at the callee's first conflicting access.
- 1.30.0 — `CHG-0373` (D-0282): §6 `rule.control.frame-references`, the conflicts of frame-held references refuted before the run (inherited facts, liveness, access summaries, the call-site rule, element accesses, evaluation order, moving out through a reference, views of temporaries); `rule.control.flow-analysis`'s Scope names it.
- 1.29.0 — `CHG-0365` (D-0275): `[Ref-Binding-Last-Use]`: a reference, slice or `StringView` to reference-free storage defers another binding's end only through a statement that may rebind it; the prose after the rule.
- 1.28.0 — `CHG-0300` (D-0247): the spawn row's tracked binding is a `ref`, not a slice; `CHG-0295` (D-0243): the closure row marks a captured reference binding escaped, and a row for a closure anywhere else; `CHG-0296` (D-0244): the consumption row forgets the consumed binding's own facts, and "Forgetting" says so; `CHG-0297` (D-0245): "A closure call" after the discharge table.
- 1.27.0 — `CHG-0285` (D-0236): §6 "Forgetting": a fact cleared because its holder ends, is reassigned or moved marks its root `escaped`; the `escaped` definition and five rows; §1's prose after `[Ref-Binding-Last-Use]`.
- 1.26.1 — `CHG-0279` (D-0233): `[Block-Exit]` ends the frame's objects last bound first, by when each one's holder was formed, as D-0008 says and both implementations do (an object moved into a later binding ends with that binding).
- 1.26.0 — `CHG-0260` (D-0221): `[Ref-Binding-Last-Use]` states the
  deferred end both implementations apply: a binding waits until no
  binding sharing a statement with it is mentioned, and is then ended
  unless the flow facts root another binding's reference in it (D-0219
  finding 8). §6: a borrow of a `Vec` element is a borrow of the
  container (finding 10). Clarification: what both implementations do.
- 1.25.0 — `CHG-0258` (D-0219): `[Block-Exit]` spares its result's
  references from the ends it makes; `[Ref-Binding-Last-Use]`: a reference
  lent to a thread is borrowed through; the flow table's row for a binding
  ended at its last use. Clarification: what both implementations do.
- 1.24.0 — `CHG-0251` (D-0213): a reference binding passed whole to
  `spawn` is a borrow of its referent, held by the handle until `join`:
  lending it twice, or writing through it before the join, is refuted
  where both are visible.
- 1.23.0 — `CHG-0244` (D-0206): `rule.control.flow-analysis` says that
  it alone fixes the accepted set, that a further analysis may only
  discharge checks, and where diagnostic precedence is stated. No rule
  changed.
- 1.22.0 — `CHG-0203` (D-0175): a `while (true)` no `break` leaves has no normal
  completion. Additive.
- 1.21.1 — `CHG-0158` (D-0134): `HashSet::key_at` (was `HashSet::at`).
- 1.21.0 — `CHG-0156` (D-0133): `[Ref-Binding-Last-Use]` covers every local
  that holds a reference and no resource or `fn` value.
- 1.20.0 — `CHG-0154` (D-0131): §3: a `for` header's declaration
  governs the body, which may not redeclare it.
- 1.19.0 — `CHG-0138` (D-0115): `[If-Pattern]` and `[While-Pattern]`: a
  condition `pattern = e` as the `match` it stands for.
- 1.18.0 — `CHG-0131` (D-0111): `[Ref-Binding-Last-Use]`: a local
  reference, slice or `StringView` binding ends after its last use.
- 1.17.0 — `CHG-0112` (D-0097): `rule.control.foreach-range`:
  `foreach (x in lo .. hi)` and `foreach (k, x in lo .. hi)` over the
  integers from `lo` up to, not including, `hi`.
- 1.16.0 — `CHG-0110` (D-0095): `¬live-resource-at` for a write to a
  part of an object — a field, a literal-index array element, a place
  reached through a valid reference — is refuted statically on the
  same terms as a whole-object write; previously only whole-object
  writes were, and a part was left to the run.
- 1.15.0 — `CHG-0103` (D-0088): a call's result that holds a reference
  (`Option<ref<V>>`) borrows from the first reference argument.
- 1.14.0 — `CHG-0102` (D-0087): a use of a binding that may have been
  moved or dropped (`valid(x) = ?`) is rejected, as a read that may be
  uninitialized is.
- 1.13.0 — `CHG-0100`: a binding holding a closure without `move`
  holds `deriv` facts for its captures.
- 1.12.0 — `CHG-0092`: "literal-bound" defined for the value-range
  row: a write, borrow or closure capture on any path ends it.
- 1.11.0 — `CHG-0083` (D-0071): `deriv` through referent roots `*q`,
  match-by-reference binders, and spawn handles until `join`.
- 1.10.0 — `CHG-0080` (D-0070): `deriv`'s paths take a slice's range.
- 1.9.0 — `CHG-0057` (D-0049): `¬live-resource-at` is refuted
  statically only for a type every value of which owns something; a
  `match (x)` consumes `x` only in an arm that moves a resource
  payload out.

- 1.8.0 — `CHG-0055` (D-0047): `foreach` over a slice.

- 1.7.0 — `CHG-0052` (D-0044): `rule.control.foreach` takes a third
  name over a map, the entry's position.

- 1.6.0 — `CHG-0050` (D-0042): `rule.control.foreach`
  (`[Foreach-Borrowed]`, `[Foreach-Consumed]`, `[Foreach-Not-Iterable]`).

- 1.5.0 — `CHG-0044` (D-0035): `rule.control.for` (`[For]`,
  `[For-Continue]`).

- 1.4.0 — `CHG-0042` (D-0033): a whole-object write `x = e` also sets
  `valid(x) := T`, since it re-establishes a binding whose value was
  moved away or ended.

- 1.3.1 — Non-normative (`CHG-0016` §"Hygiene"): §6 gains a paragraph
  confirming `escaped(x)`'s call-boundary conservatism is an intended
  usability trade, not a gap; no rule semantics changed.
- 1.3.0 — `CHG-0010`: the consuming-use transfer row now lists every
  construct that transfers, relocates, or destroys a whole resource
  binding — `match (x)`, `Name{f} = x`, `*p = x`, payload initializers
  were missing, so `valid(x)` stayed `T` and a later use would have
  been "proven" valid with its runtime check elided
  (`conf.match-resource-payload-transfers`); a discharge row for
  `¬live-resource-at` added (`[Write]` cites this analysis for it, and
  `conf.overwrite-live-resource-rejected` is stated static).
- 1.2.1 — Non-normative (consistency pass, `CHG-0009` §"Hygiene"): one
  `let` mention in §6's discharge table re-worded.
- 1.2.0 — `CHG-0003`: `[If-*]`/`[While-*]`/`[Break]`/`[Continue]`
  restated with mandatory parentheses around the condition
  (`if (c) b`, `while (c) b`), matching `spec/22` 2.2.0. No rule
  semantics changed.
- 1.1.0 — `CHG-0001`: the flow-analysis transfer-function table and one
  illustrative fragment re-spelled to `spec/22` 2.0.0 syntax; no rule
  semantics changed.
- 1.0.0 — Rewritten per D-0018/D-0019 (`spec/AUDIT-2.md` B-03, B-04,
  B-06, B-09, B-10, B-13): `[Block-Exit]` ends owned objects (no
  separate stale pass); `[Stmt-Exit]` puts results in result form,
  invalidates unheld references, destroys unstored temporaries;
  `rule.control.unwind` shared by return/break/continue/fault;
  `while` as a primitive with the body frame exited per iteration;
  `[If-No-Else]`; `rule.control.flow-analysis` given facts, lattice,
  transfer functions, discharge table, and outcome policy. All
  entities `ACCEPTED`.
- 0.5.0 and earlier — superseded.
