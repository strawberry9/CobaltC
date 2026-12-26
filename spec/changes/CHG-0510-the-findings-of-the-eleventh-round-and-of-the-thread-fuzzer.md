# CHG-0510 — The findings of the eleventh round of programs and of the thread fuzzer

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.122601); Update 235
Implements: D-0356 (decision 136)
Affects: the checker (`impl/front`), the code generator (`impl/back`), the runtime (`impl/cbrt`), `spec/07` 1.4.1,
`spec/10` 1.12.2, `spec/14` 1.62.0, `spec/18` 1.16.2, `spec/19` 1.31.0, `spec/registry/diagnostics.md` 1.83.0,
`spec/conformance.md` 3.349.0, the book, the guide, `README.md`. One form is newly refused (`&mut *p` of a
`rawptr`, which stopped the compiler); no other rule of the language changes.

## Why

Update 234 made Injunoo the only judge of references. It was then tried as a user would try it: thirty programs
of three hundred to five hundred lines written against the book alone (threads, parsers and tables, containers
and closures, raw memory and C), each with an oracle, each run in six forms, and each with mutants that break a
rule on purpose (251 of them); a generator of thread programs (5,145 programs, each built plainly and with
`--all-checks`); and the earlier fuzzer on 1,500 more programs. The earlier fuzzer found nothing. The programs
and the thread generator found programs the default build ran wrongly where `--all-checks` stopped them, programs
both builds ran wrongly, and correct programs stopped or left to the run without need.

## What changed

1. **Reads that nobody checked.** The slot of a slice or reference stored in an element or a field, reached
   through a stale reference; a text copied from a stale view; a stale slice handed on to a function that takes it
   unchecked, or lent to a thread; a slice a closure carried to a thread. The default build read or wrote freed
   memory in the last three where `--all-checks` faulted; both builds did in the first two.
2. **A guard's end.** A reference into a mutex's value, also one obtained through a helper or `HashMap::entry`,
   no longer outlives the guard: the guard's end faults while it is live.
3. **What a thread was lent** cannot be cleared, dropped, reassigned or moved by growth before the join: the
   statement faults. Before, both builds freed it and the thread read on (the default build silently).
4. **A reference received from a channel and handed to a function** is held while the function runs; a write by
   another thread faults. Both builds missed it.
5. **Decided where it was not right.** A slice stored through a `RwLock`'s write guard inside a helper; a holder
   declared outside the block of what it holds, with nothing after the block; a body left to the run that was
   requested only as a variant. Each was decided, and ran unchecked.
6. **Refused where it is certain.** A reference a function with `unsafe` returns out of its parameter, held
   across a write of the owner; an accessor with a faulting arm, as the plain one; the
   reference a pattern takes out of an accessor's `Some(…)`.
7. **Correct programs.** Six shapes stopped by the checks themselves run (a handle or `fn` value declared before
   its value, references into an inner `Vec` held by a closure or a channel, a received reference bound to a
   local); two refused ones are accepted; twelve shapes left to the run are decided, among them types that
   contain themselves. A destructor that spawns no longer hangs a faulting program.
8. **Reports.** A fault where a function ends names the closing brace; the two builds print the same notes; a
   reason for leaving a body to the run names the type or the call; a mistyped `return` in a `from` function is
   reported as the type error it is; `&mut *p` of a `rawptr` is a message, not a stop of the compiler; C that did
   not compile for a struct met only behind a `rawptr` does.
9. **A call to C under a schedule seed** that lasts no longer holds the turn (`--explore` hung).
10. **A long list through `Arc`** ends in the destruction's loop when its head is dropped or replaced in a decided
    program, as one through `Box` or `Rc` does. A shortcut for a local `Arc` called its destructor, one call for
    each cell, and a list of some hundred thousand cells ran out of stack. `--all-checks` was right.
11. **The checker's time.** A reference moved forward through itself in a loop inside another loop, then stored
    behind another reference, took the checker half a minute, or more than anyone waits: it asked where the same
    places lead again at every depth, a number of steps exponential in the depth. The answers are kept within one
    question (in the validator too, written separately); no answer changes. Reported from a compiler written in
    CobaltC.
12. **The compiled `std` serves a program with a destructor of its own.** Such a program noted a value being
    returned at all times, others only once a thread runs, so the texts differed, the library was refused whole,
    and the program was lowered twice. The text is one now, under a flag of the runtime (`cb_ret_notes`) that the
    first `spawn` sets, or the program as it starts. Same reporter.
13. **Documents.** The book on closures through a shared reference and on the shapes left to the run; the card
    and the guide give `diag.borrow-exceeds-source` both phases; `README.md` says how to report a problem.

## Left as it is

- A value moved while a reference into its heap storage is live (a `Box`'s value, a `Vec`'s elements, also into a
  channel): the reference stays valid and every later access is checked against it; there is no fault at the
  move. `spec/07` says so.
- A reference `std` gives out of its own storage (`HashMap::get`) held across a call that changes other keys: left
  to the run, which stops a real overlap.
- An accessor's `Option` kept whole under a name (`o = first(b)`), its owner grown, and unwrapped only then: at the
  growth it may be `None`, so it is left to the run, which stops an access that meets the reference (a growth that
  moves the elements, a write of the element) and no other.
- A reference made by `reclaim` where the caller's conflict is not certain: the run has no record of its owner.
  This is inside `unsafe`.
- The stability marks: both parts stay *moving*. This round found programs the default build ran unchecked, so
  the condition of `spec/STABILITY.md` §4 on soundness findings is not met by this edition's history.

## Checked

- Every finding's program, default and `--all-checks`, GCC and Clang: the builds agree, with the outcome its row
  states. Each fix has conformance cases; the thread generator's reduced programs are rerun by its `regress.py`.
- The compiler's own source stays decided; the decided list of the showcase, the benchmarks and the test programs
  is what it was, but for the shapes named above.
- A first release run, on an earlier commit, was red. Its test programs led to right programs the new reading of
  results refused (a struct returned from one of two parameters; an accessor's `None`, or `Some` of a literal):
  what a result surely holds is again what every path that returns gives it, and only a reference taken out of a
  payload is read leaving out `None`'s path. `conf.struct-result-from-another-path` and
  `conf.option-result-on-its-other-path` hold this.
- The same run's AddressSanitizer part found the `Arc` list of item 10: `conf.rc-chain-destroyed-in-loop` had it
  too short to show without the sanitizer's larger frames, and is now three times as long. Every shape a type can
  contain itself by (`Box`, `Vec`, `Rc`, `Arc`, a mutex, mixed, shared handles, two threads) ends 600,000 deep on
  a stack of 1 MiB. Four of the runtime's six bounded proofs had stopped at a declaration CBMC 5.12 cannot read;
  it is two statements now, the machine code is the same, and the six proofs pass.
- The release profile's other programs had not run since the standard library is linked from compiled objects
  (D-0352), and two of them had to follow: the constant-time harness looked a report's line up in the wrong C
  file and took decisions the source marks public for leaks (it now reads each C file as it was compiled, and
  counts what it cannot place as a leak), and the fetch of a revocation list expected the old message for a 404.
  Neither was a fault of `std`.
- The lowering's table of runtime entries (`impl/cir/rt.cb`, generated) had not followed this Update's new entry;
  it does now, and the checks before a gate compare it with what its generator writes.
- The gate profile, on the commit pushed; the commit message names its run. **The release profile was not run whole
  on it.** Of the units it has beyond the gate profile, on earlier commits of this Update: the fixpoint, the slow
  cases and the other proof kernels were green; the suite under AddressSanitizer had the one failure of item 10,
  since fixed; the stress programs' two outdated checks pass on their own since they were repaired;
  ThreadSanitizer ran on the concurrency cases alone and the `verify` form on one section, both green; the public
  servers were not tried.
