# CobaltC Control Flow

Status: normative artifact
Version: 1.62.0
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
                                                                        -- rule.value-object.object-end;
                                                                        -- not while a thread not yet joined
                                                                        -- was lent o_i (spec/19 [Lent-End])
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
        or `c = move […]…` (it holds a copy of x, and c the loans x held: §6's closure row,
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
        after s_j, no binding y ≠ x holds a loan made through x, of x.π or of *x.π for any π
        (rule.control.flow-analysis; D-0356, decision 117), but for the shared copies named below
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
        -- last mentioned in s_j, end together); one through which another binding
        -- still holds a loan after that waits, and ends after the first later
        -- statement after which none does (D-0288), or at its block's exit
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
        the block (`break`, `continue`, `return`, `?`); no closure captures x; after s_k no other binding
        holds a loan made through x
        ────────────────────────────────────────────
        after s_k: x holds no loan (the one it held ends; x stays bound, and s_l gives it a new one)
        -- assigning a reference whole is no use of the loan it held: x's last use before s_l is s_k, the
        -- last statement that reads it. The run (`--all-checks` and the default build) ends the loan there
        -- too.

        x a local binding of type ref<τ, m> or slice<τ, m>, or of a plain type holding exclusive
        references or slices (an `Option`, a `Result`, an array, a struct with no destructor and no
        `fn` value), or x.f₁…fₙ a field of a local struct binding x that is, at each step, the only
        field of its struct that may hold a reference and is itself such a type; or x.f a field of
        type ref<τ, m> beside others that may hold references, none of which can refer to a τ or a
        slice of τ, through any number of references (then only the loans that field holds end); s_j a statement of a block; s_l (l ≥ j) the first statement
        from s_j on mentioning x, and s_l is `x = e` (or `x.f₁…fₙ = e`) with e not mentioning x; or,
        s_j's block the body of a loop, x last mentioned in s_{j-1}, first in the body by s_l, the
        loop's condition and step not mentioning x and nothing after the loop reading it (x's next
        mention is s_l on the next round); none of s_j … s_l may leave the block; no closure captures
        x; no other binding holds a loan made through x, other than bindings whose loans end at s_j too
        ────────────────────────────────────────────
        before s_j: x, or its field, holds no loan (the one the old value held ends before s_j runs, so
        before e is evaluated)
        -- the last read may be on a loop's previous round or before the block: `r = h[i];` first in a
        -- loop's body, a branch, a `match` arm or a nested block lets the old copy go before `h[i]` is
        -- copied again, so a copy of the same element on the next round is no second copy while the
        -- first lives (spec/08 `[Excl-Copy-Twice]`). The run empties the slot (token 0) at the same
        -- point (D-0355 (review R2-4)), each slot of an aggregate (D-0355 (review 3)). A field
        -- x.f of type ref<τ, m> or slice<τ, m> beside another that can refer to a τ (`Ctx { cur, log }`
        -- of one referent type) has its slot emptied by the run at the same point, while the
        -- loans analysis keeps what x holds (D-0355, review 4); a conflict of s_j with it is not
        -- certain, so it is the run's, not refused because x's element is read later: the read
        -- after s_l goes through the new value (`c.cur = &mut a; c.cur[k] = 1;` beside a second
        -- slice field `c.other`, D-0355, review 5). `q = h[1];
        -- *q += 1; q = h[2]; *q += 1; r = h[2];` in a loop's body lets `q` go before `r = h[2]`;
        -- `r = h[0]; q = r;` each round lets both go together.
        -- When x is given a new referent while another binding holds a loan made through it
        -- (`a = &mut *r; r = &mut y;`), that loan is of the old value and is never carried to the
        -- new one: `a` holds the loans `r` held then, so it still borrows `r`'s old referent
        -- (D-0355, review 4, O3).

The end is deferred, never early: a binding `x` that shares a
statement with another binding that may hold a reference — a struct
built from it, an `Option` made of it, a second reference formed
beside it — waits until that other binding is no longer mentioned,
because the other binding may hold a loan made through `x`. A reference, slice or
`StringView` that reaches only reference-free storage (`ref<Vec<i32>,
exclusive>`, `slice<u8, shared>`) can come to hold it only by being
rebound, so it waits for `x` only through a statement that may rebind it
(D-0275). A binding given a value read out of a place of the other
binding, and naming it nowhere else in that statement (`ref r = h[0];`,
`ref o = c.r;`, `r = h[i].f;`), does not wait for it: a read gives the
other binding nothing of `x`'s, and the loan the copy holds of the place
is `x`'s own, which ends with `x` (D-0355, review 3). So does a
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
&a;`): `x` is made last there, so nothing there takes a loan through it; for a
binding the statement only reads (`*t += jobs[i].weight;`,
`show(jobs[i].name, *t);`: its places read as values, shared borrows of
places holding no lock or handle, a vector measured (`Vec::len(&jobs)`), the binding copied when it is not a
reference, a slice or a `fn` value; never written, borrowed or sliced
`mut`, called, or named by a closure); or for a binding declared there
as a shared view, a shared reference or slice, or a value holding no
reference, read out of `x`'s referent (`StringView nm = s.name;`, `k =
(*r).key;`), which refers where that value does, not through `x`
(D-0355, review 4). `x` ends while such a copy still holds a shared loan
made through it: the copy holds the loans `x` held as well (`nm` that of
`v[i]`, which `s` referred to; §6, *Holding*), so a read of `v` stays
allowed and a write of it stays refused. A write into
a part of a binding, or through it (`*t += …`, `s.n = …`), is a use of
that binding after the right-hand side is evaluated. These
rules say, from the text alone, where `x`'s end may stand. Whether the
other binding does hold a loan made through `x` there is the loans
analysis's to say (§6): it knows each borrow made through `x` and what
holds its loan, and `x` ends at the first such place where no other
binding holds one. The run ends `x` at the same place. So

    auto r1 = &mut y;
    Hold h1 = Hold { .r = r1 };
    *h1.r = *h1.r + 1;
    printf("%v\n", y);

ends `r1`, last mentioned in the second statement, after the third: it
shares the second with `h1`, a struct holding a reference, which is
mentioned in the third. `h1` ends after the third as well, and the
program runs; the loan `h1` copied from `r1` is ended before `y` is read.
(D-0219 finding 8: the text before D-0221 ended `x` at `s_k` or at its
block's exit; the implementations always deferred as above. Before
D-0275 the example was `*r1 = *r1 + 1` in the third statement, with `h1`
waiting for `r1`; a reference to an `i32` no longer holds anything past
its last mention.)
The end takes away what `x` held, and nothing else. A copy of `x`'s value
kept elsewhere (`r1` pushed into a `Vec`) holds the loans `x` held, and
goes on holding them after `x` ends: an access to the referent meets them
there, and is refused where the conflict is certain and the run's where
it is not (§6).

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
unreachable, and §6's analysis asserts nothing there, as after
`return`.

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
- **The cursor holds the text.** `Parts` holds a view and is held by the loop
  as a view is (`rule.control.frame-references`): each part holds a
  loan of the text, so a program looping over a splitter's parts in
  this form is decided (tier S, D-0281).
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
(D-0206). The loans analysis and the facts below fix the set of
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
where the fault is *certain* (below) the program is rejected (static);
any other conflict leaves the body to the run, which keeps its record
and stops at the fault.

*Holding.* A binding, or a part of one, holds loans: a reference its own
and those of what it was formed through; a value those of its parts, by
field to three levels of a program's own structs, a `std` type, an array,
an enum and a closure as one part. A closure holds what it captures, a
guard its mutex's loan, a thread's handle what the thread was lent. A
copy or a move gives what the source holds; a value read through a
reference gives what the referent holds. An assignment of a binding or a
field replaces what it held, and one of an element, or through a
reference that may reach several places, adds to it. A part given a new
value held the old one until then.

*Calls.* A call's result holds what the callee's summary says: for each
parameter nothing, what its referent holds, or all it holds, read from
the callee's body over the whole program to a fixed point, and for a
callee with none (a `fn` value, a foreign function) everything its
types allow. A `from` clause (D-0312, D-0318, D-0319) bounds what a
caller may rely on. A store through an exclusive argument is said the
same way, and adds to what the argument's referents hold.

*Living.* A holder is live at a point where it is used on some path from
there before it is given a new value. The end of a binding uses what it
holds where the end reads it: a guard, a handle, a value whose
destructor, or a part's, is the program's (`rule.temporal.drop-reads`).
A closure's own end is no use of what it captured. Where a binding ends,
by `[Ref-Binding-Last-Use]` or at its block's exit, it holds nothing
more.

*Apart.* Two places are apart when they part at different fields, at
different literal indexes, at an element and a range or two ranges that
literal bounds keep from meeting, at two elements whose indexes are
stable names a test shows different there (the access stands under
`if (i != j)`, or after `if (i == j) { return; }` in the same block: a
test with no `else` whose branch leaves by `return`, `break`, `continue`
or `fault` holds false for the rest of its block), or at two ranges of
which one ends where the other starts by one stable name (a local
declared once, outside every loop, and never written, borrowed or
captured without `move`; or one given its value by the branches of one
statement alone, `usize cut = if (a < b) { b } else { a };`, and by
nothing after it). The two arguments of `swap` and `swap_places` are one place or
apart (`[Swap-Places]`). An access through the very reference that holds
a loan is that holder's own, and meets no conflict with it
(`w.rest = &mut w.rest[1 .. $]`, then `w.rest[0]`).

*Certain.* A conflict is certain, and refuses the program, when the run
would stop at it whenever the access is reached and the holder is used
after it: the two places surely overlap; the holder surely holds the
loan, on every path to the access; and the holder is surely used after
it on a path from there. A holder does not surely hold a loan once a
store may have replaced it (an element written, a call given the place
exclusively whose summary does not keep it), nor when it was read out of
an element or out of a value that may hold several things. Never
certain: an access, other than its owner's end or whole replacement,
that meets a reference `std` gave out of its storage (`HashMap::get`,
`Queue::front`, `Rc::get`: whether the storage moves, or the object
goes, depends on the values); a view
that may be empty (`s[k .. k]`); and two arguments of one call reached
through references, unless no reference is on the way to either. A
result that refers, on some path through the function, to a value of the
function's own is certain on that path (`rule.temporal.ref-escape`).

What a call's result surely holds is what every path of the callee that
returns gives it: a path that ends in a fault returns nothing. Where one
path gives a value that holds nothing (`None`, a literal) or holds
something else, the result as a whole is the run's. A variant with no
payload (`None`) gives a pattern nothing to take, so the reference taken
out of the result of a function of the program's (`if (Some(r) =
first(b))`, `Option::unwrap(first(b))`) surely holds what every other
path gives, where that is one thing. A function of the program's whose body has an `unsafe` block is not read:
where its declared result type holds a reference, the result surely
comes from the parameter its signature names (the one name of its `from`
clause, else its one parameter that holds a reference), as
`rule.temporal.elision` says of every caller. A write into an
object that can hold no reference (`*count += 1`) replaces nothing a
holder holds.

This analysis alone decides which bodies keep a record: a body is
*decided* where it finds no conflict, certain or not, and has a
description of every reference the body handles. It alone refuses a
program for a conflict with a live reference (D-0356, decision 119).
The rules that are not about loans (initialisation, moves,
`[Drop-Reads]`, the overwrite of a live resource, a move out of a field
or of `*r`) are the checker's own.

A body is left to the run, beside a conflict that is not certain, where
it does one of these, since no loan describes what follows (D-0356,
decisions 97 to 125):

- it lends to a thread and lets the thread's handle leave the frame or
  be stored through a reference; a handle kept in a local, a variant, a
  `Vec` or a `move` closure of the frame is followed;
- it gives a thread a value whose references were not made in the body,
  an exclusive reference under a shared one, a `fn` value that writes
  what it captured or whose captures are not known, or a value with a
  `fn` value in it that may hold something lent exclusively (a fault in
  that thread is not contained, `spec/18`);
- it is a destructor that stores a reference through one its value holds
  (`*self.out = &self.name`): the place where the value ends does not
  show the store;
- it calls a closure for an exclusive reference while something still
  used holds a loan the closure holds: the closure may give the same
  reference at each call;
- it stores a reference through a shared reference to data that owns a
  mutex (a channel among them), or through an `Arc` or `Rc` of such data,
  itself or as a part of a value, and what the reference refers to ends
  first;
- outside `std`, it moves a value that holds references into raw storage
  or out of it, by a store or by an intrinsic, or writes through a raw
  address while a reference still to be used may be to the same place;
- a closure made in it is not decided: a body and its closures are
  decided together.

A named holder given a new value held the old one until then. Where an
owner and a holder of a loan of it end at the same block exit, the
owner's end comes after the holder's and meets no conflict, unless the
holder's end reads what it refers to. The views a struct holds of its own
field are judged by the same analysis (`rule.control.frame-references`,
**Views of a referent's own fields**): a view read after its field was
written, on a path the text shows, is the certain fault; one that may
have been is the run's.

Rejected by the loans analysis, for example:
`ref<u32, shared> b = &g[1][0]; slice<u32, exclusive> s = &mut g[1][0 .. 4]; s[0] = 50; *b`
of a `Vec<Vec<u32>>`, or the same range given to a call that writes
it (`spec/08`); a struct's view field of text reached through an
exclusive reference, read after the text has grown (`spec/16`); a
closure holding `&mut a`, stored in a struct's field and called after
`a` is written (`spec/15`). A conforming implementation rejects these.
The switch `COBALTC_INJUNOO` of `cobc` is for diagnosis only: with a part
of the analysis left out it accepts programs this rule rejects.

**Facts.** What is not about loans is decided by two facts of every
binding `x` a body declares, parameters included:

    valid(x)        -- x's path is temporally valid (not moved-from; object not ended)
    init(x)         -- x's object has init = valid

**Lattice.** Each fact takes a value in `{T, F, ?}` with `?` the top
(join of `T` and `F` is `?`); the analysis is a forward dataflow over
§5's CFG from the body's entry state (parameters: `valid = T`, `init =
T`; every other binding `F` until declared), joining pointwise at merge
points and iterating loops to the least fixed point (finite lattice,
monotone transfer functions).

**Transfer functions** (per statement/expression kind, applied in
evaluation order within the statement):

| Construct | Effect on state |
|---|---|
| `τ x = e;` / `auto x = e;` / `τ x;` | `valid(x) := T`; `init(x) := T` (with initializer) / `F` (without) |
| whole-object write `x = e` | `init(x) := T`; `valid(x) := T` (`spec/11` `[Assign-Reestablish]`: a gone value is re-established) |
| resource-typed whole binding `x` consumed: as an argument; as a local-declaration, field, element, or payload initializer (`auto y = x`, `Name { .f = x }`, `Vi(x)`); as `return x` or a trailing result; as a `move` capture; by a `match (x)` arm that binds a resource payload (D-0049: within that arm); as the source of `Name{f} = x`; or as the value of a raw write `*p = x` | `valid(x) := F` |
| `drop(x)` | `valid(x) := F` |
| block exit | for every `x` declared in the block: `valid(x) := F` |
| a binding `x` ended after `s_j` by `[Ref-Binding-Last-Use]` (D-0219, D-0221) | `valid(x) := F` |
| anything else | no change |

**Discharge.** A guarded side-condition `⟦ φ ⟧` at a program point,
where `φ` is one of the following, is resolved from the state there:

| Side-condition | `T` (proven) when | `F` (refuted) when |
|---|---|---|
| `temporally-valid(a_x)` | `valid(x) = T` | `valid(x) = F`, or (D-0087) `valid(x) = ?` for a use of the binding `x` |
| `init-state(o_x) = valid` | `init(x) = T` | `init(x) = F` |
| `authority(ℓ, destroy, o_x)` | `valid(x) = T` and `x` resource-typed | `valid(x) = F` |
| `¬live-resource-at(a_x)` for a whole-object write to resource-typed `x` | `init(x) = F` | `valid(x) = T` and `init(x) = T`, and every value of `x`'s type owns something (`spec/05` `owns`; D-0049), or `x` (of a non-quiet enum other than `Option`) was last given, on every path to the write, a variant whose payload's every value owns something (`Val e = Val::Pair(Rc::new(5)); … e = n;`, or `Val::Str(s)` of a `String`) — otherwise the value decides, dynamically |
| `¬live-resource-at(a)` for a write to a part `x.π` of an object (D-0095) | never `T` | every value of the part's type owns something, every index step of `π` is a literal inside a fixed array's length, and either `x` is a binding with `valid(x) = T` and `init(x) = T`, or `x = *r` (written `*r.π` or `r.π`) for a reference binding `r` with `valid(r) = T` — a part of a valid object always holds its value: moving one out is rejected (`[Store-Binding-Place-Transfer-Sub]`), and `[Rawptr-Move-Out]`'s trusted side-condition forbids taking cells a live object claims; what could end the referent of a valid exclusive `r` would first conflict with `r`'s loan. A computed index (the part may not exist: `diag.index-out-of-bounds` comes first), a `Vec` element (reached through a call), and a raw pointer's cells are left to the value, dynamically |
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
place (`spec/15` §6) is an access at that place: exclusive when the call
names a binding whose closure literal writes a capture, shared when it
does not, and for any other callee (a `fn` value, `(*f)(…)`) by what the
value may hold. So `auto s = &c; c();` for a self-writing `c` is
rejected before the run
(`conf.move-closure-writing-capture-while-shared`).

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

**Scope.** The facts are read within one body; the loans analysis reads a
callee by its summary. Neither reasons about values beyond literals,
literal-bound locals and stable names. A conforming implementation must
reject exactly the refuted instances and must not reject any proven or
unknown instance; it may report additional *warnings* from stronger
analyses but may not change acceptance. `cobc` warns when a program it
builds is not decided, and `cobc --decided` refuses such a build
(`CHG-0508`); neither changes what the language accepts.

**Depends on:** D-0018, rule.temporal.ref-escape,
rule.init.definite-assignment
**Affects:** rule.value-object.binding-lookup, rule.value-object.read,
rule.value-object.write, rule.alias.borrow, rule.resauth.transfer,
rule.resauth.destroy, rule.agg.index, rule.arith.checked,
rule.arith.div, rule.arith.shift, rule.arith.neg, rule.arith.convert

### `rule.control.frame-references`
**Status:** ACCEPTED (D-0282, D-0283, D-0284)

This rule says what the loans analysis (`rule.control.flow-analysis`)
does with the references a frame holds: across calls, in a struct's own
fields, in containers and in threads. It adds no check of its own.

**Holders.** A reference held by a frame is held by a binding, or by a
part of one: a reference, a slice, a view, a guard, a handle, a closure,
or a value that keeps any of these. What each construct gives:

| `e` | what `e` holds |
|---|---|
| `&_m p`, `&_m p[lo .. hi]`, a view's range | a loan of `p` in mode `m`, and what the reference `p` is reached through held; a range of a shared slice or view holds what the slice held, and is no borrow of the place holding the slice (D-0355) |
| `q`, `q.f`, `*r` | a copy or a move of what the part, or the referent, holds; a borrow of a binding (`&h`) keeps `h` a holder while it lives |
| `S { .f = e, … }`, `[e, …]`, `Some(e)` | what the parts hold, each in its part |
| `f(a1, …, an)` | by `f`'s summary, bounded by its `from` clause; a type that can hold no such reference holds none (a `Vec<ref<Element, shared>>` owns no `Element`; a `ref<u32, shared>` result cannot be a view) |
| `if`, a block, `match` | what the branches that complete give, together; a `match` arm's binder holds what the payload does, and where the scrutinee is a reference (`[Match-By-Ref]`) refers into its place |
| a `foreach` binder | what the elements of the sequence hold |
| a closure literal | what it captures: a copy of a captured reference, a loan of any other binding captured without `move`, exclusive where the body writes it |
| a literal, a `static` | nothing |

`Vec::push`, `Vec::insert`, `Queue::push_back` and `Queue::push_front`
add what their argument holds to the container; `Vec::clear` of a
binding ends what it held. A container of references whose end frees
memory alone holds them to its last use, shared or exclusive (D-0356,
decision 95), and in a body left to the run until they are removed or it
is destroyed. A temporary's storage ends with its statement, so a holder
of a loan of it used later is refused, `diag.destroy-while-aliased`
(D-0135); a loop over views of a header's temporary is such a use
(`foreach (t in StringView::split(&f(), " "))`, CHG-0412).

A guard is an exclusive holder of its mutex's data: its end, and a write
of it, meets every loan made through it (`spec/19` `[Guard-Drop]`).

**Views of a referent's own fields** (report 392; D-0356, decisions 101,
102, 110 to 112 and 114). A struct may hold views of its own field
(`d.lines = StringView::lines(&d.text)`). Such a view conflicts with no
access to the struct; it becomes *stale* when the field it is of is
written while the view is kept, and reading it then is the fault. For
each field that may hold a reference of a named local, of what a
reference parameter refers to, and of a temporary a callee is lent, the
analysis follows, path by path, whether it may hold a view that is fresh
or stale:

- a write of a part, a call lent the part exclusively, or its move makes
  the views of it stale;
- an assignment of the field, or of the whole, replaces what it held;
- a function's body gives a summary for each reference parameter: the
  fields it leaves viewed or stale, those it writes while it keeps what
  was there, and those it reads. A call that passes the struct on whole
  does in the caller what the summary says, through functions that call
  themselves too;
- a view reached through a reference, or two fields deep
  (`o.doc.lines`), is followed as the struct's own.

A read of a field that may hold a stale view leaves the body to the run.
Where the field surely holds a view, stored before a write of the whole
of what it is of, and is then read on some path, the program is refused
(`[Certain-Fault-Refused]`, `spec/18`; `diag.aliasing-conflict`), naming
the callee and the field where the write is in one. Naming the field
without reading a view (`Vec::len(&d.lines)`), a `foreach` over it, and
the struct's end read none, unless the end runs a destructor that does.
A value whose end reads what it holds, and that ends holding a view of
its own part, is refused (`[Drop-Reads]`).

*At the run.* In a body that records its references, a view a struct
keeps of its own part becomes stale at the write, and a stale view read
after all is `diag.stale-binding`. A view, slice or reference that may be
stale is validated where it is handed over out of the place that keeps
it, and a slice formed through a reference validates the reference
first: never a read of freed memory. An exclusive loan of the whole
struct leaves its views as they are; what is written through the loan
makes the views it overlaps stale.

**Slots.** A reference kept in a local that is no reference itself is
reached through a *slot*: the fields and literal indexes that name it
(`a[0]`, `h.r`). A borrow through a slot is a loan of the slot's place,
`a[0][0]`, and an access through the same slot meets it as an access to
a place of the frame would. A write of the slot, or an exclusive loan of
what holds it, ends the certainty, since the slot may then refer
elsewhere (`Vec::swap(&mut a, 0, 1)`).

**A block's end.** The end of a binding at its block's exit
(`[Block-Exit]`) is an access of all of it: a holder declared outside the
block that surely holds a loan of it and is used later is refused,
`diag.destroy-while-aliased` (D-0287), and one that only may is the
run's. Where the owner and the holder end at the same exit, the owner's
end comes after the holder's, unless the holder's end reads.

**Liveness.** A mention resolves to the binding in scope where it is
written, so a later binding of the same name does not keep an earlier
one live. A holder that is not live has ended (`[Ref-Binding-Last-Use]`,
D-0111) and conflicts with nothing. Which places a binding may end at
follows from the text; it ends there where no other holder holds a loan
made through it, and the run ends it at the same place (D-0356, decision
117).

**Access summaries** (D-0356, decision 54). For each reference parameter a
function's body gives the fields of the referent it reads and those it
writes, in itself and in what it passes the parameter on to, over the
whole program to a fixed point; a call through a `fn` value, a foreign
function and an access that names no field first count as all of them. A
function of `std` reads and writes all of what it is lent, but for those
that only measure (`Vec::len`, `Vec::is_empty`, `String::len` and their
like), which read the place alone.

**The call-site rule.** Each argument that is a reference is a borrow of
what it refers to, in the parameter's mode, made as the argument is
formed and held until the call returns; a copy of a reference argument is
the same reference. A call that lends a place whole exclusively meets a
loan of one of the place's fields only where the callee's summary reads
or writes that field. The borrow that forms one argument meets the loan
another argument holds: where both places are named with no reference on
the way and surely overlap, the call is refused
(`diag.aliasing-conflict`); any other pair that may overlap is a point
check. A closure given as an argument holds what it captured for the
whole call.

**Point checks at the call** (D-0283; D-0356, decisions 6 and 118). Where
a body's only doubts are between two arguments of one call, the body is
decided but for that pair, which the run compares when the call is made:
once the arguments are bound, before the callee's body runs. In a body
left to the run, an argument that holds a loan in doubt, or one made
through a holder in doubt, is checked at its call for each access the
callee's summary says it makes, since a decided callee keeps no record. A
clash faults there, `diag.aliasing-conflict`, located at the call,
whether or not the body would make the access: the callee's summary
decides, not the path its body takes on this run. A path whose range is
empty (`s[k .. k]`) reaches nothing and meets nothing.

**Element accesses.** A read or borrow of a `Vec`'s element `v[k]`, or of
a part of it (`v[k].arr[i]`, `&v[j].arr[0 .. 2]`), is an access to `v` at
element `k`, exclusive for a write; two elements at indexes the text does
not tell apart may be one, and the run decides (D-0284). Every element of
a `Vec` of a zero-sized type is one place, the object anchored at its
buffer (`spec/04` `overlap`, D-0217). The hidden reference of
`[Compound-Assign]` (`{ auto t = &mut p; *t = *t op e; }`, a target with
a call) is live while `e` is evaluated.

**Evaluation order.** The form keeps the order of evaluation (D-0007). In
an assignment whose place is reached through a container's element
(`v[0].x = e`) the place is found before `e` is evaluated, so an
exclusive borrow of the container in `e` meets it: `diag.stale-binding`.
The arguments of a call are evaluated left to right, and what a later
argument does as it is evaluated (a call given the place exclusively, an
assignment, a move) meets what an earlier argument holds. Where the
earlier one refers to an element of a `Vec` and a call is given the `Vec`
exclusively, the element may stay where it is, so the run decides
(`set(&mut v[0], bump(&mut v))`, D-0356 decision 119). A later
argument that is itself a borrow is formed in place and moves nothing:
only what its operand evaluates first counts, and the borrow meets the
earlier argument at the call (CHG-0382). An exclusive argument whose
source later arguments only read, for values that hold no reference
(`f(&mut v[0 .. 2], v[1])`, `Vec::push(&mut v, v[0])`), holds its place
from the call on (D-0242, D-0355). The formatting intrinsics (`printf`,
`sprintf`, `eprintf`, `String::appendf`, `File::printf`,
`TcpStream::printf`) use a reference argument at the call, after every
argument is evaluated (CHG-0504).

**Decided programs.** A program each of whose bodies the loans analysis
decides is *decided*: every access it makes through a reference has been
shown not to conflict, or is a check of a value (a bound, a resource's
state, a pair of arguments at a call) that needs no record of other
references. An implementation may execute it keeping no record of
references (paths), with the same outcome (D-0284). A body and the
closures made in it are decided together. The body of `std::slice_parts`
is decided by `[Slice-Parts]`: the parts it gives are disjoint (D-0291).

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

**Scoped lending** (D-0289; D-0356, decisions 97, 104 and 107). What a
spawn lends (its borrowed arguments, the references it passes, what its
closure captured) is held by the thread's handle, until `join`, `drop`
or the handle's end, and no thread outlives the frame that holds its
handle (`spec/19` `[Handle-Destructor]`): the lender's accesses meet the
lend as any other holder's. The handle is followed in a binding, in a
variant (`Some(spawn(…))`), in a `Vec` of the frame and in a `move`
closure of the frame. The body is left to the run when a lending handle
goes anywhere else (returned, stored through a reference, given to a
call that neither ends it nor keeps it in the frame), when a thread is
lent a shared reference through which an exclusive one is reached
(`[Thread-Lend]` lends only the exclusive paths in an argument's own
value), or when it is given a value whose references were not made in the
body. A handle, a guard and a `Vec` of handles hold to their end, not to
their last use, since the end waits or unlocks.

**Thread-run `fn` parameters** (D-0355; D-0356, decision 98). A `fn`
parameter is *thread-run* when the function gives it to `spawn`, or by
name to a thread-run parameter of a function it calls; the marks are the
least fixed point over the program. A spawn that runs a thread-run
parameter lends what a named function's would, unless the body assigns
the parameter or lends it exclusively. Each call that gives such a
parameter its argument checks the argument instead: a named function, a
thread-run parameter as given, or a closure that writes no capture and
captures no exclusive reference and no other `fn` value. Any other
argument leaves the caller to the run.

Parts of a `std::slice_parts` result taken out of its `Vec` are disjoint
(`[Slice-Parts]`).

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

- 1.62.0 — `CHG-0510` (D-0356, decision 136): §6 *Apart* (names a guard shows different; a name given by the branches of one statement) and *Certain* (`Rc::get` among the never-certain; what a result surely holds: by its signature for a body with `unsafe`, without the paths that return nothing).
- 1.61.0 — `CHG-0508` (D-0356, decisions 96 to 133): §6 is written around the loans analysis, which alone refuses a conflict with a live reference and says which bodies keep a record. `rule.control.flow-analysis`: holding, calls, living, places that are apart, what is certain, and the bodies left to the run; the `deriv` and `escaped` facts, their transfer rows, "Forgetting" and "Handing over" are gone, and `valid` and `init` stay. `rule.control.frame-references`: restated as what the analysis does across calls, in a struct's own fields, in containers and in threads. A conflict that depends on values the text does not show, refused before in some shapes, is now the run's. §1: `[Ref-Binding-Last-Use]` and `[Ref-Reassign-Releases]` are stated by loans: a binding ends at a place the text proposes where no other binding holds a loan made through it (decision 117); the ends they give are the same. §4: the unreachable code after `while (true)` and the cursor of `[Foreach-Parts]`, in the same words.
- 1.60.0 — `CHG-0507` (D-0356, decision 95): §6: a `Vec` of exclusive references whose end frees memory alone holds them to its last use, as one of shared references does; it held them to its scope's end.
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
