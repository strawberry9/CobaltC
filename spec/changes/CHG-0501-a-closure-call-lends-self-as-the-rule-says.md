# CHG-0501 — A closure call lends `self` as `[Closure-Call]` says (D-0354)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.121403); Update 227
Implements: D-0354
Affects: `spec/conformance.md` 3.341.0; `impl/cbrt/src/rt_refs.c`, `impl/cbrt/src/rt.h`; one new case. No rule
changes, and no change to the compiler: no program's C changes.

## What changed

1. **`cb_call_self_fn`** lends a boxed closure's `self` shared unless the closure, or one among its captures
   to any depth, writes its captures or holds an exclusive reference (`fn_self_shared`, over
   `fn_exclusive_capture`, the test of D-0218). Before, it was shared only where copies share the box
   (`fn_shareable`), which excludes a closure that owns a resource, holds a reference or holds a `fn` value,
   and every closure under `COBALTC_RECORD=full`. The answer is kept in the box's flags (`FN_SELF_SHARED`,
   `FN_SELF_EXCL`).
2. **`cb_rec_ref` and `cb_hold_ref`** record a closure's `self`, arriving with a light token in a body that
   keeps its record, in the mode the call lent it (`TState.self_shared`, set by `cb_call_self_fn`, cleared by
   `cb_call_done`), not the mode the body was compiled with.
3. **`conf.closure-shared-call-two-threads`**: two threads call one closure through shared references, for a
   closure that captured a plain value, a `Vec`, a shared reference, a `fn` item and another closure.

## Found by

The open item of `stress/keptpaths/LOG.md`: `stress/d0204/par/p5.cb` faulted `diag.aliasing-conflict` only
under `COBALTC_RECORD=full`. The cause was not in the full record: read-only closures that own a resource or
hold a reference or a `fn` value faulted the same way in the default build (D-0354's table).

## Also in this Update

- `CHG-0500`'s evidence is recorded: the owner ran the new `boot` on Windows 7 and on Linux, and the bootstrap
  workflow of Update 226 was green on its three machines.
- `proofs/` was looked at again on the owner's word and is kept as it is: `impl/tools/proofcover.py --check`
  reports no row without a step or a reason, `lake build` passes with no `sorry`, the gate's `fragment` unit
  replays the runtime's runs through its machine, and this change touches no rule it covers.

## Evidence

The standard gate on the commit (the run is named in the commit message). Before it: D-0354's seventeen
programs in twelve ways each, and the conformance directories `08`, `15` and `19` under GCC and Clang.
