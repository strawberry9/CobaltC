# CobaltC Trust Boundaries and Low-Level Interoperability

Status: normative artifact
Version: 1.26.0
Conforms to: `spec/02-schema.md` (Kind: Type `type.rawptr`; Kind: Rule,
`rule.trust.*`)
Governed by: `CobaltC_Master_Instructions.md` §5, §17 (External
Interfaces), §23
Realizes: D-0017 (`unsafe`, `rawptr`, `Reclaim`), D-0019, D-0252 (structs
by value, trusted calls)

## 1. `unsafe` blocks

### `rule.trust.unsafe`
**Status:** ACCEPTED

    [Unsafe-Rejected]   disposition: rejected
        a construct whose rule carries a `discharge: trusted` side-condition occurs
        lexically outside every `unsafe { }` block
        ────────────────────────────────────────────
        ill-formed; diag.trusted-outside-unsafe

`unsafe { … }` is an ordinary block (`spec/14` §1) inside which the
`trusted-unchecked` rules of this artifact may appear. It is the
*only* place a `discharge: trusted` side-condition of an operation may
occur; the block's text is the record of what the author asserts. The
one claim made elsewhere is `[Extern-Decl]`'s, which a declaration
makes with the `unsafe` written before its `extern` (D-0146). The
trusted rules are: `[Rawptr-Read]`, `[Rawptr-Write]`,
`[Rawptr-Read-Volatile]`, `[Rawptr-Write-Volatile]`, `[Rawptr-Move-In]`,
`[Rawptr-Move-Out]`, `[Rawptr-Offset]`, `[Reclaim]`, `[Release]`,
`[Copy-Raw]`, `[Extern-Decl]`, `[Extern-Call]`, and in `spec/21`
`[Deallocate]` and the rules it gives as instances of `[Extern-Call]`
(D-0233).

    [Trusted-Call]   disposition: rejected   (D-0252)
        a call of a trusted function of `std` (`String::from_c`, `Vec::from_c_bytes`; `spec/21` §3f)
        occurs lexically outside every `unsafe { }` block, or such a function, or an `extern fn`
        (§3), is named other than as the callee of a call
        ────────────────────────────────────────────
        ill-formed; diag.trusted-outside-unsafe

A *trusted function* of `std` reads through a `rawptr` its caller
supplies, so its own `[Rawptr-Read]` is discharged by the caller's
claim, written as the `unsafe` around the call, not by a fact `std`
keeps (`spec/21` §0 lists it so). Neither it nor an `extern fn` is ever
a `fn` value: a value's call (`[Callable-Fn]`, `spec/15`) needs no
`unsafe`, so the claim would have nowhere to be written.

    [Trusted-Claim-False]   -- not a transition: the boundary of every other rule
        an execution reaches a step by a trusted-unchecked rule whose
        discharge: trusted side-condition does not hold in Σ
        ────────────────────────────────────────────
        every step before it is as the rules say; from that step on,
        no rule constrains the execution's observable behavior
        (spec/01 §5; term.conformance)

The block's text is the author's claim, and a claim is not checked: a
false one is not a fault the language reports, because nothing
detects it in general. What the rules guarantee — including every
proposition of `spec/03` — is guaranteed for the executions whose
trusted claims are true. A safe client (`term.safe-client`) makes none
of its own; the claims its execution reaches are the trusted library
base's (`term.trusted-library-base`: the `unsafe` blocks in `std`'s
bodies, each listed in `spec/21` §0 with the fact that discharges it),
which a conforming implementation keeps true, so the guarantee is
unconditional for a safe client over a conforming implementation
(`term.safe-program`, D-0206).

*(Informative.)* An implementation that detects a false claim is
encouraged to stop the program with a diagnostic rather than let it
run on or crash: detecting is optional, and nothing it does from that
step on is required, but a report names the problem where a crash
does not.

**Depends on:** D-0017, D-0096

## 2. Raw pointers

### `type.rawptr`
**Status:** ACCEPTED

`rawptr<τ>`: represented domain `Address` (`spec/06` §1). A raw pointer
has no `Σ.access-paths` entry, no mode, no `clash`/`addr-in`/validity
check; `is-resource = false`; freely copyable; obtaining one is safe,
using one to reach storage is trusted.

### `rule.trust.rawptr`
**Status:** ACCEPTED

    addrs(p, τ) ≝ { p, …, p + sizeof(τ) − 1 }
    reclaimed-at(addrs, τ, Σ) ≝ the unique o with alive(o,Σ), storage-kind(o) = reclaimed,
                                  extent(o,Σ) = addrs, type-of(o,Σ) = τ, anchor(o) = p, if it exists
                                  -- p the address addrs = addrs(p, τ) was formed at: for a zero-sized τ,
                                  -- whose addrs is empty, the anchor tells two apart (D-0217); a reclaimed
                                  -- object's anchor is the p it was established at

    [Rawptr-Of]                                                 -- safe
        r : ref<τ, m> (a value a)
        ────────────────────────────────────────────
        ⟨rawptr_of(r), Σ⟩ → ⟨addr-of(a,Σ) : rawptr<τ>, Σ⟩          -- spec/04: min(target) or, for a zero-sized
                                                                   -- place, its anchor's address (D-0217)

    [Rawptr-From-Address]   disposition: trusted-unchecked      -- rawptr_from_address<τ>(a)   (D-0258)
        a : usize
        ────────────────────────────────────────────
        ⟨rawptr_from_address<τ>(a), Σ⟩ → ⟨a : rawptr<τ>, Σ⟩
        side-conditions: ⟦ the program knows what lives at a: a region it obtained from the platform
                            (a device's registers, memory it mapped), or an address it took with
                            rawptr_address ⟧ discharge: trusted            -- inside `unsafe`, rule.trust.unsafe
        -- Nothing is checked, and nothing can be: a reads as any integer does. An implementation whose
        -- storage is simulated and cannot reach a (an interpreter) is bound by its documented limit (rule.stdlib.prelude)
        -- and refuses the call as unsupported when a names none of its storage; it does not read something else.

    [Rawptr-Address]   disposition: trusted-unchecked           -- rawptr_address(p)   (D-0258)
        p : rawptr<τ>
        ────────────────────────────────────────────
        ⟨rawptr_address(p), Σ⟩ → ⟨p : usize, Σ⟩
        -- The address as an integer: to print, align, hash or keep it. Safe in itself; inside `unsafe`
        -- because it reveals the layout, beside its twin.

    [Rawptr-Offset]   disposition: trusted-unchecked
        p : rawptr<τ>,  n : isize
        ────────────────────────────────────────────
        ⟨p + n, Σ⟩ → ⟨p + n · sizeof(τ), Σ⟩
        side-conditions: ⟦ the result lies within, or one past the end of, one allocation
                            (rule.stdlib.prelude), one object's extent, or one region the program
                            obtained with rawptr_from_address, whose bounds are its own to keep
                            (D-0258) ⟧ discharge: trusted
        -- n is an isize (a bare literal is one); another type there is diag.type-mismatch, as is an
        -- argument of reinterpret_ptr, reclaim, release, deallocate or copy_raw that is not the raw
        -- pointer or the usize spec/21 §0 lists: an integer is not an address (D-0355, finding 099-1)

    [Rawptr-Read]   disposition: trusted-unchecked         -- *p in value position, ¬is-resource(τ)
        p : rawptr<τ>,  ¬is-resource(τ),  v = value-at(τ, Σ.storage, addrs(p,τ))
        ────────────────────────────────────────────
        ⟨*p, Σ⟩ → ⟨v, Σ⟩
        side-conditions: ⟦ addrs(p,τ) ⊆ dom(Σ.storage) and hold an image of represent(τ, ·);
                            no live derived path (base ≠ None) of another thread reaches them
                            in exclusive mode (D-0214: one of this thread's is not used while
                            the read runs); no other thread writes them concurrently ⟧ discharge: trusted

    [Rawptr-Write]   disposition: trusted-unchecked        -- *p = e, ¬is-resource(τ)
        p : rawptr<τ>,  ¬is-resource(τ),  ⟨e, Σ⟩ →* ⟨v, Σ1⟩
        ────────────────────────────────────────────
        ⟨*p = e, Σ⟩ → ⟨(), Σ1[ storage(addrs(p,τ)) := represent(τ, v),
                                if refs-in(v) ≠ ∅: o' = reclaimed-at(addrs(p,τ), τ, Σ1) if it exists, else a fresh identity
                                    with objects(o') := { extent: addrs(p,τ), type: τ, storage-kind: reclaimed,
                                    temp-scope: current-scope }, init(o') := valid      -- CHG-0031
                                held-by updated for refs-in(v) and the old contents as in rule.value-object.write,
                                with o' (else reclaimed-at(addrs(p,τ)), if it exists) as the holder ]⟩
        side-conditions: ⟦ addrs(p,τ) ⊆ dom(Σ.storage); no live derived path (base ≠ None) of any
                            object reaches them; no other thread accesses them concurrently ⟧ discharge: trusted

    [Rawptr-Read-Volatile]   disposition: trusted-unchecked   -- read_volatile(p), ¬is-resource(τ)   (D-0121)
        as [Rawptr-Read], and the read is an observable event of the execution: an implementation performs it
        exactly once, at its place in the evaluation order, and never merges it with, elides it for, or reorders
        it across another volatile access or a call — the storage may be a device's, changing on its own
        (side-conditions as [Rawptr-Read]; inside `unsafe`, rule.trust.unsafe)

    [Rawptr-Write-Volatile]  disposition: trusted-unchecked   -- write_volatile(p, e), ¬is-resource(τ)   (D-0121)
        as [Rawptr-Write], performed exactly once at its place in the evaluation order, never elided, merged or
        reordered as above; the value is e's, of type τ; result ()

    [Rawptr-Move-In]   disposition: trusted-unchecked      -- *p = e, is-resource(τ): moves the resource into raw storage
        p : rawptr<τ>,  is-resource(τ),  ⟨e, Σ⟩ →* ⟨r, Σ1⟩ in place position (place a_src or temp o_src)
        o_src the source object (whole object; a projection source is diag.move-out-of-field)
        every valid path on o_src is its holder (else diag.move-while-aliased)
        o' fresh identity
        ────────────────────────────────────────────
        ⟨*p = e, Σ⟩ → ⟨(), Σ2⟩
        where Σ2 = Σ1 with: objects(o') := { origin: this-event, extent: addrs(p,τ), type: τ,
                                              storage-kind: reclaimed, temp-scope: current-scope };
                             storage(addrs(p,τ)) := Σ1.storage(extent(o_src));  init(o') := valid;
                             obligations, authority, and held-by re-keyed from o_src to o' exactly as
                               rule.resauth.relocate-in re-keys to (o, path), but to a top-level key o';
                             then end-object(o_src)
        side-conditions: ⟦ addrs(p,τ) ⊆ dom(Σ.storage) and are not part of any live object ⟧ discharge: trusted

    [Rawptr-Move-Out]   disposition: trusted-unchecked     -- *p in value position, is-resource(τ)
        p : rawptr<τ>,  is-resource(τ)
        o' = reclaimed-at(addrs(p,τ), τ, Σ) if it exists, else the object [Reclaim] would establish over
            addrs(p,τ) (fresh identity, storage-kind reclaimed, init valid, fresh authority and obligation)
            -- lazy re-attachment, exactly as [Reclaim]: the cells may have been copied here by copy_raw
        ¬foreign-held(o', ℓ, Σ)  (else diag.aliasing-conflict, D-0214); a path of ℓ's own on o' ends with it
            (end-object, below) and is stale at its next use
        ⟨establish(τ), Σ⟩ →^ℓ ⟨o_new, Σ1⟩ ignoring its authority effects
        ────────────────────────────────────────────
        ⟨*p, Σ⟩ → ⟨temp o_new, Σ2⟩
        where Σ2 = Σ1 with storage(extent(o_new)) := Σ.storage(addrs(p,τ)); init(o_new) := valid;
              obligations/authority/held-by re-keyed from o' to o_new, the authority from (ℓ0, destroy, o') to
                (ℓ, destroy, o_new) whichever thread ℓ0 held it (CHG-0030); storage(addrs(p,τ)) := uninit;
              then end-object(o') (its storage is reclaimed: not released)
        side-conditions: ⟦ addrs(p,τ) hold a valid τ that no live fresh-storage object claims and, if no reclaimed
                            object exists there, whose destroy obligation is not tracked anywhere else ⟧ discharge: trusted

    [Reclaim]   disposition: trusted-unchecked             -- a place expression (spec/13 §1)
        p : rawptr<τ>;  o = reclaimed-at(addrs(p,τ), τ, Σ) if it exists, else a fresh identity with
            objects(o) := { …, extent: addrs(p,τ), type: τ, storage-kind: reclaimed, temp-scope: current-scope },
            init(o) := valid, and (if is-resource(τ)) authority(ℓ, destroy, o) := {consumed: false},
            destruction-obligations ∪= {o}
        if o was re-attached and is-resource(τ): authority(ℓ, destroy, o) := authority(ℓ0, destroy, o) and the
            (ℓ0, destroy, o) entry is removed, ℓ0 the thread holding it   -- the reclaiming thread takes it (CHG-0030)
        a ∉ dom(Σ.access-paths)
        ────────────────────────────────────────────
        ⟨reclaim<τ>(p), Σ⟩ →^ℓ ⟨place a, Σ'[ access-paths(a) := root record for o (mode exclusive, base None,
                                                                            held-by ∅, frame current-frame, temp-scope current-scope) ]⟩
        side-conditions: ⟦ addrs(p,τ) hold a valid τ that no live fresh-storage object claims (a reclaimed
                            object over exactly these cells is re-attached, above) and, if is-resource(τ),
                            whose destroy obligation is not tracked anywhere else ⟧ discharge: trusted

    [Release]   disposition: trusted-unchecked
        p : rawptr<u8>,  n : usize
        R = { o | storage-kind(o) = reclaimed ∧ ((extent(o) ≠ ∅ ∧ extent(o) ⊆ [p, p+n))
                                                  ∨ (extent(o) = ∅ ∧ anchor(o) ∈ [p, p+n) ∪ {p})) }
            -- a zero-sized object over the range is ended by its anchor; release(p, 0) ends the one at p (D-0217)
        ¬foreign-held(o, ℓ, Σ) for every o ∈ R                    -- checked (D-0214); else ↛ diag.aliasing-conflict
        ────────────────────────────────────────────
        ⟨release(p, n), Σ⟩ → ⟨(), Σ with end-object(o) for every o ∈ R, their obligations removed unfulfilled ⟩
        side-conditions: ⟦ every outstanding obligation of an o ∈ R has been discharged, or its cells have been copied
                            (copy_raw) to storage where a later [Reclaim]/[Rawptr-Move-Out] re-establishes it ⟧ discharge: trusted

    foreign-held(o, ℓ, Σ)  ≝  ∃ a. valid(a) ∧ of(a,Σ) = o ∧ base(a,Σ) ≠ None ∧ mode(a,Σ) = exclusive ∧ held-by(a) ≠ ∅
                                 ∧ thread-of(a,Σ) ≠ ℓ ∧ (thread-of(a,Σ) = transit ∨ running(thread-of(a,Σ), Σ))
                              -- D-0214: another running thread holds an exclusive path to o, or one lent to a
                              -- thread that has not taken it yet (spec/08 [Thread-Affine])

**A container's element and another thread** (D-0214). An element of a
`Vec`, a slot of a map or a queue, the value in a `Box`, is a reclaimed
object of its own over the container's buffer, so an exclusive borrow of
the container does not clash with a path to it: the container's cells and
the element's are disjoint. When the path is one of the container
owner's own thread, ending the element under it is sound — nothing uses
the path while the container's operation runs, and the next use finds it
stale (`spec/08` §4, H5). When another thread holds it, that thread may be
writing the element while the operation reads, moves or releases it; so
`[Release]` and `[Rawptr-Move-Out]` check `foreign-held` and fault first.
Every body in `std` that raw-reads an element ends it in the same operation
(`Vec::pop`, `replace`, `take_raw`, the priority queue's moves) or releases
the buffer it lies in (`grow`, `reserve`), before the value read is used, so
the check stands in front of the read: the trusted table cites it
(`spec/21` §0). An exclusive path reaches another thread only lent
(`spec/19` `[Thread-Lend]`), so `foreign-held` is the one case.

    [Copy-Raw]   disposition: trusted-unchecked
        dst, src : rawptr<u8>,  n : usize
        ────────────────────────────────────────────
        ⟨copy_raw(dst, src, n), Σ⟩ → ⟨(), Σ[ storage(dst + i) := Σ.storage(src + i) for 0 ≤ i < n,
                                            for every reclaimed object o_s over cells of [src, src+n) whose value
                                            holds references: o_d, a reclaimed object over the corresponding cells
                                            of [dst, dst+n), established as [Rawptr-Write] establishes one, holds
                                            them (held-by ∪= {o_d}) ]⟩
            -- a reference copied keeps a holder, so releasing the source (Vec::grow's [Deallocate])
            -- does not end it (D-0219); into an array of numbers the bytes are numbers, and it holds no
            -- reference, whatever they were the bytes of (D-0356, decision 131)
        side-conditions: ⟦ both ranges ⊆ dom(Σ.storage); every live object overlapping [dst, dst+n) is of a
                            plain type that holds no reference (refs-in of every value of it = ∅), lies in
                            [dst, dst+n) or holds it, and is reached by no live derived path and accessed by no
                            other thread meanwhile, as [Rawptr-Write] requires (D-0216); no reclaimed object
                            and no object of a resource type overlaps it ⟧ discharge: trusted

**Root paths and raw access.** The trusted conditions of `[Rawptr-Read]`,
`[Rawptr-Write]` and `[Copy-Raw]` speak of *derived* paths (borrows and
projections, `base ≠ None`), not of an object's own root path: reading or
writing a local's cells through `rawptr_of(&x)`/`rawptr_of(&mut x)` while
`x`'s binding exists — or filling a byte array with `copy_raw` — is the
ordinary FFI-buffer pattern, and `x`'s later reads simply see the cells
as written. What the author asserts is that
no *reference* currently reaching those cells is being bypassed.

**Reclaimed objects.** Storage reached through a raw pointer holds a
value CobaltC can reason about only once it is *reclaimed*: an object
of `storage-kind = reclaimed` is established over the cells, with
`init = valid` and, for a resource type, a fresh destroy authority —
the asserted claim (`inv.trust-transition`'s "explicit trust"
transition). Re-attaching an existing reclaimed object takes its
destroy authority for the reclaiming thread, `consumed` flag and all
(`CHG-0030`): a collection's elements, reached only below a raw
pointer, are destroyed by whichever thread the collection has moved
to, which is the author the trusted side-condition already holds
responsible. A reclaimed object persists until `[Release]`,
`[Rawptr-Move-Out]`, or `destroy`; it is not a temporary
(`spec/04` §2 `temporary`), and it has no holder unless bound. Every
access to it thereafter goes through ordinary access paths with every
ordinary check: two references obtained by two `reclaim` calls to the
same cells are two root paths on the same object, so `clash` sees
them. A raw access that bypasses `reclaim` entirely (`[Rawptr-Read]`,
`[Rawptr-Write]`) must find no such object still alive at all —
`CHG-0019` tightened both to say so, closing the one way a raw write
could otherwise have silently changed a reclaimed object's value out
from under a live reference to it without going through this
paragraph's "ordinary check" at all. `[Rawptr-Move-In]` moves a whole object into raw storage as a
reclaimed object, preserving its identity's obligations under a new
identity (no forgetting, no double authority); `[Rawptr-Move-Out]`
is its inverse. A `rawptr` obtained from a reference by `rawptr_of`
and passed to `extern` code is the FFI escape hatch; what the foreign
code does is covered by `[Extern-Call]`'s assertion.

**Depends on:** inv.spatial-validity, inv.initialization-validity,
inv.alias-validity, inv.trust-transition, inv.resource-authority,
D-0017, D-0019, rule.value-object.object-establish,
rule.value-object.object-end, rule.resauth.relocate-in,
rule.arith.represent
**Affects:** state.objects, state.storage, state.access-paths,
state.authority, state.destruction-obligations

## 3. `extern` functions

### `rule.trust.extern-call`
**Status:** ACCEPTED

    unsafe extern fn name(τ1 p1, …, τn pn) : τr;        -- spec/22 §3; every τi, τr ∈ FfiType
    unsafe extern fn name(τ1 p1, …, τn pn, ...) : τr;   -- n ≥ 1: a variable argument list after p1..pn (228)
    FfiType ::= integer types | f32 | f64 | bool | void | rawptr<τ> | S where ffi-struct(S)   -- void: a result only
    ffi-struct(S)  ≝  S is a struct (`spec/16` §1), not a `bitstruct`, ¬is-resource(S), with at least one
                      field, and every field's type (after S's type arguments) is an FfiType other than
                      void, an ffi-struct, or array<τ, N> with N > 0 and τ one of those      (D-0252)

    [Extern-Decl]   disposition: trusted-unchecked   (D-0146)
        unsafe extern fn name(τ1 p1, …, τn pn) : τr;
        ────────────────────────────────────────────
        name is declared with that signature for every call of it
        side-conditions: ⟦ the linked code has a function `name` whose parameters and result are exactly
                            these FfiTypes, in this order ⟧
                          discharge: trusted — the `unsafe` before `extern` records the assertion where it is made

    [Extern-Call]   disposition: trusted-unchecked
        v1 : τ1, …, vn : τn evaluated left to right (values; FfiTypes are never resources or places)
        ────────────────────────────────────────────
        ⟨name(v1,…,vn), Σ⟩ → ⟨claim : τr, Σ[ trust(claim) := unchecked-claim,
                                             storage := any Σ' ⊇ Σ.storage on cells not part of any live
                                             fresh-storage object or reclaimed object ]⟩
        side-conditions: ⟦ the callee honors the FfiType signature; it reads/writes only cells reachable from
                            the rawptr arguments and its own allocations; the returned image is a valid τr ⟧
                          discharge: trusted

`unsafe extern fn` (D-0146, as Rust 2024 requires `unsafe extern` of
an `extern` block): the signature is a claim about code no tool checks
— its name, its parameters' and result's types and their order — and a
wrong one makes every call wrong, each inside its own `unsafe { }`. The
`unsafe` on the declaration puts the assertion where it is made, so an
audit of `unsafe` finds it; calls still need `unsafe { }`, for the
callee's behaviour (`[Extern-Call]`). A declaration without `unsafe` is
`diag.syntax-error` (`spec/22` §3). `extern "…";` (`rule.trust.extern-code`)
declares no signature and takes no `unsafe`.

    [Extern-Call-Variadic]   disposition: trusted-unchecked   (report 228)
        unsafe extern fn name(τ1 p1, …, τn pn, ...) : τr;    v1 : τ1, …, vn : τn, w1 : σ1, …, wm : σm (m ≥ 0)
        each σj is the type wj's own text gives it (no expected type: a literal's own, i32 or f64)
        σj ∈ FfiType, σj ≠ void
        ────────────────────────────────────────────
        ⟨name(v1,…,vn,w1,…,wm), Σ⟩ → as [Extern-Call], the C function declared with p1..pn and `...`, so
        the call follows the platform's convention for a variable argument list; each wj is passed with
        C's default argument promotions (f32 to double; bool and integers narrower than int to int; an
        ffi-struct by value, as C passes one)
        side-conditions: ⟦ the callee reads its variable arguments with the types σj as promoted, in this
                            order (a format string's conversions, for the printf family) ⟧
                          discharge: trusted

    [Extern-Call-Variadic-Arg]   disposition: rejected
        some σj ∉ FfiType, or σj = void
        ────────────────────────────────────────────
        ill-formed; diag.extern-non-ffi-type

A C function that takes a variable argument list, of the C library
(`printf`, `snprintf`, `strfmon`, `open`, `ioctl`, …) or of the program's
own C code, is declared as C declares it, with `...` after its fixed
parameters (at least one, as C requires); each call passes the fixed
arguments and then any number of others, each of its own type and each
an FfiType (a plain struct by value included): the
declaration says the function is variadic, and each call's arguments
say what it passes (`[Extern-Call-Variadic]`). A declaration without
`...` is a fixed prototype. A declaration without `...` of one of the C
library's variadic functions the implementation lists (cobc:
`c_variadic_fixed` in impl/front/typecheck.cb, the `printf` and `scanf`
families, `open`, `fcntl`, `ioctl`, `strfmon`, `error`, `syscall`,
`execl`, …) is refused (`[Extern-Variadic-Without-Ellipsis]`, D-0339):
the form D-0336 allowed, the fixed parameters followed by those of the
calls the program makes, is gone, and the message says to add `...`.

    [Extern-Variadic-Without-Ellipsis]   disposition: rejected   (report 228, D-0339)
        unsafe extern fn name(τ1 p1, …, τn pn) : τr;   name is a listed variadic C library function
        ────────────────────────────────────────────
        ill-formed; diag.extern-variadic-without-ellipsis

    [Extern-Non-Ffi-Type]   disposition: rejected
        some τi or τr ∉ FfiType
        ────────────────────────────────────────────
        ill-formed; diag.extern-non-ffi-type

    extern fn name(τ1 p1, …, τn pn) : τr { body }        -- spec/22 §3 extern-def (D-0257); every τi, τr ∈ FfiType

    [Extern-Entry]   disposition: trusted-unchecked   (D-0257)
        the item is well-formed: every τi, τr ∈ FfiType; no type parameters; name is no other entry's,
        not one the implementation reserves (cb_…, cobalt_…), not one that begins with _ (C's own,
        C11 7.1.3), and not a name of C or its library: a keyword, a macro of the headers the C
        includes, a function or object the C library defines, or a name the runtime calls (cobc's
        list: impl/front/libc_names.cb)
        ────────────────────────────────────────────
        name is an ordinary function of the program, and foreign code may call it by that name with the
        implementation's C calling convention: each call is ⟨name(v1,…,vn), Σ⟩ → … as a call from the
        program, on the calling thread, in a frame of its own ([Call]); v1..vn are the images foreign code
        passed, read as values of τ1..τn (FfiTypes are never resources or places); the result is a value of
        τr given back as its image. Nothing tracked crosses outward: no path, no object.
        side-conditions: ⟦ the images foreign code passes are valid τi (a rawptr argument is read only under
                            a [Trusted-Call] inside the body, the body's own assertion); foreign code calls on a
                            thread the implementation may register; it does not call in again from a destructor
                            or callback the body is running ⟧ discharge: trusted — the C caller's
        -- A fault inside the call ends the program as any fault does ([Fault-Unwind]), unless the
        -- implementation offers a contained form (cobc's name_try: the call's frames unwind, the report is
        -- kept for the caller, and a status is given back: spec/IMPLEMENTATION-NOTES.md §5). Which
        -- signature's ill-formedness is diag.extern-non-ffi-type and which name clash diag.duplicate-item
        -- are as for declarations ([Extern-Non-Ffi-Type], [Item-Duplicate]).

**Structs by value** (D-0252). An `ffi-struct` crosses as C passes a
struct of the same members in the same order: its layout is C's
(`[Layout-Struct]`, `spec/16` §1, D-0250, `align(N)` included), and the
calling convention for it is the implementation's, as for every other
FfiType. Its cell images are values (padding aside, which no rule
reads), so a returned struct is a value of its type and each field a
claim, as a returned integer is. Excluded: an enum, whose discriminant
width is the implementation's and whose payloads have no C counterpart
(a C enum is an integer type here); a `bitstruct`, which crosses as its
backing integer; a resource, which C could copy but not own; a struct
with no fields, which ISO C does not have; and an array as a parameter
or result, which C passes only as a pointer (`rawptr`), though it is
fine as a field.

    [Trust-Transition]
        claim : τ with Σ.trust(claim) = unchecked-claim;  validate is a CobaltC function (τ) -> Result<τ', E>
        ⟨validate(claim), Σ⟩ →* ⟨Ok(v), Σ'⟩
        ────────────────────────────────────────────
        v is internally produced (origin-of-value(v) = internal); this is the transition
        `external representation → unchecked claim → validation → established value`

Only types whose every cell image is a valid value cross the boundary,
so an extern result *is* a value of its declared type — but a value
whose relationship to anything else (that an `i32` is a valid index,
that a `rawptr` points at `n` valid bytes) is a claim. Every
safety-relevant use of such a value is either already checked by the
consuming rule (`[Index-Checked]`, arithmetic) or is itself trusted
(`[Reclaim]`, `[Rawptr-Read]`). `[Trust-Transition]` is the pattern
libraries use to turn a claim into a typed fact under a checked
validator (`spec/21` §2 `String::from_utf8`); `state.trust` records
provenance for diagnostics and for `inv.trust-transition`'s statement,
not as an additional runtime gate. An `extern` call needs `unsafe`
(§1). Calling convention, name mangling, and linking are outside this
specification (Master Instructions §1); a conforming implementation
documents them.

**Depends on:** inv.trust-transition, term.trust-boundary, D-0017,
rule.trust.unsafe
**Affects:** state.trust, state.storage

### `rule.trust.extern-code`
**Status:** ACCEPTED

    extern "c";                                  -- spec/22 §3 extern-code; c a str-literal

`extern "c";` names foreign code — a source file, a compiled object, or
a library — that the program's `extern fn` declarations may be found
in. It may appear wherever an item may. It declares no name: it adds
nothing to any module, takes no visibility, and changes no name
resolution, typing or evaluation rule. Any number may appear, in any
modules; declaring the same code twice is not an error.

Which strings an implementation accepts, how it resolves them (a
relative path, for example, against the declaring file's directory, as
`[Module-File]` resolves a module's), and how it links them are
implementation-defined and must be documented, as calling convention
and linking are (`rule.trust.extern-call`). An implementation that
does not link foreign code accepts every `extern "c";` and runs the
program otherwise unchanged; an `extern fn` it then cannot call is its
documented limit, as any unavailable `extern fn` is.

**Depends on:** rule.trust.extern-call, D-0030

## Change Log

- 1.26.0 — `CHG-0508` (D-0356, decision 131): `[Copy-Raw]` says that an array of numbers holds no reference, whatever the bytes copied into it were. Clarification; `reclaim<T>(p)` has the type `T` in every implementation (decision 129).
- 1.25.0 — `CHG-0502` (D-0355): `[Rawptr-Offset]`: the offset is an `isize`; an argument of `reinterpret_ptr`, `reclaim`, `release`, `deallocate` or `copy_raw` that is not the raw pointer or `usize` listed is `diag.type-mismatch`.
- 1.24.0 — `CHG-0482` (D-0339): `[Extern-Variadic-Without-Ellipsis]`: a listed variadic C library function declared without `...` is refused (the D-0336 table form is gone).
- 1.23.0 — `CHG-0481` (D-0338): an `extern fn` declaration may end in `...`, and its calls follow the platform's variable-argument convention (`[Extern-Call-Variadic]`, `[Extern-Call-Variadic-Arg]`, 228).
- 1.22.0 — `CHG-0479` (D-0336): a variadic C function is declared with `...`, so its calls follow the platform's variable-argument convention (228); extern calls' arguments are counted and checked (104); `allocate` with an alignment that is not a power of two is `Err` (232).
- 1.21.0 — `CHG-0475` (D-0332): `[Extern-Entry]`: an entry is exported from a program with `main` too; an entry named as C, its library or the runtime has a name, or beginning with `_`, is refused.
- 1.20.1 — `CHG-0459` (D-0326): an aside named the retired interpreter `coby` beside `cobc`; it names `cobc` alone. Editorial.
- 1.20.0 — `CHG-0319` (D-0257): `[Extern-Entry]`, an `extern fn` with a body: a function foreign code
  calls by name.
- 1.19.0 — `CHG-0318` (D-0258): `[Rawptr-From-Address]`, `[Rawptr-Address]`; `[Rawptr-Offset]`'s side
  condition admits a region obtained with `rawptr_from_address`.
- 1.18.0 — `CHG-0309` (D-0252): `FfiType` gains `ffi-struct`, plain structs of FfiTypes by value.
  `CHG-0310` (D-0252): `[Trusted-Call]`: `String::from_c` and `Vec::from_c_bytes` are called only inside
  `unsafe`, and neither they nor an `extern fn` are `fn` values.
- 1.17.1 — `CHG-0279` (D-0233): `rule.trust.unsafe` lists every trusted rule, the volatile ones and `[Extern-Decl]` among them.
- 1.17.0 — `CHG-0258` (D-0219): `[Copy-Raw]` gives a copied reference a
  holder over its new cells, so a vector of references keeps them when it
  grows. Clarification: what both implementations do.
- 1.16.0 — `CHG-0255` (D-0217): `reclaimed-at` by anchor as well as
  extent; `[Rawptr-Of]` gives `addr-of`; `[Release]`'s `R` takes a
  zero-sized object by its anchor.
- 1.15.0 — `CHG-0254` (D-0216): `[Copy-Raw]`'s destination may be the
  cells of a live object of a plain type holding no reference, under
  `[Rawptr-Write]`'s conditions; "Root paths and raw access" names it.
- 1.14.0 — `CHG-0252` (D-0214): `foreign-held`; `[Release]` checks it
  (`diag.aliasing-conflict`), and so does `[Rawptr-Move-Out]`, whose old
  premise — no valid path at all, `diag.move-while-aliased` — neither tool
  checked: a path of the moving thread's own now ends with the object, as
  under `[Release]`; `[Rawptr-Read]`'s trusted condition speaks of another
  thread's exclusive paths; "A container's element and another thread".
- 1.13.0 — `CHG-0240` (D-0206): §1 says whose claims a safe client's
  execution reaches (the trusted library base's) and why the guarantee
  is still unconditional for it. No rule changed.
- 1.12.0 — `CHG-0174` (D-0146): `[Extern-Decl]`, disposition
  `trusted-unchecked`: a foreign function is declared `unsafe extern
  fn`, the signature's claim stated once at the declaration; calls stay
  `[Extern-Call]` inside `unsafe { }`. Breaking (source).
- 1.11.0 — `CHG-0144` (D-0121): `[Rawptr-Read-Volatile]`, `[Rawptr-Write-Volatile]`.
- 1.10.0 — `CHG-0111` (D-0096): `[Trusted-Claim-False]`: an execution
  that reaches a false `discharge: trusted` side-condition is
  unconstrained from that step on; the informative encouragement to
  report a detected false claim.
- 1.9.0 — `CHG-0039` (D-0030): `rule.trust.extern-code`, the `extern "c";`
  item naming foreign code to link, its meaning implementation-defined.
- 1.8.0 — `CHG-0031` (owner-directed): `[Rawptr-Write]` of a value that
  holds references re-attaches or establishes a reclaimed object over
  the written cells as their holder, as `[Rawptr-Move-In]` already did
  for resources. Before, a plain `Vec` element holding a reference was
  held by nothing once `push` returned, so `[Stmt-Exit]` invalidated it
  and a `Vec<ref<…>>` could not be used.
- 1.7.0 — `CHG-0030` (owner-directed): `[Reclaim]`, when it re-attaches
  an existing reclaimed object, and `[Rawptr-Move-Out]` re-key the
  object's destroy authority to the performing thread, keeping its
  `consumed` flag. Before, a re-attached object kept the authority of
  the thread that first moved it into raw storage, so a `Vec` of
  resources moved to another thread (or returned through `join`)
  faulted `diag.no-destroy-authority` when that thread dropped it.
- 1.6.0 — `CHG-0019`: `[Rawptr-Read]`/`[Rawptr-Write]`'s trusted
  conditions no longer exempt the target cells' own `reclaimed-at(addrs)`
  object from the "no live derived path reaches them" requirement —
  the exemption was never actually needed by any correct call site
  (every legitimate write targets either never-reclaimed or, after
  this record's `Vec::pop` fix, always-released cells) and its
  presence is what let a stale-but-still-referenced plain element
  survive a `pop`+`push` reuse of its slot undetected
  (`spec/AUDIT-STATUS.md` finding F-05). Now symmetric with
  `[Rawptr-Move-In]`'s already-strict "not part of any live object"
  condition.
- 1.5.0 — `CHG-0011`: `[Rawptr-Move-Out]` re-attaches lazily like
  `[Reclaim]` — after `Vec::grow` copied a buffer and released its
  reclaimed elements, `Vec::pop` of a resource element had no rule;
  `[Release]`'s trusted condition restated as the obligation
  hand-over `grow` actually performs (the 1.4.0 wording was false for
  it). Found deriving `ex.e2e-vec-nested-realloc`.
- 1.4.0 — `CHG-0010`: `[Rawptr-Read]`/`[Rawptr-Write]`'s trusted
  conditions restated over derived paths; the 1.3.0 wording ("no live
  path … conflicts") was false whenever the cells belonged to a local
  whose own binding path existed, which is every raw access to a local
  (`conf.rawptr-deref-inside-unsafe-ok`).
- 1.3.0 — `CHG-0009`: `[Reclaim]`'s trusted side-condition now says
  what its own premise already implements — the cells may be claimed
  by a *reclaimed* object (which is re-attached), only not by a live
  fresh-storage object; the 1.2.0 wording ("no other object") made the
  rule's re-attachment premise unreachable without a false assertion.
  Non-normative in the same pass: `[Reclaim]`'s subject written as
  the intrinsic is spelled (`reclaim<τ>(p)`, `spec/21` §0).
- 1.2.0 — `CHG-0007`: `FfiType`'s `unit` alternative re-spelled `void`
  to match its real surface token (`spec/22` 2.6.0) — the other
  alternatives here (`f32`, `f64`, `bool`, `rawptr<τ>`) were already
  literal tokens; `unit` was the odd one out. `FfiType`'s membership
  (which types may cross `extern`) is unchanged.
- 1.1.0 — `CHG-0001`: `extern fn` signature illustration re-spelled to
  `spec/22` 2.0.0 syntax; no rule semantics changed.
- 1.0.0 — Rewritten per D-0019 (`spec/AUDIT-2.md` B-05, B-11, B-17,
  B-20): reclaimed objects defined as persistent, re-attachable
  objects; `[Rawptr-Move-In]`/`-Out]` move resources across the raw
  boundary without forgetting or duplicating authority; `[Rawptr-Of]`,
  `[Release]`, `[Copy-Raw]` added for `spec/21`; `FfiType` restricts
  what crosses `extern`; `[Trust-Transition]` stated as the library
  pattern it is. All entities `ACCEPTED`.
- 0.2.0 and earlier — superseded.
