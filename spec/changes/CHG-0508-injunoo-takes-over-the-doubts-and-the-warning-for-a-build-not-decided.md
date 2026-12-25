# CHG-0508 — Injunoo alone: threads, `fn` values, escapes, self views, raw storage, its own ends and checks; the proof and the validator; the warning for a build that is not decided (D-0356)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.122401); Update 233
Implements: D-0356 (decisions 43, 44 and 96 to 134)
Affects: the checker (`impl/front`), the driver (`impl/cobc/driver.cb`), the runtime (`impl/cbrt`), `proofs/`, `impl/tools/gate.py`,
`spec/08-alias-validity.md` 1.11.0, `spec/14-control-flow.md` 1.61.0, `spec/19-concurrency.md` 1.30.0, `spec/20-trust-boundaries.md` 1.26.0, `spec/conformance.md` 3.347.0, `spec/ASSURANCE.md` 1.3.0, `spec/OVERVIEW.md`
1.4.0, `spec/10-temporal-validity.md` 1.12.1, `spec/15-function-semantics.md`
1.25.2, `spec/18-error-failure-semantics.md` 1.16.1, `spec/06-arithmetic.md` 1.26.1, `spec/21-standard-library-semantics.md` 4.100.2, `spec/examples.md` 3.24.1, the guide and the book. Two rules of
the language change: `[Lent-End]` is new, and `[Thread-Lend]` hands over what a container keeps. Which
programs are decided before the run changes with them.

## Why

Injunoo was the sole judge of what is refused (Update 232), but not of what is left to the run: a body the
present pass left kept its record whatever Injunoo found, and five families were the present pass's alone
(threads, `fn` values, references that escape, accesses only values decide, a struct's views of its own
field). On the suites about ninety bodies kept a record that Injunoo decides. Two judges with two sets of
rules also meant that a hole in either had to be looked for in both. And a program that lost its decision
was built with one line of note that did not say what it costs, and none under `--run`.

## What changed

The numbers in brackets are D-0356's decisions.

1. **Injunoo alone decides** [96, 113] (`check.cb`, `injunoo.cb`). Every body of every program is Injunoo's to
   decide or to leave, with the ends the run makes, and what the present pass says of a body is not read. The
   checks made at a decided body's calls go with its record. The parts of
   `COBALTC_INJUNOO` that chose between the judges are gone.
2. **Threads** [97, 107] and **`fn` values** [98]: the rules by which a body that lends to a thread, keeps the
   thread's handle (in a closure too) or hands on a `fn` value is decided or left.
3. **References that escape** [99, 103, 106, 108]: a body and its closures are judged as one; a store through a
   shared reference to data that owns a mutex is seen, also where the reference, or an `Arc` or `Rc` of the
   data, is a part of a value. This closes a hole: `Channel::send(&ch, Req { .reply = &y })` with `y` ending
   before the receiver reads was decided. It is now left to the run, which stops at the end of `y`.
4. **Raw storage** [105, 109]: a value holding references that goes into raw storage or comes out of it, by a
   store or by an intrinsic, leaves the body. So does a write through a raw address while a reference still to
   be used may be to the same place.
5. **A holder lives until it is replaced** [100], and **an owner's end at a block's exit** waits for that of a
   holder that ends there too, unless the holder's end reads [115].
6. **A struct's views of its own field** [101, 102, 110 to 112, 114]: Injunoo's own pass, which refuses a fault
   that is certain on a path and leaves one that may be. It follows views through references, two fields
   deep, into temporaries and through functions that call themselves, and its result is checked.
7. **A value read through a reference** is read loan by loan [116], the property the proof asks for.
8. **Injunoo's own end schedule** [117] and **call-time checks** [118]: the tables the generated program reads
   are written from Injunoo's answer, and no longer read from the present pass's.
9. **What is certain** [119]: Injunoo alone says which conflicts refuse a program: those the run would stop at
   whenever the access is reached and the holder is used after it. A correct program that gave a field or an
   array's slot another reference was refused and is accepted. Some faulty programs the present pass refused,
   where the fault depends on values the checker does not know, are accepted with the warning of 13 and
   stopped by the run.
10. **The present pass's reference facts are removed** from `typecheck.cb`, with the rules that read them,
    and `tier.cb` is removed. Its flow of initialisation and moves and the refusals that are not about loans stay.
11. **The validator** [44] (`injunoo_validate.cb`): what Injunoo claims of each body it decides is checked
    against the rules by code that shares none of the analysis. A body whose claim fails is not decided. The
    rules it checks and those it is given are listed in `proofs/Injunoo-rules.md`.
12. **The proof** [43] (`proofs/Cobalt/Injunoo.lean`): in Lean, a claim that checks means no conflicting access
    on any path, to any depth of references, over a program of bodies that call each other, and against the
    threads a body starts under two stated assumptions.
13. **The warning** (`driver.cb`): a build of a program that is not decided prints `warning: the program is not
    decided: it keeps a record of references as it runs and can run many times slower`, with the function
    and the reason. Under `--run` it is printed only when the error stream is a terminal. A build that asked
    for the record (`--all-checks`, `--lib`) prints nothing.
14. **`--decided`** refuses such a build: exit 1, and nothing is written or run.
15. **The second reading of the old facts is retired** [121]: `impl/tools/factcheck.py` is deleted, with its
    part of the gate's `fragment` unit. The validator of 11 is the independent check of what is decided.
16. **The texts** that explained a refusal or a record by the old facts (`deriv`, `escaped`, "Forgetting",
    "Handing over") explain it by loans: `spec/14` §1, the overview, the examples, the reasons of the
    conformance rows, the cases' headers, the guide and the book. No program and no result changes by that.

17. **The place of an assignment** [122] and **the elements of two `Vec`s** [123]: `v[0].x = grow(&mut v)` is
    refused by Injunoo's own rule, `diag.stale-binding` as before; `g[0][1]` and `g[0][2]` are apart.
18. **Five holes closed** [124], four of them in the rule for a struct's views of its own field: programs that
    were decided and read freed memory now keep their record, and the run stops at the read.
19. **Five more holes closed, two refusals of correct programs withdrawn** [125]: the element of a `foreach` over
    a collection taken by value, what a destructor stores, a type's own `clone`, a closure that gives one
    exclusive reference twice, a thread given a `fn` value that holds something lent exclusively; a result
    that surely holds a local's borrow on no path, and an `Arc` that holds a clone of itself, are accepted.
    What a function reads out of a value it was lent (a view a struct holds, the references of a `Vec`) is no
    view of that value, so the result may outlive it; it was left to the run, or refused by `CHG-0506`.
20. **A local lent to a thread ends before the thread is joined** [126]: `diag.destroy-while-aliased` at the
    end of the local's block, plain data as well as a resource (`[Lent-End]`, `spec/19` §1). It takes a handle
    that outlives the block. The end of plain data was silent, and in a program that keeps its record the
    thread then read whatever the storage held. A reference to another thread's local had through a channel is
    tested at each access. `[Standing-Local]`'s fifth hypothesis (`spec/08` §4) had missed both.
21. **An exclusive reference bound to a struct that holds views of itself** [127]: `ref<Doc, exclusive> r = &mut doc;`
    used only through `*` reads and writes nothing where it is bound, so a view read through it later is decided; and
    the run is given the ends of one statement in the order `spec/14` §1 states (one that refers to another first).
22. **What a container keeps goes to a thread with it** [128]: the exclusive references in a `Vec` or a `Box` moved
    to a thread, or in what it is lent exclusively, are the thread's to use (`[Thread-Lend]`); a run that keeps
    its record stopped these correct programs.
23. **`reclaim<T>(p)` has the type `T`** [129]: a wrong use is `diag.type-mismatch`, and a reference to it bound by
    `auto` ends after its last use, as one with its type written does.
24. **A value that left its binding does not end with it** [130]: a container of references received from a
    `Channel`, or put in a slot by `replace`, was `diag.stale-binding` where the program kept its record.
25. **Numbers hold no reference** [131]: a reference's bytes copied into a local array of numbers (`copy_raw`) no
    longer hold it; a write of what it referred to was `diag.aliasing-conflict`.
26. **The unwind that ends the program** [132]: a value that may be lent to a thread still running is left as it is, in
    a decided program too (it was destroyed while the stopped thread was half-way through changing it: a hang, or a
    corrupted heap); a thread is no longer stopped inside the C allocator; a value being returned when a destructor
    faults ends in every form of a program.
27. **A refused TLS client learns why** [133]: the server closed with the client's bytes unread, the connection was reset,
    and a client that was slow to read saw a closed connection in place of the alert.
28. **The address of a slice's bytes given to C keeps the program decided** [134]: `rawptr_of(&mut s[0])` was judged as
    the address of the slice.

## Conformance

`spec/conformance.md` 3.347.0: a correct and a faulty program for each new rule. Four older cases of a `Vec`
that holds an exclusive reference use the `Vec` once more after the access: since `CHG-0507` one that is used no
more holds nothing, and they ran to the end. The tool case `driver_not_decided_warning.case` holds the warning
and `--decided`.

## Checked

- The default build against `--all-checks` with Injunoo alone, over the suites, the reports of earlier rounds,
  the fuzzer's corpus and the programs inside the recorded case files, after decision 126: no program decided
  that rightly faults with every check kept (D-0356, J5). Run whole again after decision 131, with the same
  answer; its differences led to decisions 132 and 133, after which every program with a thread, an `exit`, a
  destructor or TLS was run again.
- The compiler's own source is decided, and its claims pass the validator.
- `lake build` of the proof, with no `sorry`; the new conformance cases, in the default form and with
  `--all-checks`.
- The gate profile, on the commit pushed; the commit message names its run.

## Not done

- The proof does not cover the lowering of a body to the form, the reasons for which an access meets no loan,
  the two assumptions about threads, or a struct's views of its own field (the validator reads those again, by
  rule R15). The validator does not check the following of a thread's handle, or which conflicts are certain. D-0356, decisions 43 and 44, has the lists.
- A program that sends references through a channel keeps its record, also where it is right: what comes out of
  the channel is not followed.
- A raw address is not followed from where it is taken to where it is used, so a body that takes two is judged
  as if each use were of both.
