# D-0354 — A closure call lends `self` as `[Closure-Call]` says

Status: decided by the implementer on the owner's word of 2026-12-14 ("find the root cause and fix it", and the
related findings in the same push with nothing left outstanding). Implemented by `CHG-0501`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0218, D-0221, D-0239, D-0292, D-0336 §2.17
Revisits: D-0336 §2.17 (when the runtime lends a closure's `self` shared)
Affects: no rule of the language. `spec/conformance.md` 3.341.0 (one case). The runtime's `cb_call_self_fn`,
`cb_rec_ref`, `cb_hold_ref` and `cb_call_done`

## Problem

`stress/d0204/par/p5.cb` gives two threads a slice each and a shared reference to one `move` closure that
only reads its capture. It ran in the default build and under `--all-checks`, and faulted
`diag.aliasing-conflict` under `COBALTC_RECORD=full`, the record the differential oracle keeps
(`spec/ASSURANCE.md`). The fault was reported at the call or at the closure's declaration, as the threads
happened to run.

`[Closure-Call]` (`spec/15` §6, D-0221, D-0239) borrows the closure in mode `m_self`: exclusive when the
closure writes one of its captures, shared otherwise. The runtime did not implement that. A call through a
`fn` value (`cb_call_self_fn`) borrowed the box exclusively unless copies of the closure may share the box
(`fn_shareable`, D-0336 §2.17: its captures own no resource and hold no reference and no `fn` value), and
`fn_shareable` answers no under `COBALTC_RECORD=full`, where a copy is always a box of its own. One thread
cannot tell: its calls do not overlap. Two threads calling the one box through shared references can: the
second call's exclusive borrow met the reference to `self` the first call's body had recorded.

So the fault of `p5.cb` under the full record was the visible corner of a wider one. In the default build the
same program faulted as soon as the closure was not shareable although it wrote nothing:

| The closure captures, and only reads | default build | `--all-checks` |
|---|---|---|
| a `Vec` by `move` | faults | faults |
| a shared reference by `move` | faults | faults |
| a struct holding a reference by `move` | faults | faults |
| a `fn` item by `move` | faults | runs |
| another closure that only reads, by `move` | faults | runs; faults under the full record |
| a `fn` value by borrow | runs | runs; both fault under the full record |

Some of these ran on one run and faulted on the next. Each is a correct program the run refused.

## Decision

1. **A call lends `self` shared unless the closure cannot be called through a shared reference.** At the run,
   `m_self` of a boxed closure is exclusive when the closure, or a closure among its captures to any depth,
   writes its captures or holds an exclusive reference, and shared otherwise. That is the test
   `[Read-Fn-Through-Shared]` (D-0218) already makes before a `fn` value is called through a shared reference
   (`fn_exclusive_capture`), so the two agree: every call a shared reference allows lends `self` shared, and
   two threads may make it at once. A closure that holds a `fn` value is exclusive exactly when that value's
   closure is, which only the run knows; a call of it through its owner still lends `self` exclusively, as
   before, so a closure that calls a capture which writes its own captures runs as it did.
2. **It does not depend on how the record is kept.** `fn_shareable` still says when copies share a box, and
   still says no under `COBALTC_RECORD=full`; the mode of a call no longer asks it alone.
3. **The answer is found once.** A box keeps it in its flags (`FN_SELF_SHARED`, `FN_SELF_EXCL`). It cannot
   change while no closure in the box writes its captures, and a box that holds one that does is asked each
   time, as `fn_flags` asks it.
4. **The body records `self` as it was lent.** A closure's body is compiled once, and takes `self` exclusively
   unless the compiler saw that its copies may share the box. Where the caller's frame keeps no record and the
   body's does, the body records the reference on arrival (`cb_rec_ref`, D-0292); it now records it in the mode
   of the call, not the mode it was compiled with. The call notes the closure object it lent shared in the
   thread's state, and `cb_call_done` clears the note when the call returns. Where the caller's frame keeps
   its record the token already carries the mode.
5. **The compiler does not change.** No program's C changes, and the seed stays. A first version marked the
   closures the compiler can see are read-only (a box kind) and had the body take `self` shared; it could not
   cover a closure that holds a `fn` value, whose mode only the run knows, and it was withdrawn for the one
   mechanism of rule 4.

## What still faults

A closure that writes a capture it took by `move`, one that writes through an exclusive reference it captured,
and one that holds either, called through a shared reference: `diag.borrow-exceeds-source`, as before (D-0218,
D-0239). A call while an exclusive reference to the closure is live is refused before the run, as before.

## Checked

Seventeen programs (the six rows above, `p5.cb`, three that must fault, calls in one thread through a
reference held across them, copies given to two threads by value), each built with GCC and with Clang, as the
default build and with `--all-checks`, each run three times plain, under `COBALTC_RECORD=full` and under
`COBALTC_RECORD=check`: every row that should run runs every time with one output, and the three that must
fault do. `conf.closure-shared-call-two-threads` holds five of the shapes; it ran sixty times in those twelve
ways with one output.

## Not done

A closure called in place (`c(x)` on a binding of a closure's own type, not a `fn` value) still borrows it
exclusively (`call_closure_place`). No program can make two such calls overlap: a closure's own type has no
name, a generic function cannot call a value of a type parameter, and so a second thread reaches a closure
only as a `fn` value. It is left as it is.
