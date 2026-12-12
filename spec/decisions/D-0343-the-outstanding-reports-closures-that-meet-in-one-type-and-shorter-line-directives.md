# D-0343 — The outstanding reports, closures that meet in one type, and shorter `#line` directives

Status: decided by the implementer under the owner's instruction (2026-11-28) to resolve every outstanding bug report
in one Update, together with the two closure gaps of `impl/STATUS.md`, and under the owner's rule of D-0341 §1 (a
correct program is accepted, a certain fault refused, a doubt met by improving the compiler; no change to the
language or its syntax without the owner). §3 records two questions put to the owner and the answers. Implemented
by `CHG-0489`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0081, D-0232 §5, D-0290, D-0301, D-0315, D-0338 §2.5, D-0339 §2.5, D-0340, D-0341, D-0342
Revisits: D-0232 §5 (a new `PgError` variant), D-0341 §3 (369, 392, 411, 416, 419), CHG-0486 and CHG-0488 "What is
left" (the two closure gaps)
Affects: `spec/19`, `spec/21`, `spec/registry/diagnostics.md`, `spec/conformance.md`

## 1. Problem

Sixty-four reports were outstanding: 55 open (351 to 451, found on Update 209) and 9 partly fixed (114, 246, 248,
261, 392, 410, 411, 415, 438). Most are messages that did not say what to write instead, `std` errors that did not
name their cause, tools, and performance; a few are faults: report 392 read freed memory in the default build, and
reports 410 and 411 were accepted by `--check` and stopped `cobc`. Two known gaps were correct programs refused by
the C compiler: closures that meet in one type. The C `cobc` writes was half `#line` directives.

## 2. Decision

1. **A struct that holds views of its own field (392).** `d.lines = StringView::lines(&d.text)` makes `d` a holder
   of views of the whole of `d.text`, so a write to `d.text` while a view may still be read is refused at the check
   (`diag.aliasing-conflict`, the message naming the field: `d` still borrows `d.text`). The same holds through a
   `ref<Doc, exclusive>` parameter, where `*d` holds the views in that frame; there the default build read freed
   memory in the callee too. A callee that only stores such views into its argument's own parts makes its caller's
   body the run's: the run faults instead of reading freed memory (sound, not static). A program that guards the
   later element read by a length test is refused, as D-0341 §2.2 already refuses it for other holders: the guard
   does not show that the holder is empty. Under the same rule `conf.frozen-param-held-field` (a holder of a whole
   field, `&mut a.balance`, whose element is read later) faults on every path and is now refused at the check, where
   it faulted at run time; it is the one program of the decided sweep whose verdict moves.
2. **Correct programs accepted, the lowering agreeing with the check.** A `match` on an enum that owns nothing and
   holds no reference ends the references only its scrutinee names, as an integer scrutinee does (D-0338 §2.5), and
   a block's tail `if` or `match` does too; the default build and `--all-checks` agree (114). A binder through a
   `Box` pattern ends at its last use in the arm (416, D-0301). After a real conflict the recovering walks end
   references as the first walk does, so correct code after it gets no second error (419). A copy of an enum whose
   references are all shared views is a shared view (415). `Result::map_err` of `Ok(v)` or `Err(e)` written in
   place is lowered at the types the closure's parameter and the expected result give, in the lowering and the
   typer alike (410). `Vec::len(Option::unwrap(&a))` is the type error the call alone gets, before the call's type
   parameters are fixed (411). A capture-free closure's reference parameters that its body never assigns, borrows
   as a binding or captures are unstored, as a function's are: `get(&p.b)` in a sort closure makes no object and no
   frame per call (444).
3. **Closures that meet in one type.** The check gives every closure the type `fn(P…) : R`; the lowering keeps a
   closure as a value of its own type until a `fn` type is expected, which spares a direct call its indirection. Two
   types that differ only in closures (two closures of one signature, or a closure and the `fn` type of its
   signature) are now one type to the lowering too: where such a pair meets, as two arguments for one type
   parameter, two fields, two elements, a payload against its expected type, the branches of an `if` or the arms of
   a `match`, the lowering and the typer take the check's `fn` type and box each closure as that. A closure with no
   result type written whose value names a closure gives the `fn` type, in a generic function as outside one. A
   binding keeps a closure's own type only where it is only read and its holder is not passed on: a binding that is
   assigned in whole or in part, lent exclusively, returned, declared at a written type, given to a call or captured,
   or that meets such a binding in one statement, holds the `fn` value from the start. This is a look-ahead over the
   function's syntax, not a rule that closures never keep their own type, which would cost `id(dbl)` its direct
   call. Both known gaps compile (`pick(true, dbl, inc)`; a closure in a generic function whose value is one of two
   closures), and so do `auto p = Pair { .a = dbl, .b = dbl }; p.a = inc;`, `take(p)` and `with_a(p, inc)`. A
   program with no such meeting compiles to the same C. Mechanism: `state::closure_clash`, `state::fn_form`, the
   typer's seeds (`call_fn_seeds`, `struct_fn_seeds`, `variant_fn_seeds`, `array_fn_elem`), `type_closure_result`,
   `gen::assigned_fn_hint`, `gen::branches_fn_form`, `uses::fn_formed_names`.
4. **A closure that ends in `return` was miscompiled.** A closure with no result type written whose body ends in a
   `return` (`[](i64 x) { return x + 1; }`), typed by the typer before it was lowered, was given unit as its result
   when the lowering asked again: the typer's memo held the body's `return`s, which record nothing there. Its C
   function was `void`, and under GCC the program printed a wrong number; Update 216 and earlier did this silently.
   The answer is now kept with the body (`conf.closure-ending-in-return-as-branch`).
5. **Messages name the program's operands and a form that is accepted** (246, 248, 261, 351–355, 357, 359–364,
   366–368, 371, 373, 387, 405, 420–422, 446, 450). One printer gives an expression as CobaltC writes it
   (`expr_text`, `simple_text`: the program's own operands, typed literals as `5: u64`, bytes as `b'a'`), so a
   message says `&v[0] == x` and its repair `v[0] == *x`, where it named placeholders (`*a`, `x`) before. Hint tables
   (`impl/front/hints.cb`) answer the forms of other languages: a method call (`m.lock()`, `h.join()`,
   `r.map_err(f)`, `s.bytes()`) names the function and its arguments; Python's `v[1:3]`, C's `0xFFu`, `?:` and a
   guard in a `match` arm, `return -1` from a `u8` `main`, `const String`, `Mutex`, `RwLock`, `thread::spawn` and
   `Instant::now` each name what CobaltC writes; a plain value where an `Option` or `Result` is expected gets
   `Some(…)`, `Ok(…)` or `Err(…)`; a variant of the program's own named `None` or `Ok` says that it hides `std`'s.
   Every repair was tried and is accepted. Warnings are shown as errors are, with their source line and a caret, and
   `--explain` adds their registry entry (363). The ordering of two references in a `<T: ordered>` body is refused
   at the body rather than at each instantiation (352), so a generic body never instantiated that does it is now
   refused. No program's acceptance changes otherwise.
6. **Run-time faults are placed and fitted** (375, 386, 398, 447, 451). The caret stands under the operator that
   faulted (`/`, `%`, a shift, unary `-`) and, when the message names a `std` call, under the call. An atomic's fault
   names its values (`` `Atomic::fetch_sub` of 3 from 1: 1 - 3 is outside `u32` ``) and is told to use
   `Atomic::fetch_update` with `checked_sub`; an unsigned difference below 0 is told to test first or use
   `checked_sub` or `saturating_sub`, not to widen. A deadlock in which a thread waits in `Channel::recv` or `send`
   says it waits on a channel, and its repair names `Channel::close`. `arg(i)` past the end and `BigUint::sub` of a
   larger number are requirements with messages (`requires`), so they name `arg_count()` and `BigUint::less`.
7. **`std` names what it refuses; D-0232 §5 is reversed.** `PgError` gains `UrlParameter(String)` (a query key or
   `sslmode` the client does not take, named as written, 428), `NoPassword` (the server asks for a password the URL
   lacks, found before anything is sent, 435) and `TooManyParameters(usize)` (more than the protocol's 65,535, 429),
   and `FileError` gains `NotExecutable` (ENOEXEC) and `NotSeekable` (ESPIPE) (402). D-0232 §5 kept
   `ResultTooLarge` for 429's case because a new variant breaks every exhaustive `match`; three reports need one, and
   nothing depends on the old set, so the variants stay: an exhaustive `match` on either enum without `_` needs the
   new arms, as after Update 203's `FileError` additions. `DateTime::from_iso` reads offsets with seconds
   (`+01:19:32`, `-001932`), which PostgreSQL writes for a local mean time (426). TOML names the value in the way
   of a key (433); `ParseError::describe` shows an invisible character by its code and name (434).
   `Json::describe_error(e, text)` is new: the error `Json::parse` gave, with its line and column, as
   `Toml::describe_error` gives TOML's; both place an `OutOfRange` number (448).
8. **A channel grows; `recv_timeout_ms` waits** (377, 378). `Channel::new(cap)` makes no storage up front: the ring
   grows as values are queued, to `cap` at most, in `std`'s body and in the native send. `recv_timeout_ms` waits on
   the channel's count with a deadline and is woken by the send or close that changes it, as `recv` is, where it
   polled every millisecond; a thread in that wait is never one `[Deadlock]` counts as stuck.
9. **`Arc` in a decided program (379).** `Arc::clone`, `Arc::get` and `Arc::drop` have native bodies there. Every
   property of `std`'s bodies is kept: the strong count still changes by a sequentially consistent
   compare-and-swap, its overflow is the same fault, `get` reads the payload after its `Some` test, and the last
   handle's drop runs `std`'s own checked code (`Arc::end_last`) on the thread that took the count to 0. What goes
   is the run-time check of `std`'s own unsafe code ([Reclaim] of the box, the borrow, the frame), which a decided
   program does not make (as for native `Box::get`). A struct with a destructor and no owning field ends, outside an
   unwind, without entering the runtime.
10. **An unused arm binder ends as an unused `let` does (401).** In a decided program a `match` arm's binder that
    nothing mentions (`while (Some(line) = read_line()) { n += 1; }`) takes the objectless form an unused `let`
    binding has had since D-0315, under the same conditions; it made a runtime object per line, which in a spawned
    thread took the locked paths.
11. **Entry-tested bodies in a program that names `spawn` (376).** A function whose slices are tested at entry
    becomes, in such a program, an always-inline helper called with constant flags 0 where every entry test found
    no object, so its element checks fold away as they do in a program without threads. A program that never names
    `spawn` keeps its C.
12. **`#line` directives name their file only where it changes.** C keeps the presumed file name across a `#line N`
    without one, so a directive is `#line N "FILE"` at a definition's first directive (a definition may go to an
    `--lto` part of its own) and where the file changes, and `#line N` elsewhere. The C compiler, a debugger and a
    sanitizer see the same lines: with each short directive given its file back, the C is byte for byte Update
    216's. `--report-tracking` reads `#line N` with the presumed file, as a C compiler does.
13. **The tools.** `cobfmt` spaces the colon of an arm whose pattern is one name (`None : 0`, `_ : 3`; 365).
    `cobmodel` reads a typed guard declaration and prints a refused token as the source writes it (372); a guard no
    binding holds (`*lock(&m)`, 388) and a call of a function the model does not run (389) are outside the fragment
    (status 2), and `compare` lists such programs as unmodelled; a text literal is said to be outside the fragment
    (438). `cobc --run` with a missing or read-only `TMPDIR` says so and what to set (status 2, 397), reports an
    unreadable source in one style under `--run`, `-o` and `--check` (403), and exits with 128 and the signal's
    number for a program a signal ended, as a shell does (404).

## 3. What is left

- **Two questions put to the owner, and the answers** (2026-11-28; language rules, not changed in this Update):
  - 369: `Vec<u8> b = Vec::from_slice([1, 2, 3])` is accepted (`[Coerce-Slice-Literal]` as written), and
    `&[1, 2, 3]` given where a `slice<u8>` is expected stays `i32`, its message naming `&[1: u8, 2, 3]` and
    `[1, 2, 3]`. Should a borrowed array literal be typed by the slice it is given as, as the unborrowed one is?
    The owner: yes. The rule and its implementation are the next Update's.
  - 449: a module's functions, types and submodules share one set of names (`spec/17` `[Item-Duplicate]`), so
    `export module check …;` beside `export import lib::check;` is a duplicate; the message and the book now say
    so and give two repairs. Should a submodule and a function of one name be allowed, in two namespaces? The
    owner: no, one set of names stays.
- 376, partly: the report's loop costs the same with an unexecuted `spawn` as without (1,145M instructions under
  GCC both ways, was 1,845M). An exclusive slice indexed in a spawning program (the report's merge sort, 3,289M
  against 2,199M) keeps a per-element check, and a function holding a join handle registers its notes on every
  call: both are run-time checks threads need, and they are not changed.
- 385, unchanged: the binder of `while (Some(job) = Channel::recv(jobs))` holds a `fn` value, and a `let` of a `fn`
  type takes a runtime object too, so §2.10 does not reach it. Its jobs cost 4,247M instructions per 100,000 with
  one worker (4,119M before).
- 401, partly: the spawned thread against the main thread is 1.4 (2,263M against 1,587M instructions, GCC), was
  2.3. Left: the per-line `outside_enter` around the read, the notes, and the general allocator once a thread has
  started.
- 448, the report's own line: its JSON line calls `ParseError::describe`, which is not given the number and cannot
  place it; its documentation names `Json::describe_error`, which does.
- 438, right as it is: `cobmodel` does not model text (`impl/model/README.md`), and now says so in plain words.
- 392: a callee that only stores views of its argument's own field is the run's, not the check's (§2.1).
- 410: `unwrap_or(Ok(5), 7)` stays `diag.type-annotation-needed`, since nothing fixes its error type: right.
- 416: a `let` reference whose last use is inside a nested plain block `{ … }` still ends only after the block (not
  in the report).
- 426 and 435 are verified against `from_iso` and a mock server; no PostgreSQL server is used here.
- The lowering's copies of 100,000-deep types (D-0341 §3).

## 4. What was measured

Instruction counts (`perf stat -e instructions:u`) while the work was done: the machine was shared, and a load does
not disturb an instruction count as it disturbs a time. Three reports' own programs were timed afterwards on a quiet
machine, three runs each, Update 216 against this Update (GCC): 377's round trip with one side polling 1,309 to 1,524
µs before, 18 to 33 µs after (Python's queue 114 µs); 379's clone and drop 291 to 296 ns on one thread and 1,073 to
1,097 ns on four before, 48 to 57 ns and 74 to 77 ns after; 444's closure `get(&p.b)` 839 to 847 ms before, 46 to 50
ms after, where the named function takes 46 to 52 ms. 444's program 6.45 G before, 0.89 G after. 379's million clones
and drops without a thread 1,906M before, 235M after (GCC; 241M under Clang), and with the four threads 21,230M
before, 1,247M after. 401's 3 million lines 4,872M on the main thread and 11,311M in a spawned one before, 1,587M and
2,263M after. 376 as in §3. 378 is memory: `Channel::new(100000000)` takes 1.5 MB, was 783 MB. `cobc`'s C for its own
source is 103.5 MB, was 181.2 MB (93.5 MB of it directives); the C compilers' instructions over it fall 0.4% (GCC) and
0.6% (Clang). The closure rule and the short directives were each compared with Update 216's C over the corpus and the
tools: the closure rule changed no program's C but its seven new cases' (3,282 runs), and the directives, each given
its file back, none (3,274 runs). Other programs' C differs where they reach a `std` body this Update changed.
