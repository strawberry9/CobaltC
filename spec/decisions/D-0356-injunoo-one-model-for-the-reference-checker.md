# D-0356 — Injunoo: one model for the reference checker, first as a second judge

Status: decided by the implementer on the owner's word of 2026-12-17 (after the differential fuzzer,
a uniform model for the checker, named Injunoo by the owner, as a decision record and then implemented).
Implemented by `CHG-0504`; the trial of decision 46 by `CHG-0505`; the sole judge (decisions 70 to 92) by
`CHG-0506`; decisions 93 to 95 by `CHG-0507`; Injunoo alone (decisions 96 to 121) by `CHG-0508`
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

"The present pass" below is the pass that judged references before Injunoo, by the facts of `spec/14` §6. It
judges them no longer: since `CHG-0508` Injunoo alone says which bodies keep a record of references. Decisions
14, 42, 46 to 48 and 83 record the steps on the way there, each as it stood when it was made.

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
      accepted and decided. (Taken: decision 83 for the refusals, decisions 96 to 119 for the rest.)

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

43. **The rules are proven sound in Lean** [68]. Done (`CHG-0508`): `proofs/Cobalt/Injunoo.lean`, with no
    `sorry` and no axiom of its own. The rules are stated once, in `proofs/Injunoo-rules.md` (R1 to R15), and
    the proof and the validator of decision 44 both follow that file. It was set to come before the sole judge
    and came after it: the owner put the sole judge first (2026-12-19). What is proven, of any form whose
    claim checks:
    - no path through the body reaches an access that meets a live loan, with references to any depth
      (`sound`, `core_sound`, `deep_sound`);
    - the same over a program of bodies that call each other, recursion included, where each kept summary
      says no less than its body's claim (`prog_sound`);
    - no access of a body conflicts with a thread it started, under two assumptions that are stated and not
      proven: a running thread's handle holds what the thread was lent and is still to be used, and a thread
      does only what it was lent allows (`no_race`).

    What is outside the proof: that the lowering gives the form of the body; that the reasons an access meets
    no loan (N1 to N12) are right about the run; the two assumptions about threads, and two threads against
    each other; and the views a struct holds of its own field (R15). For these the evidence is the fuzzer, the
    probes and the differential against `--all-checks`.
44. **Injunoo's verdicts are certified, and the validator restates what is proven** [69]. Done (`CHG-0508`):
    `impl/front/injunoo_validate.cb`. For each body it decides, Injunoo gives a claim: the loans, the slots
    live after each point, the pairs of slot and loan held before each point, the summaries read and the one
    given. The validator reads the claim against the rules, point by point and edge by edge. It computes no
    fixed point and shares no code with the analysis. A body whose claim does not check is not decided: it
    keeps its record, and `--report-tracking` says so. The validator is not itself proven: the proof is of the
    rules, and the validator is written to be read against them, each function naming its rule. It does not
    check:
    - the lowering of the body to the form, and which reading a body must pass (decision 96);
    - the following of a thread's handle (decisions 97 and 107), which parameters threads may run (decision
      98) and the escapes of decision 99. Each of these can only leave a body to the run;
    - what it is given: the fields a callee reads and writes through a parameter (decision 54), a capture
      never written through (decision 61), which stored views are shared, and the table of a struct's cells;
    - which conflicts are certain. A wrong answer there refuses a right program; it accepts no wrong one.

    Its cost is a small part of Injunoo's own time, and within the noise of a whole compile.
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

**The trial of the sole judge** (2026-12-19 and 20, on the owner's word that the sole judge comes before
everything else; `CHG-0505`)

46. **Injunoo was tried as the only judge, and it was not yet one** (Update 231; decisions 70 to 119 are what
    has changed since). The present pass's refusals for a
    conflict of an access with a live borrow were kept back, and Injunoo's verdict alone said whether a
    body is refused, left to the run or decided. Measured on the conformance cases, the report and probe
    programs of earlier rounds and the fuzzer's corpus, each built in the default form and with every
    check kept:
    - In the first form of the trial 231 conformance cases moved. In 84 only the words of the refusal
      differ. In 74 a fault the present pass refuses is left to the run, because a loan that comes out
      of a callee's summary is never certain (decision 28). In 54 a fault that is refused or found at
      run time today is accepted with no record kept.
    - Of those 54, Injunoo decides every body in 44. The shapes: a struct's views of its own fields,
      stored or written by a callee; what a thread is lent, which lives to its join; a reference whose
      end is deferred by `[Ref-Binding-Last-Use]`; a `Vec` of exclusive references, which holds them to
      its block's end; and two parts of one `Vec` element.
    - With those shapes given back to the present pass or corrected (decision 47), four programs of the
      earlier report sets were still accepted that are wrong: each duplicates an exclusive reference, by
      copying a struct that holds one, by taking one out of an `Option` twice, or by capturing one in a
      closure. Three of them run to the end in the default build and stop with a reference fault when
      every check is kept; the fourth runs to the end in both.

    So Injunoo's model did not yet hold everything the present pass's rules held, and a program it
    decided was not for that reason a sound one. It stayed the second judge, which accepts nothing new.
    Before the sole-judge step Injunoo's form had also to hold the shapes above: views of a referent's own fields across a call, a lend to a thread, the deferred end,
    and every way an exclusive reference is copied.
47. **Three corrections to Injunoo, in force for the second judge.**
    - A loan that a binding holds of one of its own parts meets a write, a move or an exclusive borrow
      of a part of that binding (`d.lines` holding views of `d.text`). It is a doubt, never a certain
      fault. Before, a loan held by the binding that is accessed was skipped.
    - A named generic value whose type arguments hold an exclusive reference or slice (a
      `Vec<ref<T, exclusive>>`) uses what it holds at its block's end, as a value whose drop reads does.
    - Past an element of a `Vec`, two places are not apart: two fields of one element, or two elements
      of an element, may overlap (`[Index-Vec]`: an access to a part of an element is an access to the
      element).
48. **The trial is kept as a switch, off by default.** `COBALTC_INJUNOO=sole` reads a program the
    present pass refuses for a conflict of references once more. In that reading the pass keeps each
    such refusal back and counts it; the program is accepted where every kept refusal is in a body that
    Injunoo decides, also when every holder is taken to live to its end, and where none of those bodies
    spawns a thread, takes views of a referent's own fields from a callee, or has a parameter or binding
    that holds a reference inside a value (a struct, an `Option`, a `Vec`, a closure). In every other
    case the first reading's refusal stands, word for word. A program the present pass accepts is not
    read twice and is built as without the switch. `COBALTC_INJUNOO=sole,why` says on standard error
    what kept a refusal. The switch is for measuring Injunoo against the present pass. It is not for
    building programs: what it accepts rests on Injunoo alone, which decision 46 found unsound in
    shapes the conditions above were written around, and nothing proves there are no others.

### What the second judge changed for a program (`CHG-0504`)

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
  row held and the like) stayed refused until the second step (decision 83).
- **Cost.** Compiling `impl/cobc/main.cb` takes about 10 % more time (8 to 12 % by build and run) and
  6 % more memory (Evidence, J4).
  In a profile Injunoo is about 6 % of the run: recording types and calls about 1 %, lowering 2 %, the
  judgement 3 %. The memory is the lowered form of every body, held until the summaries settle. A program's own run is unchanged unless one of its bodies moved.

### The two steps of authority

- **First: second judge** (`CHG-0504`). On by default at a compile-time cost of about a tenth (Evidence, J4):
  with it off, four shapes the fuzzer found run and print a wrong value with no fault, and a hole that is
  known is not left open for a tenth of the compile time.
- **Second: sole judge.** Taken in parts: the refusals by decision 83 (`CHG-0506`), and by `CHG-0508` which
  bodies keep a record (decision 96), the families that were the present pass's (97 to 116), the end schedule
  and the call-time checks (117 and 118), what is certain (119) and the removal of the present pass's
  reference facts. What was asked of this step, and where it stands:
  - the shapes of decision 46 are in the form, and a refusal is lifted without the conditions of decision 48:
    done;
  - the proof and the validator: done, with the limits stated in decisions 43 and 44;
  - Injunoo writes the end tables the run reads: decision 117, done;
  - every program the present pass accepted is accepted, and every one it refused is refused or listed as a
    false refusal: by the differential (Evidence, J5);
  - threads and guards are modelled to the depth of a `spawn`'s arguments and a guard's contents: decisions
    76, 97, 98, 103 and 108;
  - `spec/14` §6 is written around the model, the named per-shape rules kept as examples where a conformance
    row cites them: done, and the facts' own text is gone with them;
  - the compiler, built by itself with Injunoo alone, is decided: done.

Three changes come with the second step, by design:
- a struct field overwritten before its next read is dead (holders per part);
- a later argument's temporary slice is dead before the call;
- a reference reassigned every round after its last read does not conflict with a write in between.

### The sole judge (after the trial of Update 231)

The trial (`CHG-0505`) measured Injunoo as the only judge and found programs it accepted wrongly. The
decisions below close what the trial and the measurements after it found; they are numbered as the
comments in `impl/front/injunoo*.cb` number them.

70. A copy of a value that holds an exclusive reference (a struct with a `ref<T, exclusive>` field, an
    `Option<&mut T>` unwrapped twice, a closure's capture of one) is an exclusive reborrow through what
    it holds, not a second free holder: the copy and the original cannot both be used while either lives.
71. What a referent holds of itself (a struct's views of its own field) crosses calls: a summary carries,
    per parameter, the fields those views are of; the caller's loan of the local lent whole takes them;
    a later whole exclusive lend meets the views where the callee writes one of those fields (decision
    54's write sets), a part write where the part is one. Inside the callee the parameter's referent is
    treated the same (one leading `*`).
72. `spawn` holds what it is lent exclusively (no shared-reborrow shortcut), and a loan made at a point
    that reaches the same point again around a loop is met there when a holder kept it and lives.
73. Summaries say what a result surely holds (`ret_must`, off in a recursive component): the caller's
    result then surely holds the argument's loans, so a conflict with it can be certain.
74. A named holder used earlier in a point's own simple statement is met there (its end follows the
    statement); read in the sole judge's pass. Subsumed by 75 where the tables are read.
75. The sole judge's pass reads where the run ends bindings: the nine tables the generated program reads
    (`early_ends`, `binder_ends`, `nested_ends`, `releases`, `releases_before`, `cond_ends`, `then_ends`,
    `else_ends`, `arm_ends`) become `K_LAPSE` points in the lowered form, and the reading in which every
    holder lives to its end (lapse or END) is then the run's own reading. Decision 9 turned round: the
    end rule stays one piece of code, read by the run and by Injunoo, instead of Injunoo writing tables.
    Not placed (so the holder lives longer in Injunoo than in the run, the safe side): a `match`
    scrutinee that is a place, an assignment's value lowered as an operand, an implicit else, a field
    path through a reference.
76. A lock guard is a holder of what it guards: its END, or a write of it, meets the loans made through
    `*g` (the data is unlocked there).
77. A `Vec` of zero-sized elements has no storage a push can move: element loans are of any index, bound 0.
78. A `fn` value called where it stands is borrowed by the call until it returns. The borrow is made when
    the call is, after the arguments (`[Call-Callee-Read]`): an argument may give the place a new value
    first (`f(clobber(&mut f))`), and an exclusive argument of the place itself that lives into the call
    meets the borrow.
79. A binary operator's non-copy place operand is borrowed and read after the other operand is evaluated
    (the other operand may not write it in between).
80. Decision 70 for closures, narrowed: the closure's hold of what a captured exclusive reference refers
    to is exclusive only where the body writes through the capture or uses, as a value, something rooted
    at it that holds an exclusive reference (a twin, passed on or stored); a body that only reads through
    it, or lends parts of it shared, holds it shared (spec/14 section 6: such a closure may be made and
    called while a shared range lives). `expr_twins` in the lowering.
81. Decision 71 withdrawn as a judgement, kept as a flag. A struct's views of its own field are the
    facts' rule: a view left stale by a write is no fault until it is read, the callee that leaves one is
    decided, and the caller that reads it is refused. Injunoo has no per-field liveness and no "stale on
    exit" summary, so under 71 it doubted every such callee and lost programs the default build decides
    (the `struct_views_*` cases). Now: a conflict met through a parameter's views of its own referent, or
    with a loan a callee's summary says it stored in the argument's own referent, is not a finding; the
    body gets verdict kind 5 ("the facts' rule"), and so does any body with a call whose summary stores
    so. Kind 5: in the default build the facts' word stands unchanged; in `sole` no refusal is lifted
    while any body the facts decide has it; in `only` the body keeps what the facts left. The family is
    therefore not Injunoo's yet. To take it over: per-field holder liveness and a summary of the fields
    left stale at exit, the call then being the write in the caller.
    `std::slice_parts` (D-0291, a body its rule decides) is decided by name, as the facts do.
82. The value of a `match`, `if` or block assigned to a place is lowered into a temporary and moved to
    the place after it (`t = match (&t) { Some(n) : f(n), ... }`): the binders of the arms are ended
    before the place is written, as in the run. Lowered straight into the place, the write stood inside
    the arm, and the reading in which holders live to their ends met it (`gen::lower_elem_ref_let`, the
    one body of the compiler `only` left to the run).
    Decision 81 also covers a whole exclusive lend of a local that holds views of its own field
    (`reindex(&mut e)`): the facts' rule. Decision 78: only a callee that is a plain name is borrowed at
    the call; any other callee place (`(fs[0])(...)`, `(m.step)(...)`) is held from before the arguments
    (`[Call-Callee-Held]`).
Lift rule added to `sole`: no refusal is lifted while Injunoo leaves (any kind but 0) a body the facts
decide. Rules now outside the judge even in `sole,raw` (`refute_plain`): uninitialised reads, overwrite
of a live resource, moves out of a field or of `*r`, Drop-Reads; escapes stay with the facts.

83. **The sole judge is the default.** With `COBALTC_INJUNOO` unset or empty the compiler reads a program
    the present pass refuses for a conflict of an access with a live borrow once more, the present pass
    keeping those refusals for Injunoo's word, and accepts it where Injunoo decides every body they were
    found in (with every holder living to its end too). `COBALTC_INJUNOO=judge` gives the second judge
    alone (the default of `CHG-0504`), `off` switches Injunoo off. A program the first reading accepts is
    not read twice, so its compile time does not change. (The default since `CHG-0508` is Injunoo alone:
    `sole,raw,only,reflast`.)

84 to 86 were tried and withdrawn (two fields of one vector element apart; a certain conflict refused
whatever the present pass said; a relaxed lift): the first contradicts `[Index-Vec]`, the others
refused correct programs or let a use after free through. Their numbers are not reused.

87. A call that may store through its exclusive argument may also store through an exclusive reference
    the argument's referent holds (`fill(&mut o, &s)` with `*o.slot = x` in the callee): what such a
    reference refers to takes the stored loans too, and so on through the references that holds.

88. The value of a call, a `?`, a struct literal or an array literal is whole before the place it is
    assigned to is written (`s = note(&s, &mut seen)`): the value is lowered to a temporary and moved,
    so the write meets what the call stored.

89. Decision 87 does not apply where the callee's declared type shows it no reference to store through:
    the parameter refers to a type that, with type parameters left opaque, holds no exclusive
    reference; no parameter holds or refers to a `fn` value; no type parameter is bounded.
    `Vec::push(&mut sinks, &mut b)` stores in the vector, not in what its elements refer to.

90. In the present pass: a binding mentioned no more that waits to end on another (`q` of
    `ref<u32, exclusive> b = &mut *q;`) ends with it at the start of an `if`'s branch that names
    neither (`if (c) { *b += 1; } else { x += 1; }`), here and in the run (`then_ends`, `else_ends`);
    it ends only if nothing else is rooted in it, and still ends after the statement on the other path.

91. The first part of decision 44's validator. What Injunoo found for a body (per point, the slots
    live after it and the pairs held before it on some path and on every path) is its certificate, and
    a verdict that accepts stands only with the certificate checked: every slot live before a
    successor is live after the point; the entry state is in the first point's; what a point gives is
    in each successor's "some path" set, and each successor's "every path" set is in what the point
    gives. Each function's row is read again from its checked solution and must say no more than the
    summary its callers read. The check shares none of the solver's iteration, order, limits or set
    operations; it reads what a point does to a state from the same rules the solver uses, so it
    certifies that the solution is a solution, not that the rules are right. A body whose certificate
    does not check is not decided (`--report-tracking` names it); a summary that does not check
    leaves every body of the program so. Also: decision 89 does not apply where any parameter's type
    has a mutex, a guard or a handle in any part (what one holds is reached through a lock or a
    join, which the reading of the declared type does not follow).

92. The rule of Update 220 for a `fn` value called in place (`(m.step)(kill(&mut m))`: the value is
    held by the call, and an argument that reaches it exclusively is refused) is a rule of its own,
    and Injunoo lifts no refusal of it. Injunoo reads the callee after the arguments, as the run does,
    so it saw no conflict and the sole judge accepted the program; the rule is about the order a
    reader expects, not about a loan. Found by the tools' case files, with two more: a compound
    assignment through a call (`*lock(m) += 1;`) keeps what its place was reached through to the end
    of the statement in Injunoo's form, as in the run (the body was left to the run before); and the
    certificate of a refused program names the refused body, as the first reading saw it.

93. Injunoo's doubt stands in a body where the present pass placed a point check. Before, any body
    with a point check of the present pass (D-0283) kept the present pass's word whatever Injunoo
    found, so a body Injunoo left to the run was built with no record (found by a user's report:
    the verdict printed `left` and the program kept nothing). Only Injunoo's own point-check
    verdict (kind 4) now leaves such a body as the present pass has it. The certificate carries
    Injunoo's word too: a body it leaves to the run is written as left, with the reason, where the
    certificate said `decided` from the present pass's records alone.
94. A callee can store a loan through an exclusive reference inside an argument only if what the
    reference refers to may hold one. An `Option<ref<Vec<i64>, exclusive>>` argument was read as a
    place the callee could store every other argument's loans in, which left its callers to the
    run; a plain `ref<Vec<i64>, exclusive>` argument was already read rightly. A struct pattern
    that renames a field (`Ctx { alignment: a, .. } = ctx;`) binds `a` to the field `alignment`:
    the lowering had the two names the wrong way round, so uses of `a` were of no place it knew.
95. A container of exclusive references whose end frees memory alone (`Vec<slice<u64, exclusive>>`)
    holds them while it is live, and its end is no use of them; decision 47's second correction
    (held to the block's end) is withdrawn. It was made to match the run, where the container's
    elements keep their borrows until the container is destroyed; a container of shared references
    never had it. The cost was a decided program lost on an ordinary shape: a `Vec` of lent slices
    emptied by a loop, then the whole `Vec` used again (a parallel sort, reported 2026-12-22, ran
    up to 190 times slower with the record kept). A body left to the run for another reason can
    still stop there on this shape (`drop(parts);` or a block round the lending ends it); the
    static rule is the language's, and the run is brought to it with the end tables (decision 9).
96. A body the present pass leaves to the run is decided where Injunoo decides it. Until now the
    present pass's doubt stood whatever Injunoo found: a body it left kept its record, and Injunoo
    could only add to the bodies left. Now the present pass's reason is read as a question put to
    Injunoo. Injunoo judges the body twice, by last use and with every holder living to its end
    (the reading of decision 75, as for a body the present pass refuses); where both readings
    decide it, and every closure of the body is decided too, the body keeps no record and no point
    check. The stricter second reading is used because the present pass's doubt is evidence that
    an end is not where last use puts it. This was done in steps, by switch part:
    `doubts` lifts the doubts of a conflict of an access with a live reference alone ("an access
    to `x` that a reference may reach on some paths", "that only values decide", "a call checked
    when it is made"); `lift` lifts every reason, the ones decisions 97 to 101 give Injunoo rules
    for (threads, `fn` values, references that escape, accesses only values decide, a struct's
    views of its own field); `only,reflast`, the default, asks Injunoo alone, and what the present
    pass says of a body is not read. There one reading serves every body: each holder lives to the
    end the schedule gives it, and a plain reference the schedule gives no end lives to its last use.
97. Threads. The present pass left to the run every body in which a thread's handle was not plainly
    held, a thread was lent an exclusive reference through a shared one, or a thread was given a value
    whose references no fact describes. Injunoo has the rules themselves now (`thread_doubt`,
    `handle_kept`, the run facts of the lowering):
    - a `spawn` whose arguments hold loans is decided only where its handle is dropped at once, bound
      to a local (also inside a variant: `Some(spawn(…))`), joined, or pushed into a `Vec` of the
      frame; a handle that becomes the result, a part of a struct or array, or an argument of another
      call leaves the body;
    - a value holding a lending handle that is returned, stored through a reference, given by value
      to a call that neither ends it nor keeps it in the frame, or lent exclusively to anything but
      `Vec`'s own functions, `Drain::take` and `foreach`'s calls, leaves the body;
    - a `spawn` argument, the named function's parameter or a closure literal's capture whose type
      reaches an exclusive reference under a shared one leaves the body: the path stays the
      lender's, and only the run sees what two threads do through it;
    - a by-value argument holding references must have all it holds from borrows made in the body
      and from calls of functions and constructors; what a parameter came with, or what `join`, a
      `fn` value or a foreign function returned, leaves the body.
98. `fn` values. A written `&f` of a `fn`-typed local leaves the body (D-0218: a call through a
    shared reference to a closure is checked when made); the hold a call has of its own callee
    (decision 78) is no such borrow. `spawn(f, …)` with `f` a local value is decided only where `f` is
    a parameter never assigned and never borrowed exclusively; a named function or a closure literal
    is always decided on this count. Which parameters of a function threads may run is computed from
    the forms, to a fixed point over calls (`thread_rows`); a call that gives such a parameter a
    closure that writes or exclusively holds a capture, or captures a `fn` value, or a local that is
    not a parameter as given, leaves the body.
99. References that escape. Five rules:
    - a body and the closures made in it are one body to the run (one frame's record, one key in the
      table the generated program reads): where one of them is not decided, none is
      (`closure_groups`);
    - a `fn` value or closure given an exclusive reference to one of the program's own structs that
      may hold loans leaves the body, and the body's summary says the call stores, so its callers
      are judged by the self-view rule (decision 101);
    - a body outside `std` that names an object of raw storage as a place (`reclaim`) is left;
    - a value holding loans stored through a raw pointer leaves the body, outside `std`;
    - a parameter that is a shared reference to data owning a mutex has a slot for what it refers
      to, and an argument can be stored through it (`Channel::send(&ch, Req { .reply = &y })`): the
      sender's frame is left where `y` ends before the channel does. This was a hole in both
      judges, found by reading and not by a failing program.
100. A named holder given a new value held the old one until then, as in the run (`overwrite_uses`).
    Such a use never makes a conflict certain: it can only leave a body. With it the bodies the
    present pass left for "an access that only values decide" are left by Injunoo for its own reason
    or decided by both readings.
101. Decision 81 withdrawn: the views a struct holds of its own field are Injunoo's. A named local,
    and what a reference parameter refers to, has *cells* (its fields that may hold a reference, by
    name; the form gives a parameter's from its type). A forward pass over the body's points
    (`sv_run`) keeps, per cell, whether it may hold a fresh view of the root's own storage, a stale
    one, or what it held on entry, and which fields were written meanwhile. A write of a part makes
    the fresh views of it stale; an assignment of a cell replaces what it held; a read of a cell
    that may hold a stale view leaves the body to the run (a measure and a plain end are no reads).
    The facts at the exit are the parameter's summary, and a call is the write in the caller: of a
    local or referent lent whole, weakly through a local reference, and onto the cell of a part
    lent whole. A call through a value that may store such views (decision 99) makes the summary
    unknown. The one rule no longer meets a loan a named local or `*p` holds of its own storage; a
    copy of a view a callee stored is a shared loan of the fields the summary names. A finding is a
    doubt, never a certain fault (decision 47). Verdict kind 5 is not given.

102. A certain fault in a struct's views of its own field is refused before the run. Decision 101 says what
    may be, so its finding is a doubt. A second pass over the same cells (`sv_sure_run`) keeps facts that hold
    on some path to a point: a cell holds a view of a field, and the field was written whole after the view
    was stored. A point passes a cell's fact on only where nothing it does could replace what the cell holds.
    A read of the cell's value where the view is stale on a path is the certain fault of
    `[Certain-Fault-Refused]`, which is per path, and is refused at the write. A borrow of the cell is no such
    read (a `foreach` over it may read nothing), and a function that may call itself is sure of nothing. The
    summary carries what holds at the exit on some path, so a write in a callee is found in the caller. Until
    this rule these refusals were the present pass's. The cost: a second pass, over the bodies with such cells
    alone.
103. A lock reference inside a value. A value that holds a shared reference to data owning a mutex, in a
    struct, an `Option`, a `Vec` or behind another reference, is one a callee can store through, as the bare
    reference is (decision 99). `post(W { .ch = &ch }, &s)` may put a view of `s` in the channel, and the
    caller is left to the run where `s` ends first. The reason is the hole decision 99 closed, one level down.
    The cost: a caller whose callee stores nothing there, but whose summary cannot say so, keeps its record.
    The value is searched to any depth (124).
104. A thread's handle moved into a closure left the body that made the closure to the run. Superseded by
    107, which follows the handle.
105. A raw store made by an intrinsic (`write_volatile(p, v)`, and the address of a value whose bytes
    `copy_raw` moves) is judged as `*p = v` is by decision 99: where the value holds loans, they go where no
    loan describes them, and the body is left. Widened by 109.
106. One rule for a body and its closures. Decision 99's rule (where one of them is not decided, none is)
    is the only one: a rule of decision 97 that said the same of a closure in a body the present pass left,
    read from that pass's tables, is gone. A body whose only doubt is a check at a call does not leave its
    closures.
107. A thread's handle a closure keeps. A `move` closure that captures the handle of a thread that was lent
    something, and whose body never moves the handle out, lends it exclusively or gives it a new value, holds
    the handle while it lives, and its end joins the thread. The body that makes the closure is decided while
    the closure's value stays in bindings of its frame (moved to another binding, put in a value, called, lent
    shared, dropped); where the value is stored through a reference, lent exclusively, given to another call
    or returned, the body is left.
108. Shared owners of a mutex. `Arc<T>`, `Rc<T>` and their weak forms, where `T` owns a mutex whose data may
    hold a loan, share what they hold: a store through one owner is a store through each. A clone holds a loan
    of the owner it was made from, and that link is how the others are found. A value that holds such an owner
    is, to a callee given it, what a shared reference to the data is (103). Without this a view stored through
    one `Arc` was not seen by the holder of another. The cost: a view kept behind such an owner counts as held
    by all of them while any may be used.
109. Raw storage and raw addresses, outside `std`. An access through a raw pointer is the program's to vouch
    for, and the run does not check it. What Injunoo owes is that no reference comes or goes where no loan
    describes it, and that a body called decided has no conflict it can see. So a body is left where it:
    - reads a value that may hold references out of raw storage (`*p`, `read_volatile`), or makes a reference
      into raw storage (`&*p`);
    - takes for writing the raw address of a value that holds references;
    - writes through a raw address, or gives one to a call, while a reference still to be used may be to the
      place the address was taken from; or reads through one while an exclusive reference may be.

    An address is a number, and the form does not follow a number: each use in a body stands for every address
    taken in the body. The cost: a body that takes two addresses and holds a reference to one of the places is
    left when it writes through the other. Numbers moved through raw storage, a buffer filled through its
    address, and a read beside a shared reference stay decided. A body that
    takes an address for writing and makes a closure is left: the closure may keep the address, and write
    through it where it is called, which may be after the body. (120 narrows two parts of this.)
110. What may come to hold a view of itself. A call no summary describes (of a `fn` value) may store in what
    it is given exclusively references into its own parts. That needs one of the program's own structs or enums
    that may hold loans, as the value itself or in a part of it: an `Option<Doc>`, a `HashMap<K, Doc>`, a
    `Box<Doc>`, an enum's payload. A `std` container of plain values and views alone is none, so a
    `Vec<StringView>` given to a `fn` value leaves nothing to the run. Before, only a
    struct, or a `Vec`, an array or a slice of structs, counted (decision 99), and the other kinds were missed.
111. What a result surely holds, path by path. A summary's row says what a result may hold; decision 102 read
    it as what the result holds, and refused a correct program: a vector given a view, emptied, and given a
    literal. A pass of its own now says, per parameter, whether on some path the result holds what the
    parameter holds, and decision 102 reads that. `Vec::clear` of a local lent whole by the call's own borrow
    ends what the local held.
112. Views reached through references and nested fields. Decision 101 followed the views of a named local and
    of a parameter's referent. It now follows them also:
    - through a reference kept in a binding or in a value (`r.text`, `h.d.text`): a read or write there is one
      of each struct the reference may reach, and a write that meets a fresh view leaves the body at once, as
      the run stops at the write;
    - for a field two names deep (`o.doc.lines`);
    - in a temporary a callee is lent;
    - for a function that calls itself, by its own summary;
    - at a move of the whole struct, which takes the storage from under its views: a doubt.

    A by-value parameter or capture that holds an exclusive reference has a slot for what is stored through
    that reference, and a holder no longer named is live while a reference to it is.
113. The same reading for every program. Until this rule decision 96 reached only a program that was read
    twice, one with a refusal to lift. Injunoo now reads every body of every program, in the first reading too,
    with the ends the run makes. A conflict the present pass kept back in an earlier round of the checker is
    still a kept conflict of its body in the last one. The checks made at the calls of a body (D-0283) go with
    its record when the body is decided, unless a body that is not decided has a call at the same place.
114. The self-view pass is certified. What decision 101's pass found (per point, the facts held of each cell;
    the doubts) is read once more against its rules stated as conditions, one point and one edge at a time, by
    code that calls none of the pass's steps. A body whose result does not check is not decided. A certain
    fault of decision 102 stands only with its write and its read checked to be reached, the one from the
    other. The validator of decision 44 restates the facts of a body once more (R15).
115. An owner's end at a block's exit. Where the owner and a holder of a loan of it end in the same exit, one
    after another, the run puts the owner's end off behind the holder's (`[Block-Exit]`), so the end meets no
    conflict: `Vec<StringView> words` declared before the text it views is decided. A holder whose end reads
    what it refers to (`[Drop-Reads]`: a guard, a thread's handle, a type with a destructor of the program's)
    keeps its conflict, and the order is refused.
116. A value read through a reference is read loan by loan. What such a value holds was chosen for the whole
    set of the reference's loans: what the referents hold where any referent was seen, else the reference's
    own loans. A larger state could then give a smaller value, and a solution closed under the rules did not
    by itself bound every path. Now each loan is read by itself: one the body cannot see into, by the form
    alone, stays as it is, and every other gives what its referent holds. No failing program was known; the
    proof asks for exactly this property. The cost: a value may hold a few loans more, which can only leave a
    body.
117. Injunoo's own end schedule. The checker's walk proposes, from the text
    alone, where the language's rules let a binding's end stand: after the statement of its last mention, once
    a condition is evaluated, at the start of a branch or an arm, before a reassignment. Whether it ends there
    is a question about references, and Injunoo answers it: the binding ends at a proposed place where no
    other holder holds a loan made through it, and a release needs a loan to release. A copy of the binding
    that holds what it holds counts as made through it, but for a shared reference, slice or view of the
    body's own that holds it shared: what that one refers to is what the binding referred to, and outlasts it. The nine tables the
    generated program reads are written from the answer. So the run and the judgement read one schedule, and
    decision 75, which had Injunoo read the present pass's tables, is turned back to decision 9.
118. Injunoo's own call-time checks. A body left to the run keeps its
    references' records, but a use inside a callee that keeps none is not seen there: it is checked where the
    call is made (D-0283). Injunoo writes these checks from its own doubts. An argument that holds a loan in
    doubt, or one made through a holder in doubt, is checked at its call for what the callee does through it
    (decision 54's summary): an argument whose loan may overlap a loan of the same root that another live
    holder has. A borrow written at the call is checked where it is formed, and here only against another
    argument. A call through a `fn` value has no summary and gets no such check: its callee keeps its own
    records. A decided body has no such check.
119. What is certain. A conflict refuses the program only where the run would stop at it whenever the access is
    reached and the holder is then used (`[Certain-Fault-Refused]`); any other is a doubt, and the body keeps
    its record. The holder must therefore surely hold the loan, which is a second flow, read by nothing but
    refusals. It leaves out what it does not know:
    - a store that may replace what a place holds (an element written, a call given the place exclusively)
      ends what was surely held there, unless the callee's summary says it keeps it (`keeps`), or the callee
      only adds to a container (`Vec::push`, `Vec::insert`, `Queue::push_back`, `Queue::push_front`);
    - a store through an exclusive reference is sure where the reference surely names one place, and a call
      surely stores what its summary says it stores on every path (`store_must`);
    - a value read out of an element, or taken as a part of a value that may hold several things, surely
      holds none of them;
    - a variant's or a struct's value holds what its parts hold, and a thread's handle what the thread is
      given.
    A closure that borrows all it captures surely uses it at its own end; the end of one that copied any of
    it (`move`) is no sure use (decision 67). Three accesses are never certain: any but the end or the
    overwriting of an owner, met by a reference `std` gave out of raw storage (`HashMap::get`,
    `Queue::front`: whether the storage moves depends on the values); and a container lent to a function of
    `std`, met by a borrow of what a reference in the container refers to; and a later argument given a
    `Vec` exclusively, met by an earlier argument's reference to an element of it (`set(&mut v[0],
    bump(&mut v))` is right where `bump` moves nothing). An owner's end at a block's exit,
    met by a holder that ends in the same exit, is refused where `[Drop-Reads]` says so (decision 115): the
    owner and the holder are both named, the holder was declared first, and its end reads what it refers to.
    That is a rule about the order of the declarations, so it holds whether or not the run would stop.
    Before this decision an array slot or a field that had held a reference, and was
    then given another, refused a correct program. Some programs the present pass refused are now accepted,
    keep a record, and run to their end where the values allow it: a map entry held across an `insert` that
    does not move the entries is one. The build says that the program is not decided.
120. The holder's own access, and raw pointers as values. An access that goes through the very reference that
    holds a loan is that holder's own and meets no conflict with it: after `w.rest = &mut w.rest[1 .. $]`,
    the read `w.rest[0]` is through `w.rest`. The slot is known to the field, so another field of `w` that
    kept a view of the same text still conflicts (112). Of decision 109, two parts were too wide. A write
    through the pointer a shared borrow's address was put in is an ordinary write of the place
    (`rule.trust.rawptr`, root paths) and a doubt only where a reference still to be used reaches it. And a
    function of `std` that runs no code of the program's and writes through no pointer it is given
    (`Vec::len`, `Vec::push`, `Box::get`, `Option::unwrap`, those of `AtomicPtr`) neither writes through the
    raw pointers its arguments hold nor gives back a new address.
121. The second reading of the old facts is retired. `impl/tools/factcheck.py` (D-0300) derived the reference
    facts of the text again, for a core of the language, and compared its verdict with the certificate's.
    The text has no such facts since decision 119 and `CHG-0508`, so the tool had nothing left to check. It
    is deleted, with its part of the gate's `fragment` unit. The independent check of what is decided is the
    validator of decision 44: it reads every decided body of every compile, not a core of some programs, and
    shares no code with the analysis. What is lost: the tool read the source by itself, through the parse,
    and so stood outside the lowering to the form too. The validator reads the form it is given. For the
    lowering the evidence is what decision 43 names: the fuzzer, the probes and the differential against
    `--all-checks`.
122. The place of an assignment is found first. In `v[0].x = e` the element's address is found before `e` is
    evaluated (D-0007), and what `e` does to `v` may move the elements. The form has a shared borrow of the
    `Vec` at that point, used once `e` is made. So a value that takes the `Vec` exclusively
    (`v[0].x = grow(&mut v)`) is refused with `diag.stale-binding`, as before Injunoo; the values do not
    matter, since the order is wrong on every path. The borrow is of the `Vec` itself: another element
    written or lent by `e` does not meet it. The validator has the same rule (N14).
123. Elements of two `Vec`s. An access to a part of a `Vec`'s element is an access to the whole element
    (`[Index-Vec]`), so two parts of one element are the same place, for a refusal too. An element of a
    `Vec` that lies inside another's element is an object of its own: `g[0][1]` and `g[0][2]` are apart.
    Decision 3 had called them perhaps overlapping.
124. Five holes of decision 101's rule and of the types it reads. Restating the rule for the validator showed
    programs that were decided and read freed memory. Each now keeps its record:
    - a view two names deep (`o.doc.lines` of `o.doc.text`) takes the callee's row of its first name when `o`
      is lent whole; it had none;
    - a view stored over what it is of (`d = rebuild(&d)`) is stale once stored; it was taken for fresh;
    - the fields a callee's summary names are those of the place lent. Where that is a part (`&mut o.doc`),
      the loan is of the whole part; its names had been read as fields of `o`;
    - what a call stores through a reference its argument holds (`fill(&mut h)`, `h.d` to `e`) is a view in
      `e`, also where `h` is lent whole;
    - the bytes of a value holding references, copied through raw addresses (decision 105), leave the body.
    The questions asked of a type (does it hold a lock, a shared owner, a thread's handle, an exclusive
    reference under a shared one) follow it to any depth, a type met again adding nothing; they had said no
    past eight levels. No failing program was found for that. The cost of the third: after
    `index(&mut o.doc)` a write of another field of `o.doc` is taken for one of the text.
125. Holes the recorded case files showed. Their programs, run by default and under `--all-checks`, differed
    in eight places, of five causes:
    - `foreach (x in v)`, `v` taken by value: the hidden calls that read the loop's holder were taken for
      moves of it, so `x` held nothing. They read it, and `x` holds what the holder holds. `Vec::append` was
      decided wrongly by the same cause;
    - a destructor that stores a reference through one its value holds (`*self.out = &self.name`) is left to
      the run: no caller sees the store;
    - a type's own `clone` may make views of the value it copies (`H { .v = &h.name }`). A `clone(&x)` of a
      value with such a part is a call of that function, and what `std` does with its elements' `clone` is
      read from its body, not from its declared type;
    - a closure that gives an exclusive reference it captured may give the same one twice; a call of one,
      while something still used holds a loan the closure holds, is the run's;
    - a thread whose closure captured a `fn` value holding something lent exclusively is never contained
      (`spec/18`), and the closure's type does not show it. Such a body is left to the run, which knows.
    And two refusals of correct programs:
    - the refusal of a result that holds a local's borrow on some path (D-0340 §2) asks that the result
      surely holds it once that path is taken. What a callee may have stored is the run's;
    - a value read through a reference no longer holds the loan by which the reference itself was made
      (`out` given `*k`, `k` over a `Vec` of references: the result does not refer to the `Vec`). The
      validator (R4) and the Lean model have the same rule.
    `[Drop-Reads]` does not take the link between an `Arc` and its clone (108) for a view.
    Two readings are sharper:
    - a shared reference parameter to what holds shared references, and no exclusive one, has a slot for what
      its referent holds, as an exclusive parameter has. A function that gives back a view its argument holds
      (`h.view`), or the references of a `Vec` it was lent, is no longer taken for one that views the
      argument, so the result may outlive it. Out of an exclusive reference the value would be a reborrow,
      which lasts no longer than the reference it was reached through: such a parameter keeps its one loan;
    - an exclusive reference given to a `fn` value whose type takes a shared one (`rule.check(s, o)`) is lent
      shared, and the call stores nothing in it.
126. A local lent to a thread that ends before the thread is joined. Found in the run of 125's programs, and as
    old as D-0188: in a program that keeps its record, a function given a reference tests it once as it
    arrives and then reads it with no check, by the lemma `[Standing-Local]` (`spec/08` §4). The lemma said
    that an object in fresh storage ends with the holding thread's own frame. A local lent to a thread ends
    with its *lender's* block, and where the handle outlives that block (`keep`, declared before it) the thread
    read what was no longer there. Testing at each access instead was tried: right, except for a slice's
    elements, and it made every thread that reads its lender's data many times slower, which is what threads
    are lent data for. The rule is now at the other end (`[Lent-End]`, `spec/19` §1): what a `spawn` lent does
    not end before the join, and the lender's end is `diag.destroy-while-aliased` for plain data as it always
    was for a resource. That is what `spec/19` already said of a lend, what the static refusal already said of
    the certain case, and it depends on the lender's steps alone, not on how far the thread has run. The
    entry tests (`cb_direct_ok`, `cb_frozen_ok`, `cb_paths_disjoint`) and the check made once in a body
    (D-0353) keep their fast path for what the thread's own `spawn` was lent, and go to the checked form for
    another thread's local that came through a channel; a direct slice is asked the same (it was not: 135).
    Two things seen on the way: a fault of a block's end was reported at the line the block begins on, not at
    its closing `}` as `spec/14` `[Block-Exit]` says (D-0355, 29), where the block is a statement or an arm;
    and two repairs the old messages gave were lost with them (`drop(inc);` for a closure whose end reads what
    it holds; the field to copy first for a closure that captures a variable whole). All are back.
    The last comparison found one more, made by 117: a struct that ends holding views of its own field, not used
    again, lapses before its end, and the run was no longer told of those views; a correct program that keeps
    its record stopped at that end. The row is now written where the struct lapses.

127. An exclusive reference bound to a struct that holds views of itself, and the order of the ends of one
    statement. `ref<Doc, exclusive> r = &mut doc;`, where `doc.lines` are views of `doc.text`, counted as an
    access to all of `doc` that is not read, so the body kept its record though `r` only reads a view later; the
    old pass decided it. To bind a reference reads and writes nothing: where the binding is used only through
    `*` (never itself copied, moved, lent or passed), each use through it is taken where it stands, by the loans
    it holds, as decision 112 takes a reference a call returned. So is a second reference bound to `*r`. A write
    of the text through either, with the view read after, is left to the run as before.
    `spec/14` §1 `[Ref-Binding-Last-Use]` ends bindings of one statement one at a time, one another still refers
    to after that other: `r` before `doc`. Since 117 the ends reached a run that keeps its record in the order of
    the declarations alone, `doc` first, which stopped a correct program there. They are given in the rule's order.
128. What a container keeps goes to a thread with it. `spec/19` said that an exclusive reference in a `Vec` moved
    to a thread stays the spawner's, and that the thread's use of it faults while the spawner runs. The program
    is correct: the spawner has no other way to the reference, and any program that keeps its record stopped
    there, a thread that gives the `Vec` back among them. Injunoo already decided these, so the default build
    and `--all-checks` disagreed (the last comparison found it, over `impl/tests/fragment`). The language now
    says what is right (`[Thread-Lend]`, `kept`). The runtime knows no container's layout, so where a type the
    thread is given can keep one (`layout::keeps_excl`) `cb_lend_kept` offers each exclusive path that a cell of
    the heap alone holds; one the thread was not given can be reached by its own thread only, which takes it
    back. A thread so given one is not contained (D-0237), as with one it is given directly. A shared reference
    to the holder hands nothing over, as before.
129. `reclaim<T>(p)` has the type `T`. The type checker gave the place none, so `bool b = reclaim<i32>(p);` passed
    `--check` and failed in the C compiler, and `auto r = &mut reclaim<i32>(p);` was held to the end of its block
    where the same line with the type written ended after its last use. `conf.reclaim-two-paths-clash` had
    rested on that: its first reference is now used after the second is made.
    With them went what the old pass had left in the type checker: the tests with nothing under them, the flag
    `arg_ref_param`, and three functions nothing called.
130. A value that left its binding does not end with it. A container that keeps references in the memory it owns
    (`Vec<StringView>`, report 265; `Vec<slice<u64, exclusive>>`, decision 95) ends after its binding's last use.
    In a body that keeps its record the end names the object by its light root, which a move does not change, and
    `cb_take` gave the object a new root only where its type holds references in itself. So in
    `Option<T> x = replace(&mut st.slots[at], none);` the end of `none` ended what `replace` had just given back,
    and a `Vec<StringView>` received from a `Channel` was `diag.stale-binding`, in Update 232 too. The type's
    record now says that its bindings end so (`cb_type.ends_early`), and such an object has a root of its own
    after each move. No rule changes: `spec/14` never ended a value that had moved.
131. Numbers hold no reference. A `copy_raw` of a reference's cells into an array of `u8` left the body to the run
    (109), and the run took the array for a holder of the reference, past the array's own end: `x = 5;` after
    `copy_raw(&mut image, &r, …)` was `diag.aliasing-conflict`, in a program Update 232 ran. `[Copy-Raw]` never
    said so: the destination is of a plain type. Now a copy whose destination is a local array of numbers, by an
    address taken there or by a pointer declared with one and given no other value, is a copy of numbers: no
    doubt, and the generated program copies the bytes alone (`Items::image_fns`), with `--all-checks` too. In
    exchange the body that could make them a reference again is always left to the run: one that takes for
    writing the address of what may hold references, though it holds none yet, and moves raw bytes. A copy to
    any other address stays a doubt. `is_null` joins the functions of `std` to which a raw pointer is a value
    (120). Two correct programs of the conformance suite that 109 had left to the run are decided again.
132. The unwind that ends the program. (a) `[Terminate-Exit]` leaves a value another thread still holds a reference to,
    but a decided program keeps no record of who holds what, and destroyed it: beside a thread stopped in the middle
    of a change of it (D-0346 §4), a destructor read, and freed, a half-changed value. One run in a hundred of a
    program that called `exit(3)` while its thread filled a lent `Doc` hung or ended with the allocator's `abort`.
    Now the checker says which locals of a body may be lent to a thread (`Items::lent_locals`: some borrow of them
    is given to `spawn`, to a function that may spawn, or to a call of a `fn` value), their notes say so, and the
    unwind leaves them while a thread that was given references runs. The rule says as much, and says it of
    `[Fault-Unwind]` too. (b) The counter that keeps a thread from being stopped inside `malloc` was compiled away:
    a C compiler knows that `malloc` reads no variable of ours. Fences keep it. (c) A value being returned when a
    destructor of the returning frame faults ends in every form of a program: it did only in a decided one, and only
    once a thread had been started (report D09). All three are older than Injunoo; the differential between a default
    build and `--all-checks` found them.
133. A server that refuses a TLS handshake (`TlsStream::server`) sent its alert and closed. In TLS 1.3 the client has
    finished by then and may have sent its request: closing with that unread resets the connection, and a reset
    discards the alert the client had not read yet. The server now closes its sending side, and reads what comes for
    a second and 256 KiB at most. (Found as a difference between the default build and the slower `--all-checks`.)
134. The doubt of decisions 105 and 109 (the address of a value that holds references, taken for writing or in a
    body that moves raw bytes) read what the local at the root of the place holds. For `rawptr_of(&mut s[0])`
    that is the slice `s`, a reference itself, so a body that gave a slice's bytes to C was left to the run.
    It reads now what the object the address is in holds: the local, or what the last reference, slice or
    `Vec` on the way refers to (`Place::holds`). An address reaches no further than the object it was taken in.
135. The slice decision 126 meant to ask was not asked. A slice given to a function that only reads its elements
    comes without its token (a *direct* slice): the body checks nothing, and is right where what the slice
    refers to outlives the call. What a `spawn` lent does (`[Lent-End]`); what a thread had through a channel or
    a lock may end while the body runs, and was then read unseen. The test 126 added gave the runtime the
    slice's address where a token is taken, which finds nothing, and a caller that had checked the slice went
    past the test. The test is gone. A program that spawns a thread and has a channel or a lock that holds
    references (`Items::passes_refs`, by the types of its locals) has no direct slices when it keeps a record.
    (The address where a token is taken is also an error to GCC 14 and Clang 16, which is how it was seen:
    Update 233's seed did not build on GitHub. The gate now reads the generated C as those compilers do.)
136. A round of real programs and a fuzzer of thread programs, run on Injunoo alone (Update 234), found places
    where a reference was read with no test, in the default build, in `--all-checks`, or in both. Each is
    closed where it was, and no rule of the language changes:
    - *The slot of a stored reference.* A slice or a reference kept in an element or a field is reached
      through another reference; its slot was loaded (and its token with it) before the reference it was
      reached through was read. Through a stale one that was a read of freed memory. The place is read first
      (`slot_read`), in dereferencing, indexing, sub-slicing and `slice_len`.
    - *A text copied raw.* `String::copy` of a view or a reference, where the lowering took the copy with no
      check of its own, reads its argument first.
    - *A slice handed on.* A direct slice (135) is tested by nobody in the function that has it; a caller that
      hands on a slice it did not form in the call reads it there.
    - *A function value between threads.* A closure given to a thread carries what it captured, as a channel
      or a lock does: a program that spawns and has a `fn`-valued local counts under 135's `passes_refs`.
    - *A `fn`-valued local declared with no value* holds empty slots, so its first assignment ends nothing;
      *a struct met only behind a `rawptr`* is defined in the generated C.
    - *A guard's end* (`[Guard-Drop]`). It faults (`diag.destroy-while-aliased`) while a reference into the
      mutex's value, or into storage that value owns (the elements of its `Vec`s, the values of its `Box`es and
      maps; not through `Rc` or `Arc`), is live and held outside the value. Before, such a reference outlived
      the lock and was used with the lock released.
    - *What a thread was lent* (`[Lent-End]`). Decision 126's rule holds for every object, those over raw
      storage included, and for an object leaving its cells as for one ending: clearing, dropping, reassigning
      or growing a container while a part of it is lent to a thread not yet joined faults at that statement.
    - *A reference received and handed to a call* (from a channel, from a map) has a holder for as long as the
      binder of the arm lives; another thread's write under it faults. A reference received and bound to a
      local outlives the arm that bound it (it was retired with the arm: a false fault).
    - *Ends, last bound first, beside locals with no object*; the value of an assignment counts as a holder
      where an end is proposed after it; a `spawn` made while the program ends runs on a thread of its own.
      These took away false faults and one hang.
    - *The checker.* A result is read by its signature where the body has `unsafe` (the parameter the `from`
      clause names, else the one that holds a reference; `std`'s accessors over its own storage stay never
      certain). A path that ends in `fault` says nothing of the other paths; the reference a pattern
      or `unwrap` takes out of a function's result surely holds what every path but `None`'s gives it, where
      that is one thing. Of the result as a whole nothing is certain where the paths differ: the release gate's
      cases showed a right program refused, a struct returned from one of two parameters. A write into an object that can hold no reference clears no holder. Decision 115's put-off
      end holds within one exit of a block only (N13). `RwLock` is a lock. A store through `&mut *p` stores to
      its own loan alone (R8). A type that contains itself is followed once. A test with no `else` whose
      branch leaves holds false after it; a local written only by the branches of one statement is a stable
      name. A copy of a value whose type holds no reference raises no doubt of raw reads. An argument is kept
      by another only where that one's type, as called, can receive it. A body left to the run that is
      requested only as a variant blocks the pathless program as any other does: without it a decided program
      wrote through a stale reference.
    - *Reports.* A fault where a function ends is reported at its closing brace or `return`, and one raised in
      a `std` body at the program's statement. The note that names the calls an access was reached through
      lists those whose statements kept a scope, so it can differ between the two builds. Under a schedule seed a call
      to C that lasts goes on out of turn, as a socket call does.
    - *Refused now:* a borrow of a `rawptr`'s target in place (`&mut *p`), which stopped the compiler;
      `reclaim` makes the reference.
    Not changed, and said where it is read: a reference into a `Box`'s value or a `Vec`'s element stays valid
    and checked after the `Box` or `Vec` is moved (`[Authority-Transfer-Aliased]` is about paths on the moved
    object); references `std` gives out of its own storage are judged at the run; a reference made by
    `reclaim` has no record of its owner where the caller's conflict is not certain. The Lean model is
    unchanged: N1 to N15 are outside the proof, and R8's addition narrows what is decided.

Decided after these where the present pass left the body, by argument (each run under `--all-checks` without
a fault where it could be run): `type_parameter_given_two_closures_ok`, `entry_local_string_key_views_ok`,
`nested_match_arm_temporaries_end_ok`, `split_at` with its `from s` clause,
`guards_moved_between_vecs_ok`, `spawn_generic_from_constructor_ok` and their like; and, in negative
programs, bodies that are right by themselves where the caller is left at the line the run stops at.

What the sole judge is, and is not:

- Injunoo's word alone says which bodies keep a record of references. What the present pass says of a body is
  not read.
- A conflict Injunoo finds certain (119) refuses the program, and nothing else does for a conflict with a
  live reference. The present pass's reference facts, and the rules that read them, are removed from
  `typecheck.cb`: about eighteen thousand lines. Its walk keeps which places are initialised, and proposes
  where a binding may end (117).
- The rules that are not about loans stay the checker's own, and Injunoo lifts none of their refusals: reads
  of an uninitialised place, the overwrite of a live resource, moves out of a field or of `*r`, and
  `[Drop-Reads]`.
- An accepting verdict stands with its solution read again (decision 91), its self views read again (114) and
  its claim checked by the validator (44). The rules are proven to the extent decision 43 states; the lowering
  is not.
- A build that is not decided says so with a warning, and `cobc --decided` refuses it (`CHG-0508`).

### Not done, by decision

- Threads and guards are modelled as holders: a `spawn`'s handle holds everything its arguments hold until
  it is joined, and a guard is an exclusive reference. This is sound (it can only leave bodies to the run)
  but not precise.
- A raw address is not followed from where it is taken to where it is used (decision 109).
- A reference kept in data behind a lock is not followed out of it again: a program that sends references
  through a channel keeps its record, also where the channel ends first.
- Three faults known from the fuzzer and the suites are found at run time only:
  - a closure called through a shared reference that writes a capture (`diag.borrow-exceeds-source`);
  - two calls of an emptied `fn` value (`diag.stale-binding`).

  The default build's run checks, which keep no record, stop each of them.
- Holding is tracked to three levels of a program's own structs, and a `std` type is one part. Recursive
  types stop at the first recursion.

## Evidence

Measures J1 to J4 are of the second judge (`CHG-0504`), and compare the judge on with the present pass alone.
The oracle is the full-record run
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
- **J5: Injunoo alone** (`CHG-0508`), measured on a build before decisions 107 to 119. The default build of each
  program was held against its `--all-checks` run and against the compiler of Update 232, over the programs of
  the conformance suite, the tests, the showcase, the reports of earlier rounds and the fuzzer's corpus. No
  program was decided that faults under `--all-checks`, and no correct program was newly refused. Five programs
  lost their decision, for a raw address or an owner declared after its holder; decisions 109 and 115 decide
  them again. The compiler's own source stays decided. Run again after
  decision 126, with the programs inside the recorded case files added: no program was decided that faults
  rightly under `--all-checks`. Three kinds of correct program were stopped by the checks themselves: a struct's
  views at its lapse (126) and the order of the ends of one statement (127), and an exclusive reference that a
  container took to a thread (128). After each of decisions 127 to 133 the programs it can affect were run
  again, not the whole set; the default build and `--all-checks` agree on all of them.
