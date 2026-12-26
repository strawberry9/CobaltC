# CobaltC Error and Failure Semantics

Status: normative artifact
Version: 1.16.2
Conforms to: `spec/02-schema.md` (Kind: Rule, `rule.fail.*`)
Governed by: `CobaltC_Master_Instructions.md` §17, §23
Realizes: D-0008, D-0009, D-0204

## 1. Fault termination

### `rule.fail.fault-unwind`
**Status:** ACCEPTED

    [Fault-Unwind]
        ⟨e, Σ⟩ ↛ d   in thread ℓ                        -- any rule's diagnostic judgment
        ℓ is the main thread, or ¬contained(ℓ, Σ)
        f_0 = the bottom frame of Σ.frame-stack(ℓ)
        Σ' = unwind-to(f_0, (), Σ)                       -- rule.control.unwind, thread ℓ only
        ────────────────────────────────────────────
        ⟨program, Σ⟩ ↛↛ terminate(d, Σ')

    [Fault-Contain]   -- D-0204
        ⟨e, Σ⟩ ↛ d   in a spawned thread ℓ,  contained(ℓ, Σ)
        Σ_1 = Σ[ sync(m) := poisoned(ℓ)  for every mutex place m with sync(m) = locked-by(ℓ) ]   -- D-0310
        Σ_2 = Σ_1 with every handle ℓ's frames own cancelled ([Cancel])
        Σ' = unwind-to(f_0, (), Σ_2)                    -- as [Fault-Unwind], thread ℓ only; a handle's
                                                        -- destructor there waits ([Handle-Destructor])
        ────────────────────────────────────────────
        the program steps to Σ'[ threads(ℓ).value := failed(d) ];  ℓ takes no further steps

    contained(ℓ, Σ)  ≝  ℓ was lent no exclusive reference -- none among the arguments `[Spawn]` bound in ℓ
                         (or the captures of the closure it runs), and ℓ has locked no mutex whose interior
                         type may hold one (an exclusive reference or slice, or a closure, in a field, payload,
                         element or type argument: a channel of them is such a mutex), and ℓ has taken over no
                         exclusive path by [Thread-Affine] (spec/08: one in transit, or one whose thread had
                         ended; D-0237) -- and the program is not already terminating

A `checked` fault is fatal (D-0009). The faulting thread unwinds every
statement scope and frame it has open — running every destructor
D-0008 would run on ordinary exit, so that resources with effects
outside the process (files, locks, OS handles) are released — and the
program terminates reporting `d`. Other threads take no further
steps; their frames are not unwound (their resources are abandoned —
the process is ending, and a second unwind could itself fault). An
implementation stops every other thread before the unwind's first
destructor runs, so that no destructor ends a value another thread is still
using (D-0346 §4; a thread inside the runtime's own critical section stops
at its end). What such a thread holds a reference to, or may hold one to, is
left as it is, as `exit` leaves it (`spec/15` `[Terminate-Exit]`): it may be
half-changed (D-0356, decision 132). A value being returned when a destructor
of the returning frame faults is destroyed with the rest. A thread that the unwinding thread spawns during the unwind
(a destructor's) is not stopped: its handle's end joins it (report I05).
Nor is one such a thread spawns in turn. Each runs as a thread of its own:
whatever ran before the stop is stopped for good and is given none of this
work, so the destructor's join ends
(`conf.fault-unwind-destructor-spawns-after-join-dynamic`).
Running out of stack during the unwind ends the program with
`diag.stack-exhausted` (report N02). A
destructor that faults during the unwind does not stop it: its fault is
reported after `d`, and the unwind goes on with the next destructor, so
every one runs (`conf.fault-unwind-first-fault`). The next destructor is
the rest of the value being destroyed first: a struct's later fields, a
`Vec`'s later elements (each handle among them still waiting for its
thread) and its buffer, then the next binding (D-0346 §3,
`conf.vec-element-destructor-fault-rest-destroyed`,
`conf.vec-of-handles-fault-waits-for-the-rest`). `drop(x)` ends `x` before
its destructor runs, so a fault in that destructor never destroys `x` again
(report A15). An unwind for a
stack exhausted (`spec/15` `[Call-Stack-Exhausted]`) runs its
destructors as any other does -- except when the stack ran out inside a
destructor (one that calls itself for each level of a long chain, or a
long chain of `Rc`s that still have `Weak` handles, which is not destroyed
in a loop): then the program ends
with that fault alone and no destructor runs, since the unwind would end
again the values whose destruction was under way (report 337). A
`handle` the unwinding thread destroys therefore does not wait for its
thread (`[Handle-Destructor]`, `spec/19` §1): that thread takes no
further steps, so the wait could never end; its result is abandoned
too.
D-0204: a spawned thread's fault is contained to that thread
(`[Fault-Contain]`) unless it was lent an exclusive reference: that thread
unwinds as above, but the program goes on. Any mutex it held is poisoned
(`spec/19` `[Lock-Poisoned]`), since its interior may be half-changed; the
threads it started are cancelled and waited for as its handles end (and
so is a thread whose `join` the fault interrupted, the handle having been
given to that `join`: report 312); its
result is the failure, which `[Join-Failed]` raises again in whoever joins
it, and `std::try_join` hands over as a value. No code continues past a
failed check in a state the check protected: what the failed thread was
changing was its own, or is poisoned, and a thread lent exclusive access to
another's data is not contained -- its fault ends the program as before.
A destructor that faults while a contained fault unwinds its thread ends
the program: both faults are reported, the thread's own first (report 277).
So is a thread that comes to hold such access otherwise (D-0237): one that
accesses through an exclusive reference it was not lent at `spawn` -- in a
`Vec` moved to it, returned by a thread it joined -- takes the path over
(`[Thread-Affine]`), and from then on it is neither contained nor
cancelled.
The main thread's fault always ends the program.
The same unwind, ending in `ok(s)` instead of `d`, is `exit(s)`
(`rule.fn.program` `[Terminate-Exit]`, D-0150). `↛↛` is never a premise
of any rule (`spec/01` §2.5a): there is no
catching. A contained failure is not caught either: the thread that faulted
ends, and only its result -- at the thread's boundary, where `join` or
`try_join` takes it -- carries the failure on.

**Depends on:** D-0008, D-0009, rule.control.unwind

### `rule.fail.certain-fault-refused`
**Status:** ACCEPTED

    [Certain-Fault-Refused]   -- D-0340
        P a program;  π a path through a function of P (the branches it takes, the rounds of
        each loop, the schedule of its threads) on which a rule's side condition is false for
        every value and every schedule the static facts (`rule.control.flow-analysis`) allow
        at the point the path reaches
        the side condition's check is one whose diagnostic d is a fault ([Fault-Unwind]):
        an arithmetic fault (`spec/06`), an access, alias or validity fault (`spec/08`,
        `spec/10`), a resource fault (`spec/07`), a thread's (`spec/19`), a lost `Result`
        ────────────────────────────────────────────
        P is rejected with d (static), at the point π reaches

A fault that is certain once a path is taken is a compile-time error,
never left to the run-time record: the program is wrong as written, and
only its input or its threads' timing decide whether it shows. It is
refused even when whether the path runs depends on input (an `if` whose
one branch returns a reference to a local; a loop's second round that
overwrites a live resource; a thread lent the same exclusive element
twice), because a test that does not take that path would ship a
function that faults whenever it does. The run-time check (`checked`,
`spec/04`) stays only for what is uncertain: a value the static facts
do not know (an index read from input, a reference chosen from a
container by a run-time value, the variant an `Option` returned by a
call holds), where some executions of the path fault and others do not.

The program's own stop is not a fault in this sense: `exit`,
`assert(false)`, a call to a `: never` function and a failed `requires`
the program wrote are what it asks for, judged by their own rules
(`rule.fn.program`, §1a, D-0317).

Each place a rule's discharge reads "dynamic (static where constant)"
(`spec/06`) or "static where visible" means this: the static form is
taken wherever the facts decide the side condition, the dynamic form
only where they do not.

**Depends on:** D-0340, rule.control.flow-analysis, rule.fail.fault-unwind

## 1a. Assertions

### `rule.fail.assert`
**Status:** ACCEPTED

`assert` (D-0065) is a function of `std` taking a condition and, as
`static_assert` does, an optional message — here a format and its
arguments, as `printf`'s (`spec/21` §2f):

    assert(c)                ≡  if (!(c)) { assert_fail(); }
    assert(c, f, a1, …, an)  ≡  if (!(c)) { assert_fail(format(f, a1, …, an)); }

    [Assert]
        ⟨c, Σ⟩ →* ⟨true, Σ1⟩
        ────────────────────────────────────────────
        ⟨assert(c, f, a1, …, an), Σ⟩ → ⟨(), Σ1⟩          -- a1 … an are not evaluated

    [Assert-Fail]   disposition: checked
        ⟨c, Σ⟩ →* ⟨false, Σ1⟩;  ⟨format(f, a1, …, an), Σ1⟩ →* ⟨text, Σ2⟩
        ────────────────────────────────────────────
        ⟨assert(c, f, a1, …, an), Σ⟩ ↛ diag.assert-failed, reporting text   -- then [Fault-Unwind];
                                                                            -- assert(c): no text

    [Assert-Ill-Formed]   disposition: rejected
        there is no condition; c is not of type bool; or f and a1 … an fail
        [Format-Invalid] or [Format-Arg-Mismatch] (spec/21 §2f)
        ────────────────────────────────────────────
        ill-formed; diag.type-mismatch (diag.format-invalid for the format)

The condition is evaluated exactly once, always: there is no mode in
which assertions are left out. The message is formatted, and its
arguments evaluated, only when the condition is false. A failed
assertion is a fault like any other (`[Fault-Unwind]`): destructors run,
the program ends reporting `diag.assert-failed` with the call's location
and the message. `static_assert` (`spec/17` §1b) is the same check made
before the program runs, for a constant condition.

**What a failure shows** (D-0322). A condition `p && q` is two assertions,
`assert(p, f, …)` then `assert(q, f, …)`: `q` is evaluated only when `p`
holds, as `&&` evaluates it, and the failure reported is the first false
term's. A condition (or a term) that compares two operands `l ⊙ r`, `⊙` one
of `==`, `!=`, `<`, `<=`, `>`, `>=`, both of an integer type, `f32`, `f64`
or `bool`, outside a generic function's body, is evaluated as

    { τl a = l; τr b = r; if (!(a ⊙ b)) { assert_fail(format("assertion failed: %v ⊙ %v", a, b)); } }

or, with a message, `format(f ++ " (%v ⊙ %v)", a1, …, an, a, b)`, where `τl`
and `τr` are the operands' types (a literal's taken from the other operand,
as `⊙` takes it). Each operand is evaluated exactly once, the left before the right, as `⊙` evaluates them, so the assertion
does what it did; only the text of a failure is longer. The same holds
(D-0355, finding 092-1) for operands of the other types `%v` prints, outside a
generic body and neither a reference: `str`, `StringView`, an enum of
plain values (shown by its variant's name), each bound by value as above;
and `String`, bound by value when the operand makes it (a call, a
literal) and shown as `&a`, or, when the operand is a local or a field of
one, bound as `ref<String, shared> a = &l;` and compared as `*a`. A left
operand that is a local (or a field of one) of these types is bound after
the right one, where `⊙` reads it (Update 220, B08). An element, or a
place reached through a reference, of a type other than a scalar is not
bound, and its failure reports what `[Assert-Fail]` says. Any other
condition reports what `[Assert-Fail]` says.

**Depends on:** D-0065, rule.fail.fault-unwind, rule.stdlib.format

## 1b. Test runs

### `rule.test.run`
**Status:** ACCEPTED (D-0230)

A *test run* of a program (`cobc --unittest --run FILE.cb`; implementation-defined
how it is asked for) runs the program's tests (`spec/17` `rule.module.unittest`) in place of its
`main`. A program that has no `main` may be test-run. It runs them in the order of its text: a
file-backed module's tests come where the module is declared, so the modules a program declares before
its own items are tested first. Each test runs as the body of a spawned thread whose failure is contained
(`spec/19` [Fault-Contain]), and the run waits for each to end before starting the next:

    ⟨test t⟩  ≡  try_join(spawn(t))    -- t's body as a function of no parameters

A test passes when its thread ends without failing. When it fails, by a failed `assert`, any other
fault, or cancellation, its scopes unwind as a contained fault's do and the run goes on to the next
test. The run writes one line per test to standard output: `test FILE:LINE NAME ... ok`, or `FAILED`
followed by the fault's report. A final line gives the counts. The run then ends with status 0 when
every test passed and 1 otherwise. A run may be asked to run only the tests whose name contains a given
text. A text that no test's name contains is refused before anything runs, with status 1.

**Depends on:** rule.module.unittest, rule.conc.spawn, [Fault-Contain], D-0230

## 2. `Result` propagation

### `rule.fail.propagate`
**Status:** ACCEPTED

    e?  ≡  propagate(e)                                  -- spec/22 §2

    [Propagate]
        ⟨e, Σ⟩ →* ⟨r, Σ1⟩,  r : Result<τ, E>                -- either variant: the match below decides
        ────────────────────────────────────────────
        ⟨propagate(e), Σ⟩ → ⟨match (r) { Ok(v) : v, Err(err) : return Err(err) }, Σ1⟩
            where a temporary r ends (rule.value-object.object-end) as soon as the arm has bound
            its payload, rather than at [Stmt-Exit] (D-0060)

    [Propagate-Err-Mismatch]   disposition: rejected
        the enclosing function's return type is not Result<_, E'> with E' = E
        ────────────────────────────────────────────
        ill-formed; diag.propagate-outside-fallible-context

    [Propagate-Option]                                   -- D-0130
        ⟨e, Σ⟩ →* ⟨o, Σ1⟩,  o : Option<τ>,  the enclosing function returns Option<τ'>
        ────────────────────────────────────────────
        ⟨propagate(e), Σ⟩ → ⟨match (o) { Some(v) : v, None : return None }, Σ1⟩
            where a temporary o ends as soon as the arm has bound its payload (as above)

    [Propagate-Option-Mismatch]   disposition: rejected
        o : Option<τ>, and the enclosing function's return type is not an Option
        ────────────────────────────────────────────
        ill-formed; diag.propagate-outside-fallible-context

`e?` is sugar for the `match` shown (`rule.agg.match`), which is why
it consumes a resource-bearing `Result` exactly as a `match` does and
why the early return reuses `rule.fn.return` unchanged. One difference
from a written `match` (D-0060): when `r` is a temporary it ends at the
`?`, not with its statement, whatever it owns. Its payload has been
taken, and nothing can name the rest; so `match (peek(p)?)` holds only
the reference `?` produced, not a copy of it inside the `Result` too. A
binding that holds a resource (`x?`, `x : Result<String, E>`) is used by
value, as an argument is: it is moved, and consumed whichever variant it
holds (D-0273); a later use of it is a use after a move. A binding that
holds no resource is read and stays, and a field or element holding a
resource is not moved out (`diag.move-out-of-field`). The error
type must match the enclosing function's declared error type exactly
(D-0006); convert first with `Result::map_err` (`spec/21` §0).

`?` on an `Option` (D-0130) gives the payload of `Some`, or returns
`None` from a function that itself returns an `Option`: the common case
of checked arithmetic (`checked_add(start, n)?`) and of a chain of
lookups in an `Option`-returning helper. Nothing converts between the
two: in a function returning a `Result`, `Option::ok_or(o, e)?` names the
error to return (D-0114), and a `Result`'s `?` in an `Option`-returning
function is `[Propagate-Err-Mismatch]` as before.

**Depends on:** rule.agg.match, rule.fn.return, D-0006, D-0009, D-0060, D-0130

## Change Log

- 1.16.2 — `CHG-0510` (D-0356, decision 136): a thread spawned while the program ends runs on a thread of its own; a fault where a function ends is reported at its closing brace.
- 1.16.1 — `CHG-0508` (D-0356, decision 132): §1: the unwind leaves what a stopped thread may hold a reference to, and ends a value being returned.
- 1.16.0 — `CHG-0502` (D-0355): §1a: a failed `assert` of a comparison shows both operands for text and enums of plain values too. The stack exhausted inside a destructor: the example is a destructor that calls itself, since `Rc` and `Arc` chains end in a loop.
- 1.15.0 — `CHG-0492` (D-0346): `[Fault-Unwind]`'s next destructor is the rest of the value whose destructor faulted (its later fields and elements, its buffer); `drop(x)` ends `x` before its destructor; other threads are stopped before the unwind's first destructor, a thread spawned during the unwind is joined at its handle's end; the stack running out during the unwind is `diag.stack-exhausted` (D07, D08, A15, I01, I05, N01, N02). Clarification.
- 1.14.0 — `CHG-0483` (D-0340): `rule.fail.certain-fault-refused` `[Certain-Fault-Refused]`: a fault certain once a path is taken is refused statically; the run-time check is for what is uncertain.
- 1.13.0 — `CHG-0480` (D-0337): both faults are reported when a destructor faults during a contained thread's unwind (277); cancel of a supervisor blocked in `join` cancels the child (312); stack exhaustion while destroying an `Rc` chain is one fault (337).
- 1.12.0 — `CHG-0479` (D-0336): a destructor that faults during the unwind no longer stops it (170); the unwind after a stack exhausted runs its destructors (166); `[Print-Reader-Gone]`: standard output whose reader is gone ends the program as `exit(1)` (102); the threads still running when `main` ends are waited for (134).
- 1.11.1 — `CHG-0459` (D-0326): an aside named the retired interpreter `coby` beside `cobc`; it names `cobc` alone. Editorial.
- 1.11.0 — `CHG-0448` (D-0322): §1a, what a failed assertion shows: a `&&`
  condition tested term by term, and a comparison of two scalars reported
  with both values.
- 1.10.0 — `CHG-0411` (D-0310): `[Fault-Contain]`'s `Σ_1` poisons each mutex place the thread holds.
- 1.9.0 — `CHG-0360` (D-0273): §2 `x?` moves a binding that holds a resource.
- 1.8.0 — `CHG-0286` (D-0237): `contained(ℓ, Σ)` requires that ℓ took over no exclusive path; prose.
- 1.7.0 — `CHG-0274` (D-0230): §1b, test runs: `rule.test.run`.

- 1.6.1 — `CHG-0234` (D-0204): `contained` names the other way a thread is
  lent another's data: locking a mutex whose interior may hold an exclusive
  reference (a channel of them).

- 1.6.0 — `CHG-0233` (D-0204): `[Fault-Contain]`: a spawned thread's fault,
  unless the thread was lent an exclusive reference, ends that thread
  alone; `[Fault-Unwind]` keeps the main thread's fault and the others.

- 1.5.3 — `[Fault-Unwind]`'s prose: a handle destroyed by the unwind does not wait
  for its thread (found by a server showcase, 2026-10-05: both tools hung instead
  of reporting the fault). Clarification.
- 1.5.2 — `CHG-0178` (D-0150): `[Fault-Unwind]`'s prose points to
  `[Terminate-Exit]`, the same unwind ending in `ok(s)`.
- 1.5.1 — `CHG-0158` (D-0134): `Result::map_err` (was `map_err`).
- 1.5.0 — `CHG-0153` (D-0130): `[Propagate-Option]` and
  `[Propagate-Option-Mismatch]`: `?` on an `Option` in a function
  returning an `Option`.
- 1.4.0 — `CHG-0075` (D-0065): §1a (new) `rule.fail.assert`.
- 1.3.0 — `CHG-0068` (D-0060): `[Propagate]` ends a temporary operand at
  the `?`.
- 1.2.0 — `CHG-0010`: `[Propagate-Ok]` renamed `[Propagate]` and its
  `discriminant = Ok` premise dropped — as written, no rule reduced
  `e?` on an `Err` value, so `conf.propagate-err` had no derivation;
  the desugaring's `match` already handles both variants.
- 1.1.0 — `[Propagate-Ok]`'s desugaring target re-spelled: mandatory
  parentheses around the `match` scrutinee (`CHG-0003`, missed for
  this file in that pass) and `:` instead of `=>` for the arms
  (`CHG-0005`). No rule semantics changed — `?`'s desugaring into a
  `match` is unaffected.
- 1.0.0 — Rewritten (`spec/AUDIT-2.md` B-13, B-17, B-20):
  `[Fault-Unwind]` per thread over `rule.control.unwind`; `?` given
  surface syntax and defined as a `match` desugaring; `map_err` moved
  to the library (`spec/21` §0) as an ordinary generic function. All
  entities `ACCEPTED`.
- 0.3.0 and earlier — superseded.
