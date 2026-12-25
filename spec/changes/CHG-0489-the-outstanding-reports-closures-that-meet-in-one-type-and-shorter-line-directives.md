# CHG-0489 — The outstanding reports, closures that meet in one type, and shorter `#line` directives

Status: implemented (2026-11-28); Update 217
Affects: `spec/19` 1.26.0, `spec/21` 4.93.0, `spec/registry/diagnostics.md` 1.78.0, `spec/conformance.md` 3.332.0
(34 rows, one changed); `impl/front` (`typecheck.cb`, `hints.cb`, `parser.cb`, `lexer.cb`, `each.cb`, `modres.cb`,
`check.cb`, `prelude.cb` generated), `impl/back` (`gen.cb`, `uses.cb`, `state.cb`, `direct.cb`, `refs4.cb`,
`strings4.cb`, `native_misc.cb`, `native_io.cb`, `std_values.cb` generated), `impl/cir` (`typer_call.cb`,
`typer_place.cb`, `typer_flow.cb`, `reach.cb`, `pprog.cb`, `pprog_stack.cb`), `impl/cobc` (`driver.cb`,
`driverbase.cb`, `frontend.cb`, `diags.cb`, `doc.cb`, `report.cb`), `impl/cbrt` (`diagnostics.c`, `diag_table.h`,
`rt_threads.c`, `rt_refs.c`, `rt_lock.c`, `rt_init.c`, `fileio.c`, `procio.c`, `plat_posix.c`, `plat_win.c`),
`impl/std` (`sync.cb`, `memory.cb`, `time.cb`, `text.cb`, `fs.cb`, `std.cb`, `env.cb`, `math.cb`,
`database/postgres.cb`, `encoding/json.cb`, `encoding/toml.cb`), `impl/cobfmt`, `impl/model`; `CARD.md`;
`book/src/ch02-hello.md`, `ch04-values.md`, `ch12-modules.md`; `htmlguide/` (`content_intro.py`, `content_c.py`);
`impl/tests/cases/tools/diagnostic_forms_bugs217.case`, `reports_update217_tools.case`,
`impl/tests/cases/cobc/driver_reports_update217.case`, `driver_line_directives.case`; 27 foreign-forms rows; D-0343.

## Why

D-0343 §1: 64 bug reports were outstanding (55 open, 9 partly fixed), two known gaps were correct programs refused by
the C compiler, and half of the C `cobc` writes was `#line` directives each naming its file.

## What changes

| Item | Was | Now |
|---|---|---|
| 392 | a struct whose `Vec<StringView>` field views its own `String` field passed the check; the default build read freed memory (locally, and through `ref<Doc, exclusive>` in the callee) | refused at the check; a callee that only stores such views makes its caller the run's |
| `conf.frozen-param-held-field` | faulted at run time | refused at the check (a holder of a whole field whose element is read later) |
| 114 | an enum `match (*it)` scrutinee made the default build and `--all-checks` disagree | the references it alone names end after it, a block's tail `if`/`match` too |
| 416, 419, 415 | a `Box`-pattern binder borrowed to the arm's end; a second, false error after a real one; an enum of views copied as exclusive | the binder ends at its last use; one error; a shared view |
| 410, 411 | passed `--check`, then stopped `cobc` | built (410); the type error the call alone gets (411) |
| 444 | a capture-free closure's `get(&p.b)` made an object and a frame per call | unstored, as a function's parameter |
| closures | two closures for one type parameter, or a generic function's closure result of two closures, failed in the C compiler | the check's `fn` type where closures meet; a binding keeps a closure's own type only where it is only read and not passed on |
| closure ending in `return` | given a `void` C function after a second typing (a wrong result under GCC) | its result type is the returned value's |
| messages (27 reports) | placeholders for operands, no form of what to write | the program's operands in CobaltC's syntax and a repair that is accepted; foreign forms named |
| warnings (363) | a line of text | source line, caret, and the registry entry under `--explain` |
| 352 | a two-reference ordering in a `<T: ordered>` body refused at each instantiation | refused at the body, instantiated or not |
| faults (375, 386, 398, 447, 451) | caret at the statement's start; no values; "widen" for a result below 0 | caret under the operator or the `std` call; values; repairs that fit |
| `std` (402, 426, 428, 429, 433, 434, 435, 448) | causes reported as `Io`, `BadConnectionUrl`, `ResultTooLarge`, `AuthFailed`; no place for `OutOfRange` | named variants; offsets with seconds; the value in the way; invisible characters by code; places |
| 377, 378 | `recv_timeout_ms` polled every millisecond; `Channel::new` allocated every slot | a wait with a deadline woken by the send; the ring grows |
| 379 | `Arc::clone`/`get`/`drop` ran `std`'s bodies with every run-time check | native in a decided program, every property kept |
| 401 | an unused arm binder made a runtime object | objectless, as an unused `let` |
| 376 | an unexecuted `spawn` made entry-tested bodies keep their element checks | a copy entered with flags 0 |
| `#line` | `#line N "FILE"` before every statement | the file named at a definition's first directive and where it changes |
| tools (365, 372, 388, 389, 397, 403, 404, 438) | `None: 0`; `cobmodel` crashed or misreported; `cobc` faulted on `TMPDIR`, mixed styles, exit 1 for a signal | as D-0343 §2.13 |

## The specification

- `spec/19`: the fault of `Atomic::fetch_sub`/`fetch_add` names the call, the amount, the value and the result's
  range, the caret under the call; `[Channel-New]` makes no storage up front, it grows to `cap`.
- `spec/21`: `[From-Iso]` reads `+HH:MM:SS` and `+HHMMSS`; `[Pg-Url]` gives `UrlParameter(p)`; `[Pg-Auth]` gives
  `NoPassword` before anything is sent; `[Pg-Query]` gives `TooManyParameters(n)`, nothing sent; `[Json-Error]`
  defines `Json::describe_error`; `[Toml-Error]` names the value in the way and places an `OutOfRange`;
  `recv_timeout_ms` is a wait, not a poll, never counted as stuck; `arg` and `BigUint::sub` state requirements with
  messages; the trusted table gains `Arc::end_last`; `FileError::text` and `PgError::text` gain the new variants.
- `spec/registry/diagnostics.md`: `diag.arith-overflow` (values, the caret under the operator, the repairs that fit
  an unsigned result below 0, an atomic, `BigUint::sub`), `diag.index-out-of-bounds` (`arg(i)`), `diag.deadlock` (a
  thread waiting on a channel, the repair `Channel::close`).

## The conformance rows

`spec/conformance.md` 3.332.0, 34 rows added and one changed:

- `conf.div-by-zero-caret-under-operator`: `total / count` in an argument, the caret under `/` (398).
- `conf.shift-caret-under-operator`: `1 << k` with `k` 42 in a `match` arm, the caret under `<<` (398).
- `conf.negation-caret-in-argument`: `-m` of the minimum in an argument, the caret under `-` (398).
- `conf.unsigned-sub-below-zero-repair`: `1 - 3` on `u32` names its values, the repair is not "widen" (375).
- `conf.match-enum-scrutinee-ends-reference`: an element written in an arm of `match (*it)`, both builds (114).
- `conf.one-conflict-no-false-second`: one real conflict, one error (419).
- `conf.match-view-payload-through-exclusive`: a `StringView` payload's binder through `ref<Parser, exclusive>` (415).
- `conf.match-box-binder-last-use`: a binder through a `Box` ends at its last use (416).
- `conf.match-box-binder-used-after-overwrite`: the same binder read after the overwrite is refused (416).
- `conf.struct-views-of-own-field`: a struct's views of its own field, the field grown, a view read: refused (392).
- `conf.struct-views-of-own-field-through-reference`: the same through `ref<Doc, exclusive>` (392).
- `conf.unwrap-of-reference-nested`: `Vec::len(Option::unwrap(&a))` is a type error (411).
- `conf.array-literal-typed-by-slice-argument`: `Vec<u8> b = Vec::from_slice([1, 2, 200])` (369).
- `conf.array-literal-borrowed-untyped`: `&[1, 2, 3]` for a `Vec<u8>` is `i32`; the message names both forms (369).
- `conf.map-err-of-variant-literal`: `Result::map_err(Ok(small), …)` and `(Err(p), …)` built (410).
- `conf.type-parameter-given-two-closures`: two or three closures for one type parameter.
- `conf.values-holding-two-closures`: a binding assigned another closure's holder, `if` branches, `match` arms.
- `conf.binding-holding-closure-written`: a binding whose closure is replaced later, in whole or in part.
- `conf.binding-holding-closure-leaves`: a binding only read whose value meets a `fn` type elsewhere.
- `conf.binding-holding-closure-given`: a binding given to a call or captured; one used only where declared.
- `conf.closure-result-closures-in-generic`: a generic function's closure result of two or three closures.
- `conf.closure-ending-in-return-as-branch`: a closure ending in `return`, as an `if` branch and a binding.
- `conf.iso-offset-seconds`: `+01:19:32` and `-001932` offsets; a second 60 is `OutOfRange` (426).
- `conf.pg-url-parameter-named`: `sslmode=require`, `sslmode=prefer`, `application_name=api` (428).
- `conf.pg-errors-named`: `TooManyParameters(n)`; `NoPassword` and `AuthFailed` read differently (429, 435).
- `conf.toml-value-in-the-way`: `port.tls` after `port = 8080`, an inline table extended, `[a.b]` (433).
- `conf.parse-error-invisible-chars`: a byte order mark, a zero-width and a no-break space by code (434).
- `conf.out-of-range-placed`: TOML integers and floats and JSON numbers out of range, placed (448).
- `conf.file-error-exec-seek`: a script without `#!` is `NotExecutable`, a pipe's position `NotSeekable` (402).
- `conf.arg-past-the-end-named`: `arg(0)` with no argument names the index and `arg_count()` (447).
- `conf.biguint-sub-below-zero-named`: `BigUint::sub` of a larger number names `BigUint::less` (451).
- `conf.arc-clone-drop-threads-once`: four threads, 100,000 clones and drops each, one destructor, weak upgrade (379).
- `conf.channel-close-forgotten-deadlock`: a worker in `Channel::recv` no one closes; the repair names `close` (386).
- `conf.reexport-function-beside-its-module`: a submodule and a re-export of one name is a duplicate (449).
- Changed: `conf.frozen-param-held-field` is `diag.aliasing-conflict` (static), was (dynamic) (392).

## Diagnostics whose text changed

- At the check: `diag.reference-identity` (the operands as written, 351); `diag.type-mismatch` and its hints (the
  operands, `Some`/`Ok`/`Err`, coded enums, `&[1: u8, …]`, `const str`, `CString`, a method call's function, an
  `&String` from a literal; 246, 248, 355, 359, 360, 362, 369, 371, 373, 405, 446); `diag.text-join` for `v + v` of
  views (354); the ordering of two references (352); `foreach` over a `HashMap` with one name (353) and over an array
  of resources by value (422); a guard used as its value (367); `+=` on `HashMap::entry` (364); `-` on `u8` in
  `main` (366); unbound names of other languages' threads and clocks (387) and of a mutex or handle method (368);
  a variant named `None` or `Ok` (420); a submodule path after `import` (450); `?` in a `unittest` (357);
  `diag.aliasing-conflict` naming the field held (392); `diag.duplicate-item` for a re-export (449).
- At the parse: `v[1:3]` (361), a guard or `?:` in a `match` arm (421), `0xFFu` (261).
- Warnings carry an excerpt and a caret (363).
- At run time: `diag.div-by-zero`, `diag.shift-amount-out-of-range`, `diag.arith-overflow` (the caret under the
  operator; values and repairs, 375, 398, 451), `diag.index-out-of-bounds` for `arg` (447), `diag.deadlock` on a
  channel (386); `Option::unwrap`'s faults have the caret under the call. The recorded runs of the existing cases
  and rows these texts change were recorded again.
- `cobc`: an unreadable source (403), a temporary directory that cannot be made (397).

## The `std` API

- New variants: `PgError::UrlParameter(String)`, `PgError::NoPassword`, `PgError::TooManyParameters(usize)`,
  `FileError::NotExecutable`, `FileError::NotSeekable` (D-0232 §5 reversed for them, D-0343 §2.7).
- New function: `Json::describe_error(ref<ParseError, shared> e, StringView text) : String`.
- New `requires` clause: `arg(i)` requires `i < arg_count()`, with a message; `BigUint::sub` requires
  `!BigUint::less(a, b)`, with a message (was `BigUint::compare(a, b) >= 0`, without one).
- Changed texts: `PgError::text(AuthFailed)` says the server refused the user name or the password.
- Changed behaviour: `DateTime::from_iso` (offsets with seconds), `Channel::new` (the ring grows),
  `Channel::recv_timeout_ms` (a wait, not a poll), `Toml::describe_error` (the value in the way; `OutOfRange` placed),
  `ParseError::describe` (invisible characters); `Arc::clone`, `get`, `drop` native in a decided program.

## What is left

D-0343 §3: the owner's two answers (369, `&[…]` is to be typed by the slice it is given as, in the next Update; 449,
a submodule and a function of one name stay a duplicate); 376 and 401 partly (the run-time checks threads need; 401's ratio 1.4, was 2.3); 385
unchanged; 448's own line; 438 right as it is; the lowering's copies of 100,000-deep types.

## Verification

The new cases and the changed recorded runs under GCC and Clang; `std`'s tests; ASan and ThreadSanitizer on the
channel and `Arc` cases; the C compared with Update 216's over the corpus and the tools for the closure rule and the
directives; the decided sweep; one gate-profile run before the push.
