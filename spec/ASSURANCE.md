# CobaltC Assurance Case

Status: non-normative artifact (like `STABILITY.md`: it carries no rule,
invariant, type or state entity). It says what evidence the project keeps
that the rules, the compiler and the runtime do what the specification
says, what kind of evidence each piece is, what each establishes and what
it leaves trusted. Decided by D-0299; kept current by
`impl/tools/assurance.py --check`, which fails when a file, a theorem, a
tool option or a record this page names no longer exists.
Governed by: `CobaltC_Master_Instructions.md` §12 (the safe-program
guarantee), §20 (completeness and adversarial review)

## 1. The claim

A *safe program* — a program with no `unsafe { }` block of its own, run on
a conforming implementation — never reaches a state that breaks an
invariant of `03-invariants.md`: every access reaches a live object through
a valid path, no two live paths conflict, every resource has one authority,
no arithmetic result leaves its type's range, nothing crosses the trust
boundary unvalidated (`term.safe-program`, D-0206; `OVERVIEW.md` §10 puts
the theorem and its three hypotheses in plain words). A reader who runs
`cobc prog.cb` and trusts that claim is trusting a chain of six things,
listed in §3. This page says, for each, what the project has done to
deserve that trust and what it has not.

The question this page answers is the one a user cannot answer by running
the test suites: *when the compiler leaves a check out, how do I know it
could not have failed?* Testing shows the programs that were run; the
evidence below is ranked by how far it reaches beyond them.

## 2. Kinds of evidence

From strongest to weakest. Each row of §3 names one of these words.

| Kind | What it is | What it establishes |
|---|---|---|
| **proof** | A theorem checked by a proof assistant (`proofs/`, Lean 4, `lake build` with no `sorry`) | The statement, for every program and every run within the statement's scope; nothing is re-run |
| **certificate** | A record the compiler writes of what it decided about one program (`--certificate`), checked by something that did not make the decision | For that program, that each elision the compiler made is one the checker's reading of the rules also admits |
| **independent derivation** | A second implementation of the same rules, written from the text and sharing no code, compared with the first | Where the two agree, the agreement is evidence about the text; where they disagree, one of them, or the text, is wrong |
| **checked table** | A correspondence between the text and the code kept by a tool that fails when they drift (`impl/tools/speccheck.py`, `impl/tools/proofcover.py`, `impl/tools/runtime_contract.py`, `impl/tools/trusted_table.py`, this page's checker) | That the argument in the text covers every rule, entry point or block the code has, and names each; not that the argument is right |
| **tested** | Conformance cases, differential runs, verify modes, sanitizers, fuzzing | The programs and schedules that were run, as run |
| **trusted** | Not checked by the project | Nothing; named so that the reader knows what rests on it |

A *port* — the same algorithm written again in another language, as the
toolchain in CobaltC was of the Rust one until D-0326 retired the Rust tools —
is compared byte for byte and is strong evidence that the port is faithful,
but it is not an independent derivation: both can be wrong together. Since
D-0326 the toolchain exists once, and what stands in place of the two
toolchains and of the interpreter is named in each obligation below: the
compiler reproducing itself from the seed, the compiler built by two C
compilers writing the same C, every case's recorded run, the compiler against
itself in its forms on random programs, the validator that checks in every
compile what the compiler decided about references
(`impl/front/injunoo_validate.cb`), and the independent readings
(`impl/tools/validate_c.py`, the replays).

## 3. The obligations

Each obligation names what must hold, the evidence, its kind, where the
reader finds it, and what remains. The record numbers are the decision
records (`decisions/`) that introduced each piece.

### O1. The rules preserve the invariants

*What must hold.* Every rule of `05`–`21`, taking a state that satisfies
`03`'s invariants to one that does.

| Evidence | Kind | Where |
|---|---|---|
| The preservation lemmas: for each invariant and each rule that writes a component it ranges over, why it survives; `impl/tools/speccheck.py` reports a writing rule with no row (D-0262) | checked table | `23-preservation.md`, `impl/tools/speccheck.py` |
| The mechanised fragment: the abstract machine of the alias and temporal rules stated in Lean, and every reachable state proved to satisfy nine invariants (`reachable_invariants`), with its corollaries (`one_lock_path`, `bound_parameter_clashes`, `sub_obligation_owned`) and an executable form proved to take only admitted steps (`exec_sound`) (D-0265, D-0270) | proof | `proofs/Cobalt/Preservation.lean`, `proofs/Cobalt/Corollaries.lean`, `proofs/Cobalt/Exec.lean`, `proofs/README.md` |
| Which rule rows of `23` the fragment has as steps and which it leaves outside, generated and checked (D-0270) | checked table | `proofs/COVERAGE.md`, `impl/tools/proofcover.py` |
| Each result restated with its full statement, and the axioms it rests on checked by the build: `lake build` fails if a result comes to rest on an axiom other than those `proofs/Cobalt/Statements.lean` lists for it (`sorryAx` included), and `proofcover.py --check` fails on any but Lean's own three (`propext`, `Classical.choice`, `Quot.sound`) (CHG-0414) | proof + checked table | `proofs/Cobalt/Statements.lean`, `proofs/COVERAGE.md` |
| The development checked again by two other kernels: Lean's `leanchecker` over the compiled files, and nanoda, an independent kernel, over `leanexport`'s export (the release unit `proofs-kernels`) (CHG-0414) | proof (rechecked) | `impl/tools/gate.py`, `proofs/README.md` |

*What remains.* The rules outside the fragment — cells and addresses,
the value constructions that only move references between slots, foreign
calls — are argued in prose only; `[Match]`, the atomics and `[Recv]` are
steps since CHG-0414, though the executable machine and so the replays
stop at a channel or an atomic as before. The fragment reads two rules more loosely than the text
(`proofs/README.md`, "two readings"). Nothing here is about the tools.

### O2. The static rules accept exactly the language's programs

*What must hold.* `cobc --check` rejects a program if and
only if `rule.control.flow-analysis`, `rule.control.frame-references` and
the other static rules reject it, with the diagnostic the registry names
(`14-control-flow.md` §6; `term.conformance`).

| Evidence | Kind | Where |
|---|---|---|
| The reference checker is the executable form of the rule by definition (D-0206): a third implementation is measured against it on any program | — | `IMPLEMENTATION-NOTES.md` §4 |
| The static conformance rows, each a program with the rejection the text requires, its diagnostic and location recorded (`NAME.expect`) | tested | `conformance.md`, `impl/conformance/` |
| The front end written in CobaltC was compared with the Rust one on every tracked program and on mutated copies until D-0326 (the last comparison recorded in `CHG-0459`; the Rust tools are no longer published, D-0328) | port | `spec/changes/CHG-0459-no-rust.md` |

*What remains.* The static rules exist as text and as one implementation.
Which conflicts are certain, and so refuse a program, is outside both the
validator and the proof (O3): a wrong answer there refuses a right program,
and accepts no wrong one. The rules that are not about loans (initialisation,
moves, the overwrite of a live resource) are tested only. Until `CHG-0508` a
second reading of the rules, sharing no code with the static pass, compared
its verdict with the certificate's for a core of the language (D-0300); it
read the reference facts that the loans analysis replaced, and went with them
(D-0356, decision 121).

### O3. A static discharge removes only checks that cannot fail

*What must hold.* Where the compiler leaves a check out — an access the
discharge table *proves*, a body the loans analysis *decides* so that
no record of its references is kept (D-0284), a reference made
*light* (D-0292), a parameter accessed directly under `[Standing-Local]`
(D-0188, D-0209) — no run of the program could have failed that check.
This is the one place where the tools trust a static argument and the run
checks nothing, and it is where the independent reviews found their
soundness holes.

| Evidence | Kind | Where |
|---|---|---|
| The elision lemmas: a standing path keeps its validity, object, projection and mode across any step of another thread, and is a `clash` witness against every conflicting access (`standing_step`, `standing_run`, `conflict_diagnosed`); an object no valid path reaches is reached by no other thread (`unreached_stays`) (D-0270) | proof | `proofs/Cobalt/Elision.lean`, `08-alias-validity.md` §4 |
| The certificate: `cobc --certificate FILE prog.cb` writes, for every body the static pass checked, `decided` or each conflict left to the run, the checks made when a call is made, and the program's verdict (D-0299) | certificate | `impl/cobc/certificate.cb`, `impl/STATUS.md` |
| The reference facts `14` §6 had before `CHG-0508`, for a core of the fragment, against the proven machine (the loans analysis has replaced them; this is no proof about it): the facts as an abstraction of the machine's state (`Describes`), the discharge's proven row (`proven_no_clash`), a lemma for each transfer row of the core (`row_read`, `row_write`, `row_end`, `row_borrow`, `row_borrow_field`, `describes_mono`), and `run_sound` over a run of the core's commands (D-0300) | proof | `proofs/Cobalt/Statics.lean` |
| Injunoo's rules (R1 to R14 of `proofs/Injunoo-rules.md`): a body whose claim checks has no path to an access that meets a live loan, with references to any depth (`sound`, `core_sound`, `deep_sound`), over a program of bodies that call each other (`prog_sound`), and against the threads a body starts under two stated assumptions (`no_race`) (D-0356, decision 43) | proof | `proofs/Cobalt/Injunoo.lean` |
| The validator: in every compile, the claim Injunoo gives for a body it decides (loans, live slots, what holds what, summaries) is checked against those rules point by point, with no fixed point and no code shared with the analysis; a body whose claim fails is not decided, and `cobc --report-tracking` says so. The validator is not itself proven: it is written to be read against the rules, each function naming its rule (D-0356, decision 44) | certificate | `impl/front/injunoo_validate.cb` |
| The cost cases: conformance programs whose compiled form must keep no record of references, and the undecided sweep over the real programs (D-0281, D-0291) | tested | `conformance.md` (`decided: yes`), `impl/tests/cases/cobc/` (the `tracking_*` cases) |
| Every elided form against its checked form: `cobc --all-checks`, `COBALTC_RECORD=full` and `COBALTC_RECORD=check` builds compared with the default on the suites, the showcases and the stress programs (D-0209, D-0292) | tested | `impl/battery.sh`, `impl/tools/suites.sh` |

*What remains.* Since `CHG-0508` Injunoo, the loans analysis, alone says
which bodies are decided. The proof is of its rules, over the small form a
body is lowered to; the validator checks each claim against those rules.
D-0356, decisions 43 and 44, has the full lists of what is left. In short,

- neither covers the lowering of a body to the form, or whether the reasons
  for which an access meets no loan are right about the run;
- the proof assumes, about threads, that a running thread's handle holds what
  the thread was lent and is still to be used, and that a thread does only
  what it was lent allows. It says nothing of two threads against each other;
- the proof does not cover the views a struct holds of its own field; the
  validator restates every rule about them (R15);
- the validator does not check which reading a body must pass, the following
  of a thread's handle, which parameters threads may run, or the rules for
  references that escape (each of these can only leave a body to the run). It
  is given, and does not check, the fields a callee reads and writes through
  a parameter, a capture never written through, which stored views are shared,
  and the table of a struct's cells.

The evidence for these is the fuzzer and the comparison of the default build
with `--all-checks`. The discharge table's *proven* outcome for
initialisation, moves and values is argued in `14-control-flow.md` §6 and
tested.

### O4. The lowering preserves the program's meaning

*What must hold.* The C `cobc` writes, compiled by a C compiler against the
runtime, has every outcome the rules admit the program and no other: the
same output, the same fault at the same line, the same destructor order,
the same exit status.

| Evidence | Kind | Where |
|---|---|---|
| The conformance suites under `cobc` with GCC and with Clang, byte for byte against each case's recorded run (written when the interpreter, GCC and Clang agreed, D-0326), with and without `--all-checks` | tested | `impl/tests/cbtest/`, each case's `.expect` file, `impl/tests/rows/` |
| Random well-typed programs compiled by `cobc` in the default form, with every check and with the full record, under each C compiler, all agreeing on status and both streams | tested | `impl/tests/differential/` |
| The compiler reproduces itself: built from the seed by GCC and by Clang, each writes the seed again (the gate's `bootstrap` unit, every update) | tested | `impl/bootstrap/boot.c`, `impl/tools/fixpoint.sh` |
| The sanitizer sweeps and the fuzzer under ASan and UBSan: no undefined behaviour of the generated C's own | tested | `impl/fuzz/`, `impl/gate.sh release` |
| The compiler written in CobaltC wrote the same C byte for byte as the Rust one until D-0326 (D-0276, D-0296; the Rust tools are no longer published, D-0328) | port | `spec/changes/CHG-0459-no-rust.md` |

| The decided lowering checked in the C it writes, after the C preprocessor, by a tool that shares no code with the compiler: a decided program's C forms, records and reads no access path, its verdict and the C agree, and every body the certificate leaves to the run records its references (`cb_frame_push_rec`); with `--deep`, the checks a decided program still makes are attributed to source lines through the C compiler's line table (D-0300) | checked table (translation validation) | `impl/tools/validate_c.py` |

*What remains.* The translation validation is of the record of references,
not of the meaning of each access: that the C reads and writes the places
the source names is tested (the suites, differential runs), not checked
per program.

### O5. The runtime refines the rules

*What must hold.* `cbrt`'s tables represent the abstract state `Σ` of
`04-abstract-state.md`, and each entry point the generated C calls takes
exactly the rule steps its contract names, over real addresses.

| Evidence | Kind | Where |
|---|---|---|
| The contract: every `cb_*` entry point's comment names the rule steps it performs and what it assumes; the table is generated into the implementation notes and a checking group's entry with no rule label fails (D-0263) | checked table | `impl/cbrt/include/cbrt.h`, `IMPLEMENTATION-NOTES.md` §6, `impl/tools/runtime_contract.py` |
| The verify mode: at every Nth statement's end the runtime re-derives, from its whole state, that its path and object tables agree with each other (D-0261); the conformance suite runs under it (the release profile's `verify` unit) | tested | `impl/cbrt/src/rt_threads.c` (`verify_state`) |
| Bounded proofs of the smallest tables: ids stable until removed, sets exact, places filled before read, the path fold streamed as built, overlap symmetric (CBMC over the runtime's C, at the bounds the Kani harnesses of the Rust runtime had, with unwinding assertions; D-0326) | proof (bounded) | `impl/cbrt/tests/cbmc/harness.c` |
| AddressSanitizer with UBSan, and ThreadSanitizer, on the runtime and the program instrumented together over the conformance suite (`impl/cbrt/tests/sanitize.sh`; the battery runs the first): no report (D-0326; the first ThreadSanitizer run found the lowered read of `cb_threaded` racing `cb_spawn`, fixed); earlier, ThreadSanitizer on the Rust runtime in the campaign that introduced the verify modes (two races found and fixed, D-0261) | tested | `impl/cbrt/tests/sanitize.sh` |

| The runtime's runs replayed: a program built with every check and every reference recorded writes its run's steps in the replay's action format (`COBALTC_REPLAY_TRACE`), and each step is checked and performed by the proven machine; a fault of the alias and temporal rules must be the machine's refusal of the same step (`flt` in a trace), and the two C compilers' traces must be the same (D-0300) | exhaustive + proof (per run) | `impl/cbrt/src/replay.c`, `impl/tools/replay_runtime.py`, `proofs/Replay.lean` |

*What remains.* No refinement proof. The runtime's replay covers one run
and stops where the run leaves the fragment (threads, raw storage,
vectors' elements, closures, slices, destructors); a call's argument is
written pending until bound, so the rules' and the runtime's treatment of
an unheld temporary borrow within its statement are not compared.

### O6. The trusted library base makes only true claims

*What must hold.* Every `unsafe { }` block in `std` claims a side-condition
of a trusted rule, and the claim is true (`term.trusted-library-base`,
D-0206): a safe client reaches no false claim.

| Evidence | Kind | Where |
|---|---|---|
| The trusted table: every `unsafe` block covered by a `// trusted:` comment naming its rule and why its side-conditions hold, generated into `21` §0 and checked (D-0206) | checked table | `impl/tools/trusted_table.py`, `21-standard-library-semantics.md` §0 |
| The safe-client traces: conformance rows that derive, step by step, which trusted side-conditions a safe program reaches and the fact in the table that discharges each (D-0206) | checked table | `conformance.md` |
| The parsers of the security-relevant modules fuzzed under the sanitizers, and the cryptography checked against its standards' vectors and against OpenSSL | tested | `impl/fuzz/` |

*What remains.* Each comment is an argument, not a proof; the modules are
not independently audited (`21` §0 says so).

### O7. What the project does not check

The C compiler, the operating system and the hardware are **trusted**. A program with an `unsafe` block of its own that makes a false
claim voids the guarantee from that step on (`[Trusted-Claim-False]`).

## 4. What a user can check about their own program

None of these needs the project's test suites; each is a command on the
user's program, and says what it does and does not establish.

| Command | Establishes | Does not establish |
|---|---|---|
| `cobc --check prog.cb` | The program is accepted, or rejected with the language's diagnostic, exactly as `14` §6 defines (O2) | Anything about the run |
| `cobc --certificate cert.txt prog.cb` | The record of every static decision the compiler acted on: which bodies keep no record of references, which conflicts the run checks, where a call is checked as it is made, and why paths were kept if they were (O3) | That the decisions are right: the record is for audit, and for the checker below; that each decided body's claim passed the validator is part of every compile (O3) |
| `python3 impl/tools/validate_c.py prog.cb` | The C `cobc` writes for the program keeps no record of references where the certificate says decided, and records them where it says left (O4) | That the C means what the source means |
| `python3 impl/tools/replay_runtime.py prog.cb` | One run of the compiled program, built with every check, is a run of the proven machine up to where it leaves the fragment (O5) | Other runs; anything after the point it leaves the fragment |
| `cobc --report-tracking prog.cb` | Which lines of the compiled program still call the runtime's tracking, loops first | That the remaining checks pass |
| `cobc --all-checks prog.cb` | A build with every check kept, to compare with the default build's behaviour (O3, O4) | The comparison itself, beyond the runs made |
| `COBALTC_VERIFY=1 ./prog` | On that run, the runtime's own bookkeeping agreed with its whole state at every check (O5) | Other runs; the rules themselves |
| `cobc --explore N prog.cb` | The distinct outcomes of N schedules of a threaded program, each with a seed that replays it | That there is no other outcome |
| `cd proofs && lake build`; `python3 impl/tools/proofcover.py --check` | The theorems of O1 and O3 check, with no `sorry`, rest on Lean's own axioms only, and cover the rows they claim | Anything about the tools |
| `impl/gate.sh proofs-kernels` | The same theorems accepted by two kernels besides `lake build`'s (leanchecker, nanoda) | That the statements say what the text means (the restatements in `proofs/Cobalt/Statements.lean` are for a reader to compare) |

## 5. From checked to proved: the road (D-0299)

The weakest link a user depends on is O3: the compiler's static decisions.
The road moves it to *certificate* for the whole language and to *proof*,
and then does the same for O5. The first is done for references, and the
second for the rules of the loans analysis, each with the limits O3 lists.

1. **Done.** The certificate as a record of the decision (`--certificate`);
   this page. (Until D-0347 an executable model also checked it against
   every interleaving, for a small fragment.)
2. **A checker of the compiler's claims for the whole language** (done for
   references, D-0356, decision 44: `impl/front/injunoo_validate.cb`). The
   loans analysis gives its solution for each body it decides: the loans, what
   is live and what holds what at each point, the summaries. The validator
   checks it locally, against `proofs/Injunoo-rules.md`, with no fixed-point
   iteration of its own and no code shared with the analysis: checking a
   solution is simpler than finding one. It runs in every compile, and a body
   whose claim it refuses keeps its record. The claim is not written to the
   certificate file. The first increment, a second reading of the facts the
   loans analysis replaced (D-0300), is retired (D-0356, decision 121).
3. **The static rules mechanised.** Done for the rules of the loans analysis
   over its own small form (D-0356, decision 43: `proofs/Cobalt/Injunoo.lean`);
   and, for a core of the fragment, for the facts it replaced, against the
   machine of O1 (D-0300: `proofs/Cobalt/Statics.lean`). Open: that the form a
   body is lowered to means what the body does on that machine, that the
   reasons for which an access meets no loan are right there, the two
   assumptions about threads, a struct's views of its own field, and a proof
   of the validator itself.
4. **The runtime's runs replayed** (done for one thread, D-0300:
   `impl/tools/replay_runtime.py`). `cbrt` writes a run's steps in the
   replay's action format, so that a user's compiled
   program, built with every check, is replayed through the proven machine:
   every step it took was one the rules admit, and the invariants held
   throughout. A per-run certificate of O5, where today there is a table and
   a verify mode.
5. **Translation validation of the decided lowering** (O4; done for the
   record of references, D-0300: `impl/tools/validate_c.py`): a decided program's C has no path to a runtime check, which the
   lowering already asserts of itself (`pathless`), stated as a property of
   the C that a reader of the C can check.

What each step costs, and what it buys, is in D-0299.

## 6. Reading an edition's evidence tier

An edition's row in `README.md` carries a word — *reviewed*, *tested*,
*battery*, *explored to N* — that says what was run on it
before it was published. Those words are about the project's corpus and
are evidence of the *tested* kind. The certificate of §4
is about one program, the user's, and is independent of editions: it is
what a user can hold in hand when the corpus is not theirs.

## Change Log

- 1.3.0 — D-0356 (`CHG-0508`): the proof of Injunoo's rules and the validator of its claims are rows of O3, with what they leave trusted. The second reading of the old facts is retired from O2, O3 and §4 (decision 121), and §5's steps 2 and 3 say what is done and what is open.
- 1.2.0 — D-0347 (`CHG-0492`): the executable model is removed, and with it the *exhaustive* kind and the rows that rested on it.
- 1.1.1 — D-0307 (`CHG-0406`): the fuzzer runs in the gate's release profile.
- 1.1.0 — D-0300 (`CHG-0397`, `CHG-0398`): steps 2–5 of §5 begun or done; O2–O5 gain their rows; §4 gains three commands.
- 1.0.0 — D-0299 (`CHG-0396`): the page.
