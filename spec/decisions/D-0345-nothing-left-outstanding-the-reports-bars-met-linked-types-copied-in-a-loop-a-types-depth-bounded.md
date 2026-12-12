# D-0345 — Nothing left outstanding: the reports' bars met, linked types copied in a loop, a type's depth bounded

Status: decided by the implementer under the owner's instruction of 2026-11-29 (after Update 219 nothing is to be
outstanding; runtime work is authorised with correctness and memory safety first; a language or syntax change for
CobaltC's long-term good is authorised) and under D-0341 §1 (a correct program is accepted, a certain fault
refused, a doubt met by improving the compiler). Implemented by `CHG-0491`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0010, D-0116, D-0200, D-0204, D-0209, D-0257, D-0269, D-0286, D-0290, D-0309, D-0315, D-0326, D-0341,
D-0342, D-0343, D-0344
Revisits: D-0344 §3 (all of it), D-0343 §3 (392's callee, the lowering's copies of 100,000-deep types), D-0341 §2.2
(a later read of views replaced before it), `[Coerce-Slice-Literal-Generic-Disagree]` (removed)
Affects: `spec/12`, `spec/14`, `spec/16`, `spec/17`, `spec/19`, `spec/21`, `spec/22`, `spec/OVERVIEW.md`,
`spec/STABILITY.md`, `spec/IMPLEMENTATION-NOTES.md`, `spec/registry/diagnostics.md`, `spec/conformance.md`

## 1. Problem

D-0344 §3 left: reports 385 and 401 short of their own bars (the channel's locks, the input lock, the allocator
beside threads), 376 at the threads' own cost, the fold's cost in the compiler, a quarter of the lowering's
operands not yet nodes, drops and compound assignments as text, a `fn` value holding a named function at two and a
half times the closure literal, the generic-body call written with its type argument (`sum<T>(&[1, 2])`) and `&a`
of an `array<T, N>` in a generic body. D-0343 §3 left report 392's callee that only stores views and the lowering's
copies of 100,000-deep types. `impl/STATUS.md` listed besides: `Vec::from_slice<T>(&[])` refused in a generic body,
locking with entry points and `--lib` (a race when a C thread arrived; the first thread paid every lock), two cases
whose outcome depended on the machine's load, and derived `clone` and destruction of linked types recursing to the
depth. The owner's instruction of 2026-11-29: after this Update nothing is to be outstanding.

## 2. Decision

### 2.1 The checker in generic bodies

Inside a generic body `&a` of `array<T, N>`, `&v` of `Vec<T>`, `&mut a` and a reference to an array are the slice
they are given as (`[Coerce-Slice]` no longer gives up on the body's own type parameters). An array literal given
where a slice of the parameter's type is expected is typed in each instantiation, with or without the written type
argument (`sum<T>(&[1, 2])`, `sum<T>([1, 2])`, `g(x, [1, 2])` with `x : T`); unborrowed it is a constant of each
instantiation. `&[]` and `[]` are the empty array of the slice's element type anywhere (`Vec::from_slice<T>(&[])`;
outside generic bodies only `i32` had worked). An element that does not fit an instantiation is refused at that
instantiation (`diag.literal-out-of-range`). `[T-Bound-Literal]` covers an unsuffixed floating-point literal: where
a type parameter whose bound implies `number` is expected, `0.5` is of that type, typed again in each instantiation
(`max(x, 2.0)` had been refused where `T k = 0.5;` was accepted). `[Coerce-Slice-Literal-Generic-Disagree]` is
removed: the body's own check now types a literal from the same sources as every instantiation, and a rewritten
program is checked again, where a constant of the wrong element type is an ordinary `diag.type-mismatch`; no program
reaches the rule. A sweep of 34 forms in 5 contexts (130 correct programs, 40 wrong): Update 218 refused 60 of the
correct ones; all 130 are accepted and run under GCC and Clang, all 40 refused.

### 2.2 Array lengths are constants of the program

`spec/16` `type.array`: `[Array-Length-Constant]` (a length is one constant expression of `usize` for the whole
program and names no type parameter), `[Array-Length-Type-Param]` (`array<u8, sizeof<T>()>` refused,
`diag.syntax-error`: the length would make the type depend on the instantiation, a dependent type CobaltC's
generics do not have; `Vec::filled(sizeof<T>(), 0)` or a type parameter over the array is the spelling), and
`[Array-Length-Self-Size]` (a length that depends on the size of a type holding the array, directly or through
other types, refused: no length satisfies it). A cycle through two types had crashed the compiler.

### 2.3 Views of a referent's own fields (392)

A function that stores into its reference parameter's referent shared views of that referent's own fields has a
summary its callers take, so they are decided: the fields viewed, the fields it certainly assigns whole first, and
the viewed fields it may write after the views were stored, on some path to its return. At the caller such a call
is a write of that field at the call; a view read later, before the views are replaced whole, is refused at the
check on the path that takes the write (`diag.aliasing-conflict`, naming the callee, the field and the repair). Views
replaced before any read, never read, or only measured (`Vec::len`) are accepted and decided. A call through a `fn`
value, and stale views read only by a `foreach` (which may read none), stay the run's. `spec/14` §6. Found on the way:
a call through a `fn` value given an own struct exclusively was decided, and a decided program read freed memory
through the views the callee stored (Update 218 too): such a call now leaves its body to the run. Update 218 left
three correct programs of the 392 shape to the run, which faulted on them; they are decided and run.

### 2.4 The channel's waits (385)

An event count is an object of 64 bytes; a native send or receive that need not wait takes the channel's lock by
one compare-and-swap each way and reads one count to learn that nobody sleeps. A step that must wait spins at most
40 µs (one spinner a side), then sleeps in the kernel on a 32-bit word (futex; `WaitOnAddress` on Windows; a table
of locks and conditions elsewhere) as the side's napper, its watch, or deep on a token word. The invariant: whenever
the ring holds a value and a waiter of that side sleeps, a waiter of the side is awake for the ring, or its napper or
watch is on duty. A put wakes nobody while the side is served, one sleeper otherwise; a sender and a receiver that
share a processor hand it over a ring at a time. Deep sleepers register in the book after 1 ms as before (deadlock
detection, cancellation); a deadlock is reported up to 6 ms later than before. The closure of plain captures is
boxed from the thread's own lists of the allocator, with no object, and ended lock-free.

### 2.5 Threads that start with the program, and what a `spawn` passes

A library and a program with entry points run their first thread unlocked behind a door until a C thread arrives;
the arriving thread turns locking on while the first is outside the program's code (a call out to C, a wait on
input, a socket, a process or the clock, a library entry's return). The race an arriving thread met is gone, and so
is the cost of having an entry point. A rule (`spec/19` §1): what a `spawn` passes stays lent until the thread is
joined, whether or not the thread has finished; the run-time check now holds the duration the static check
assumed, so the two cases whose outcome depended on the machine's load (`conf.exclusive-ref-in-struct-two-threads`,
`split_looped`) fault at the second spawn on every run. The model (`impl/model`) holds it the same way.

### 2.6 The allocator and the input beside threads (401)

From the first spawn each thread pops and pushes its own lists through one thread-local pointer; a program with one
thread runs the C it ran before. A block freed by another thread goes on the freeing thread's list; a list past 32
KiB goes whole to the central lists; a job's lists go there at its end. Standard input: a line in progress is its
thread's (with several readers Update 218 gave parts of a long line, or of one crossing the buffer's end, to other
threads), and the lock is biased to a thread that reads many lines in a row, with no atomic instruction a line; any
other use ends the bias through an asymmetric fence (`membarrier` on Linux, `FlushProcessWriteBuffers` on Windows).

### 2.7 A vector held across a fault point in a spawning program (376)

A frame's note table whose noted values register themselves is registered only while threads run. What remains is a
rule of the design, not a gap: a contained fault must end every live vector exactly once, so a worker's frame gives
the runtime each vector's address, and Clang then keeps the vector's length in memory through the function. Five
alternatives were measured (a guarded write, the address hidden in an empty `asm`, a refreshed copy of the header,
unwind tables with `cleanup`, twin bodies); each was worse or took GCC over its bar. Memory safety comes before the
count; in wall time the spawning sort is faster than the sequential one. `conf.worker-fault-frees-vectors-once`.

### 2.8 Faults and ends in the runtime

A thread's stack overflow is reported outside the signal handler (x86-64 Linux: the handler rewrites the saved
context to resume in the runtime and returns; ThreadSanitizer had reported, rightly, the report's stdio and
unwinding inside the signal). Dropping a `Vec` or a channel of `fn` or `Option<fn>` checks liveness once for the
buffer, and an empty slot costs about ten instructions. A fault's report text is freed after it is written.

### 2.9 Linked types copied and destroyed in a loop; a type's depth bounded

The derived `clone` of a type on a cycle of the declarations' mentions of one another (any module, through `Box`,
`Vec`, `HashMap`, `HashSet`, `Option`, any struct or enum) is the compiled recursion while the stack is shallow; past
a depth of stack the copy goes on in the runtime's loop over a stack of its own, driven by the type descriptors,
which makes the same `clone` calls in the same order (`spec/16` §4a, `[Derived-Clone]`). The checker sees two
derived helpers per type (`clone$now`, `clone$walk`) as ordinary calls, so a group of m types costs m times one; the
source-level loops of Updates 204 and 205 and of the first design of this Update are gone. What still nests calls: a
`clone` the program writes itself, and, where the run keeps a record of references, a linked type that holds a
reference or a view (a clean `diag.stack-exhausted` at the stack's end). Destruction of a deep value runs in one loop
(`deep_drop`), in `[Destroy-Composite]`'s order. Two walks of the type graph that were exponential in a ring of
types with two links each (`typecheck::quiet_go`, the lowering's walk for objectless types) are linear.

A rule of the language (`spec/12` §2a, `rule.type.depth`, `[Type-Depth]`): a type nests at most 64 type
constructors (a written type; every expression's type; a reference or slice at the outside not counted; asked of a
body as written, its instances bounded by the instantiation rule's 64); deeper is refused, `diag.type-too-deep`
(static), with the repair of naming the inner part. `Some(` 100,000 deep had compiled in hours where it compiled at
all; it is refused in seconds. Within the limit the checker and the lowering cost a little more with depth (each
level's type is a copy), which the bound keeps small.

### 2.10 Values as nodes, the fold on the nodes

Every operand the lowering writes is a node (the compiler's own source: 1,651,888 of 1,651,888; the corpus: none raw);
drops and compound assignments are nodes of their own kinds. The fold of single-use temporaries decides and rewrites
on the values' facts, composed once per value and once per template; no statement is read by its tokens (a statement
no shape fits is one value of its whole line). The C is byte for byte the C of the fold verified before. A `fn` value
holding a named function, and a `fn` local declared with a closure literal and never assigned, are read as that
function or closure by the native loops (`retain`, `position`, `any`, `all`, `count`, `sort_by`,
`binary_search_by`, `from_fn`): within 5% of the literal. `std::clone_into`, the call the copy loop makes for a part
with a `clone` of its own, is written natively in a decided program (`std`'s body put an object over the cells, and
a program that can do so loses `CB_QUIET_CELLS` for the whole run), and a `String`'s drop glue is written `inline`.

### 2.11 Memory a contained fault had left

A temporary whose end frees memory alone (a `String`, a `Vec<u64>`), made before a later part of the same expression
that can fault (a struct literal's field, an array literal's element, a call's argument), has its entry in the body's
table until it is taken, so a fault contained to its thread frees it. A derived `clone` faulting in its last field
had kept every earlier field's copy: 159 MB after 20,000 contained faults in the test, now 2 MB. In a program that
never spawns the entry costs a flag; the table is written only while threads run.

## 3. What is left

Nothing that is a gap. Decided and kept as they are: one set of names for a module's items and submodules
(`[Item-Duplicate]`, 449, the owner); `cobmodel` does not model text (438, right as it is); `std` compiled with each
program (the owner, 2026-11-28). Rules this record makes, each with its cases: `[Type-Depth]`, the array lengths of
§2.2, the lending of §2.5, the design rule of §2.7. A fault that ends the program runs the destructors a fault runs
(`spec/18` §1); memory a value frees alone is the operating system's to reclaim at that end, and LeakSanitizer
reports it as it does for any program that exits with live allocations.

## 4. What was measured

Instruction counts (`perf stat -e instructions:u`) unless said; GCC unless said; the machine was shared, which
does not disturb a count.

- 385, 100,000 jobs, wall time in ms, median of 20 runs on a quiet machine (load 1.5 at the start), one worker /
  four workers: closures GCC 53 / 60, Clang 51 / 55; `u64` GCC 55 / 59, Clang 55 / 62. Update 218 in the same
  minutes: 305 / 781, 433 / 780, 197 / 269, 144 / 221. Context switches a run: about 20 / 200, Update 218 6,500 /
  71,600. With the program in a scheduling group of its own at a load of 7 to 10: 60 / 65 (Update 218 364 /
  1,049). The report's bar: a job under 1 µs with one worker, and four workers no slower; its own measure is whole
  microseconds a job, 0 for both, and its reference (Go) has four workers 1.10 times one worker, this channel 1.08.
- 401, a spawned thread reading lines against the main thread: 0.89 (GCC), 0.92 (Clang), was 1.20 and 1.16; in
  time 0.96 under both. With four readers Update 218 tore 424 to 21,612 lines a run; none in 46 runs now.
- 376, the merge sort with its `spawn` against the one without: 1.039 (GCC), 1.124 (Clang), was 1.12 and 1.21; in
  time the spawning sort 831 to 860 ms against 1,066 to 1,076 ms without the threads.
- A spawn and join after earlier threads had ended: 134,000 instructions, now 10,000. 4,000,000 boxes made by one
  thread and freed by another: peak 4 MB.
- An entry point under `--all-checks` (a string-building program): 13,120M, now 3,624M, as without one.
- 100,000 slots of a dropped `Vec<Option<fn>>`: 334.7M, now 1.0M. A closure job with no waiting: 916, now 693.
- Linked types: a ring of 5, 10, 20, 40 types compiles in 0.66, 0.99, 1.77, 3.80 G (40 against 20: 2.14). `cobc`
  on its own source 1.6% fewer instructions than before this work, on the model checker's 4.6% fewer. A type 8,
  16, 32, 63 deep: 305, 312, 335, 417 M. A million links copied and destroyed under GCC, Clang and ASan. The
  clone micro benchmarks against the build before (the stack's test and the pending entries of §2.11): a tree
  +0.6%, a node with a `String` +1.3%, an expression enum +2.1%.
- The fold: `cobc` on its own source 255.8 G with the fold, 245.6 G without (+4.2%; Update 218 +14.3%); its C 100.1
  MB against 116.3 MB. A whole build of `cobc` (the compiler and the C compiler together): GCC 812 s of processor
  time with the fold against 830 s without (three runs each); Clang 1,545.6 G instructions against 1,602.5 G
  (−3.5%); the formatter 145 s against 148 s (GCC), 148 s against 156 s (Clang). The fold pays for itself.
- `fn` values in the native loops, against the closure literal: every named form within 5% under GCC and Clang
  (the worst Clang `sort_by` through a method, +4.9%).
- A contained fault in a derived `clone`, 20,000 times: peak memory 159 MB before §2.11, 2 MB after.
