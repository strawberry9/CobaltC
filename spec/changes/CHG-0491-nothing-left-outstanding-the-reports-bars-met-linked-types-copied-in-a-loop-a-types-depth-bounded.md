# CHG-0491 — Nothing left outstanding: the reports' bars met, linked types copied in a loop, a type's depth bounded

Status: implemented (2026-11-30); Update 219
Affects: `spec/12` 1.37.0, `spec/14` 1.55.0, `spec/16` 1.41.0, `spec/17` 2.23.1, `spec/19` 1.27.0, `spec/21` 4.95.0,
`spec/22` 2.69.1, `spec/OVERVIEW.md` 1.3.6, `spec/STABILITY.md` 1.1.2, `spec/IMPLEMENTATION-NOTES.md`,
`spec/registry/diagnostics.md` 1.79.0, `spec/conformance.md` 3.334.0 (54 rows, one removed); `impl/front`
(`typecheck.cb`, `check.cb`, `items.cb`, `parser.cb`, `derive.cb`, `modres.cb`, `prelude.cb` generated),
`impl/back` (`gen.cb`, `bodies.cb`, `deepclone.cb` new, `natives.cb`, `native_channel.cb`, `native_vec.cb`,
`layout.cb`, `state.cb`, `header.cb` generated, and the values work's files), `impl/cir` (`values.cb`, `pfold.cb`,
`pemit.cb`, `proto.cb`, `typer_place.cb`, `reach.cb`, `pprog_stack.cb`, `rt.cb` generated), `impl/cbrt`
(`rt_alloc.c`, `rt_refs.c`, `rt_objs.c`, `rt_threads.c`, `rt_lock.c`, `rt_init.c`, `rt_tables.c`, `fileio.c`,
`io.h`, `plat.h`, `plat_posix.c`, `plat_win.c`, `rt.h`, `include/cbrt.h`, `tools/exports.txt`,
`tools/sigcheck.py`), `impl/std` (`memory.cb`), `impl/model`; `book/`; `htmlguide/`; `CARD.md`; `README.md`;
`showcase/README.md`; `proofs/README.md`; `impl/STATUS.md`; D-0345.

## Why

D-0345 §1: the owner's instruction of 2026-11-29 that after this Update nothing is outstanding, and what D-0344 §3,
D-0343 §3 and `impl/STATUS.md`'s known gaps listed.

## What changes

| Item | Was | Now |
|---|---|---|
| generic bodies | `sum<T>(&[1, 2])`, `&a` of `array<T, N>`, `Vec::from_slice<T>(&[])` refused; `max(x, 2.0)` refused for `T: number` | accepted, typed in each instantiation; `[Coerce-Slice-Literal-Generic-Disagree]` removed |
| array lengths | `sizeof` of a type parameter and a size cycle: a gap; a cycle through two types crashed the compiler | rules: `[Array-Length-Constant]`, `[Array-Length-Type-Param]`, `[Array-Length-Self-Size]` |
| 392 | a callee that stores views of its argument's own field and writes the field after: left to the run, which faulted | refused at the check per path; views replaced or only measured decided; a call through a `fn` value given an own struct exclusively the run's (a decided program read freed memory) |
| 385 | 100,000 closure jobs about 300 ms with one worker, four workers about three times as long | one worker about 53 ms, four about 60 ms; waits sleep in the kernel on a word |
| entry points, `--lib` | a race when a C thread arrived; every lock paid by the first thread | the first thread runs unlocked behind a door until a C thread arrives |
| what a `spawn` passes | lent until the thread finished (two cases depended on the machine's load) | lent until the thread is joined (`spec/19` §1) |
| allocator beside threads | one shared path once a thread had started | each thread's own lists; cross-thread frees bounded |
| 401 | a reading thread 1.20 times the main thread; with several readers a long line went in parts to other threads | 0.89 (GCC), 0.92 (Clang); a line in progress is its thread's |
| 376 | 1.12 (GCC), 1.21 (Clang) | 1.039 and 1.124; the rest a rule of the design (D-0345 §2.7) |
| a thread's stack overflow | reported inside the signal handler | reported outside it (x86-64 Linux) |
| a `Vec` or channel of `fn` dropped | about 3,300 instructions a slot | about 10 for an empty slot |
| derived `clone` and destruction of linked types | recursion to the depth (a million links exhausted the stack); per-type source loops | the recursion while the stack is shallow, then the runtime's loop; destruction in one loop |
| very deep types | `Some(` 100,000 deep compiled in hours | `[Type-Depth]`: at most 64 type constructors, `diag.type-too-deep` |
| values | three quarters of the operands nodes; the fold read statements by their tokens | every operand a node; the fold on the nodes, no tokens |
| `fn` values | a named function's `fn` value 2.5 times the literal; a closure in a `fn` local about ten times | within 5% of the literal in the native loops |
| a contained fault | a temporary that frees memory alone, made before a later faulting part, leaked | its entry in the body's table: freed |
| a fault's report | its text left allocated (LeakSanitizer) | freed after it is written |

## The specification

- `spec/12`: `rule.type.depth` `[Type-Depth]` (§2a); `[T-Bound-Literal]` covers a floating-point literal;
  `[Coerce-Slice]`, `[Coerce-Slice-Literal]`, `[Coerce-Slice-Literal-Borrowed]` inside a generic body;
  `[Coerce-Slice-Literal-Generic-Disagree]` removed.
- `spec/14` §6: views of a referent's own fields: the callee's summary, stale views, views replaced before a read.
- `spec/16`: `type.array` `[Array-Length-Constant]`, `[Array-Length-Type-Param]`, `[Array-Length-Self-Size]`;
  §4a `[Derived-Clone]` of linked types bounded by memory, not the stack; `[Destroy-Composite]` unchanged.
- `spec/17`: the array-length paragraph points at `spec/16`.
- `spec/19` §1, §4: what a `spawn` passes stays lent until the thread is joined.
- `spec/21`: `std::clone_into` (private); the trusted table's lines; the Rust-era file names in its quoted comments
  are the runtime's C files.
- `spec/registry/diagnostics.md`: `diag.type-too-deep` (static).
- `spec/OVERVIEW.md`, `spec/STABILITY.md`, `spec/22`: one implementation (`cobc`), no "both implementations".

## The conformance rows

`spec/conformance.md` 3.334.0: 54 new rows (generic bodies 10, type depth 3, array lengths 3, views of own
fields 14, linked types 7, threads 10, `fn` values 6, and the removed rule's row replaced by
`conf.coerce-slice-literal-generic-each-instance`); removed: `conf.coerce-slice-literal-generic-disagree-rejected`.

## The `std` API

No public change. Private: `std::clone_into<T: clone>(rawptr<u8>, ref<T, shared>)`.

## The switches

`COBALTC_CLONE_LOOP_AT=N`, read by a program when it starts (for tests): the copy of a linked type goes on in the
loop past N bytes of a thread's stack (1 MiB when unset; 0: every such copy by the loop). It is in the test
store's key.

## The runtime's entries

New: `cb_chan_wait`, `cb_clone_walk`, `cb_clone_table`, `cb_set_stack_deep`, `cb_heap_mine`, `cb_heap_spill`,
`cb_notes_mine`, `cb_entries_on`'s door (`cb_door_in`, `cb_door_out`, `cb_entry_leave`), `plat_heavy_fence_ready`,
`plat_heavy_fence`. Removed: `cb_chan_starved`.

## What is left

D-0345 §3: nothing that is a gap.

## Verification

The merged tree's conformance suite, rows, cases and recorded programs under GCC and Clang, with the tools built
beside the compiler and the Windows runtime built; AddressSanitizer on chapters 16, 18 and 19 and ThreadSanitizer on
18 and 19 with the final runtime; each stream's own: the typer's and the verdict walk's checks silent on its cases,
the C compared byte for byte with the build before it over the corpus and the tools at levels 0 and 10 (every
difference explained: the header, the programs that copy linked types, the new cases, the native loops' named
functions); the fold's C byte for byte the C of the fold the suites ran on; the decided sweep; the bench's counts
(the tree's +8% found after the merge and removed: a direct call's guard tests the threads first again); the gate.
