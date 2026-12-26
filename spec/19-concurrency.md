# CobaltC Concurrency

Status: normative artifact
Version: 1.31.0
Conforms to: `spec/02-schema.md` (Kind: Type `type.handle`,
`type.mutex`, `type.guard`; Kind: Rule, `rule.conc.*`)
Governed by: `CobaltC_Master_Instructions.md` §17 (Aliasing and
Concurrent Access), §23
Realizes: D-0003, D-0004, D-0008, D-0016, D-0017, D-0018, D-0019, D-0249

## Purpose

Threads, join handles, the one synchronization-mediated access
mode (`mutex`/`guard`), and atomic integers (§2a). Cross-thread aliasing is caught by the
checks every access already makes: `clash` (`spec/04` §2) is
thread-independent and evaluated at every access in every thread, so
a write in one thread while another thread holds a conflicting
reference is `diag.aliasing-conflict` at whichever access comes
second — regardless of timing; and an exclusive path is its own
thread's, so an access through one that another thread holds is
`diag.aliasing-conflict` too (`[Thread-Affine]`, `spec/08` §1,
D-0213). Lending a reference to a new thread or through a channel
hands the path over first (`[Thread-Lend]`). What this
artifact adds is the ability to *share* mutable state deliberately,
through a mutex whose interior is reachable only by a serialized lock.
The same property makes a path's standing local to its thread: once a
path (not lock-derived) is valid and clash-free, only its own thread's
steps can end it or make it clash, apart from a projection whose own
access faults in the other thread (`spec/08` §4, D-0188). An
implementation may rely on this to check a function's reference
arguments once, at entry, instead of at each access.
`spawn` and `join` are prelude intrinsics (`spec/21` §0), not
dedicated surface grammar (`spec/22`) — ordinary calls to `rule.conc.
spawn`/`rule.conc.join`, ever since `CHG-0008` reclassified them
alongside `drop`/`sizeof`/`allocate`. Nothing below this line changed
as a result: their reduction subjects were already call-shaped text.

## 1. Threads

### `type.handle`
**Status:** ACCEPTED

`handle<τ>`: `is-resource = true`; its built-in destructor
(`[Handle-Destructor]`, `rule.conc.join`) joins the thread. `sizeof = AddrWidth/8` (`spec/06` §7).
So `_ = spawn(f, x);` ends its handle at that statement and joins the
thread there; `--check` warns of it (`diag.handle-discarded`, a warning:
keep the handle and `join` it later).

### `rule.conc.spawn`
**Status:** ACCEPTED

    [Spawn]
        ⟨e_f, Σ⟩ →* ⟨r_f, Σ_0⟩;  callable(type-of(r_f), (τ1..τn) -> τr);  r_f is a fn value or a move closure
        ⟨e_i, Σ_{i-1}⟩ →* ⟨r_i, Σ_i⟩ left to right, e_i in place position iff is-resource(τi)
        ⟨lend(r_1 … r_n, captures(r_f)), Σ_n⟩ →^ℓ ⟨(r'_1 … r'_n), Σ'_n⟩        -- D-0213 [Thread-Lend]; r_i stands for r'_i below
        ℓ' fresh Thread;  f' fresh Frame
        ⟨establish(handle<τr>), Σ_n⟩ →^ℓ ⟨o_h, Σ'⟩                 -- rule.value-object.object-establish (resource)
        Σ'' = Σ'[ frame-stack(ℓ') := [f'], temp-scope-stack(ℓ') := [],
                  threads(ℓ') := { expr: body(r_f), handle: o_h, value: None },
                  init(o_h) := valid, storage(extent(o_h)) := represent(handle<τr>, ℓ') ]
        ⟨store(binding(p_i), r_i), Σ''_{i-1}⟩ →^{ℓ'} ⟨(), Σ''_i⟩   for i = 1..n   -- rule.fn.bind-param in ℓ';
                                                                  -- rule.resauth.transfer's ℓ2 ≠ ℓ case moves authority to ℓ'
        ────────────────────────────────────────────
        ⟨spawn(e_f, e1..en), Σ⟩ →^ℓ ⟨temp o_h, Σ''_n⟩

Each `e_i` is typed as the argument of a call of `r_f` is, `τi` its expected
type (`rule.type.expected`): a text literal where `τi` is `String` is that
`String` (D-0149), so `spawn(mirror, "fast", 40)` passes a `String` to
`mirror(String name, u64 n)` as `mirror("fast", 40)` does (CHG-0412).

    [Thread-Lend]   -- D-0213
        a_1 … a_k the exclusive paths in refs-in(r) (r a value, or a moved object's contents), in order,
        other than lock paths: a guard's token is not lent, and stays its locking thread's (D-0240)
        ⟨borrow(a_j, exclusive), Σ_{j-1}⟩ →^ℓ ⟨a'_j, Σ_j⟩   for j = 1..k        -- spec/08 [Borrow], its premises checked
                                                                         -- ([Thread-Affine], ¬clash: a second lend of
                                                                         -- a live lent path is diag.aliasing-conflict)
        ────────────────────────────────────────────
        ⟨lend(r), Σ⟩ →^ℓ ⟨r[a_j := a'_j], Σ_k[ access-paths(a'_j).thread := transit, held where a_j was,
                                               access-paths(b).thread := transit for every b ∈ kept(r) ]⟩
        kept(r) = the exclusive paths b, other than lock paths, with thread-of(b) = ℓ and one holder, that holder
            a cell of storage a part of r owns (a `Vec`'s elements, a `Box`'s contents), a cell of an object some
            a_j or some path of kept(r) reaches, or a cell of storage such an object owns; not what is reached
            only through a shared path, a mutex, or a value with several owners (`Rc`, `Arc`, `Channel`)   -- D-0356 (128)

    [Thread-Body-Done]
        Σ.threads(ℓ').expr has reduced to r_b in result form; ⟨block'(f', r_b), Σ⟩ →^{ℓ'} ⟨r_b, Σ1⟩   -- parameter frame exit
        ────────────────────────────────────────────
        Σ1[ threads(ℓ').value := r_b ];  ℓ' takes no further steps

    [Thread-Step]   outcome: unspecified { any interleaving consistent with each thread's own →^ℓ order }
        ⟨Σ.threads(ℓ).expr, Σ⟩ →^ℓ ⟨e', Σ'⟩   for any live ℓ
        ────────────────────────────────────────────
        the program steps to Σ'[ threads(ℓ).expr := e' ]

A thread is a call (`rule.fn.call`) running in its own frame and
scope stacks under a fresh label; arguments are bound exactly as for a
call (resources move, references are values), except that every
exclusive reference among them — however deep in an argument's value or a
moved argument's contents, or among a `move` closure's captures — is
first lent (`[Thread-Lend]`, D-0213): replaced by a path borrowed from it
that the new thread takes over at its first access (`spec/08`
`[Thread-Affine]`). The spawner's own copy stays valid and clashes with
the lent path until the thread is joined (`join`, `try_join`, or the
handle's end, which joins), whether or not the thread has finished by
then, and a second lend of the same
reference is a second exclusive borrow: `spawn(f, r)` twice is
`diag.aliasing-conflict` (`conf.exclusive-ref-lent-twice`), before the
first handle is joined, in every interleaving (Update 219). An
exclusive reference kept in storage an argument owns — a `Vec`'s
elements, a `Box`'s contents — or in what an exclusive reference among the
arguments reaches (`h.r`, given `&mut h`) goes with it (`kept`, D-0356,
decision 128): the storage is its one holder, so the thread that has the
container has the reference, and takes the path over at its first access.
One the spawner holds a copy of too (`r` beside `v[0]`) stays the
spawner's, and the thread's access through it faults while the spawner
runs. The arguments are bound by the
`[Spawn]` step itself, so a reference passed is held by the new thread
from `spawn` on, whether or not that thread has taken a step yet, and by
its handle after the thread finishes, until the thread is joined: what
`spawn` passed is released by the join, never by how far the thread has
run, so whether an access of the spawner meets it depends on the
spawner's own steps alone (the loans analysis gives it the same
duration: the handle holds the loans until the thread is joined,
`spec/14` §6, *Scoped lending*). The handle is a
temporary resource that the caller stores. Stored in a field of the
local whose other field the thread was lent
(`Vec::push(&mut p.workers, spawn(f, &p.queue))`), the lend is followed to
a move of that local in the same block or one inside it: on a path that
moves the local (returning it, passing it by value) before any join of
the handles, the move is `diag.move-while-aliased`, naming the line of
the `spawn`. Any write or `exclusive` borrow of the local or a part of
it on the way (which a join of the handles takes) ends the rule's
claim, and the run's checks judge the move as before. Steps of different threads
interleave arbitrarily at the granularity of `→`; each step is
atomic with respect to `Σ` (sequentially consistent). A closure passed
to `spawn` must be a `move` closure (`diag.spawn-borrow-closure`,
static), or one whose capture list is empty (`[]`, which borrows
nothing): a borrow-capturing closure would hold references into the
spawning frame with nothing but dynamic checks between them and that
frame's exit.

    [Lent-End]   disposition: checked   (D-0356, decision 126)
        ℓ ends o (`[Object-End]`, plain data or a resource), no fault or `exit` ending the program
        ∃ a. of(a,Σ) = o ∧ temporally-valid(a, Σ) ∧ a held by the handle of a thread not yet joined
        ────────────────────────────────────────────
        ⟨end-object(o), Σ⟩ ↛ diag.destroy-while-aliased

What a thread was lent does not end before the thread is joined. For a
resource this is `[Destroy-Not-Solitary]`; `[Lent-End]` asks it of plain
data too, whose end needs no `solitary` otherwise. It arises where the
handle outlives the block of the local that was lent (a handle moved to a
`Vec` declared before the block): the fault is at the lender's end, on the
lender's own steps alone, whether the thread has read the local for the
last time or not, and in the text the loans analysis refuses it where the
handle certainly stands (`conf.lent-local-ends-while-thread-reads`). A
frame's end puts off, once, an object that is still lent, below the
frame's other objects, since one of these may be the handle whose end
joins the thread. In the unwind of a contained fault (`[Fault-Contain]`)
nothing faults again: the threads that were lent the object are cancelled
and waited for, as at their handles' ends, and then it ends.

`o` is any object: a local, and an object over raw storage too — an
element of a `Vec`, the value of a `Box`, a value of a `HashMap`. Such an
object ends where it is destroyed or its cells are released, and where it
leaves its cells (`spec/20` `[Rawptr-Move-Out]`: `Vec::pop`, `Vec::clear`,
`HashMap::remove`, a push or an insert that moves the elements to a new
buffer). So an operation on a container that takes an element a thread
was lent out of its place faults there, at the lender's statement, in
every build: the thread reads what it was lent with no test of its own
(`conf.lent-elements-vec-cleared-before-join-dynamic`,
`conf.lent-element-vec-grows-before-join-dynamic`,
`conf.lent-map-value-removed-before-join-dynamic`). The unwind of the
fault leaves the other elements that are still lent as they are.

    [Handle-Result-Lost]   disposition: rejected (a binding) / checked (a container)   (report 380, D-0340)
        a binding h : handle<Result<τ, ε>> that may reach the end of its scope on some path without
        being joined, moved or returned
        ────────────────────────────────────────────
        ill-formed; diag.result-discarded (static)
        -- a handle<Result<τ, ε>> held elsewhere (a Vec's element) that ends unjoined: its end
        -- ([Handle-Destructor]) waits for the thread, and if the thread gave Err(_), faults with
        -- diag.result-discarded (dynamic)

    [Thread-Confined]   disposition: rejected
        some e_i (i ≥ 1), some capture of r_f where r_f is a closure literal or a
        closure binding of the spawning frame (or a closure binding such a closure
        captured), or the result type τr, has a type that is thread-confined
        ────────────────────────────────────────────
        ill-formed; diag.not-thread-safe (static)

A type is **thread-confined** when it is `Rc<T>` or `Weak<T>` (`spec/21`
`rule.stdlib.rc`; their counts are not synchronised), or `guard<T>` (D-0340:
a guard stays on the thread that locked it; `diag.thread-affine-moved`,
which says to pass the mutex and lock in the thread), or holds or refers to one: a
reference, slice, raw pointer, `mutex`, guard, handle or array of a
thread-confined type, and a struct or enum one of whose fields or payloads
(with its type arguments put in), or one of whose type arguments, is
thread-confined. A type parameter is not: each instantiation is checked
with its own types (`rule.type.kind`). A value of such a type reaches
another thread only through a `spawn`, since a `static` holds an atomic
alone (`spec/17` §1a′) and a `Channel`, a `mutex` or an `AtomicPtr` is
shared only by a reference a thread is given, whose type is then
thread-confined; so a value whose counts are not synchronised is only
ever touched by the thread that made it (D-0213's lending is of
references, not of counts). The static rule cannot see what a `fn` value held
in a parameter or in data has captured: a closure made elsewhere that
captured an `Rc` and reaches `spawn` as such a value is not refused when
it is compiled. The rule is completed at run time (`diag.not-thread-safe`,
dynamic): an `Rc` or `Weak` records, in its box, the thread that made it
(`rule.stdlib.rc`), and `Rc::clone`, `Rc::get`, `Rc::downgrade`, `Rc::drop`,
`Weak::upgrade`, `Weak::clone` and `Weak::drop` fault with
`an Rc made in another thread` when the running thread is another, whatever
type of closure, field or channel carried the handle there. So a count that
is not synchronised is touched by one thread only, in every program that
runs. (`Arc<T>` is the handle that may cross.)

**Depends on:** D-0016, D-0019, rule.fn.call, rule.fn.bind-param,
rule.value-object.object-establish, rule.resauth.transfer,
rule.fn.closure
**Affects:** state.threads, state.frame-stack, state.temp-scope-stack,
state.objects

### `rule.conc.join`
**Status:** ACCEPTED

    [Join]
        ⟨e, Σ⟩ →* ⟨place a, Σ1⟩ with of(a) = o_h : handle<τ>, e in place position;  ℓ' = value-at(handle<τ>, …)
        Σ1.threads(ℓ').value = r_b ∉ {None, taken}            -- blocks (no step) until the thread is done
        Σ1' = Σ1[ threads(ℓ').value := taken,                  -- the joiner claims the result (state.threads)
                  authority(ℓ, destroy, o) := {consumed: false}, authority(ℓ', destroy, o).consumed := true
                      for o ∈ objs-in(r_b) with (ℓ', destroy, o) ∈ dom(Σ1.authority) ]
                                                                -- re-keys the result's own top-level authority
                                                                -- (if any) from the worker to the joiner, exactly
                                                                -- as rule.resauth.transfer's ℓ2 ≠ ℓ case does for
                                                                -- rule.conc.spawn's argument-passing direction
        ⟨destroy(a), Σ1'⟩ →^ℓ ⟨(), Σ2⟩                         -- rule.resauth.destroy; [Handle-Destructor] finds the
                                                              -- result taken and discards nothing
        ────────────────────────────────────────────
        ⟨join(e), Σ⟩ →^ℓ ⟨r_b, Σ2[ objects(o).temp-scope := current-scope(ℓ,Σ2) for o ∈ objs-in(r_b),
                                    access-paths(a').temp-scope := current-scope(ℓ,Σ2) for a' ∈ refs-in(r_b) with held-by = ∅ ]⟩

    [Handle-Destructor]   -- the built-in destructor of handle<τ>, run by rule.resauth.destroy when a handle
                          -- is dropped or swept without join; ℓ is the thread running this destructor
                          -- (the one destroying the handle — possibly, but not necessarily, ℓ');
                          -- under [Fault-Unwind] a thread ℓ' that the unwinding thread spawned during the
                          -- unwind still runs, and this destructor waits for it (D-0346 §4, report I05)
        Σ.threads(ℓ').value ≠ None                           -- blocks until done
        ────────────────────────────────────────────
        if Σ.threads(ℓ').value = r_b ≠ taken:  authority(ℓ, destroy, o) := {consumed: false},
                                               authority(ℓ', destroy, o).consumed := true
                                                   for o ∈ objs-in(r_b) with (ℓ', destroy, o) ∈ dom(Σ.authority)
                                                   -- re-keyed to the destroying thread first, exactly as [Join]
                                               — then r_b is discarded: objs-in(r_b) destroyed/ended as temporaries
                                                 of the current statement scope, and threads(ℓ').value := taken
        if Σ.threads(ℓ').value = taken:        nothing ([Join] already claimed r_b)

`join` consumes the handle (it is `destroy`), waits for the thread,
and hands its result to the joiner's statement as a temporary or
value — re-keying the result's own top-level destroy authority to the
joiner's thread first if the result is a resource, since authority is
granted to whichever thread established the object
(`rule.value-object.object-establish`), which for a value returned out
of a spawned thread's body is the worker, not the joiner. Destroying a
handle any other way — `drop(h)` or automatic sweep at block exit —
also waits for the thread, re-keys the same way, and discards the
result: a thread can never outlive the frame that owns its handle,
which is what lets `rule.temporal.ref-escape` and the dynamic checks
treat references passed to threads like references passed to any
other call. Waiting is blocking, not failure: the absence of a step
is not `↛`; a wait that can never end is `[Deadlock]` (§4).

    [Join-Failed]   -- D-0204
        Σ1.threads(ℓ').value = failed(d)                        -- its fault contained (spec/18 [Fault-Contain])
        ────────────────────────────────────────────
        ⟨join(e), Σ⟩ ↛ d                                         -- raised again in the joiner, at d's own location;
                                                                 -- [Handle-Destructor] likewise, unless the destroying
                                                                 -- thread is unwinding, or cancelled ℓ' and d is
                                                                 -- diag.thread-cancelled (then the failure is discarded)

A failed thread's failure is raised again wherever its handle is joined or
ends, so a program that never asks for failures as values fails as a whole,
one scope at a time. `std::try_join(h) : Result<R, ThreadFailure>`
(`spec/21` §3c) asks: it waits as `join` does and gives the failure as a
value, taking it, so the handle raises nothing. `std::is_finished(&h)` tells
whether the thread has ended -- with a result or a failure -- without
waiting: how a supervisor finds which threads to take. A `ThreadFailure`
gives the report the program would have printed (`text`) and the
diagnostic's name (`diagnostic`).

**Order at an unwind** (D-0210). When a contained fault `d` unwinds a
frame that owns a handle, the thread is cancelled first
(`[Fault-Contain]`'s `Σ_2`), the handle's destructor then waits for it
(`[Handle-Destructor]`), and the failure it reports — its own, or
`diag.thread-cancelled` — is discarded (`[Join-Failed]`'s exception): the
unwinding thread's result is `failed(d)`, its own fault, and nothing else
is raised (`conf.thread-failure-handle-end-in-unwind`). A thread
unwinding a fault that is not contained — the main thread's,
`[Fault-Unwind]` — destroys a handle without waiting (`spec/18` §1), and
a failure the handle holds is discarded the same way: the program reports
the fault that began the unwind (`conf.failed-handle-in-main-unwind`). A
failed or cancelled thread has no result: whatever it had built was
destroyed in its unwind; `join` raises its failure, `try_join` returns it.

**Depends on:** rule.resauth.destroy, D-0008, D-0016, D-0019, D-0204
**Affects:** state.threads, state.objects

### `rule.conc.cancel`
**Status:** ACCEPTED

    [Cancel]   -- D-0204; cancel is a prelude intrinsic (spec/21 §0)
        ⟨e, Σ⟩ →* ⟨v, Σ1⟩,  v = a_h : ref<handle<τ>, shared>;  ℓ' = the thread a_h's handle names
        ────────────────────────────────────────────
        ⟨cancel(e), Σ⟩ →^ℓ ⟨(), Σ1[ cancelled(ℓ') := true ]⟩

    [Cancelled-Wait]   disposition: checked
        cancelled(ℓ') ∧ contained(ℓ', Σ) ∧ ℓ' is waiting, or begins to, in [Join], [Lock], a channel's
        [Send] or [Recv], `sleep`, or a socket's wait (spec/21 §2l), and is not unwinding a contained fault
        ────────────────────────────────────────────
        that wait ↛ diag.thread-cancelled   in ℓ'                 -- contained like any fault (spec/18)

A thread is asked to stop, and does at its next wait: the fault unwinds it
(its destructors run, its own threads are cancelled in turn), and its result
is the failure. A thread not waiting runs on until it waits or ends -- a
cancelled thread that never waits finishes its work. A thread lent an
exclusive reference is never cancelled (`contained` is false): stopping it
would leave the data it was changing half-changed. Cancelling a thread that
has ended changes nothing.

**Cancellation points** (D-0210). The waits `[Cancelled-Wait]` names are
the only ones: `[Join]` (and `std::try_join`, which waits as `join` does),
`[Lock]`, a channel's `[Send]` and `[Recv]` (and the waits inside
`Channel::recv_timeout_ms`), `sleep`, a socket's wait, and a read of
standard input that waits for its next bytes (`read_line`, `stdin_read`,
`read_all`: report 332; on Windows a console's read is seen to be cancelled
at its next input event). Any other call outside the program — a file, a
child process (`spec/21`) — is not a wait of the rules: a thread inside one
is cancelled when it next waits, or finishes its work. A cancelled thread that holds a lock unwinds through
`[Guard-Drop]` like any faulting thread, and the mutex is poisoned
(`[Fault-Contain]`'s `Σ_1`): what it was changing may be half-changed
(`conf.thread-cancelled-holding-guard`).

**Depends on:** rule.conc.spawn, rule.conc.join, rule.fail.fault-unwind, D-0204
**Affects:** state.threads

## 2. Mutex

### `type.mutex`, `type.guard`
**Status:** ACCEPTED

`mutex<τ>`: `is-resource = true`; a struct-like object whose layout is
one field, `inner` of type `τ`, plus `sizeof(usize)` of implementation state
(`outcome: impl-defined` for the extra cells' meaning; they are never
read by any rule). Its built-in destructor destroys `inner`
(`destroy-composite`). `guard<τ>`: `is-resource = true`; values are
lock-path tokens; built-in destructor `[Guard-Drop]`.

### `rule.conc.lock`
**Status:** ACCEPTED

    [Mutex-New]                                               -- the construction spec/21 §0's `Mutex::new` names
        ⟨e, Σ⟩ →* ⟨r, Σ1⟩, e in place position iff is-resource(τ)
        ⟨establish(mutex<τ>), Σ1⟩ →^ℓ ⟨o, Σ2⟩;  ⟨store(sub(o, inner, τ), r), Σ2⟩ →^ℓ ⟨(), Σ3⟩
        ────────────────────────────────────────────
        ⟨Mutex::new(e), Σ⟩ →^ℓ ⟨temp o, Σ3[ init(o) := valid, sync((o, ε)) := unlocked ]⟩

    [Lock]
        ⟨e, Σ⟩ →* ⟨v, Σ1⟩,  v = a_m : ref<mutex<τ>, shared>;  m = place(a_m, Σ1) = (o, p)   -- D-0310
        sync-state(m, Σ1) = unlocked                          -- blocks (no step) while locked-by(ℓ'), ℓ' ≠ ℓ
        a_g ∉ dom(Σ1.access-paths)
        ────────────────────────────────────────────
        ⟨lock(e), Σ⟩ →^ℓ
            ⟨temp o_g, Σ2⟩
            where Σ2 = Σ1 with: sync(m) := locked-by(ℓ);
                  access-paths(a_g) := { target: sub-range(o, p·inner), of: o, type: τ, mode: exclusive,
                                         thread: ℓ, valid: true, formed-at: this-event,
                                         frame: current-frame(ℓ,Σ1), temp-scope: current-scope(ℓ,Σ1), base: a_m, held-by: ∅ };
                                       -- base := a_m: the locking reference and its ancestors (the mutex's
                                       -- owning binding) are ancestors of the lock path, not competitors
                  o_g established as a guard<τ> resource object (object-establish) with
                    storage represent(guard<τ>, a_g), init valid, and a_g.held-by := {o_g}
                    -- the derived held-by (spec/04 §1) agrees: a guard value's refs-in is {a_g} (D-0240)

    [Lock-Reentrant]   disposition: checked   sync-state(m, Σ1) = locked-by(ℓ)   ⟨lock(e), Σ⟩ ↛ diag.mutex-reentrant-lock

    [Lock-Poisoned]   disposition: checked   -- D-0204
        sync-state(m, Σ1) = poisoned(ℓ')                      -- ℓ' held the lock when its fault was contained
        ────────────────────────────────────────────
        ⟨lock(e), Σ⟩ ↛ diag.mutex-poisoned

    [Guard-Deref]
        ⟨e, Σ⟩ →* ⟨place a_gd, Σ1⟩ or ⟨temp o_g, Σ1⟩,  of type guard<τ>     -- e in place position (spec/13 §1): a guard is a
                                                                            -- resource and is never read as a value
        a_g = value-at(guard<τ>, Σ1.storage, target(a_gd,Σ1))  (resp. extent(o_g,Σ1))    -- spec/06 [Repr-Guard]
        ────────────────────────────────────────────
        ⟨*e, Σ⟩ →^ℓ ⟨place a_g, Σ1⟩                                          -- a place expression; spec/09 §2

    -- `g.f` and `g[i]` are `(*g).f` and `(*g)[i]`: spec/16 [Guard-Auto-Deref] (D-0064)

    [Guard-Drop]   -- built-in destructor of guard<τ>, run by rule.resauth.destroy
        ────────────────────────────────────────────
        Σ[ sync(m) := unlocked   if Σ.sync(m) = locked-by(ℓ') for some ℓ',
           access-paths(a_g).valid := false ]
                                 -- m: the place of the mutex whose `inner` a_g targets (D-0310)
                                 -- D-0215: a poisoned(ℓ) that [Fault-Contain] set before the unwind
                                 -- that runs this destructor is left as it is

    lock-derived(a, Σ)        ≝  some path in ancestors(a, Σ) was formed by [Lock]
    sync-exempt(a, m, a', Σ)  ≝  (lock-derived(a) ∧ ¬lock-derived(a') ∧ mode(a') = shared)
                                ∨ (lock-derived(a') ∧ ¬lock-derived(a) ∧ m = shared)

`lock` takes a shared reference to a mutex — which any number of
threads may hold — and yields a guard owning an exclusive root path
into the mutex's interior; the interior is reachable through no other
path (a mutex has no projections), and at most one lock path is live
at a time (`[Lock]` blocks otherwise), so accesses through it can
never race. `sync-exempt` is the one extension to `clash`
(`spec/04` §2): a lock-derived path and a shared path that is not
lock-derived do not conflict with each other — whether the shared path
is to the mutex or to an aggregate around it (a struct with a `mutex`
field, shared between threads by reference; `CHG-0072`), it can reach
nothing inside the mutex, which only a lock reaches. Two lock-derived
paths are checked as any two paths are. The mutex's serialization is what
`synchronized(a1, a2, o, Σ)` (`inv.concurrency-validity`) means
beyond D-0004's baseline. Everything else is unchanged: destroying or
moving a mutex while a guard is live is `diag.destroy-while-aliased`/
`diag.move-while-aliased` (`solitary` fails); a guard is released by
`drop` or at its owner's block exit (D-0008, RAII); a reference reached
through a guard (`&*g`, `&(*g).f`, a view or slice of its `String` or
`Vec`) that is used after the guard ends — `drop(g)`, `g`'s block's end,
or the end of the statement for the temporary guard of `&*lock(&m)` — is
refuted, `diag.destroy-while-aliased` (static; `spec/14` §6
`rule.control.frame-references`, whose temporary `lock(&m)` is, holding
no reference): unlocked, the interior is another thread's to change, and
the next lock's write may free what it refers to. Where the text leaves
it open (the reference came back from a call that may have given another,
or was stored on one path), the run decides it at the guard's end, in
every build: `[Guard-Drop]` faults with `diag.destroy-while-aliased`
while a path that is no root is live (valid and held) on the interior, on
a part of it, or on an object in storage the interior owns — an element
of its `Vec`, the value of its `Box`, at any depth through the values it
owns, not through an `Rc` or `Arc` — and its holder is outside the
interior (`conf.guard-ends-reference-into-element-live-dynamic`,
`conf.guard-ends-reference-from-map-returned-dynamic`,
`conf.guard-dropped-entry-reference-live-dynamic`,
`conf.guard-ends-reference-to-value-perhaps-live-dynamic`). The holders
inside the interior do not count: a value's views of its own elements
stay locked with it (`conf.guard-ends-value-views-itself`). Locking a mutex
the same thread already holds is a fault, not a deadlock. A guard
destroyed by the unwind of a contained fault (`spec/18` `[Fault-Contain]`,
which poisons every mutex the thread holds before it unwinds) leaves the
mutex `poisoned`: `[Guard-Drop]` unlocks a mutex that is `locked-by` a
thread and leaves a `poisoned` one as it is, so the next `lock` meets `[Lock-Poisoned]`
(`conf.mutex-poisoned`, D-0215). The state belongs to the mutex's place and
goes with its value (D-0310): a poisoned mutex moved to another binding or
into a field stays poisoned, and a mutex `Mutex::new` makes is unlocked,
whatever was in its storage before (`conf.mutex-poison-follows-the-value`).

A guard's value is its lock path's token (`spec/04` `refs-in`, D-0240), so
the object holding the guard is what holds the lock path, as `[Lock]` sets
it. A guard is a resource and may be moved, into a struct or to a spawned
thread; its lock path is not lent (`[Thread-Lend]`): it stays the locking
thread's, and the thread it was moved to faults on accessing through it
while the locking thread runs (`[Thread-Affine]`,
`conf.guard-moved-to-thread`). Ending the guard there, untouched, releases
the mutex (`[Guard-Drop]`), whichever thread ends it
(`conf.guard-moved-to-thread-and-dropped`).

Sharing a mutex between threads is by `ref<mutex<τ>, shared>`; a
thread holding such a reference cannot outlive the mutex's frame
(§1 `[Handle-Destructor]`). A thread that must outlive that frame owns
its share of the mutex through an `Arc` (`spec/21` §3′, D-0259), a
strong handle it carries with it and drops when it is done. A single
integer shared this way is better
an `Atomic` (§2a). A weak memory model is not provided (`spec/22` §5).

**Depends on:** D-0004, D-0008, D-0018, inv.concurrency-validity,
rule.alias.borrow, rule.resauth.destroy,
rule.value-object.object-establish
**Affects:** state.sync, state.access-paths, state.objects

## 2a. Atomics

### `rule.conc.atomic`
**Status:** ACCEPTED (D-0249)

`Atomic<τ>` (`spec/21` §3c″) is a `resource` struct of `std` with one
field, private to `std`, of an integer type τ of at most 64 bits. `std`
names the field only to construct the atomic; every other access is one of
the operations below, written in `std` over the std-only intrinsic
`atomic_op(a, op, x, y)`. Each operation is **one step**, so the total
order sequential consistency asks for is the interleaving `[Thread-Step]`
already defines: every thread sees every atomic operation on every atomic
in that one order. No ordering weaker than that is provided.

    atomic-cell(o, Σ) ≝ sub(o, ⟨the field⟩, τ)      -- the integer's cells; no access path ever targets them

    [Atomic-Op]
        ⟨e, Σ⟩ →* ⟨v, Σ1⟩,  v = a : ref<Atomic<τ>, m>;  o = of(a)
        ⟨x, Σ1⟩ →* ⟨x', Σ2⟩;  ⟨y, Σ2⟩ →* ⟨y', Σ3⟩                -- values of τ
        temporally-valid(a, Σ3);  ¬clash(a, shared, Σ3) with a's ancestors excluded;  [Thread-Affine] for a
        old = value-at(τ, Σ3.storage, atomic-cell(o, Σ3));   (new, r) = op(old, x', y') per the table below
        ────────────────────────────────────────────
        ⟨atomic_op(e, op, x, y), Σ⟩ →^ℓ ⟨old, Σ3[ storage(atomic-cell(o, Σ3)) := represent(τ, new) ]⟩     -- one step

    [Atomic-Overflow]   disposition: checked
        op ∈ {4, 5};  old ± x' ∉ represented-domain(τ)
        ────────────────────────────────────────────
        ⟨atomic_op(e, op, x, y), Σ⟩ ↛ diag.arith-overflow        -- nothing is stored

The fault names the call, the amount and the value held, and the result
outside τ: `` `Atomic::fetch_sub` of 3 from 1: 1 - 3 is outside `u32` (0 to
4294967295) ``, the caret under the call (report 375).

| op | `std` | `new` |
|---|---|---|
| 0 | `Atomic::load` | `old` (nothing is written) |
| 1 | `Atomic::store` | `x` |
| 2 | `Atomic::swap` | `x` |
| 3 | `Atomic::compare_exchange` | `y` if `old = x`, else `old` |
| 4, 5 | `Atomic::fetch_add`, `fetch_sub` | `old + x`, `old − x` (`[Atomic-Overflow]` when outside τ) |
| 6, 7 | `fetch_add_wrapping`, `fetch_sub_wrapping` | `old ± x` modulo `2^bitwidth(τ)` (`rule.arith.alt`) |
| 8, 9, 10 | `fetch_and`, `fetch_or`, `fetch_xor` | `old & x`, `old \| x`, `old ^ x` |

The operand `a` is checked as a **shared access** of the atomic: an
operation while another path (another thread's included) holds the atomic,
or an aggregate around it, exclusively is `diag.aliasing-conflict`, as any
read would be, and lending is unchanged (`[Thread-Lend]`). The operation
forms **no access path** into the atomic: it reads and writes
`atomic-cell` directly, as `[Lock]` changes `sync` without a path. Because
no path ever targets those cells, nothing can clash with the write and no
read can see a value half written. This is the second route, beside a
mutex's lock, by which a shared reference reaches mutation
(`rule.alias.read-through-shared`). A `static` atomic (`spec/17` §1a′,
D-0258) is reached by every thread by name, with nothing lent: the one
datum a thread reaches without being given it, and the operations through
`&NAME` are checked as these are; `synchronized` (`spec/04` §2) counts two
atomic operations on one atomic as synchronized.

An `Atomic` is a resource without a destructor: it moves and is never
copied, so `*r` through a shared reference does not copy one out
(`conf.atomic-copy-out-through-shared`), and moving or destroying it while a
reference to it lives is `diag.move-while-aliased` /
`diag.destroy-while-aliased`. `Atomic::new` asserts `sizeof<τ>() ≤ 8`
(`rule.module.static-assert`): `Atomic<u128>` is
`diag.static-assert-failed` (static). Its layout is its field's
(`rule.agg.layout`): `sizeof = alignof = sizeof(τ)` for every τ allowed.

**Pointers and booleans** (D-0253). `AtomicPtr<τ>` is the same with a
`rawptr<τ>` cell: ops 0 to 3 only, comparing addresses (`[Eq-Rawptr]`);
storing an address and loading one are safe, and reading through it is
`unsafe` as for any `rawptr`. `AtomicBool` is a plain struct of `std` over an
`Atomic<u8>` holding 0 or 1, so its operations are that atomic's.

**Waiting** (D-0253). Each atomic `o` has a wake count `wake(o)` in
`state.sync` (`wake-count(n)`, `spec/04`), 0 when the atomic is made.
`Atomic::wait` reads it, checks the value, and sleeps until it changes;
`notify_one` and `notify_all` add one to it. `std`'s `Barrier`,
`Semaphore` and `Once` (`spec/21` §3c‴, D-0260) are wait loops over these
rules and nothing else.

    [Atomic-Wake-Read]
        a as in [Atomic-Op]                      -- the same checks: a shared access, temporally valid
        ────────────────────────────────────────────
        ⟨atomic_wait_op(a, 0, _), Σ⟩ →^ℓ ⟨wake(o, Σ), Σ⟩          -- one step

    [Atomic-Wait]
        a as in [Atomic-Op];  wake(o, Σ) ≠ s
        ────────────────────────────────────────────
        ⟨atomic_wait_op(a, 1, s), Σ⟩ →^ℓ ⟨wake(o, Σ), Σ⟩          -- no step while wake(o, Σ) = s

    [Atomic-Notify]
        a as in [Atomic-Op];  op ∈ {2, 3}
        ────────────────────────────────────────────
        ⟨atomic_wait_op(a, op, _), Σ⟩ →^ℓ ⟨n, Σ[ sync(o) := wake-count(n) ]⟩,  n = wake(o, Σ) + 1

    [Atomic-Fence]   ⟨cpu_op(0), Σ⟩ →^ℓ ⟨(), Σ⟩     -- one step; see below
    [Spin-Hint]      ⟨cpu_op(1), Σ⟩ →^ℓ ⟨(), Σ⟩     -- one step; a schedule may pass the turn here

A waiting thread takes no step, as for `[Lock]` and `[Join]`; `std`'s
`Atomic::wait(a, v)` loops — read the count, return if `a` no longer holds
`v`, wait for the count to change — so it returns only once it has seen
another value, and a notification between its check and its wait changes
the count it waits on, so none is lost. An implementation may let one
atomic's notification raise the counts of others (the tools share 256
counts among all atomics): a waiter woken so checks its value and waits
again, never returning early. `notify_one` wakes at least one waiter; both
tools wake every waiter, which is permitted for the same reason. A wait
that can never end is `[Deadlock]` (§4): an atomic wait is the end of a
chain of waits, as a channel's is, and the main thread waiting alone on an
atomic is `[Deadlock]` too (`[Channel-Deadlock]` stays the channel's).

`[Atomic-Fence]` changes nothing the rules can see: every step is already
sequentially consistent. It is an implementation obligation for what the
rules do not see: raw and volatile accesses and foreign code (`spec/20`)
are ordered across it as by C's `atomic_thread_fence(memory_order_seq_cst)`.
`[Spin-Hint]` is the processor's pause.

**Depends on:** D-0249, D-0253, rule.alias.borrow, rule.alias.thread-affine, rule.arith.alt, rule.arith.checked,
rule.module.static-assert, inv.concurrency-validity
**Affects:** state.storage, state.sync (`wake-count`)

## 3. Channels

### `rule.conc.channel`
**Status:** ACCEPTED

`Channel<T>` (D-0063) is a resource type of `std`, written in CobaltC
over `mutex` (`spec/21` §3c, `rule.stdlib.channel`): a queue of at most
`cap` values of type `T`, shared between threads by
`ref<Channel<T>, shared>` as a mutex is. Its state is `(q, closed)`: the
values in it, oldest first, and whether it is closed.

    [Channel-New]
        ⟨Channel::new(cap), Σ⟩ → ⟨temp o, Σ'⟩, o a Channel<T> with q = [], closed = false,
        holding at most cap values                                             when cap ≥ 1
        (the storage for q grows as values are queued, to cap at most; none is made up front,
        report 378, so a large cap costs nothing until it is used)
    [Channel-Zero-Capacity]   disposition: checked   cap = 0   ⟨Channel::new(cap), Σ⟩ ↛ diag.channel-zero-capacity

    [Send]   -- v is first lent: v := lend(v) ([Thread-Lend], D-0213; std's body: lend_places(&mut v))
        closed = false, |q| < cap:   ⟨Channel::send(ch, v), Σ⟩ → ⟨Ok(()), Σ'⟩ with q := q · [v]   (v moved in)
        closed = true:               ⟨Channel::send(ch, v), Σ⟩ → ⟨Err(v), Σ⟩                     (v given back)
        closed = false, |q| = cap:   no step: blocks until another thread changes the channel

    [Recv]
        q = [v] · q':                ⟨Channel::recv(ch), Σ⟩ → ⟨Some(v), Σ'⟩ with q := q'          (v moved out;
                                     access-paths(a).temp-scope := current-scope(ℓ, Σ) for a ∈ refs-in(v)
                                     with held-by = ∅, as [Join] does for a result, D-0219)
        q = [], closed = true:       ⟨Channel::recv(ch), Σ⟩ → ⟨None, Σ⟩
        q = [], closed = false:      no step: blocks until another thread changes the channel

    [Close]
        ⟨Channel::close(ch), Σ⟩ → ⟨(), Σ'⟩ with closed := true                 (already closed: unchanged)

    [Channel-Destroy]   -- its destructor
        the values of q are destroyed, oldest first; then the channel's own state

    [Channel-Deadlock]   disposition: checked
        [Send] or [Recv] blocks in the main thread while no spawned thread is running
        ────────────────────────────────────────────
        ↛ diag.channel-deadlock

Each step is taken under the channel's lock (`[Lock]`), so the steps of
different threads on one channel are serialized. Blocking is the
absence of a step, as for `[Lock]` and `[Join]`: not failure, and a
waiting thread's step is taken once another thread's `send`, `recv` or
`close` makes one possible. When several threads wait, which one
proceeds is `outcome: unspecified`. A value sent is received at most
once, in the order it was sent relative to the other values of that
channel. The main thread waiting alone is `[Channel-Deadlock]`; any other wait
that can never end is `[Deadlock]` (§4, D-0204).

**Depends on:** D-0063, rule.conc.lock, rule.conc.spawn, rule.conc.join,
rule.resauth.destroy, rule.stdlib.channel
**Affects:** the channel's state

## 4. The guarantee

### `rule.conc.guarantee`
**Status:** ACCEPTED

What every program without `unsafe` (`spec/20`) can rely on when it runs
threads, gathered from the rules above. Each clause is a consequence of
them; the rule adds none, but states what an implementation must not
depart from, whatever it proves in advance or runs in parallel.

    [Conc-Interleaving]   outcome: unspecified { which interleaving }
        every execution of the program is a sequence of steps of its threads, each step
        one `→^ℓ` of `[Thread-Step]`, atomic with respect to Σ: sequentially consistent

    [Conc-No-Race]
        a1 an access of thread ℓ1 and a2 an access of thread ℓ2 ≠ ℓ1 to overlapping cells of one
        object, at least one of them a write, neither ordered after the other by `[Join]`,
        `[Lock]`/`[Guard-Drop]` of one mutex, or `[Send]`/`[Recv]` of one value
        ────────────────────────────────────────────
        the later of the two is `↛ diag.aliasing-conflict` (or a stale or moved-from diagnostic
        when the earlier ended the object), whatever the timing: there is no data race

    [Conc-Defined]
        every step of every interleaving is defined: an access that is not permitted is a
        diagnostic, never undefined behaviour

    [Conc-Checks-Omitted]   -- an implementation obligation
        an implementation may leave out a check (a `discharge: static` proof, `spec/03`) only where
        it cannot fail in any interleaving of any thread's steps

    [Deadlock]   disposition: checked   -- D-0204
        thread ℓ waits ([Join], [Lock], a channel, [Atomic-Wait]) and either
          (a) its wait closes a cycle: following each wait to the thread it waits on -- a joined thread,
              a mutex's holder -- comes back to ℓ, no thread on the way being cancelled; or
          (b) every live thread waits on another thread, a mutex, a channel or an atomic, none on the
              clock, a socket or input, and none can end its wait -- and ℓ is one member of a cycle as in
              (a), if there is one; otherwise ℓ is each thread at the end of a chain of waits (one waiting
              on a channel or an atomic, not on a thread or a mutex), whose failures then reach the threads waiting on it
              through [Join-Failed] and [Lock-Poisoned]
        ────────────────────────────────────────────
        that wait ↛ diag.deadlock   in ℓ                   -- contained like any fault (spec/18)

`[Conc-No-Race]` holds because a path's standing is local to its thread
(Purpose): what one thread holds, another thread's access finds in
`clash`, and a reference passed to `spawn` is held from the spawn
(§1). An exclusive reference copied into two threads would be one path
`clash` cannot tell from itself; `[Thread-Affine]` (`spec/08`, D-0213)
keeps every exclusive path to one thread, and `[Thread-Lend]` gives a
thread a path of its own for each one it is handed. Which of two permitted outcomes a run shows can depend on timing:
what a thread received through a channel, or borrowed itself, it holds
only until it lets it go (at the latest when it finishes), so an access
that would conflict with it while held is permitted after. What `spawn`
passed is not of that kind: its handle holds it until the join (§1), so
an access of the spawner that meets it faults or not by the spawner's own
steps, whatever the timing. An implementation
shows only permitted outcomes; which it shows depends on its schedules
(`cobc --explore` tries several). Deadlock is not ruled out, but it is diagnosed:
`[Deadlock]` faults a thread whose wait closes a cycle, and, when every
thread waits and none can go on, one of a cycle or the ends of the chains
of waits -- so the outcome does not depend on timing; the main thread
waiting alone on a channel remains `[Channel-Deadlock]`; a thread asleep
on the clock can go on, so a wait on it is no deadlock
(`conf.channel-wait-sleeper`). Which member of a
cycle closes it can depend on timing (a thread holding a mutex joins a
thread that waits for it: either wait may come second); the program's
outcome need not, since the member's failure reaches the others through
`[Join-Failed]` and `[Lock-Poisoned]` (`conf.lock-join-cycle`,
`conf.mutex-poisoned-second-waiter`, D-0210). Because the
fault is contained, a deadlocked pair of handlers in a server is reported
and the server goes on.

What is not decided: a wait on a channel while another thread is in a
call outside the program (a socket, input, the clock). That thread may
send once its call returns, and which threads can reach a channel is not
known at run time, so such a wait is never a deadlock, however long it
lasts. A program that must not wait forever there says how long it will
wait (`Channel::recv_timeout_ms`), or a supervisor `cancel`s it;
`--explore` (both tools) finds orders that leave a thread waiting.

**Depends on:** inv.concurrency-validity, rule.conc.spawn,
rule.conc.join, rule.conc.lock, rule.conc.channel, D-0203
**Affects:** none (a statement of what the rules above establish)

## Change Log

- 1.31.0 — `CHG-0510` (D-0356, decision 136): §1: a guard's end faults while a reference into the mutex's value, or into storage that value owns, is live and held outside it; `[Lent-End]` holds for objects over raw storage and for an object leaving its cells.
- 1.30.0 — `CHG-0508` (D-0356, decisions 126 and 128): `[Thread-Lend]` hands over the exclusive references kept in storage an argument owns or an exclusive one reaches (`kept`); before, they stayed the spawner's and a thread's use of one faulted. Permissive. `[Lent-End]` (new): an object lent to a thread by its `spawn`, plain data included, does not end before the thread is joined: `diag.destroy-while-aliased` at the lender's end. Before, a plain local ended in silence and the thread read what was no longer there.
- 1.29.1 — `CHG-0508` (D-0356): §1 says by loans how long a thread's handle holds what the thread was lent. No rule changed.
- 1.29.0 — `CHG-0502` (D-0355): §1: a thread handle stored in a field of the local whose other field the thread was lent: a move of that local before a join is `diag.move-while-aliased`, naming the `spawn`.
- 1.28.0 — `CHG-0492` (D-0346): `[Handle-Destructor]` under `[Fault-Unwind]` or `exit` waits for a thread the unwinding thread spawned during the unwind (I05); the other threads are stopped (`spec/18` §1). Clarification.
- 1.27.0 — `CHG-0491` (D-0345): §1, §4: what a `spawn` passes stays lent until the thread is joined, whether or not it has finished.
- 1.26.0 — `CHG-0489` (D-0343): `Atomic::fetch_sub`/`fetch_add`'s fault names the call, the amount, the value held and the result's range, the caret under the call (375); `[Channel-New]` makes no storage up front, the queue grows to `cap` (378).
- 1.25.0 — `CHG-0483` (D-0340): `[Handle-Result-Lost]`: a `handle<Result<…>>` binding that may end unjoined is refused, one in a container that ends unjoined after `Err` faults (380); a guard is thread-confined, `diag.thread-affine-moved` (390); report 313's refusal covers element places (381).
- 1.24.0 — `CHG-0480` (D-0337): a spawn of a closure capturing nothing needs no `move` (320); `_ = spawn(…)` is warned of (`diag.handle-discarded`, 302); a lone waiting thread has its own deadlock message (321); reading standard input is a wait `cancel` ends (332); a second interrupt ends a program under `watch_interrupts` (331).
- 1.23.0 — `CHG-0476` (D-0333): `[Thread-Confined]`: the run-time completion — an `Rc` or `Weak` used in a thread other than its maker's faults, `diag.not-thread-safe` (bug 031).
- 1.22.0 — `CHG-0475` (D-0332): `[Thread-Confined]` (new): `spawn` refuses an `Rc` or `Weak`, or a value that holds or reaches one (`diag.not-thread-safe`); after `[Guard-Drop]`, a reference through a guard ends with the guard.
- 1.21.2 — `CHG-0459` (D-0326): an aside named the retired interpreter `coby` beside `cobc`; it names `cobc` alone. Editorial.
- 1.21.1 — `CHG-0412`: `[Spawn]`'s arguments are typed as a call of the function's are, so a text literal where a `String` is declared is that `String` (D-0149), as the implementations' own message already said (`conf.spawn-text-literal-string-argument`).
- 1.21.0 — `CHG-0411` (D-0310): `[Mutex-New]`, `[Lock]`, `[Lock-Reentrant]`, `[Lock-Poisoned]` and `[Guard-Drop]` name the mutex's place (`place(a_m, Σ)`), whose state goes with its value.
- 1.20.0 — `CHG-0322`, `CHG-0323` (D-0259, D-0260): §2 a thread outlives the frame through an `Arc`; §2a the waiting primitives are wait loops.
- 1.19.0 — `CHG-0320` (D-0258): §2a a `static` atomic is reached by every thread by name.
- 1.18.0 — `CHG-0311` (D-0253): §2a `AtomicPtr`, `AtomicBool`, `[Atomic-Wake-Read]`, `[Atomic-Wait]`,
  `[Atomic-Notify]`, `[Atomic-Fence]`, `[Spin-Hint]`; `[Deadlock]` counts a wait on an atomic.
- 1.17.0 — `CHG-0306` (D-0249): §2a `rule.conc.atomic`, `[Atomic-Op]`, `[Atomic-Overflow]`; atomics leave §2's list of what is not provided.
- 1.16.0 — `CHG-0289` (D-0240): `[Thread-Lend]` lends no lock path; `[Lock]`'s note; a guard moved to another thread.
- 1.15.1 — `CHG-0279` (D-0233): Purpose names `[Thread-Affine]` and `[Thread-Lend]`.
- 1.15.0 — `CHG-0258` (D-0219): `[Recv]` moves the value into the
  receiver's statement: its unheld paths are re-stamped to the receiver's
  scope, as `[Join]` does, so the sender's statement exit does not end a lent
  path the receiver has taken. Clarification: what both implementations do.
- 1.14.0 — `CHG-0251` (D-0213): `[Thread-Lend]`; `[Spawn]` lends the
  exclusive references among its arguments and captures, `[Send]` those in
  the value it carries; §4 says why `[Conc-No-Race]` needs
  `[Thread-Affine]`.
- 1.13.0 — `CHG-0253` (D-0215): `[Guard-Drop]` unlocks a mutex that is
  `locked-by` a thread and leaves a `poisoned` one as it is: it stays poisoned
  through the unwind of a contained fault, as `[Fault-Contain]`,
  `[Lock-Poisoned]` and the rows that rely on them always assumed.
- 1.12.0 — `CHG-0248` (D-0210): §1 names the cancellation points and
  the order at an unwind that owns a handle (cancel, wait, discard the
  failure; the frame's fault is the result), and that a failed thread has
  no result; §4 says which member of a cycle `[Deadlock]` faults. Six
  conformance cases. No rule changed.
- 1.11.2 — `CHG-0245` (D-0207): `rule.conc.cancel` depends on
  `rule.fail.fault-unwind`, where `[Fault-Contain]` is stated, not on a
  `rule.fail.fault-contain` that does not exist. No rule changed.
- 1.11.1 — `CHG-0234` (D-0204): `[Deadlock]` (b) without a cycle faults the
  ends of the chains of waits, so its outcome does not depend on timing; §4
  says which waits are not decided.

- 1.11.0 — `CHG-0233` (D-0204): `[Join-Failed]`; `[Handle-Destructor]`
  raises a failure nobody took, and during a contained fault's unwind
  cancels its thread first; `rule.conc.cancel` (`[Cancel]`,
  `[Cancelled-Wait]`); `[Lock-Poisoned]`; `[Deadlock]` in §4.

- 1.10.0 — `CHG-0232` (D-0203): §4 (new) `rule.conc.guarantee` states
  what threads can rely on (`[Conc-Interleaving]`, `[Conc-No-Race]`,
  `[Conc-Defined]`) and what an implementation may omit
  (`[Conc-Checks-Omitted]`). §1 says that `[Spawn]` binds the parameters
  itself, so a reference passed is held from the spawn. No other rule
  changed.

- 1.9.0 — `CHG-0216` (D-0188): Purpose notes that a path's standing is
  local to its thread (`spec/08` §4). No rule changed.

- 1.8.1 — `[Handle-Destructor]` under `[Fault-Unwind]` (`spec/18` §1): no wait for the
  thread, which takes no further steps. Clarification; `conf.fault-with-live-thread`.

- 1.8.0 — `CHG-0074` (D-0064): `[Guard-Deref]` notes `spec/16`
  `[Guard-Auto-Deref]`.
- 1.7.0 — `CHG-0073` (D-0063): §3 (new) `rule.conc.channel`.
- 1.6.0 — `CHG-0072` (D-0063): `sync-exempt` exempts a lock-derived
  path from every shared path that is not lock-derived, not only from
  shared references of type `mutex<_>`; a struct holding a mutex can be
  shared between threads by reference.

- 1.5.0 — `CHG-0015`: `[Join]`/`[Handle-Destructor]` re-key a
  resource-typed thread result's top-level destroy authority from the
  worker thread to the destroying thread. `authority` is keyed by
  `Performer` (`spec/04`), granted to whichever thread established the
  object (the worker, for a value returned out of a spawned body); with
  nothing to transfer it, a joiner or an automatic handle sweep could
  never actually destroy a resource-typed thread result —
  `[Destroy-No-Authority]` would fire on the very first attempt. No
  existing conformance case exercised a resource-typed thread result
  (`conf.spawn-join-value` and every other `spec/19` case return
  `i32`), so the fix changes no existing outcome; found deriving
  `conf.spawn-join-resource-result`. `objs-in(r_b)` for a plain value
  is empty, so both added clauses are vacuous whenever the result is
  not a resource.
- 1.4.0 — `CHG-0010`: `[Guard-Deref]` restated over a place or
  temporary guard result (its operand is a place position, `spec/13`
  1.5.0); the 1.3.0 form read the guard as a value, which
  `[Read-Resource-Rejected]` forbids.
- 1.3.0 — `CHG-0009`: `[Join]` claims the thread's result
  (`threads(ℓ').value := taken`) before destroying the handle, and
  `[Handle-Destructor]` discards a result only if it is still
  unclaimed. As written in 1.2.0, `[Join]` invoked `destroy`, whose
  `[Handle-Destructor]` discarded `r_b`'s temporaries — the very
  objects `[Join]` then returned — while the rule's own comment called
  the destructor "a no-op". Non-normative in the same pass:
  `[Mutex-New]` moved under the `rule.conc.lock` heading that
  `spec/21` §0 cites for it; `type.handle`'s destructor citation
  corrected from `[Join]` to `[Handle-Destructor]`.
- 1.2.0 — `CHG-0008`: noted that `spawn`/`join` are now classified as
  prelude intrinsics (`spec/21` §0) rather than dedicated `spec/22`
  grammar. No rule in this file changed — `[Spawn]`/`[Join]`'s
  reduction subjects were already call-shaped text, unaffected by the
  reclassification.
- 1.1.0 — `CHG-0001`: mutex layout description rephrased in prose to
  avoid a colon-bracket shape that could be misread as surface
  struct-literal syntax; no rule semantics changed.
- 1.0.0 — Rewritten per D-0018/D-0019 (`spec/AUDIT-2.md` B-13, B-17):
  per-thread stacks; `[Spawn]` yields a temporary handle and binds
  parameters via `store` in the new thread; `[Join]` and the handle
  destructor both wait, so no thread outlives its handle's frame;
  `[Lock]` produces a guard resource owning a lock path, with
  `sync-exempt` as the sole extension to `clash`; reentrant lock
  diagnosed. All entities `ACCEPTED`.
- 0.3.0 and earlier — superseded.
