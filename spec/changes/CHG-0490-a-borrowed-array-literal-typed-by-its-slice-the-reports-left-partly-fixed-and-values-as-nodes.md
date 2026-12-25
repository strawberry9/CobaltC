# CHG-0490 — A borrowed array literal typed by its slice, the reports left partly fixed, and values as nodes

Status: implemented (2026-11-29); Update 218
Affects: `spec/12` 1.36.0, `spec/21` 4.94.0, `spec/conformance.md` 3.333.0 (25 rows, one removed, four changed);
`impl/front` (`typecheck.cb`, `each.cb`, `prelude.cb` generated), `impl/back` (`gen.cb`, `state.cb`, `header.cb`,
`native_io.cb`, `native_misc.cb`, `native_text.cb`, `flights.cb`, `fresh3.cb`, `literals.cb`, `points.cb`,
`vec3.cb`), `impl/cir` (`typer_place.cb`, `pprog_stack.cb`, `values.cb` new, `pfold.cb` new), `impl/cobc`
(`driver.cb`, `main.cb`), `impl/cbrt` (`rt_init.c`, `fileio.c`, `io.h`, `cbrt.h`), `impl/std` (`text.cb`,
`encoding/json.cb`, `encoding/toml.cb`); `showcase/tier5/convert.cb`, `stats.cb`; `CARD.md`; `README.md`; `book/`;
`htmlguide/`; `impl/STATUS.md`; D-0344.

## Why

D-0344 §1: D-0343 §3 left the owner's ruling on report 369 to be made a rule and five reports partly fixed or
unchanged (376, 385, 401, 416's nested block, 448's own line); D-0342 §4 left values as text; and two costs were
found while the guide's performance advice was checked.

## What changes

| Item | Was | Now |
|---|---|---|
| 369 | `&[1, 2, 3]` given where a `slice<u8, shared>` is expected was `i32`, refused with a message naming `&[1: u8, 2, 3]` and `[1, 2, 3]` | typed by the slice, as `[1, 2, 3]` is; a temporary borrowed for the call; an element that does not fit is `diag.literal-out-of-range` |
| 448 | `Json::parse`'s number beyond `f64` was `OutOfRange`, which `ParseError::describe` could not place; `Json::describe_error` read the document again | `OutOfRangeAt(byte)` from `Json::parse` and `Toml::parse`, placed by `ParseError::describe`; `Json::describe_error` removed |
| 416's kin | a `let` reference last used inside a nested plain block ended after the block | ends at its last use in the block, in the checker and the run alike |
| 385 | `Channel::send`/`recv` of a `fn` element ran `std`'s generic bodies; the binder of `while (Some(job) = Channel::recv(jobs))` was a runtime object | native in a decided program, a fault note for the job while `send` holds it; a `fn` binder its arm only calls is a note, not an object |
| 376 | a program that spawns kept a check on each element of raw cells; a frame's note table was registered on entry by every call | no element check where nothing in the program puts an object over raw cells; the table registered before its first entry is written |
| 401 | `Result::unwrap` registered a table on every call while threads run; every `read_line` in a thread entered and left the `outside` bracket | the `Ok` path of `unwrap`/`expect` native in a decided program; a buffered line taken without the bracket |
| splitter loop, paths kept | the hidden cursor, which holds a view, passed by value three times a part | the cursor's numbers and its view passed apart: no by-value protocol in the loop |
| checked `+ - *` on a slice element | the element kept in a register for the fault's values | the fault reads the element again; the load folds into the operation |
| values | every C expression a text | a node beside its text (kind, flags, operands); the C unchanged with the fold off |
| single-use temporaries | a declaration for every intermediate result | folded into their one reader where nothing between can change what they read or reorder a fault or an effect (three tiers) |
| documents | measured times, counts and sizes in the guide, the book and `README.md` | advice and its reasons; figures only in the records made for them |
| `cobc --help` | sizes for `-s` and `--lto` | what each does |

## The specification

- `spec/12` `rule.type.coerce-slice`: `[Coerce-Slice-Literal-Borrowed]` (D-0344 §2.1).
- `spec/21`: `ParseError::OutOfRangeAt(usize)`; `[Json-Error]` and `[Toml-Error]` give it for a number beyond its
  type and a nesting too deep, and define what `ParseError::describe` says of it; `Json::describe_error` is gone;
  the trusted table's line numbers.
- No diagnostic is added or renamed. `diag.type-mismatch` loses the hint of Update 217 for `&[1, 2, 3]` (the
  program is accepted).

## The conformance rows

`spec/conformance.md` 3.333.0:

- `conf.array-literal-borrowed-typed-by-slice`: a parameter, a method's argument, a generic call whose declared
  result fixes the type, a nested call, `&[x; N]`; `&[1: u8, 2, 3]` kept (369).
- `conf.array-literal-borrowed-element-does-not-fit`: `&[1, 300]` for a `Vec<u8>` (369).
- `conf.array-literal-borrowed-in-generic-body`, `conf.array-literal-borrowed-generic-element`,
  `conf.array-literal-borrowed-generic-element-does-not-fit`: inside a generic function the literal is typed by the
  slice in each instantiation, whether its element type names a type parameter or not (`u8` in `twice<u8>`, `i64`
  in `twice<i64>`); an element that does not fit one instantiation is refused at the check for it. The checker
  records the type per instantiation (`settled_inst`, by `body_key`) for the lowering and the typer.
- Removed: `conf.array-literal-borrowed-untyped` (its program is now accepted).
- `conf.ref-ends-in-nested-block`, `conf.ref-used-in-nested-block-after-write` (416's kin).
- `conf.document-number-out-of-range-placed`: JSON and TOML numbers and nesting, placed by `ParseError::describe`;
  a number read alone stays `OutOfRange` (448).
- `conf.channel-closure-jobs-run`, `conf.channel-closure-job-dropped-unrun`,
  `conf.channel-closure-jobs-left-in-channel`, `conf.channel-closure-job-worker-faults`,
  `conf.channel-closure-job-sent-to-closed`, `conf.channel-closure-jobs-other-receives`: each job's captured value
  ended exactly once on every path (385).
- `conf.notes-registered-at-first-entry`, `conf.fault-between-spawn-and-join`: what a contained fault ends when a
  frame's notes are registered at its first entry (376, 401).
- `conf.slice-lent-thread-fault-quiet`: the bounds check stays where the element check goes (376).
- `conf.read-line-beside-thread-fault`: a reader thread takes every buffered line once and in order (401).
- `conf.foreach-parts-kept-paths`, `conf.foreach-parts-kept-paths-local-text-write-dynamic`,
  `conf.foreach-parts-kept-paths-write-dynamic`: a splitter loop where paths are kept gives the parts the `Vec`
  form gives, still borrows the text, and a write the static pass does not follow faults.
- `conf.arith-fault-slice-operand-add`, `-sub`, `-mul`, `conf.arith-fault-array-ref-operand`: the fault names the
  element read again.
- Changed: `conf.array-literal-typed-by-slice-argument` (the borrowed form beside it), `conf.json-errors`,
  `conf.out-of-range-placed`, `conf.toml-deep-keys-many-members` (`OutOfRangeAt`).

## The `std` API

- New variant: `ParseError::OutOfRangeAt(usize)`. An exhaustive `match` on `ParseError` without `_` needs the arm.
- Removed: `Json::describe_error` (`ParseError::describe` does its work).
- Changed behaviour: `Json::parse` and `Toml::parse` give `OutOfRangeAt` where they gave `OutOfRange` for a number
  beyond its type and (JSON, and TOML's arrays and inline tables) for nesting too deep; `ParseError::describe`
  places it.
- Internal: `std::Parts` is `{ v, sep, kind, n: PartsPos }`; `Parts::next` is replaced by `Parts::step`.

## The compiler's switches

`COBALTC_FOLD=off` writes the C without the fold. `COBALTC_PROTO=vcheck` compares each value's node with its text;
`COBALTC_PROTO=stats` adds the counts of values and folds. The fold's tiers are stages 11 to 13 of
`COBALTC_BOOTSTRAP_UPTO`.

## What is left

D-0344 §3.

## Verification

The new cases and the changed recorded runs under GCC and Clang; chapters 06, 12, 14, 18, 19 and 21, the rows, the
recorded programs and the tool cases on the merged build; ASan and ThreadSanitizer on the channel, thread, note and
`read_line` cases; the Windows runtime built; the typer's and the verdict walk's checks silent on the new cases;
stage 1 of the values compared byte for byte with the build without them over the corpus and the tools, levels 0
and 10; the final fold compared the same way with the fold the suites ran on; the decided sweep and the bench and
perf-guide instruction counts against the last gate's; the guide's performance advice counted again; one
gate-profile run before the push. The sanitizer runs and the typer's and the walk's checks were made on each
stream's own build, before the merge.
