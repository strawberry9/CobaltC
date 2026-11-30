# D-0344 — A borrowed array literal typed by its slice, the reports left partly fixed, and values as nodes

Status: §2.1 decided by the owner (2026-11-28: "yes to 369", D-0343 §3); the rest decided by the implementer under
the owner's instruction of the same day to complete everything D-0343 §3 left and the follow-on work of D-0342 §4,
and under D-0341 §1 (a correct program is accepted, a certain fault refused, a doubt met by improving the compiler;
no change to the language or its syntax without the owner). Implemented by `CHG-0490`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0111, D-0237, D-0287, D-0292, D-0309, D-0314, D-0320, D-0337 §6, D-0341, D-0342, D-0343
Revisits: D-0343 §3 (369, 376, 385, 401, 416, 448), D-0342 §4 (values as nodes), D-0343 §2.7 (`Json::describe_error`,
removed)
Affects: `spec/12`, `spec/21`, `spec/conformance.md`

## 1. Problem

D-0343 §3 left six items: the owner's answer on report 369 (a borrowed array literal is to be typed by the slice it
is given as) was not yet a rule; 448's own line still could not be placed; a `let` reference last used in a nested
plain block ended only after the block (416's kin); closure jobs sent through a channel ran `std`'s generic bodies
with every run-time check (385); a spawning program kept a check on every element of an exclusive slice, and a
spawned thread reading lines cost 1.4 times the main thread (376, 401). D-0342 §4 left the values the lowering writes
as text, so that no pass could see inside an expression, and the C carried a declaration for every intermediate
result. Two costs were found while the guide's performance chapter was checked against Update 217: a `foreach` over
a splitter's call cost more than twice the `Vec` form in a program that keeps paths, and a checked sum over a slice
ran four more instructions an element than at Update 185.

## 2. Decision

### 2.1 A borrowed array literal is typed by the slice it is given as (369)

A borrowed array literal `&[e1, …, eN]` or `&[e; N]` whose elements are written out as literals (numbers, bools,
arrays and structs of them: the literals of `[Coerce-Slice-Literal]`), at a position whose expected type is
`slice<τ, shared>` with τ plain, has its elements typed with τ as their expected type, exactly as the unborrowed
literal has (`spec/12` `rule.type.coerce-slice`, `[Coerce-Slice-Literal-Borrowed]`): `count(&[1, 2, 3])` for
`fn count(slice<u8, shared> s)`, a method's argument, a nested call's, and a generic call whose declared result
fixes τ (`Vec<u8> b = Vec::from_slice(&[1, 2, 3]);`). An element with a written type (`&[1: u8, 2, 3]`) is
unchanged; an element that does not fit τ (`&[1, 300]` for `u8`) is refused with the message the unborrowed form
gives (`diag.literal-out-of-range`).

Two choices were made:

1. **A temporary, not the constant.** The borrowed literal stays what `&[1: u8, 2, 3]` already is: a temporary of
   the statement, borrowed for the call (`[Ref-Form-Temporary-Argument]`), not the unnamed constant the unborrowed
   literal becomes. The lowering and the typer give it the array type the checker gave it and lower it as before,
   so no program accepted before is lowered differently.
2. **Shared slices only, and only where a slice is expected.** `&mut [1, 2, 3]` given for a `slice<u8, exclusive>`
   is not typed by the slice (the unborrowed rule gives no exclusive slice either: a literal's object is no one's
   to write) and is refused as a type mismatch, as before. `ref<array<u8, 3>, shared> r = &[1, 2, 3];` is refused
   as before (`diag.borrow-of-non-place`), so its element type does not arise.

The message of Update 217 that named `&[1: u8, 2, 3]` and `[1, 2, 3]` as what to write is gone with the refusal.

### 2.2 A document's number out of range carries its place (448)

`ParseError` gains `OutOfRangeAt(usize)`. `Json::parse` and `Toml::parse` give a number beyond its type, and a
nesting deeper than 512, as `OutOfRangeAt(byte)`, and `ParseError::describe(&e, text)` places it (`line 2, column
7: 1e400 is out of range`), so the report's own line, which calls `describe`, now says where.
`Json::describe_error` (Update 217), which read the document a second time to find the place, is removed;
`Toml::describe_error` stays, since it adds TOML's reasons. A number read alone (`parse`) stays `OutOfRange`: there
is no document to place it in. An exhaustive `match` on `ParseError` without `_` needs the new arm.

### 2.3 A reference last used in a nested plain block ends there (416's kin)

A `let` reference whose last mention is inside a nested plain block `{ … }` ends after that mention, as it does in
an `if`'s branch (D-0111, report 292), in the checker and in the run alike (the default build and `--all-checks`
agree); a reference waiting for one derived from it ends there too. A use in the block after a write of what it
borrows is still refused.

### 2.4 Closure jobs through a channel (385)

In a decided program `Channel::send`, `recv`, `try_recv` and `recv_timeout_ms` for an element of `fn` type are
written by the lowering as they are for plain data and `String` (the lock taken bare, the ring used directly),
in place of `std`'s generic bodies, which made a runtime object for the job at each of its six moves. While `send`
holds the job a fault note names it, so a fault there still ends it once. The binder of `while (Some(job) =
Channel::recv(jobs))`, and any pattern binder of `fn` type that its arm only calls or lets end, is no runtime
object: a note in the function's fault table ends it. Every property is kept and held by cases that count the
drops of a captured value: a job run, received and dropped unrun, left in a channel that ends, in a worker that
faults while it runs, sent to a closed channel (it comes back in `Err`).

### 2.5 A spawning program without per-element checks, and notes registered when first needed (376)

- **Quiet cells.** The check on each element read or written through raw cells asks whether an object lies over
  them. Only three things put one there: reclaiming storage, an element borrow where paths are kept, and moving a
  resource into raw cells; `spawn`, `join` and lending do none of them. A pathless program with none of the three
  is now compiled without the element checks whether it spawns or not (it was excluded for spawning alone). The
  bounds checks stay.
- **Notes.** A frame's fault-note table was registered on entry by every call of a function that holds a value a
  contained fault must end. It is now registered just before its first entry is written: an entry not yet written
  is not live and the unwind ends live entries only, so the table ends exactly what it ended before, and a call
  that returns before binding anything (a recursion's leaf) registers nothing. Only in bodies that push no runtime
  frame or statement scope and have no `setjmp`.

### 2.6 A spawned thread reading lines (401)

- `Result::unwrap` and `Result::expect` in a decided program return the payload of `Ok` directly; the `Err` path
  calls `std`'s body (its message and notes kept). The table that body registered on every call while threads run
  had nothing to end on the `Ok` path.
- `read_line` serves a line already in the buffer under the input's lock, without the bracket that declares the
  thread outside the program for the wait (no deadlock is declared while it lasts): only a read that may wait
  needs it. Under a schedule (`cobmodel`) the bracket stays.

### 2.7 A splitter loop in a program that keeps paths (finding 1)

D-0287's `foreach` over `split`, `split_whitespace`, `lines` or `chars` kept a hidden cursor that holds a view, and
passed it by value three times a part. In a program that keeps paths every value holding a reference has an
object, so each part paid the by-value protocol three times (17,600 instructions a part). The cursor is now its
view, its separator and a struct of numbers (`PartsPos`); the loop's step takes the view and the numbers and
returns the numbers (`Parts::step`), and the bound reads a number. None of the removed calls checked anything: the
view does not change during the loop, each part is still a recorded view of the text, and the text stays borrowed
shared for the loop (a write inside it is refused, or faults where the static pass does not follow the reference).

### 2.8 A checked operation's fault reads a slice element again (finding 2)

Since CHG-0479 an overflow's fault gives its two values, so the second operand had to stay in a register for the
fault's sake, and the C compilers no longer folded an element's load into the addition. Where the second operand
of a checked `+`, `-` or `*` is an element read of a slice or of an array reference, the fault now reads the
element again from memory (through a `volatile` access, so that the read belongs to the cold path alone). The
message and its values are unchanged: nothing can write the element between the check and the fault.

### 2.9 Values as nodes (D-0342 §4, stage 1)

A C expression the lowering writes is kept as a node beside its text: its kind (a local, a constant, a field, a
dereference, an address, an index, a cast, an operator, a call, a pure call, a checked operation, a compound
literal, an argument list, a conditional), flags for what it and its operands do (reads memory, may fault, calls),
and its operands. The node is built from the same pieces by the constructor that writes the text, and printing the
node gives the text again byte for byte; `COBALTC_PROTO=vcheck` compares the two at every construction, and
`COBALTC_PROTO=stats` counts the operands built against those still raw text. A body's values lie in one pool made
with the body. With the fold of §2.10 off (`COBALTC_FOLD=off`) the compiler writes the C it wrote before, for every
program of the corpus and the tools.

### 2.10 Single-use temporaries are folded

A declaration with an initialiser, `T t = E;`, whose name the rest of its block reads exactly once, in a later
statement J of the same block, is removed and E written in J in the name's place, where nothing between could
change what E reads or reorder a fault, a location or a side effect. By what E is:

- **A, still**: constants and locals that only an assignment naming them can change. No statement between, and
  not J but as its own target, assigns one of them; anything else may stand between.
- **B, reads memory, calls nothing**: between, only declarations, assignments to still locals, block lines, jumps
  out and location stores, none of them a call or a store through memory; J calls at most its own callee.
- **C, calls (or divides, or is a statement expression)**: only past still declarations, into a J that calls at
  most one program function, reads no memory and no name a call could change, and not as a runtime entry's
  argument (some are macros that drop their arguments).

No label between. The C type stays: E goes in as `((T)(E))` where its type is not evidently `T`. When in doubt the
declaration stays. Nothing is folded into a conditional jump (`if (!c) break;`, a loop's exit test): with the
comparison written inside it Clang laid a counted loop out with one more jump a pass, so the condition keeps its
name and its operands fold into its declaration. It is the last pass over a body's statements; the pass that inlines small functions counts the
folded lines back, so that what is inlined does not change. Each tier is a stage of the bootstrap ladder (11, 12,
13), so `COBALTC_BOOTSTRAP_UPTO` can switch them off one by one. The fold asks an index of each body's names and
each statement's facts, made once, so that its cost is linear in a body's size.

### 2.11 The documents give advice, not measured figures

The guide, the book, `README.md` and the other documents written for a reader of the language say what to write
and why, with magnitudes in words; measured times, instruction counts and sizes stay in the records that are made
to hold them (`bench/README.md`, `bench/RESULTS.md`, `impl/CHANGELOG.md`, `impl/COBC-PLAN.md`, `spec/`). The advice
is still checked against measurements before each Update. (The owner, 2026-11-28.)

## 3. What is left

- 369 in a generic body: the borrowed literal is typed by the slice in each instantiation, also where the slice's
  element type is the type parameter (`T s = sum(&[1, 2]);` inside `fn twice<T: number>`: `u8` in `twice<u8>`,
  `i64` in `twice<i64>`; it is a temporary, so two instantiations may type it differently, and the checker records
  each for the lowering and the typer). Left: the call written with its type argument, `sum<T>(&[1, 2])`, is refused
  by the generic body's own pass (`ref<array<i32, 2>>` for `slice<T>`), as the unborrowed `sum<T>([1, 2])` is, and
  `&a` of an `array<T, N>` is not yet the slice inside a generic body (`&a[0..$]` is): gaps of `[Coerce-Slice]`
  older than this Update.
- 376: the report's merge sort with its `spawn` runs 1.12 times the instructions of the one without (GCC; 1.21
  under Clang), was 2.25. What is left is not a check on elements: the calls that hold a vector across a point
  that can fault still register their notes (a contained fault in a worker must free the vector), and the threads
  cost their start, their joins and the allocator's shared path while they run.
- 401: a spawned thread reading lines runs 1.20 times the main thread's instructions (GCC; 1.16 under Clang), was
  1.43. What is left is the input's lock, which glibc makes dearer once the process has a second thread and which
  must stay (several threads may read standard input), and the allocator's shared path once a thread has started:
  the in-line lists are the lone thread's, and a per-thread in-line path would need thread-local storage the
  generated C reads at every allocation (an emulated call on Windows, slower for every single-threaded program).
  In time the thread takes about 1.26 times the main thread (§4), where the report asks for about 1.2: its bar is
  not met.
- 385: a closure job through a channel costs about twice a `u64` sent the same way (6,640 instructions a job
  against 3,200), was thirteen times. What is left is the closure itself: its box, its object in the sender, and
  its end after the call.
  The report's bar is not met: with one worker a job takes about 3 µs where it asks for under 1 µs, and four
  workers take about three times the one worker's time, which goes to waiting on the channel's locks (§4).
- Values: about a quarter of the operands the lowering writes are still raw text or have a raw part (three
  quarters are built as nodes); a declaration whose value is raw text is folded by its text's tokens, the stricter
  way. The fold costs the compiler 14% more instructions on its own source than with the fold off (lexing the
  statements, the per-statement facts, the index of names), and the C compilers less than it costs, so a whole
  build takes the same time or a little less (§4). Lexing only the blocks that hold a candidate, names as numbers
  in place of text keys, and not copying the statements that do not change would bring the compiler's part down.
  Drops and compound assignments are not nodes yet (D-0342 §4).
- A `fn` value that holds a named function, given to `Vec::retain`, costs about two and a half times the closure
  literal (found with §2.7 and §2.8; the same before this Update; not changed).
- From D-0343 §3, unchanged: 438 and 449 right as they are; 392's callee that only stores views; 410; the
  lowering's copies of 100,000-deep types.

## 4. What was measured

Instruction counts (`perf stat -e instructions:u`), Update 217 against this Update, the reports' own programs,
GCC unless said (the machine was shared; a load does not disturb an instruction count):

- 385, 100,000 closure jobs, one worker: 4,072M before, 664M after (Clang 4,068M and 661M); the same jobs as
  `u64`: 320M. With four workers 4,482M before, 861M after.
- 376, the merge sort with its `spawn`: 8,603M before, 4,277M after, against 3,819M without the `spawn` (Clang
  8,539M, 4,257M, 3,519M). The report's loop with an unexecuted `spawn`: 1,145M both ways, as at Update 217.
- 401, three million lines: the main thread 1,587M before, 1,360M after; a spawned thread 2,263M before, 1,631M
  after (Clang 1,804M and 1,641M; 2,474M and 1,903M).
- §2.7, 320,000 parts in a program that keeps paths: the loop over the call 5,651M before, 2,228M after; the `Vec`
  form about 2,500M both times (it varies by a few percent from run to run: the program runs a thread). In a
  decided program 87M before, 76M after.
- §2.8, a guarded 3 by 3 sum over a `u32` slice, instructions a cell: 21 before, 18 after (GCC); 19 before, 15
  after (Clang); through an array reference 21 and 17 (GCC). Update 185 had 17 and 16.
- §2.9: with the fold off the merged compiler wrote the C of the compiler without the values work for 3,376 of
  3,380 runs over the corpus and the tools at levels 0 and 10 (the four are two cases of §2.1 a fix between the
  two builds changed). Of 1,531,922 operands in the compiler's own lowering, 76.8% are built as nodes, 7.5% have
  a raw part, 15.7% are raw.
- §2.10: 357,816 declarations folded in the compiler's own source (120,792 of tier A, 147,457 of B, 89,567 of C).
  `cobc`'s C for its own source: 110.6 MB with the fold off, 95.5 MB with it (Update 217: 108.6 MB for its smaller
  source). `cobc` compiling itself to C: 224.5 G instructions at Update 217; 228.0 G with the fold off (+1.6%: the
  values and the other work of this Update); 260.1 G with it (+14% on that); peak memory 826 MB, 867 MB and 793 MB.
  A whole build of the formatter (`cobc -O 2`, processor time, two runs each): 139.1 and 138.6 s with the fold off,
  136.9 and 137.8 s with it (GCC); 135.6 s and 131.2 s (Clang). Two small programs: no difference. The fold
  before its last rule (no fold into a conditional jump) wrote the C of the fold that was verified by the suites
  for 3,376 of 3,382 runs (the six are three cases of §2.1 changed since); the last rule followed the perf guide's
  counts, where one program under Clang had risen by a tenth (475M to 525M) and is back at 475M.
- Times, three runs each, Update 217 against this Update's release compiler, GCC, the machine at a load of about
  2 (so indicative): 385 with one worker 1,189 to 1,277 ms before, 280 to 306 ms after, and with four workers 3,451
  to 3,605 ms before, 885 to 986 ms after; 376's merge sort with its `spawn` 1,140 to 1,183 ms before, 861 to 874
  ms after (without the `spawn` 1,053 to 1,088 ms: the two threads now pay); 401's spawned thread 449 to 456 ms
  before, 311 to 314 ms after, the main thread 276 to 288 ms and 246 to 254 ms.
- Against the last gate's baselines, with the final compiler: no decided program lost; the bench's 20 counts none
  more than 3% up, the total 0.7% down; the perf guide's 72 counts none more than 3% up, the total 1.75% down.
