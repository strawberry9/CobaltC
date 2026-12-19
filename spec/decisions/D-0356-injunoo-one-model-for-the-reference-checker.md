# D-0356 — Injunoo: one model for the reference checker, first as a second judge

Status: decided by the implementer on the owner's word of 2026-12-17 (after the differential fuzzer,
a uniform model for the checker, named Injunoo by the owner, as a decision record and then implemented).
Implemented by `CHG-0504`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0007, D-0011, D-0018, D-0206, D-0283, D-0284, D-0290, D-0314, D-0339, D-0340, D-0341, D-0352,
D-0355
Affects: `spec/14` (§6, the loans analysis; `[Certain-Fault-Refused]` of `spec/18` reads its findings as
static facts), `spec/conformance.md`

## Problem

The static pass that decides which bodies keep a record of references at run time (`spec/14` §6) states a
general model, the facts `deriv(r, x.π, m)` over a control-flow graph, but its implementation is a set of
rules keyed on the shapes of the text. Some 600 functions decide what an expression gives by its form. A
holder's facts are kept under its name, so a struct with two view fields is one holder. Where a reference
ends is its last mention in the text, corrected shape by shape.

The hundred programs of D-0355 and the reviews before them found 92 items about references in that pass.
Sorted by cause:

- a rule written for one shape did not reach the next one: 25. The rule "a closure capturing an exclusive
  slice uses it" was widened four times (a bare slice, a sub-range written, a struct field, an exclusive
  reference), and each time the next shape was unsound;
- a fact kept for a whole value where a field or an element was meant, or for a value where its storage or
  its referent was meant: 19. "A binder of plain data gives no facts" fixed a false refusal and opened
  `&binder` escapes twice;
- the end of a reference computed wrongly: 14. Ending per branch was added for `if`, then for `match` and
  early return, then for `else if` and any depth;
- what a call keeps, from summaries too coarse: 20;
- the static pass and the run disagreeing on where a reference ends or in which order operands are
  evaluated: 11;
- other: 3.

Three fifths have one of three causes that a model of places, loans and liveness over the control flow
leaves no room for. A differential fuzzer then built each generated program in the default form and with
`--all-checks`, which keeps the full record. It found four more holes of the same kinds: programs the
present pass decides and whose full-record run faults (U1 to U4, below).

## Decisions

### The model

1. **One model, named Injunoo.** The name covers the model and the pass that implements it
   (`impl/front/injunoo.cb`, `injunoo_form.cb`, `injunoo_lower.cb`).
2. **Every body is checked in a small form.** A body is a control-flow graph of points. A point is a
   borrow of a place in a mode, a copy or move of a place into a place, or a call on places already
   evaluated. It can also be a read, a write, the end of a local's storage, or a branch, join, loop edge
   or leave. Every construct of the language is lowered to these once:
   - a binder by value is a new local assigned from the scrutinee's part, and a binder by reference is a
     borrow of that part;
   - a `foreach` binder is a borrow of the element;
   - a closure is a value whose parts are the borrows or moves of its captures;
   - a range is a borrow of the place `v[a .. b]`, and a view is a shared borrow of the text;
   - a temporary is a local that ends with its statement.

   After this point no rule speaks of a shape of the text.
3. **A place** is a local followed by projections: a field, an element (a literal, a stable name, or
   unknown), a range (the same three kinds of bound), a variant's payload, and `*`. Two places are
   apart, the same or nested, or perhaps overlapping.
4. **A loan** is made by each borrow point, with its place and mode. A value holds loans, tracked per part
   of the holder to the depth of its type, so a struct with two view fields holds two sets. A copy holds
   what its source holds. A reborrow makes a new loan and also holds what the reference held. A value of a
   type that cannot hold a reference holds nothing.
5. **A loan is live at a point** if some place that holds it may still be used on a path from that point.
   This is computed backwards over the graph. A reference ends after its last use on each path, a holder
   not used again holds nothing more, and a reassigned reference drops what it held.
6. **The one rule.** At each access of a place (a read, a write, a borrow by its mode, a move or an end),
   a live loan conflicts with the access when its place is not apart from the accessed place and its mode
   does not permit the access.
   - If the places are the same or nested and the loan is held on every path to the access, the fault is
     certain and the program is refused (`[Certain-Fault-Refused]`).
   - Otherwise the body is left to the run.

   A body with no conflict is decided. An access through the loan's own holder is no conflict.
7. **An escape is the same rule at `end`.** A reference that outlives its referent is a loan of a local
   live at that local's end. A function's result, and what it stores through its reference parameters,
   hold only what its signature allows.
8. **What a call keeps is read from one summary per function.** The summary is computed from the body in
   the same form, to a fixed point over the call graph. It says whose loans each of these may come to hold:
   the result, and each part reached through an exclusive reference parameter. A `from` clause states the
   result's row and is checked against the computed row. A callee with no body to read (extern, `unsafe`,
   or a `fn` value of unknown target) has the widest row its types allow.
9. **Ends and evaluation order come from the lowering**, for the static pass and the run alike. A call's
   arguments are evaluated left to right into temporaries. An exclusive borrow argument is made at the
   call when the later arguments only read its place. In the first step (decision 14) this order serves
   Injunoo's own verdict only; the run's end tables become Injunoo's in the second step.
10. **The interface to the generator and the runtime does not change.** It stays: the set of bodies that
    keep a record and why, point checks, the end tables, `--report-tracking`, `--all-checks` and the
    runtime record.
11. **Where Injunoo is not sure, it leaves the body to the run.** A construct it does not yet model gives
    "left to the run: not modelled". An incomplete Injunoo is slower, never unsound.
12. **Diagnostics keep their ids**: `diag.aliasing-conflict`, `diag.destroy-while-aliased`,
    `diag.reference-escapes-scope`, `diag.stale-binding`, `diag.move-while-aliased`,
    `diag.borrow-exceeds-source` and `diag.result-source-kept`. The message names the loan, where it was
    made, the access that conflicts with it, and a later use of it.
13. **Injunoo runs in the front end over the checked tree.** While the checker walks a body it records the
    type of each expression and the callee of each call. At the body's end the body is lowered to the form
    and these tables are dropped. After the checker's last pass every body is judged.
14. **Authority comes in two steps.**
    - **First, Injunoo is a second judge.** The present pass still runs and still plans where references
      end. A body is decided only if both decide it. A certain fault that Injunoo finds in a body the
      present pass decides refuses the program. A doubt there leaves the body to the run, which uses the
      present end tables, as `--all-checks` does. In this step Injunoo only makes programs safer: it
      accepts nothing the present pass refuses.
    - **Second, Injunoo becomes the sole judge**, with its own end tables and the old rules switched off.
      This is where programs that today are refused, or keep a record, for a shape's reason become
      accepted and decided.

### Decisions made in the implementation

The numbers in brackets are those of the implementation log (`stress/injunoo/IMPL.md`).

**Where it runs and what it costs**

15. A body is lowered at the end of its walk, so the table of expression types lives for one body only.
    Only the compact form is kept until the judgement [1, 2]. A closure body is a body of its own, keyed
    under the body that makes it, and its verdict counts as that body's [13].
16. A generic body that Injunoo leaves is judged by its instances instead, each with its types known [55].
    A call inside a generic body, when the callee instance has no body of its own, reads the callee's
    generic summary [46].
17. Bodies whose flow or summaries do not settle are "not modelled", never decided. The bound is 200 rounds
    for a flow, and a bound proportional to the number of bodies for the summaries. Summaries only grow
    [21].
18. Changes for cost, with no change of meaning:
    - field names in the access summaries are numbers [64];
    - each body's own accesses are found once and merged along the callee edges [64];
    - bodies are taken one component of the call graph at a time, callees first. A body is prepared when
      its component comes and freed once judged [65];
    - each lowered body is kept at its exact size [66];
    - the flow takes a point again only when its state changed since it was last taken; a point filters
      its state by liveness only where a slot may die there; the pairs a point adds are sorted alone and
      merged in. On a body of 4,000 references live at once (`impl/tests/cases/cobc/
      check_scales_with_nesting_and_references.case`), `--check` took 25.3 s of CPU time with the judge
      before these, 13.8 s after, and 10.1 s without it; the static pass alone (`--certificate F --check`)
      of 4,000 element references 19.0 s before, 7.3 s after, 2.8 s without. The memory stays
      quadratic in such a body (1.5 GB against 0.2 GB): every point keeps its own state.

**Loans and what holds them**

19. Two loans per parameter stand for what it holds on entry and, for an exclusive reference, what its
    referent holds. Summaries are read off the exit state [3]. Holding is tracked to three levels of a
    program's own structs; a `std` type is one part [4].
20. A copy of an exclusive reference is a reborrow of its referent. A copy of a whole local whose value
    holds an exclusive reference is an exclusive use of it (`[Excl-Copy-Twice]`) [5, 23]. `clone(&x)` is a
    copy of `x` [14]. A whole local that has been moved out holds nothing afterwards [50].
21. What a dead part holds is dropped, except for locals that some point borrows, since a live reference
    may still reach their contents [22]. An assignment to a whole local kills the loans of places through
    it [28].
22. Reborrows and stores:
    - a reborrow through a shared `*` holds what that shared reference holds; through an exclusive path it
      keeps what the holder holds [36];
    - what is stored behind a reference is in the parts of what it refers to, not in the reference's own
      part [42];
    - a store through a temporary that borrowed a local's own part goes to that part only [41];
    - a value read through several references holds what the innermost view holds [57].
23. A copy or read of a value that holds no reference gives no path to what is behind a `*` in it [35]. A
    borrow of a `static`, a literal or a `const` makes no loan, since static data does not end [45].

**Places**

24. When elements are the same or apart:
    - `v[i]` and `v[i]` are the same element only when `i` is written once and not declared in a loop;
      different variants' payloads are apart [9];
    - inside `if (a != b)`, and the other forms that make two names differ, `v[a]` and `v[b]` are apart
      [25];
    - two ranges of one place that meet at a stable name (`[0 .. mid]` and `[mid .. n]`) are apart [58].
25. The two borrows of `swap_places` do not conflict with each other, since two places of one type are one
    place or disjoint (`[Swap-Places]`) [48]. A shared borrow given to a `std` call that only measures its
    argument (`Vec::len`, `String::len` and the like) reads the place, not what its elements refer to
    [59].

**Accesses**

26. Accesses through references:
    - ending or overwriting a place leaves alone the loans of places behind a `*` past it;
    - a move is deep, except past a shared `*`;
    - reads and exclusive borrows are deep [11].

    A write or read through a reference after a place's field prefix uses that reference [32]. An operand
    of an operator that is a place is read where it is, not moved [43].

**Certainty**

27. A fault is certain only when all of these hold [6, 31]:
    - the two places are the same or nested;
    - the loan is held on every path from its borrow;
    - its holder is surely live after the access. This is a second liveness, in which an exclusive borrow
      covering the holder may overwrite it;
    - the loan is not behind a `*` past the accessed place.
28. Loans that reach a value only through a summary, a store through a reference, or a read through one
    are "may" only, and never make a refusal certain [7]. An earlier argument's reference met inside a
    nested expression of a later argument is never certain, since that order is the run's (D-0284) [37].

**Ends and liveness**

29. A temporary is ended at its statement's end only when it was borrowed. A condition's temporaries end
    at the condition's end, and an arm's at the arm's end. On a return path every pending borrowed
    temporary ends [10, 33].
30. An end is a use of what the value holds when its destructor may reach through it: a guard, a thread
    handle, or a type with a `drop` function that holds references [19].
31. A closure's or `fn` value's end keeps its captures' loans live, because a closure holds its
    references as long as it lives (`spec/15`). So the text a closure views cannot be written while the
    closure is in scope [60]. That end is not a read against an owner's end at the same block close: the
    closure's destruction reads none of its borrowed captures [67].

**Evaluation order of calls**

32. An exclusive borrow argument (`&mut p`, a range, or an exclusive reference passed on) is made after the
    later arguments when they only read its root [8]. The same holds for a shared reborrow of a reference
    path [44].
33. A borrow argument of storage that no call can move is made at the call when no later argument assigns
    its root or passes it whole [51]. Such storage is a local that is not a reference, a field chain, or
    `*r` of a reference local. An assignment whose place is found through a call evaluates its right side
    first, when that side writes none of the locals the place names [53]. The names are read through an
    index computed from them too (`*Vec::index_exclusive(&mut v, Vec::len(&v) - 1) = e`): twelve decided
    programs of the local stress corpus lost their decision without it (the gate's sweep).

**Summaries**

34. Rows are split in two: the result (or a store) holds a loan of the argument itself, or only what the
    argument's referent holds [18, 26, 30, 47]. Declared types narrow the widest row:
    - a result or parameter type holding no reference of its own cannot be given a reference argument
      itself [18, 26];
    - a callee's type parameter is opaque, even where a program type shares its name [39];
    - a parameter whose type is a bare type parameter is not stored through, unless the callee also takes
      a `fn` value [49].
35. Three cases get the widest summary:
    - a by-value parameter that holds an exclusive reference inside a value [27];
    - a body with `unsafe`, which is still checked [12];
    - `spawn`, whose handle holds every argument until it is joined [17].

    A guard is an exclusive reference [17].
36. An exclusive reference passed where the callee declares a shared one is a shared reborrow [29].
    Intrinsics that write through an argument take it exclusively [38].
37. A computed row that goes beyond a `from` clause is a doubt (left to the run), not a refusal, since
    rows are "may" [16, 34].
38. Access summaries record, for each body and parameter, which fields it may read and write through the
    parameter, or that it may touch the whole. An exclusive reborrow of `*p` given to a callee that touches
    only some fields does not conflict with a live loan of another field. The present pass reads its own
    access summary the same way [54, 62].

**Closures and `fn` values**

39. A closure's effect is applied where it is made, from its body's summary, capture by capture. A borrowed
    capture holds its borrow; the closure object itself is no source [24, 63].
40. A call through a `fn` value takes the value as its first argument, and stores nothing into the value.
    A closure that stores what an argument holds into a capture is left to the run where it is made [20,
    52, 56]. A parameter that the `fn` type declares shared, given an exclusive reference, is a shared
    reborrow [44].
41. A `move` capture copied from a value that holds an exclusive reference uses the referent exclusively
    only when the closure's body writes through it. A closure that only reads may run while a shared
    reborrow lives [61].

**Judge mode**

42. The second judge is on by default; `COBALTC_INJUNOO=off` turns it off. It acts on each body the present
    pass decided [15, 40]:
    - a certain fault refuses the program. The first one in source order is reported, with the
      diagnostic's id and a message naming the loan;
    - "left", "point check" and "not modelled" add the body to those that keep a record, with the reason
      `Injunoo: …`, which `--report-tracking` prints.

    Bodies the present pass left are untouched. The variable takes parts separated by commas: `off`,
    `judge` (the default, kept as a name for it) and `shadow:FILE`, which writes, per body, where the two
    verdicts differ, and a summary line, with the judge on or off. With `off` alone nothing is recorded.

**The steps after this one** (decided 2026-12-18 under the owner's delegation; neither is part of this
decision's change)

43. **The proof comes before the sole-judge step** [68]. The Injunoo form and its rules are stated in Lean
    and proven sound (no access through a dead or conflicting loan in an accepted body) before Injunoo's
    verdicts replace the present pass's, and before any of the present pass's code is removed. The
    second-judge step does not wait for it, since a second judge accepts nothing new. What the proof does
    not cover, the lowering to the form and the code's agreement with the rules, stays with the fuzzer and
    the probes.
44. **Injunoo's verdicts are certified, and the validator is what is proven** [69]. For each body it
    decides, Injunoo gives a certificate: the loans, the points where each is live, and for each access
    the reason no live loan meets it. A small validator, separate from Injunoo and sharing none of its
    analysis, checks the certificate against the body's form; a body whose certificate does not check is
    not decided (it keeps its record at run time), and the compiler says so under `-v`. The Lean work of
    decision 43 states the form, the rules and the validator's check, and proves that a certificate that
    checks means a sound body. The validator is written in CobaltC from that statement, small enough to
    read against it line for line. It is part of the sole-judge step. It is not yet designed or sized.
45. **The formatting intrinsics use a reference argument at the call.** One program the second judge
    leaves to the run (`printf("%v %v\n", Option::unwrap_or(HashMap::get(&m, k), &0),
    Option::is_some(&HashMap::remove(&mut m, k)))`) ran to the end with the record kept, where a function
    reading the same parameters faults. The cause is older than Injunoo and is in the lowering:
    `printf`, `sprintf`, `eprintf`, `String::appendf`, `File::printf` and `TcpStream::printf` checked a
    reference argument only where it stands, and read a `&String`'s or a view's text when the output is
    put together, after every later argument. With an `if` choosing `&v[0]` or another text and a later
    argument clearing `v`, the text was read out of freed memory. Decided: the intrinsics use a reference
    argument at the call, after every argument, as a function's body reading its parameter does
    (`spec/14` §6). In a body that keeps its record, each such argument but the last has its read checked
    again once all arguments have run; a body that is decided is not touched, since the facts already
    refuse the shape there. A number written `*r` by the program is read where it stands, as before.

### What the second judge changes for a program

- **A program decided before stays decided, except where the old decision is unsound.** Over the 3,589
  programs measured (below), 8 bodies move from decided to keeping a record, each with its cause:
  - six fuzzer programs of the form `either(&v[i], &zero, no)`. Each returns a reference that may be
    `v[i]`, and `v` is pushed to while that reference is used: a conflict by the language. The run is
    clean only because the result happens to be `&zero`;
  - two functions of one program (`get_int` and `get_bool`), with the shape `find_entry(d, …)?` inside a
    function `from sec, key`. The present pass decides this shape wrongly. A variant of it that the present
    pass decides prints freed text in the default build, and faults with `diag.destroy-while-aliased` under
    `--all-checks`.

  In the repository's own programs, one conformance case moves: it prints `HashMap::get(&m, "k7")`'s value,
  defaulted by `&0`, beside `HashMap::remove(&mut m, "k7")` in one `printf`. This is the same class as the
  fuzzer's `either` programs: with a local default the present pass refuses the line. The case's subject
  is another one, and reading the value where it is evaluated (`*…`) keeps it decided.

  The compiler itself (10,233 bodies) stays decided. So does every other decided program of `showcase`,
  `bench`, `book/examples`, `impl/conformance` and `impl/tests`.
- **Refused at compile time** where the present pass decides and the fault is certain, all with
  `diag.aliasing-conflict`:
  - U2: `&mut g[1][0 .. 4]` taken while `b = &g[1][0]` is used later;
  - U2b: the same range given to a call;
  - U4: a struct's view field, viewing text reached through an exclusive reference, read after the text
    has grown;
  - a closure holding an exclusive reference to a local, stored in a struct field and called after the
    local is written;
  - one exclusive reference passed twice to one call (`two(r1, r1)`, a program of `impl/tests/fragment`
    whose header expects this fault). The first copy is used after the second retired it
    (`[Excl-Copy-Twice]`). The present pass decides it, and the full record does not see it either.
- **Left to the run** where the present pass decides and the fault is possible. The body keeps a record,
  and the run stops at the fault:
  - U1: an element reference kept from a two-source `from` while the `Vec` is pushed to
    (`diag.stale-binding`);
  - U1b: the same with an element written (`diag.aliasing-conflict`);
  - U3: a closure viewing an exclusive parameter's text, the text written while the closure is still in
    scope (`diag.aliasing-conflict`);
  - the `find_entry(d, …)?` shape above (`diag.destroy-while-aliased`);
- **Nothing that was refused is accepted.** The false refusals the fuzzer found (F1 to F4, a nested `Vec`
  row held and the like) stay refused until the second step.
- **Cost.** Compiling `impl/cobc/main.cb` takes about 10 % more time (8 to 12 % by build and run) and
  6 % more memory (Evidence, J4).
  In a profile Injunoo is about 6 % of the run: recording types and calls about 1 %, lowering 2 %, the
  judgement 3 %. The memory is the lowered form of every body, held until the summaries settle. A program's own run is unchanged unless one of its bodies moved.

### The two steps of authority

- **Now: second judge.** It is on by default from `CHG-0504`, and `COBALTC_INJUNOO=off` switches it off.
  The bar for that was a compile-time cost under a tenth on a quiet machine at `-O2`; the measures sit at
  it (Evidence, J4). It is on all the same: with it off, four shapes the fuzzer found run and print a
  wrong value with no fault, and a hole that is known is not left open for a tenth of the compile time.
- **Later: sole judge.** Injunoo's verdicts and end tables replace the present pass's, the old rules are
  switched off at their exits, and the per-shape code leaves `typecheck.cb`. Before that step, all of
  these must be true:
  - the proof of decision 43 is done, and the validator of decision 44 checks every verdict Injunoo
    gives as the only judge;
  - Injunoo writes the end tables the run reads (decision 9), and `--all-checks` builds from them;
  - the conformance cases whose verdicts move for a stated reason are listed and recorded again;
  - every program the present pass accepts is accepted by Injunoo alone;
  - every program the present pass refuses is refused by Injunoo alone, or is listed as a false refusal
    that Injunoo removes: F1 to F4, the "not done, by decision" list of D-0355, and the expected changes
    below;
  - threads and guards are modelled to the depth of a `spawn`'s arguments and a guard's contents, not as
    the widest row;
  - `spec/14` §6 is written again around the model, keeping the named per-shape rules as examples where a
    conformance row cites them;
  - the compiler builds itself with Injunoo alone in no more time than today plus a tenth.

Three changes are expected in the second step, by design:
- a struct field overwritten before its next read is dead (holders per part);
- a later argument's temporary slice is dead before the call;
- a reference reassigned every round after its last read does not conflict with a write in between.

### Not done, by decision

- Threads and guards are modelled shallowly: a `spawn`'s handle holds everything its arguments hold until
  it is joined, and a guard is an exclusive reference. This is sound (it can only leave bodies to the run)
  but not precise.
- The false refusals of the present pass (fuzzer F1 to F4) wait for the second step, since the second
  judge accepts nothing the present pass refuses.
- Three faults known from the fuzzer and the suites are found at run time only, by both judges:
  - a closure called through a shared reference that writes a capture (`diag.borrow-exceeds-source`);
  - two calls of an emptied `fn` value (`diag.stale-binding`).

  The default build's run checks, which keep no record, stop each of them.
- The present pass's code stays; nothing is removed in this step.
- Holding is tracked to three levels of a program's own structs, and a `std` type is one part. Recursive
  types stop at the first recursion.

## Evidence

Each measure compares the judge on with the present pass alone. The oracle is the full-record run
(`--all-checks`) of the final compiler of Update 228.

- **J1: what was decided stays decided.** 3,589 programs, of which the present pass accepts 2,302:
  - the 123 real programs of D-0355;
  - 842 conformance cases (`spec/08`, `10`, `14`, `15`, `16` and `19`);
  - 1,234 programs of the checker's case files;
  - 947 review probes;
  - 443 fuzzer programs.

  8 bodies move, each listed above with its cause; 17 more move in programs whose expectation is a fault.
  These corpora were measured with the implementation before it was brought onto Update 228.
  On Update 228 with this change (the judge on by default):
  - the compiler: 10,233 bodies, none moved, and `cobc --report-tracking impl/cobc/main.cb` says "no
    run-time tracking";
  - the decided set of `showcase`, `bench` and `impl/tests/programs` is the same, line for line, as
    before;
  - the lowering sweep, judge on against off (`--emit-c`, whether the C is decided), covered every
    tracked `.cb` with `fn main` in `impl/conformance`, `showcase`, `book/examples`, `bench`,
    `impl/tests/programs` and `impl/tests/fragment`, and the performance guide's programs: 3,069 files.
    1,681 are decided both ways, 243 not decided both ways and 1,144 refused both ways. One file moves:
    `two(r1, r1)` above, newly refused. The `printf` case above, unrepaired, moves from decided to not
    decided; repaired, it is decided both ways.
- **J2: every new refusal is a fault.** In the corpora there are 4 refusals, each faulting under
  `--all-checks`: U2, U2b, U4, and the closure stored in a field. In the repository there is one more,
  `two(r1, r1)`: a fault by `[Excl-Copy-Twice]`, as its file's header says, which the full record misses. No
  correct program is refused.
- **J3: what the judge catches.** 16 programs are decided by the present pass and fault under the full
  record. Of these, 13 are refused or left to the run. The other 3 are run-only faults that the default
  build stops.
- **J4: cost.** `cobc --emit-c impl/cobc/main.cb` with the compiler built at `-O2` (the default build), on
  an otherwise idle machine, the judge off and on alternately, three runs each (medians), on the final
  build of this change:
  - wall time 185.0 s off, 207.8 s on: 12.3 % more;
  - CPU time (user) 182.0 s off, 205.3 s on: 12.8 % more;
  - peak memory 1,082,564 KB off, 1,142,052 KB on: 5.5 % more.

  An earlier build of the same change, before the changes for cost on large bodies (decision 18), measured
  8.1 % more wall time and 5.7 % more memory the same way; over the six pairs together the median is
  10.0 % more. The runs off vary by up to 7 % among themselves, so the cost sits at the bar of a tenth.
  Injunoo's own functions are about 3 s of the difference; the rest is the recording of every
  expression's type, the lowering, and the memory they hold, spread over the whole run. The checker
  checks a program again after its rewrites (D-0162), and the record and lowering of each round but the
  last are thrown away: a cheap saving is not in sight there, since which round is the last is known only
  after it. Earlier, at `-O0`: Injunoo's share of a call-graph profile about 6 %.
