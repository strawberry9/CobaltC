# The tools: what they do now

What each tool in `impl/` does, its limits, the platforms it runs on, and how it is built and tested. This
page describes the present state only; the dated record of how it came to be, one section for each piece of
work and each D-record, is `impl/CHANGELOG.md`. The language itself is `spec/`; a reader who wants the
model behind the rules first can start with `spec/OVERVIEW.md`.

## The workspace

`impl/` is built with a C compiler alone (D-0326): `impl/bootstrap/boot.c` builds the runtime (C) and the
compiler from the seed, the compiler's own C, and `impl/build.sh` builds the tools again with the compiler
installed (README, "Building"). Every tool is written in CobaltC; the runtime is C.

| Part | Directory | What it is |
|---|---|---|
| `cobc` | `front/`, `back/`, `cobc/` | The compiler: the front end (the parser, name resolution, the static pass), the lowering to C, and the driver, which compiles that C with a C compiler. It compiles itself |
| `cbrt` | `cbrt/` | The runtime every compiled program links (`libcbrt.a`), written in C (`cbrt/build.sh`): the checks the specification discharges at run time, over real addresses |
| `cobfmt` | `cobfmt/` | The formatter: changes layout only, never a token |
| `cbparse` | `cbparse/` | The front end standing alone: a program's parse, resolved and folded program, and the static pass's verdict, as text |
| `std` | `std/` | The standard library's CobaltC source, embedded in `cobc` |
| Bootstrap | `bootstrap/` | `boot.c`, the seed (`cobc-seed.c.gz`, `SEED`) and `mkseed.sh`, which writes it |
| Tests | `tests/` | `cbtest`, the test runner (`cbtest/`), the tools' cases (`cases/`), the rows' recorded runs (`rows/`), the tools' own program cases in the suite's format (`programs/`), the random-program tester (`differential/`), the fragment's programs (`fragment/`), the foreign forms and the cold drafts |
| Conformance | `conformance/` | The file-based conformance suite, each case's recorded run (`NAME.expect`), and `run.py`, a standalone runner for any implementation |
| Fuzzing | `fuzz/` | The std parsers' fuzzer, its sanitizer build and the interoperability checks against OpenSSL |
| Tools | `tools/` | `speccheck.py`, `manifest.py`, `trusted_table.py`, `std_coverage.py`, `cobdoc.py`, `gate.py`, `assurance.py`, `validate_c.py`, `replay_runtime.py`, `fixpoint.sh` |
| Gate | `gate.sh` (`tools/gate.py`) | Every check, as units with declared inputs, on a snapshot; green verdicts kept by the hash of their inputs (D-0307). `battery.sh` is its release profile |

## `cobc`, the compiler

`cobc FILE.cb` reads the program and the module files it declares, checks it statically (`front/`), lowers it
to C (`back/`) and compiles that with `cc`, or the compiler `--cc` names, against `libcbrt.a`; `--run` runs it.
`--check` checks files or directories and runs nothing; `--check-syntax` parses one text; `--unittest` runs the
program's `unittest` blocks (`--unittest-filter TEXT` a subset, `--unittest-std` `std`'s own, which are the std
reference's examples); `--doc` shows `std`'s documentation; `--explain` (or `COBALTC_EXPLAIN=1`) adds each
diagnostic's registry entry (a warning is shown, as an error is, with its source line and a caret);
`--allow-deprecated` (or `COBALTC_ALLOW_DEPRECATED=1`, D-0303) accepts a name marked `[[deprecated("…")]]`, with
a warning; `--about` describes the tool. Exit status: 0 for `ok` (or `main`'s `u8`); 1 for a diagnostic, static or
dynamic; 2 for a usage error; 3 for `unsupported:`; 4 for an internal error, a bug in the tool, printed as one line.
Under `--run`, a program a signal ended gives 128 and the signal's number, as a shell does (report 404).

- **Output.** `-o OUT` keeps the executable, `--run` builds in a temporary directory and runs it, and
  `--keep-c` keeps the C. The C is written in a directory of `cobc`'s own; `--keep-c` puts it beside the
  executable over a file there only if `cobc` wrote it, and no output replaces one of the program's own
  files (its source, modules, `extern "./x.c"` files). An output that cannot be written is reported before
  compiling (status 2). During `--run`, SIGINT, SIGTERM and SIGHUP go to the program, and `cobc` removes its
  directories and ends by the same signal; so too while `cobc` compiles, under `--explore` and under a runner
  (POSIX). On Windows a console handler waits for the programs `cobc` started (they get Ctrl-C, Ctrl-Break or
  the console's closing too), removes the directories and ends `cobc` with STATUS_CONTROL_C_EXIT, and the
  program `--run` starts is in a job that ends it with `cobc`. A command-line mistake names the argument and the reason. `-O LEVEL` (default `-O2`), `-march=CPU`, `-g` (debug information, with the
  program's lines in `#line` directives, each naming its file only at a definition's first and where the file
  changes; `--no-line-directives` leaves them out), `-s` (strip) and `-v` pass through to the C compiler.
- **Checks.** A compiled program makes every run-time check the specification discharges dynamically. The lowering leaves
  out the checks it can prove redundant (`spec/08` §4 `[Standing-Local]`, `spec/14` §6), and it keeps
  every check whose hypotheses it cannot show. A decided program (`spec/14` §6, D-0284: no conflict left
  to the run) is built with no record of references at all; `-v` says "lowered pathless" or names the
  first conflict that kept the record, and `COBALTC_PATHLESS=0` keeps it. Such a program is lowered a
  second time knowing it is decided (D-0285): a value holding references is then plain data, with no
  object, and statements that would record nothing open no scope; `-v` says "lowered pathless and
  decided", and `COBALTC_DECIDED=0` keeps the first lowering. There values pass between functions with no
  object (D-0286): an argument or a result is handed over as its value, and the receiver binds it objectless
  where it can. A consuming `foreach` over a text splitter's call (`StringView::lines(v)`, `String::split(&s,
  ",")`, …) walks the text, holding a view of it, and makes no `Vec` (D-0287), so it leaves a
  program decided. A local `Vec<StringView>`, `Vec<ref<T>>` or struct of references that stays in its frame
  is checked before the run as a reference is (D-0290), and leaves it decided too; so do a handle wrapped in
  an `Option`, a reference `call(…)?` gives, and a slice lent whole to a thread (D-0291), which lets the
  self-hosted compiler and the showcase `parallel_chunks` be decided. In a program that keeps paths, a
  function the static pass decided forms *light* references (D-0292): recorded nowhere, checked once at their
  formation against the owner's recorded references, and recorded where they are stored into data or arrive in
  a function the static pass left a conflict in; `-v` says "lowered with holders", `COBALTC_RECORD=full` keeps
  the full record (the differential oracle) and `COBALTC_RECORD=check` aborts where a light reference reaches
  what should have recorded it; `COBALTC_REPLAY_TRACE=FILE` (D-0300) writes the run's steps in the proven
  machine's action format (`proofs/Replay.lean`; `impl/tools/replay_runtime.py` builds, runs and replays). The token's kind is tested inline (D-0293): a light reference, and an owner's
  binding whose object has no recorded reference on it, make no runtime call for a check, a read or (in a
  decided function) a borrow. In a decided program the lowering places no object where no check could read it
  (D-0294): recursive types are objectless, an objectless local may be assigned, matched, sliced and moved like
  any other, results built in place leave with no object, every reference parameter is unstored, and a record
  nothing reads is removed from the C; the self-hosted compiler runs in far fewer instructions. In a program
  that keeps paths, a decided function's element references are light too when the element's object persists,
  and a reference's flight leaves the statement's scope pending (D-0295); there too an element reference or a
  slice bound by `let`, `m[i][j] op= e`, and an element reached through a recorded reference handed down are
  written as in a decided program (D-0353); phase 3 of D-0281 is closed, its
  tier-D promises restated in `spec/14` §6. In a decided program the compiler, not the runtime, ends the
  values a body owns (D-0315): a value whose end frees memory alone passes between bindings, arguments and fields
  with no object and is dropped by generated C (drop glue `cb_dg_*`), a statement's temporaries end where it ends,
  a `fn` parameter the body only calls and a value whose type has a destructor of its own (a local, a pattern's
  binder, a statement's temporary, a thread's handle, a lock's guard) are noted in the function's table, read
  only by a fault's unwind, closures and threads' values take no object, a `match` arm's binder nothing mentions
  takes no object as an unused `let` does, `Arc::clone`, `get` and `drop` are native, and a statement's location
  is stored before a call only where the callee may read it; `spec/14` §6 states the cost. The C of every decided
  showcase, benchmark and speed-test program keeps no frame, scope or object (CHG-0420). `--all-checks` keeps every
  check, for differential testing. `--report-tracking` says which functions kept which tracking, and for a
  decided program lists, by line, the frames, statement scopes and objects its C still writes.
  Injunoo (D-0356; `impl/front/injunoo_form.cb`, `injunoo_lower.cb`, `injunoo.cb`) judges every conflict of an
  access with a live reference, in a small form of places, loans and liveness: a fault it finds certain
  refuses the program, and a doubt keeps the body's record (`--report-tracking` gives the reason
  `Injunoo: …`). It alone says which bodies are decided (`CHG-0508`), with rules of its own for threads, `fn`
  values, references that escape, raw storage and a struct's views of its own field. What it claims of a
  body it decides is checked against the rules by `impl/front/injunoo_validate.cb`, which shares no code with
  the analysis; the rules are in `proofs/Injunoo-rules.md` and proven in `proofs/Cobalt/Injunoo.lean`. D-0356,
  decisions 43 and 44, says what neither covers.
  The static pass keeps the rules that are not about loans: reads of an uninitialised place, the overwrite
  of a live resource, moves out of a field or of `*r`, and `[Drop-Reads]`. It holds no fact about references.
  It proposes where a binding may end, and Injunoo settles the proposal; the end tables and the call-time
  checks the run reads are Injunoo's (decisions 117 and 118).
  A build that is not decided prints a warning with the reason; `--decided` refuses it.
  `COBALTC_INJUNOO` takes parts separated by commas, for diagnosis and measuring: `shadow:FILE` (the form and
  the verdict of each body), `noval` (without the validator), `nocert`.
  `--certificate FILE` (D-0299) writes the decision itself: for each body the static pass checked, `decided`
  or every conflict it left to the run, the point checks, and the program's verdict (`decided`, or why paths
  were kept); `spec/ASSURANCE.md` says what each kind of evidence establishes.
- **Threads** are operating-system threads. An `Rc` stays in its thread: `spawn` refuses an `Rc` or `Weak`,
  or a value holding or reaching one (`diag.not-thread-safe`, `spec/19` `[Thread-Confined]`). `--explore N` runs the program N times under different
  schedules and groups the outcomes; `--schedule-seed S` repeats one, the runtime choosing the schedule at
  each synchronization point.
- **One C file, and the compiled std.** A program's C, the `std` it reaches included, is written whole every
  time and compiled as one file with no link-time optimisation, which is how the compiler itself is built
  (Update 209). The compiled std (D-0352) leaves out of that file each larger non-generic `std` function
  whose C is byte for byte the library's: `cobc --build-std` (run by `impl/build.sh`) lowers `std` alone into
  C files by source file, one set per form, beside the runtime (`impl/target/release/std`), and a build
  links such a function from an object compiled once per C compiler, level, `-g` and `-march`, the first
  time a build needs it. A function of 40 lines or fewer, one whose `std` callers all stay in the program,
  one called once, and one of at most 240 lines that the program's own code reaches stay in the program, so
  that the C compiler still inlines them; the library's copy of
  a function checks the stack itself. A program lowered decided does not lower at all a `std` function the
  library holds whole with everything it reaches, nor check its body again (the `units` file `--build-std`
  writes says what such a unit would have left the program); where that cannot stand (the program keeps
  paths, a type takes another id, the C compiler refuses) the build is made again from the source without
  it, and the program is the same. `-v` says how many were linked, how many never lowered and why the rest stayed;
  `--no-std-objects` (or `COBALTC_STD_OBJECTS=0`) compiles everything, as `--lto`, `--lib` and a build for
  another platform do. `--lto` compiles a large program's C in parts, at most eight, all at once, and links
  them with GCC's LTO or Clang's ThinLTO.
- **Memory.** A block of up to 1,024 bytes that `allocate` returns is the runtime's own (D-0329): one of 64
  size classes, with no header, since `deallocate` is given the size again; while the program has one thread
  the generated C takes and returns such a block in line. A larger or over-aligned block is the C library's.
  Under a sanitizer, of the runtime or of the program, every block is `malloc`'s. A block from `allocate`
  must not be given to C's `free`, nor a `malloc` block to `deallocate`.
- **What a program links.** The linker keeps what the program refers to (`--gc-sections`), and the runtime
  reaches what only some programs need through pointers filled where the need arises: the locks and heap
  holds when a thread is first started, the ends of objects, of objects over raw cells and of stored
  references when the first of each is made (`CHG-0468`).
- **Language additions in Update 203.** `foreach (x in lo ..= hi)` counts to `hi` included, without
  overflow (`spec/14` `[Foreach-Range-Inclusive]`). A reference through a lock guard ends with the guard
  (`spec/19`). `FileError` gained `IsDirectory`, `NotDirectory`, `NoSpace` and `TooManyOpen`, and `NetError`
  `NoDescriptors` and `MessageTooLong`, so an exhaustive `match` on either without `_` needs the new arms.
- **Additions in Update 217.** `FileError` gained `NotExecutable` and `NotSeekable`, and `PgError`
  `UrlParameter(String)`, `NoPassword` and `TooManyParameters(usize)`, so an exhaustive `match` on either without
  `_` needs the new arms (D-0343 §2.7, reversing D-0232 §5 for them). A document's number out of range is `ParseError::OutOfRangeAt(byte)` (Update 218), which `ParseError::describe` places.
- **Additions in Update 228.** `NetError` gained `NotSupported` (an address family, protocol or operation the
  system does not support), so an exhaustive `match` on it without `_` needs the new arm; `Failed`'s text is
  "network failure". `std::fs` gained `File::set_len`, `set_modified_unix_ns` and `FileInfo.modified_unix_ns`;
  `std::net` and `std::tls` `read_exact_or_end`; `std::sync` `Condvar` and `RwLock`. A run-time
  `diag.aliasing-conflict` names, in notes, where the live reference was made and the calls that reached the
  access. Under a schedule (`--explore`, `--schedule-seed`) a thread whose `compare_exchange` failed waits for
  another thread's atomic write before it runs again (at most 64 turns). `abs` of a float clears the sign bit
  (a NaN's too), and every NaN prints as `nan` (`+nan` with `+`). A chain of `Rc` or `Arc` handles, each the
  last of its value, is destroyed in a loop, as a chain of `Box`es is.
- **Hash tables.** `HashMap` and `HashSet` are `std`'s CobaltC (`spec/21` `rule.stdlib.hashmap`): the
  entries, a key beside its value, in one vector in insertion order (D-0331), and a table of their indices
  whose cells keep hash bits (D-0330). For integer, `bool` and `String` keys the compiler writes the lookups,
  `insert` and `entry` itself, and in a decided program `remove` and `swap_remove` for a plain value.
  `remove` keeps the order without moving the later entries: the removed entry's place is left empty, the
  empty places counted in a Fenwick tree, and closed up together when they outnumber the entries, when the
  table grows, and before the map is cleared, drained or destroyed (bug 045). A
  `HashSet<K>` is a map to `bool`, so one of its entries takes the key's size rounded up for the one byte
  (16 bytes for a `u64` key, 32 for a `String`). The runtime
  gives the hash of a key's bytes: eight bytes at a time, from a seed drawn from the system's randomness at
  the first hash of each run (D-0330), so a program with no table draws nothing. `COBALTC_HASH_SEED=N` fixes
  the seed, for measuring: without it the instructions a program with a table executes differ a little from
  run to run, and its output does not.
- **The checked forms.** With every check on (`--all-checks`) and in the bootstrap form, a program's time is
  the runtime's: each frame, statement scope, object, path and stored reference is a record made and ended.
  While the program has one thread and writes no trace, the entries that run at every statement do their
  common case in line (`CHG-0471`, `CHG-0472`); the compiler in the
  bootstrap form compiles `tinyos.cb` much more slowly than the default form does, and
  `CHG-0472` has what each form costs on four workloads.
- **Diagnostics.** A fault is the specification's diagnostic, with its location, exit status 1; its caret stands
  under the operator that faulted or under the `std` call named, and the message names the values. A program
  whose standard output the system refused, and that would exit with 0, exits with 1 (`[Print-Failure]`).
  A frame too large for what is left of the stack faults as `diag.stack-exhausted` (Clang probes large
  frames, `-fstack-clash-protection`; GCC does by default, MinGW's GCC with `___chkstk_ms`), contained to its
  thread: on POSIX the SIGSEGV is caught on a signal stack (an access near the stack's guard, or any taken
  while the stack pointer is below the stack: GCC makes the room for a large argument passed by value at the
  call, unprobed), on Windows EXCEPTION_STACK_OVERFLOW by a vectored
  handler, which makes the guard page again after a contained overflow. Source text with
  bidirectional control characters is refused (`spec/22` `[Bidi-Controls]`), by `cobc` and `cobfmt`.
- **Limits.**
  - The targets are x86_64 Linux, with GCC or Clang, and x86_64 Windows, with MinGW-w64's GCC
    (`--target x86_64-pc-windows-gnu`, D-0255; the runtime built by MinGW-w64's GCC), from Linux or
    on Windows. Checked under Wine and on GitHub's Windows runners (README, "Compiling for Windows"). macOS is not a target (D-0234). MSVC's `cl.exe` would need more than a port, since the
    generated C uses statement expressions and `__builtin_*_overflow`.
  - A program whose type arguments the lowering cannot solve is refused with `diag.type-annotation-needed`
    (status 1, D-0339), which says what to write. Such cases are rare and each one is a known gap.

## `cobfmt`, the formatter

`cobfmt PATH…` rewrites `.cb` files, or each `.cb` file under a directory, in the house style: Allman
braces for functions, aligned `match` arms and bitstruct fields, the author's line breaks kept (no line is
broken unless `--width N` asks for it; `--no-wrap` spells out that default). It also has `--check` (lists the files it would change; exit 1 if any), `--diff`,
`--stdout`, `--backup`, and `-` for standard input to standard output. It changes layout only, and it keeps
comments, `///` documentation included, where they are. It rewrites a file in place, keeping links, owner and
permissions, and leaves a read-only file as it was (status 2). An attribute that begins a line (`[[deprecated("…")]]`,
D-0303) stands on a line of its own above what it marks.

The formatter is written in CobaltC (`cobfmt/`, CHG-0346), built by `build.sh` as `target/release/cobfmt`;
it decides whether a text parses with the compiler's own parser (`front/`). Its tests, carried over from the Rust
formatter it reproduced until D-0326 retired that, are `cobfmt/tests.py`.

## The compiler compiling itself

`cobc` is a decided program (D-0284), so it runs pathless and objectless. Built from the seed, it writes the
seed again: `bootstrap/boot.c` checks that on every new machine, and the gate's `bootstrap` unit on every update,
once built by GCC and once by Clang; `tools/fixpoint.sh` checks it in each level of D-0274's bootstrap form
(`COBALTC_BOOTSTRAP_UPTO=N`). The seed is written by `bootstrap/mkseed.sh` and the gate's build unit checks it is
the C of the committed source. Until D-0326 the toolchain also existed in Rust, and each part written in CobaltC
was compared with its Rust original byte for byte on every tracked file (the parse and its mutants, the C in every
form, the reports, `--doc`); the last comparison is recorded in `CHG-0459`, and the Rust tools are no longer
published (D-0328).

## `std`

The standard library is the module `std` and its submodules (`spec/21` §0 lists them; the map is frozen,
D-0223). Every exported item has `///` documentation (D-0229), and the guide's section R is generated from
it. `std` links no third-party C library: TLS, HTTP, the PostgreSQL client and the cryptography are
written in CobaltC.

The static pass checks `std`'s items as the program reaches them; `COBALTC_CHECK_ALL=1` checks every item.
A retired name keeps its declaration: a deprecated one is marked `[[deprecated("…")]]`, and a removed one is a
tombstone at the end of its module's file (`STABILITY.md` §3a), as `String::from_str` (D-0305) and the fourteen
`String::` text wrappers (`as_view`, `find`, … `split_whitespace`; D-0306) are, and the six `_str` lookups and the ten
other text twins D-0308 retired (`String::len`, `chars`, … `StringView::sub`): a literal or a `str` is the `String`
reference where one is declared, `&s` the view, `==` and `&s[lo..hi]` the comparison and the part.
`spec/21` §0 labels the security-relevant modules (cryptography, X.509, TLS, HTTP, PostgreSQL) as tested
against their standards' vectors and against OpenSSL, and fuzzed, but not independently audited.

Since Update 221 (D-0348) `std` is post-quantum: SHA-3 and SHAKE, ML-KEM-768/1024 (`std::crypto::kem`),
ML-DSA-44/65/87 (`std::crypto::mldsa`) and LMS/HSS verification (`std::crypto::lms`); `zeroize` and `SecretBytes`
(`std::memory`), every private key cleared when it ends; RSA keys made from 2048 bits and no signature made over
SHA-1 (`diag.crypto-disallowed`). `std::x509` checks a chain under a `CertPolicy` (`standard`, `cnsa1`, `cnsa2`,
`ism`), reads ML-DSA certificates and keys, and establishes revocation status from CRLs and OCSP responses.
`std::tls` takes a `TlsConfig` with the same four profiles: hybrid and pure ML-KEM key exchange (X25519MLKEM768
first by default), ML-DSA signatures, client certificates both ways, OCSP stapling, `TlsInfo`, a deadline over a
client's or a server's whole handshake (`server_until`, Update 222), an alert before every refusal. `std::http` refuses an https-to-http redirect unless
allowed, sends no program header to another origin, and fetches CRLs within bounds (`connect_with_crls` does
the whole sequence for a client, Update 222); the PostgreSQL client takes a
configuration too. Not in: pre-hash ML-DSA, ML-KEM-512, LMS signing, SLH-DSA, TLS 1.2.

## Platforms

| Platform | `cobc` and the tools |
|---|---|
| Ubuntu 22.04, x86_64 (GCC 12, Clang 14) | built and tested, every suite, both C compilers |
| the same machine, GCC 15.2 and Clang 21.1 beside the system's (the versions GitHub's machines have) | built by `boot` from the seed by each, the conformance suite run by that build, in the gate (`bootstrap`); the benchmarks' results (`bench/RESULTS.md`) |
| Ubuntu 22.04 and 24.04, Debian 12, Fedora 41 (GCC 11 to 14, Clang 18) | built by `boot` from a fresh clone in a clean container, the conformance suite run there (D-0326) |
| Windows 7 and later, x86_64 (MinGW-w64) | built by `boot.exe` on GitHub's Windows runner, the conformance suite run there; a program compiled for Windows from Linux run under Wine here (`portable`) |
| macOS, other architectures | not targets (D-0234) |

## Building

```
gcc impl/bootstrap/boot.c -o boot && ./boot   # a new machine: the runtime, cobc from the seed, cobfmt
impl/build.sh                                 # later: the runtime if changed, then every tool, with the cobc installed
impl/bootstrap/mkseed.sh                      # the seed, after a change to the compiler's source or std
```

`build.sh` builds with the `cobc` an earlier build left (copied first to `target/prev/cobc`, which stays as the
one to go back to), and compiles every tool's C as one file with no link-time optimisation (`cobc`'s
default; an installed compiler from before Update 209 is given `--one-unit` for the compiler), as `boot.c`
compiles the seed: in parts with link-time optimisation (`--lto`) the compiler ran slower and was larger. What the compiler takes from `std` is generated and tracked: `front/prelude.cb`, which
`cobc --prelude-summary std > front/prelude.cb` writes, and `back/std_values.cb` (`back/gen_std_values.sh`);
after a change to `std/`, write both, then build again, since `cobc` carries the old ones until it is rebuilt,
then write the seed.

`cobc` links against the `libcbrt.a` beside its own executable (or in `COBALTC_CBRT_DIR`), which `build.sh` and
`boot.c` write. A compiler refuses a runtime built from other sources than its own: the stamp, a hash of the files
`cbrt/SOURCES` lists (`cbrt/tools/stamp.c`, computed the same way by `bootstrap/boot.c`); a new source file of the
runtime goes into that list. After a runtime change `build.sh` builds `cobc` in two stages (the previous `cobc`
with the runtime it was built with, kept in `target/prev`). The `cobc` `boot` makes from the seed has no stamp and
accepts any runtime.

## Testing

| What | Command | Covers |
|---|---|---|
| An urgent fix | `impl/gate.sh rapid` | The rapid profile's units below (D-0351); the next push runs the gate profile |
| What a commit and a push need | `impl/gate.sh` (`--dirty` for the working tree) | The gate profile's units below, on a snapshot; a unit whose inputs have a green verdict is not run again |
| An evening | `impl/gate.sh extended` (on the owner's word) | The gate and the extended profile's units |
| Everything | `impl/gate.sh release` (on the owner's word) | Every unit |
| One implementation | `python3 impl/conformance/run.py --impl "CMD {file}"` | Any implementation against the file suite |
| The corpus checks | `python3 impl/tools/speccheck.py`, `std_coverage.py`, `cobdoc.py --check`, `trusted_table.py --check`, `assurance.py --check` | The specification's cross-references, std's cases, std's documentation, the trusted table, the assurance case's evidence |
| The decided C | `python3 impl/tools/validate_c.py impl/tests/fragment showcase --check` | The C a decided program is lowered to forms, records and reads no access path, and every body left to the run records its references (D-0300) |
| The runtime's runs | `python3 impl/tools/replay_runtime.py impl/tests/fragment --check` | Each sample program's run, built with every check, is a run of the proven machine up to where it leaves the fragment, its faults the machine's refusals (D-0300) |
| The suites | `impl/target/tests/cbtest conformance` / `rows` / `cases --root impl/tests/cases` (`--cobc PATH`) | The file suite, the specification's rows and the tools' own cases, each under GCC and Clang, against its header and its recorded run |
| The guide | `cd htmlguide/generator && python3 gen.py --check` | Every example under `cobc` with GCC and Clang |
| The cryptographic vectors | `impl/tests/vectors/run.sh` (`--full ORIGINALS` for the untrimmed sets) | SHA-3, SHAKE, ML-KEM, ML-DSA, LMS and X25519 against the vendored ACVP, Wycheproof and RFC 8554 sets (D-0348) |
| Constant time | `impl/tests/ct/run.sh` | memcheck over secret-tainted inputs of every private operation; each target clean, strict or known (`impl/tests/ct/README.md`); a skipped run fails unless `COBALTC_CT_SKIP_OK=1` |
| Interoperation | `impl/fuzz/interop/suite.sh` (after `prepare.sh`); `impl/fuzz/interop/run.sh` | TLS, X.509, HTTP and PostgreSQL over TLS against OpenSSL 4.1.1 and Go 1.27.5, and a scan for secrets left in memory; the earlier suite against the system's OpenSSL and curl |
| The post-quantum and TLS fuzz rounds | `impl/fuzz/pq.sh` | `pqfuzz.cb` (ML-KEM, ML-DSA, LMS, CRL, OCSP, keys) and `tlsfuzz.cb` (key shares, Certificate, CertificateRequest, stapled responses) |
| std's tests | `cobc --unittest-std --cc CC --run F.cb` | The std reference's examples |

The gate's units (D-0307; `impl/gate.sh --list` shows whether each has a green verdict for this tree):

Four profiles, each holding the one before it (D-0351):

- *rapid* profile: `build` (`build.sh`; the prelude summary, the value names, the runtime's table and interface and
  the seed current; run again only when a tool's source or the registry changed), `format`, `formatter`,
  `records` (speccheck, proofcover, assurance, the runtime contract, cobdoc, std coverage, the card, the foreign
  forms, the cold drafts, the conformance coverage), `portable` (the runtime by MinGW-w64 and Clang, a program
  run under Wine), `strict-c` (the seed's C under the errors of newer C compilers; `strict-c-corpus`, every conformance program's, in the gate profile), `sweep-check`, `corpus-gcc` (the suite, the rows and the tools' own program cases against
  the recorded runs, under GCC), `std-tests`.
- *gate* profile: `corpus` (the same under GCC and Clang, in `corpus-gcc`'s place), `tests` (cbtest's cases),
  `guide`, `book`, `showcase`, `differential` (the compiler against itself on random programs); and, run again
  only when the compiler or the runtime changed (not `std`, not the tests): `premises` (the showcases under
  ASan and UBSan, with the elisions and with every check), `bootstrap` (a clone built from the seed by GCC and
  by Clang, each compiler writing the seed again), `lowering` (the undecided sweep, the perf guide, the bench,
  against the last green numbers).
- *extended* profile: `premises`, `bootstrap` and `lowering` whatever changed; `fragment` (the fragment's
  programs read again, the decided C, the runtime's replay, `lake build`), `all-checks`, `slow-cases`, `verify`.
- *release* profile: `fixpoint` (the bootstrap form), `runtime` (CBMC, ASan with UBSan, ThreadSanitizer),
  `programs` (stress programs, sanitizers, crypto sweep, local TLS, the fuzzer, interop), `proofs-kernels`,
  `external` (advisory).

The interpreter `coby` was, until D-0326, a second reading of the run-time rules: the suites required every
compiled program's output and diagnostics to be its, and the random programs compared the two. Each case's
output, on which the interpreter and both C compilers agreed, is recorded beside the case (`NAME.expect`) and
holds the compiler to it; `spec/ASSURANCE.md` says what stands in the place of that second reading.

## Known gaps

None open.

Kept as they are, by decision:

- A module cannot name a submodule and a re-exported function alike (`spec/17` `[Item-Duplicate]`): the owner
  keeps the one set of names (449).
- `std` is compiled with each program, not kept compiled (the owner, 2026-11-28). A program that uses `std::http`
  compiles about a quarter slower since Update 221 (`std::tls` brings ML-KEM and ML-DSA with it; D-0348, what was
  measured). The code is reachable from the handshake; the one cheap cut measured (constant tables written once)
  saves 0.5% and was not made (D-0349 §6).
- Rules made in place of gaps, each with its cases: a type nests at most 64 type constructors (`spec/12`
  `[Type-Depth]`); an array's length is one constant of the program (`spec/16` `[Array-Length-Constant]`,
  `[Array-Length-Type-Param]`, `[Array-Length-Self-Size]`); what a `spawn` passes stays lent until the thread is
  joined (`spec/19` §1); a function that holds a vector across a point that can fault registers the vector's
  address while threads run, so that a contained fault frees it (D-0345 §2.7); a binding whose end reads may not
  refer to one declared after it (`spec/10` `[Drop-Reads]`, `[Drop-Reads-Self]`); a `fn` value called in place
  through a field or element is held by the call (`spec/15` `[Call-Callee-Held]`), and a callee that is a place is
  read when the call is made, after its arguments (`[Call-Callee-Read]`); a copy of an exclusive
  reference or slice out of a place holds the place exclusively while it lives, however it is made (D-0355,
  review R2-4): a second copy while the first is used is refused where certain and faults under the record
  otherwise, where each such copy is an exclusive reborrow and a newer copy retires the older ones, the fault
  coming at the older copy's next use (`spec/08` `[Excl-Copy-Twice]`, review 3), and a binding or field
  whose next mention is a whole reassignment not reading it lets its copy go before the right side is evaluated,
  in the static pass and the run alike (`r = h[i];` first in a loop's body; `spec/14` `[Ref-Reassign-Releases]`,
  second form); review 3: a copy of a whole aggregate is reborrowed part by part at the run and let go at its last
  use, a copy out of a place the static pass cannot name (a run-time index, a match, a loop binding, a closure's
  result, a thread) is the run's, a copy last used frees its source (`ref s = sinks[cur]; s.items += 1;` then
  `Vec::len(&sinks)`), a reference field no other field can refer to the type of is released alone, a loop's
  next round releases its body's last copy, references given at their depth into shared slots stay shared, a
  part's destructor that stores keeps the path, and an exclusive slice field moves on as a cursor
  (`w.rest = &mut w.rest[1 .. $];`, `spec/14` §6); review 4: a copy's last use in a statement that also reads or
  measures its source (`*t += jobs[i].weight;`, `Vec::len(&jobs)`) ends the copy there, a `foreach` binder over a
  `Vec` of exclusive references writes through each, a view copied out of a record through an exclusive reference
  lets the reference end, two fields of one reference type are re-pointed in turn, and a reborrow through a
  reference that is then re-pointed still borrows the old referent (`spec/14` `[Ref-Reassign-Releases]`); review 5:
  an exclusive slice used whole (passed, copied, iterated, split, returned) while a range of it is used later is
  refused, and read whole (`slice_len`) it is not (`spec/14` §6); a reference ends in each `match` arm as in an `if`
  branch, and in a branch that leaves by `return`, `break` or `continue` though the code after uses it; a closure
  bound in an inner block holds its captures to that block's end; a `Vec` of shared references ends at its last
  mention, while a `Vec` of exclusive references holds them to its block's end (the refusal names the cure); two
  exclusive slice fields re-pointed in turn are the run's, as two reference fields are; an owner access later in the
  statement that last mentions a reference meets it (`spec/14` `[Ref-Binding-Last-Use]`); review 6: a write to an
  element of an array that is or is in a `Vec`'s element (`v[k][0] = e`) is an access to that element, refused
  against a certain live reference into it and the run's at value indices (`spec/14` §6); an exclusive slice captured
  by a `move` closure, or by a borrowing one that hands it on whole, is used whole; a reference ends on a leaving
  path at any depth (`else if`, an `if` nested in a branch or loop body; a `break` or `continue` ends only the loop
  body's); `l = String::copy(<a view of l>)` ends the view once the value is made, in the run too; review 7: a closure
  that writes through a range of a captured exclusive slice, or captures by `move` a struct or `Option` holding one,
  uses it whole; `v[i] = String::copy(<a view of v[i]>)` (an element or a field of one) as for a binding; an
  exclusive range argument whose source a later argument only reads (`f(&mut v[0 .. 2], v[1])`) holds its range from
  the call on, in every form; review 8: so does one whose later argument reads the source into a plain value through
  calls and shared borrows (`widen<u64>(v[1])`, `narrow<i64>(Vec::len(&v))`, `(&v[1 .. 2])[0]`), and one beside an
  argument that writes the source faults in every form; a closure that writes through an exclusive reference held in
  a captured struct or array conflicts with a live reborrow through it (`p = &*k.r`); `swap(&mut s[i], &mut s[j])`
  of one slice place is `[Swap-Places]` as for a `Vec`, and two arguments carved from one slice place meet by their ranges
  and elements as from a `Vec`; `&mut s[i]` of a slice binding passed to a call meets a live
  range of it at the run; `*k.r` read beside a live `&*k.r` is no copy (no `--all-checks` fault); past 128 nested
  closure boxes a box's end waits on its thread's list (D-0346 §3); a holder that holds views of its own
  fields when it is lent whole is judged by the callee's body (`spec/14` §6, *Views held at a call*: a view
  read there after a write of the viewed field is refused, D-0346 §14).
- What the checker leaves to the run (round 11, each with the reason the build prints): a value that holds a view
  (`Option<StringView>`, a struct with one) holds it to its block's end, so a write to what it views before that
  end is the run's (203-1); two elements picked by indexes that only arithmetic relates (`v[i]`, `v[i + 1]`) are
  not known apart, where literal indexes and names tested by a guard are (221-1); a struct that keeps a `fn` value,
  or a reference to a lock or to a thread's handle, in a field is followed by the run, and the reason names the
  type and its line (227-1, 234-1; D-0290, D-0291); a body that names raw storage as a place with `reclaim` is not
  read, so its program keeps the record, while its callers are held to its signature (231-4, 231-3; D-0356
  decision 99); a reference `std` gives out of storage it manages (`HashMap::get`, `Rc::get`) held across a call
  that takes the owner exclusively is no certain fault, since the run accepts it while the entry stays and the
  object lives, and it faults `diag.stale-binding` at the next use otherwise (234-2, 226 m6; decision 119).
- A value moved while a reference into its heap storage is live (a `Box`'s value, a `Vec`'s elements; also a
  move into a channel) is not stopped at the move: the storage does not move, the reference stays valid, and every
  later access through the new holder is checked against it (`spec/07` §2; 222-2, 206-1). A loop that lends
  `&mut data[lo..hi]` to each thread is left to the run, where `slice_parts` is decided (204-1).
- A reference made by `reclaim` where the caller's conflict is not certain has no record of its owner at the run
  (inside `unsafe`; 231-3).
- Under a schedule seed, a call to C that lasts over a tick goes on out of turn: a replay of that seed may then
  order it differently (232-1).
- Known to the constant-time harness, by FIPS 204's own method (D-0348): ML-DSA key generation's rejection sampling
  of s1 and s2 depends on the seed. Every other private operation the harness covers is `strict` (D-0349). Not
  constant-time, and documented so: building an `RsaPrivateKey` from its numbers and RSA key generation; RSA signing
  is not blinded.
- The items the compiler builds in (`printf`, `sqrt`, …), which have no CobaltC source, are
  documented in `impl/std/builtins.md`, checked by `cobdoc.py --check` against the compiler's native lists.
