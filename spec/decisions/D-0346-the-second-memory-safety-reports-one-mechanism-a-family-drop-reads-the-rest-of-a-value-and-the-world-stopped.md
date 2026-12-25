# D-0346 — The second memory-safety reports: one mechanism a family, `[Drop-Reads]`, the rest of a value, the world stopped

Status: decided by the implementer under the owner's delegation of 2026-12-05 ("the plan should not leave decisions
for me to make. you are authorised to make the decisions yourself"), the instruction of 2026-11-29 (after an Update
nothing is outstanding; runtime work is authorised with correctness and memory safety first; a language change for
CobaltC's long-term good is authorised) and D-0341 §1 (a correct program is accepted, a certain fault refused, a
doubt met by improving the compiler). Implemented by `CHG-0492`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0007, D-0008, D-0107, D-0179, D-0191, D-0192, D-0193, D-0200, D-0204, D-0218, D-0233, D-0237,
D-0287, D-0290, D-0293, D-0312, D-0340, D-0341, D-0345
Revisits: bug 265's permissive rule (kept for a binding whose end reads nothing, §2), D-0007's in-statement order
(certain overlaps refused, §6), `spec/18` §1's "other threads take no further steps" (made something the pathless
lowering can do, §4), D-0290's elements of aggregates of references (§7)
Affects: `spec/08`, `spec/10`, `spec/11`, `spec/12`, `spec/14`, `spec/15`, `spec/18`, `spec/19`, `spec/21`,
`spec/IMPLEMENTATION-NOTES.md`, `spec/conformance.md`

## Problem

A review of Update 219 for memory safety filed 101 reports (100 firm, one borderline, four duplicates merged).
Each is a program that `cobc --check` accepts, or a default build runs, and that reads or writes freed memory, leaks,
races or runs a destructor twice. Most are one broken premise reached by a new spelling: a view handed to code that
reads it without a check while the view was already stale; a later operand freeing what an earlier one refers to; a
type test that stops at the outermost type (a closure, a guard, a handle, an aggregate); a cut-off or counter that
answers "safe" past its bound; a destructor's fault abandoning the rest of a value; an unwind that ends values other
threads still use. The reports' own summary asked for one mechanism a family, a check of the premises that does not
rest on the same reasoning, and the model extended to text, user destructors and their faults.

## Decision

Every report is fixed, or turned into a written rule with a case that pins it. Where a report allowed either a
refusal or a fault at run time, the refusal is taken when the fault is certain on a path, and the run's check when
it is not.

### 1. Escape: stores through references, `swap`, captures, closures as values (A03, A04, A06, A07, A10)

`rule.temporal.ref-escape` follows four more ways a reference reaches a longer-lived place. A store through a
reference whose referent is a visible borrow stores into the referent's binding; `swap` and `replace` store each
value into the other's place; a closure's captures are declared in a block that encloses its body, so a view of a
body local stored into a capture escapes; a closure that is a block's or a branch's value and captures that block's
bindings (or, by `move`, a borrow the block made of its own value) is refused where it is used after the block. A
by-value parameter that holds no reference is an owner, so a view of it returned through a local escapes too (A06);
a parameter whose type mentions the callee's type parameter is not plain (A03).

### 2. `[Drop-Reads]` (A09, A18, M01)

A binding whose end reads (a user destructor, a handle's join, a guard's unlock, in it or a part) may not refer to a
binding declared after it in the same block, nor hold a view of one of its own parts. Bindings end in reverse
declaration order, so the read would follow the referent's end. This is the drop check of other languages, stated
over the facts the checker already has. Bug 265's permissive rule stays for a binding whose end reads nothing.
A write that makes such a binding's views stale is the run's, not refused as "nothing reads them": its end does.

### 3. The rest of a value after a destructor's fault (A13, A14, A15, D06, D07, D08, D09, M03, D03, E06)

`[Fault-Unwind]` goes on with the next destructor; the next is the rest of the value whose destructor faulted. The
runtime keeps one mechanism for it, a note on the unwind's table (`ABORT_NOTE`): the deep destruction loop, a frame's
list, the closure-box nest, the in-flight queue of the linked-clone loop, the rest of a struct, a `Vec`'s remaining
elements and buffer (the type table now names the element type of every `Vec` of a resource), a native's scratch
buffers. `drop(x)` ends `x` before its destructor runs. `std`'s `Vec::clear` and `Drain::drop` hand what is left to a
`Vec` with no capacity before emptying the owner; `PriorityQueue::pop` shortens before it compares. A value a
function is returning is kept on a per-thread stack until the frame's exit destructors have run. Past 128 nested
closure boxes a box's end waits on its thread's list (the order of `[Block-Exit]` holds exactly up to there; past it
a link's box ends after its holder's other captures: destruction order is observable only through destructors, and
the alternative is a stack overflow inside the runtime).

### 4. The world stopped at `exit` and an uncontained fault (I01, I04, I05, N01, N02)

`spec/18` §1 said other threads take no further steps; the pathless lowering could not make that true. Now the
unwinding thread stops every other thread before the first destructor: a signal (`SIGRTMIN+4`, `SIGUSR2` where there
is none; `SuspendThread` on Windows), and a thread inside the runtime's critical section (a held runtime mutex, a
call into the C allocator) parks at its end. The stopper waits at most 5 s for the answers. A thread the unwinding
thread spawns during the unwind is not stopped, and its handle joins it (I05). A contained fault cancels and waits
for the thread it was joining before folding its frames (I04). "Unwinding" is the thread's own state, not the
program's (N01). The signal stack is 8 MiB with a guard; running out during the unwind is `diag.stack-exhausted`
(N02).

### 5. `fn` values (A11, A12, A16, B01, D04, E01–E05, C06, J01, O01)

A `fn` value called in place through a field or element is held by the call (`[Call-Callee-Held]`): copy it to a
local first. A `fn` value the callee expression makes is a temporary of the statement. `clone` refuses a type
holding a `fn` value; a copy out of a shared path stays the run's, and the run no longer moves a resource-owning
closure out of the shared place (it faults, `diag.borrow-exceeds-source`). A copy of a closure carries its facts
and its bookkeeping. A closure argument passed beside an operand that may jump or fault is a pending temporary
(E03), and a pass to a name the callee binds is an escape (E05). The box records the closure's alignment (C06); its
count is 64 bits (O01); the walks over nested boxes use an explicit stack and answer "writes" past their bound (J01).

### 6. In-statement order and exclusive copies (A19, B05–B08, C05, H02–H04)

D-0007's order is applied to format intrinsics, text comparisons and struct literals' fields as to a call. A later
operand that certainly borrows exclusively a place overlapping an earlier operand's certain reference into a part,
or passes on whole an exclusive reference to a callee whose access summary certainly writes it, makes every run
fault, so it is refused (`diag.aliasing-conflict`); a possible overlap marks the statement for the run. A reference
to the whole referent (an empty path) is not affected: a write through it moves nothing, and D-0107's pending borrow
stands. `[Excl-Copy-Twice]`: a second copy of an exclusive reference or slice out of the same slot while the first
is used is refused.

### 7. Facts through what is kept, definite assignment, cut-offs (A02, A17, B03, B09–B17, C01, C02, C03, F01–F10, I03, J02–J04, K01, K02, M02, M04, M05, M06)

`spec/14` §6's facts reach through references kept in aggregates, closures called or passed, `clone`s, calls through
references to storage holding references, and guards (which hold their mutex's facts, shared). `break` and
`continue` leave the scopes they cross. Every depth cut-off is a visited set; a type-depth cut-off answers "may
hold". A move, an index's or slice's base and a field through a reference or guard are uses for definite
assignment. A user binding that shadows a visible one is renamed before checking (`front/places.cb`), and
parentheses around a place are taken away, so no rule can be avoided by spelling. An instantiated generic item named
as a value is lowered (M05).

### 8. Hand-over validation in the back end (G01–G04, H01, L01–L08, C04, D05)

A view, slice or reference argument a body reads without receiving it is validated once where it is handed over, in
programs that keep paths: pure views and pure direct parameters, probes, comparisons, `match` on text, SIMD places,
key-order helpers, reader slices, confined holders, and the natives (on the caller's side: every call to a native is
`cobc`'s). A decided program keeps none of these checks, since its paths are proved. `HashMap::entry`'s store tests
the table after the value is made (C04); a cancelled send's value is destroyed (D05); `Vec::insert` tests its bound
before it takes its argument (H01).

### 9. Counters and slots (J05)

A path slot whose 21-bit generation would wrap is retired for good, never reused: one slot lost per 2^21 reuses,
and no stale reference can pass the check.

### 10. The premise-check unit

Each elision rests on a premise ("this check cannot fail here"). The form with every check (`COBALTC_ALL_CHECKS=1`,
`--all-checks`) keeps the check each elision removes, so it is the premise-checked form. A gate unit (`premises`)
builds every showcase in the default form and in that form, both under AddressSanitizer and UBSan, and requires each
to give its recorded output: a false premise shows as freed memory read in the default form, or as a fault the
checked form raises and the default does not. It checks the premises without relying on the reasoning that made
them.

### 11. The review of the fixes: the checker's holders, the frame's end, generated programs

The fixes were reviewed before the gate, and programs were generated against them (a matrix of every way a view
of a holder's own field is stored, made stale and read, in a local, a parameter, a result and an alias; random
ownership programs and mutants of the reports, each built in the default and the every-check form under
AddressSanitizer). Any difference between the two forms, and any sanitizer report, is a defect. What they found,
all older than this Update, is fixed in the checker, none by a check at run time:

- What a reference parameter refers to is a holder as a local is (`spec/14` §6, *Through a reference parameter*).
  Its facts were dropped where paths join, were not live where only the parameter was used again, were given by a
  callee's summary on the last round of a loop's analysis only, and were not judged at a call passing the
  parameter on: four ways a decided program read a stale view.
- A view that may be stale is validated where it is handed over, in the slot and in the place it was read from;
  a slice through a reference validates the reference (`spec/14` §6, *At the run*).
- The run is told where a holder's own views become stale, so the every-check form faults where the default form
  does and nowhere else: a stale view read is `diag.stale-binding` at the read.
- `[Block-Exit]` puts off once an object that an earlier object of its frame still refers to (a vector of views
  declared before the text it views): the two forms disagreed there, the every-check form faulting.
- *Replaced before read* passes over a statement that names only fields holding no references.
- An exclusive loan of the whole holder leaves the holder's own views as they are on every path of the run, and
  the thread holding the loan reads them through it; a write accepted because the other holder is not read again
  makes what that holder held stale (the two forms disagreed on each).
- A fault taken while the stack pointer is below the stack is the stack's overflow (GCC on x86 makes the room for
  a large argument passed by value at the call, unprobed, far below the guard: a signal where
  `diag.stack-exhausted` was due).

The compiler's own source stays decided under the checker it carries: a checker that left one of its functions
to the run would build a compiler that keeps a record of references throughout.

### 12. The callee is read when the call is made

A report's own regression case found it: `(g.f)(release(g))`, `g` a guard and another thread waiting for the
lock, passed when the machine was idle and failed under load. The callee's `fn` value was read before the
arguments, and the handle the call then used was a copy: an argument that moved the value (`f(take(f))`), moved
what holds it (`(s.f)(take(s))`), replaced it (`(s.f)({ s.f = g; 1 })`, `f(set(&mut f))`) or gave up the guard
it was reached through left a call of a destroyed closure, in a single thread too, in both forms of the build,
and in Update 219. `[Call-Callee-Held]` (§5) refused only an exclusive borrow written as the argument of a field
or element callee.

Decided (delegated; a language rule, under the standing authority for the long-term good): a callee that is a
place holding a `fn` value or a closure is evaluated, and read, after the arguments, when the call is made
(`spec/15` `[Call-Callee-Read]`). Nothing an argument does can then come between the read and the call, in a
decided program as in a tracked one, with no check added: the read is an ordinary read of the place as the
arguments left it. A moved callee is `diag.stale-binding` (refused where the binding itself was moved), a
replaced one is a call of the new value. D-0007's order (callee first) stays for every other callee expression.
`[Call-Callee-Held]` stays: it refuses an argument that reaches the callee exclusively *during* the call.

Considered and not taken: holding the place by a shared path across the arguments (a check at run time, and no
help to a decided program, which keeps none); pinning the closure's box (a count and an unwind note on every
such call); refusing every argument that names the callee's root (it refuses `(s.f)(s.count)`).

A defect of this Update's own stop of the world (§2, report F12) was found by the same round of checks, under
the thread sanitizer: the runtime counted a lock as held after taking it, and a stop that came between the two
parked the thread with the lock, the stopping thread then waiting for that lock for good (one run in some
hundreds under the sanitizer, which delivers a signal where a lock call returns; a few instructions wide
otherwise). The count is made before the lock is asked for, on both platforms.

Two costs of this Update's own fixes were found by the guide's timing round and removed: the note a `return`
makes of its value while the frame's exit runs (report D09) is made only where that exit can fault (in every
function returning a collection it kept the C compiler from inlining: the guide's e01 under Clang ran half as
many instructions again), and the note of a line's buffer across a wait on standard input (report D03) is made
only while threads run.

### 13. An element reference that needs no path checks its element

The generated fuzzing on the last build found one more divergence, and it is not one of safety: a correct
program ran in the default form and faulted `diag.aliasing-conflict` with every check kept (`--all-checks`).
Update 219 did the same.

```
slice<String, exclusive> x = &mut v[0..2];
ref<String, shared> r = &v[2];
printf("x %s\n", &x[0]);
```

`r` is an element reference that needs no path (D-0200): `v` is named nowhere after it. Its lowering made
`[Borrow]`'s check on the whole of `v`, where the index call's own check is on the element; the whole clashes
with the exclusive slice, the element does not. The check is on the element now, made once the first index is
known; where the index may run code, `v` is found valid first, as the index call does. A program decided
before the run has no check there and is unchanged. Rows:
`conf.element-reference-beside-exclusive-slice-of-others`, and
`conf.element-reference-inside-exclusive-slice-dynamic` for the element inside the slice, which still faults.

### 14. Views held at a call

The release gate's first run showed three programs that Update 219 decided before the run and this Update,
after §11's corrections, left to the run: each writes a viewed field through an exclusive reference parameter
and then replaces the views (`grow_n`, `outer`) or names only a field that holds none (`d.count = 3;`). Update
219 decided them only because it took a parameter's referent for never read again, the defect §11 removed.
Two rules give the decision back on its own ground:

- the referent of an exclusive reference parameter is read again, as a holder of views of its own fields,
  only where a field that may hold references is named later, or the parameter itself;
- *Replaced before read* holds for such a referent by its second alternative (the next statement that names
  the parameter assigns each such field, or passes it to a function whose summary assigns them first).

Probing those rules with programs that must not be accepted found a hole older than this Update (219 accepts
the same programs): a holder that holds views of its own text, lent whole to a callee that writes the text
and then reads a view, or returns before replacing them, was accepted and decided, and the callee read freed
memory. The every-check build faulted `diag.stale-binding`. Nothing judged the views the *caller's* holder
held: a callee's summary speaks of the views it stores itself, and its stale fields were computed only where
its own views were known to be held at its write.

```
fn show(ref<Doc, exclusive> d)
{
    String::append(&mut d.text, "…");
    printf("%s\n", d.lines[0]);     // a view the caller stored, of the old text
}
```

Decision (*Views held at a call*, `spec/14` §6). A holder that holds views of its own fields when it is lent
whole to a function of the program is judged by that function's body, read path by path for the viewed
fields the holder holds, whether or not the function has a summary of its own views:

- a viewed field left written with the views not replaced on some path to the return is stale at the call,
  as a summary's stale field is (a view read later is refused);
- a view read in the body after the write and before the views are replaced (`p.lines[i]`, or a view field
  taken as a value), itself or in a function it passes the parameter on to, is refused at the call
  (`diag.aliasing-conflict`), for views held for sure or on some path, as a read written in the caller's own
  body is (D-0340 §3);
- a field that may hold views only named there (`Vec::len(&p.lines)`), and a body of the program that the
  reading does not follow, leave the call to the run: the caller records its references, and a stale view
  read after all is `diag.stale-binding`.

Views are replaced by assigning each field that may hold references, one after another with no branch
between (a struct with two such fields was not seen as replaced before); a body that assigns only some of
them is not followed, since the caller may read only the fresh ones (the family found this refused). A callee passed on to is read with
the state it is entered in, so a wrapper is judged as the function it calls.

The generated fuzzing could have found this (default against every-check form) and did not, because its
callees never wrote a text and then read or abandoned the views; six such callees are in its prelude now, and
a family of programs (`stress/fuzz/calleeviews.py`: nineteen callee shapes, the caller holding views for
sure, on some path or not at all, reading afterwards or not, one or two fields, called directly or through a
wrapper) is run in both forms under the address sanitizer.

On the final build the family's 1,216 programs give no sanitizer report and no difference between the two
forms: 576 run to their end, 168 fault with a named diagnostic, 472 are refused. Update 219's compiler ran 40
of the refused ones to their end, each only because the value chosen at the run avoided the path that reads
the stale view.

### 15. A `fn` value given to a native loop is ended

The release run's every-check unit failed one case (`fn_value_closure_local_natives_ok`): a closure that
writes a capture, held in a `fn` local and given to `Vec::retain` (or `any`, `all`, `count`, `position`,
`binary_search_by`), left the capture's exclusive borrow live after the closure's scope, and the next read
of the captured variable faulted `diag.aliasing-conflict` on a correct program. Update 219 does the same;
its push ran the gate profile, which has no every-check unit. The call reads the local as a value (a copy
of the box, its own object and borrows) and hands it to the loop's helper, which, unlike the prelude's
function, did not end it. The helper's branch now ends the handle after the loop (`fn_handle_end`,
`cb_drop_value`). The default form kept no borrow and showed nothing; it ends the copy as well.

## What is left

Nothing. The gap this record's first release run found (the every-check build, `cobc --all-checks`, reporting
`diag.aliasing-conflict` at a write `spec/14` §6 accepts when the views a holder keeps of its own field are
replaced before any is read, D-0345 §2.3) is closed: the run is told where such views become stale (§11), and the
three cases run alike in both builds.
Rules this record makes, each with its cases: `[Drop-Reads]`, `[Drop-Reads-Self]`,
`[Call-Callee-Held]`, `[Excl-Copy-Twice]`, the escapes of §1, the order of §6, and the destruction order past 128
nested closure boxes (§3). The reports' summary asked for the model to be extended; the owner removed it instead
(D-0347).

## What was measured

Filled at the gate.
