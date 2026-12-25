# CHG-0492 — The second memory-safety reports: `[Drop-Reads]`, the rest of a value, the world stopped, and the model removed

Status: implemented (edition 2026.121101); Update 220
Affects: `spec/08` 1.9.0, `spec/10` 1.11.0, `spec/11` 1.6.0, `spec/12` 1.38.0, `spec/13` 1.9.0, `spec/14` 1.56.0, `spec/15` 1.24.0,
`spec/18` 1.15.0, `spec/19` 1.28.0, `spec/21` 4.96.0, `spec/OVERVIEW.md` 1.3.7, `spec/ASSURANCE.md` 1.2.0, `spec/STABILITY.md` 1.1.3, `spec/22` 2.69.2, `spec/registry/diagnostics.md` 1.80.0, `spec/conformance.md` 3.335.0; `impl/front` (`typecheck.cb`,
`check.cb`, `items.cb`, `tier.cb`, `places.cb` new, `prelude.cb` generated), `impl/back` (`gen.cb`, `layout.cb`,
`literals.cb`, `native_io.cb`, `native_text.cb`, `native_vec.cb`, `passes.cb`, `state.cb`, `header.cb` generated),
`impl/cbrt` (`include/cbrt.h`, `common.h`, `plat.h`, `plat_posix.c`, `plat_win.c`, `rt.h`, `rt_init.c`, `rt_init.h`,
`rt_objs.c`, `rt_objs.h`, `rt_refs.c`, `rt_refs.h`, `rt_tables.c`, `rt_threads.c`, `tools/exports.txt`), `impl/std`
(`collections.cb`), `impl/cobc`, `impl/cobfmt`, `impl/cbparse`, `impl/model` (removed), `impl/tests/fragment` (new), `impl/tools` (`gate.py`, `manifest.py`,
`assurance.py`, `battery_stages.sh`, `asancc` new, `validate_c.py`; `certify_model.py` and `replay_model.py` removed); D-0346, D-0347.

## Why

D-0346: the 101 reports of the second memory-safety review, each fixed or made a written rule with a case. D-0347:
the executable model removed.

## What changes

| Item | Was | Now |
|---|---|---|
| a binding whose end reads (destructor, handle, guard) referring to one declared after it | accepted; the end read freed memory | `[Drop-Reads]`, refused; so is one viewing its own parts (`[Drop-Reads-Self]`) |
| a destructor's fault | the rest of the value (later fields, later elements, the buffer) abandoned; `drop(x)` could destroy `x` twice | the unwind goes on with the rest of the value, then the frame; `x` ends before its destructor |
| `exit` or an uncontained fault beside other threads | the unwind freed what they still used | the other threads stopped first; one spawned during the unwind joined at its handle's end |
| a view or slice already stale when handed to code that reads it unchecked | read in every build | validated where it is handed over (programs that keep paths) |
| a later operand freeing what an earlier one refers to | unchecked in format intrinsics, text comparisons, struct literals; certain cases never refused | D-0007's order everywhere; certain overlaps refused, possible ones the run's |
| a reference reached through what an aggregate, closure, guard or `clone` keeps | not followed by the facts | followed (`spec/14` §6) |
| a `fn` value called in place through a field or element | the argument could destroy it | `[Call-Callee-Held]`, refused |
| a callee that is a place (`f(take(f))`, `(s.f)(take(s))`, `(s.f)({ s.f = g; 1 })`, `(g.f)(release(g))`) | read before the arguments: an argument that moved or replaced it left a call of a freed closure | `[Call-Callee-Read]`: evaluated and read after the arguments, when the call is made |
| `ref<T, m> r = &v[i];` that needs no path (D-0200), beside a live exclusive slice of other elements, with every check kept | the borrow checked on the whole vector: `diag.aliasing-conflict` on a correct program | the check is on the element, as the index call's own is (D-0346 §13) |
| a holder holding views of its own field, lent whole to a callee that writes the field and then reads a view, or returns before replacing them (`show(&mut e)`) | accepted and decided; the callee read freed memory (Update 219 the same) | *Views held at a call* (`spec/14` §6): the callee's body is read for the views the holder holds; a view read after the write is refused, a field only named is the run's, a path that leaves them stale is judged as a stale call (D-0346 §14) |
| a write of a viewed field through an exclusive reference parameter, the views replaced by the next statement or never named again (`grow_n`, `outer`) | decided in Update 219 only because a parameter's referent was taken for never read again; left to the run once that was corrected | *Replaced before read* holds for the referent; it is read again only where a field that may hold views is named (D-0346 §14) |
| a closure that writes a capture, held in a `fn` local and given to a native loop (`Vec::retain(&mut d, counting)`), with every check kept | the copy of the closure the loop was given was never ended: the capture's borrow stayed live and a later read of the variable faulted `diag.aliasing-conflict` (Update 219 the same) | the loop's helper branch ends the handle it was given (D-0346 §15) |
| two copies of an exclusive slice out of one slot | two exclusive paths | `[Excl-Copy-Twice]`, refused |
| stores through `*r`, `swap`, a closure's captures, a closure as a block's value | escapes not seen | `rule.temporal.ref-escape` follows them |
| depth cut-offs (facts, closure nests, types) | answered "safe" past their bound | visited sets; "may" past a type bound |
| a path slot's 21-bit generation; a closure box's 32-bit count; its alignment | wrapped; ignored | the slot retired; 64 bits; recorded |
| shadowing and parenthesised places | could hide a binding from a rule | renamed and taken away before checking (`front/places.cb`) |
| a view of its own field held by what a reference parameter refers to | its facts dropped where paths join, not live through the parameter, not judged in a loop or at a call passing the parameter on: a decided program read a stale view | a holder as a local is (`spec/14` §6, *Through a reference parameter*): refused where the read is certain, the run's otherwise |
| a frame's object an earlier object of the frame still refers to at its end | a fault in the every-check build, none in the default | put off once, behind the earlier one (`[Block-Exit]`); the builds agree |
| a holder's own views made stale by a write `spec/14` §6 accepts | a fault at the write in the every-check build | the run is told; a stale view read faults at the read (`diag.stale-binding`) in both |
| a 100 MB array passed by value twice (GCC, x86) | a signal: the room made at the call, unprobed, past the stack's guard | `diag.stack-exhausted`: the overflow handler knows a fault taken with the stack pointer below the stack |
| a write accepted because the holder that may refer to the place is not read again | a fault at the write in the every-check build | the run is told; what that holder held is stale |
| a write of a field holding no references between a viewed field's write and the views' replacement | refused | accepted (*Replaced before read*) |
| `cobmodel` (`impl/model`), the gate's unit `model`, the tier's *modelled* | kept | removed; its sample is `impl/tests/fragment`, read by the gate's unit `fragment` (D-0347) |
| the gate | — | the `premises` unit (D-0346 §10) |

## The specification

- `spec/08`: `[Excl-Copy-Twice]`.
- `spec/10`: `rule.temporal.ref-escape`'s new escapes; `rule.temporal.drop-reads` (`[Drop-Reads]`,
  `[Drop-Reads-Self]`).
- `spec/11`: moves, an index's base and a field through a reference or guard are uses.
- `spec/12`: `clone-holds` is false for a type holding a `fn` value.
- `spec/14` §6: facts through what is kept; *Replaced before read* in statement order; *Held for sure*,
  *Passed on*, *Through a reference parameter*, *At the run*, slots, an element cleared by a later argument.
  `[Block-Exit]`: an object still referred to by an earlier one of its frame is put off once.
- `spec/13`: the call's evaluation context notes `[Call-Callee-Read]`.
- `spec/15`: `[Call-Callee-Held]`; `[Call-Callee-Read]`; a `fn` value the callee expression makes; operand order with certain overlaps.
- `spec/18` §1: the rest of a value; the world stopped; the stack during the unwind.
- `spec/19`: `[Handle-Destructor]` under the unwind.
- `spec/21`: `Vec::clear`, `Drain::drop`, `PriorityQueue::pop`, `Vec::insert`; the trusted table's lines.

## The `std` API

No public change. Private: `Vec::take_all<T>(ref<Vec<T>, exclusive>) : Vec<T>` (the elements, to a `Vec` with no
capacity; `v` left empty with its buffer).

## The runtime's entries

New: `cb_ret_push`, `cb_ret_pop`, `cb_scratch_push`, `cb_scratch_pop`. `cb_fn_box` and `cb_fn_box_plain` take the
closure's alignment as a last argument.

## Found by the release run

The first release run of this Update (`20261206_102311`) was red in eight units. What each showed, and what was done:

| Unit | Finding | Now |
|---|---|---|
| corpus | `Vec::clear` written as `drop(Vec::take_all(v))` gave `diag.destroy-while-aliased` where Update 219 gave `diag.stale-binding` (five cases) | `clear` drains what it took, element by element (`spec/21`); the five cases as before |
| corpus | new cases without a recorded run; six whose recorded text changed with this Update's rules | recorded (`cbtest record`), the C compilers agreeing |
| all-checks | three `struct_views_*` cases fault under `--all-checks` (so they do under Update 219's compiler) | closed: the run is told where a holder's own views become stale (`spec/14` §6, *At the run*); the three cases run alike in both builds |
| verify, slow-cases | `clone_deep_views_ok` takes over ten minutes where every check re-derives the state (Update 219 too) | `slow:` |
| runtime | the CBMC harness did not build beside the runtime's critical sections (`cb_crit`, the `realloc` macro) | the harness defines them; six harnesses pass |
| premises | a library's contained fault (`_try`) leaked the text an `assert` built, and the report the thread still held at the program's end | both freed (`rt_init.c`) |
| lowering | the perf guide's runner named one kernel's `perf` | it finds the installed one |
| programs | `stress/net/shutdown.cb` waited for a second interrupt it never sent (stale since an interrupt once seen stopped ending a later `accept`) | a second signaller |

## What is left

Nothing. The every-check build's false `diag.aliasing-conflict` at a write `spec/14` §6 accepts (views of a
referent's own field, replaced before read), found by this Update's first release run, is closed: the three
cases run alike in both builds.

## Verification

Filled at the gate.
