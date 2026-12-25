# D-0355 — The findings of a hundred real programs

Status: decided by the implementer on the owner's word of 2026-12-15 ("a much bigger size (100), collect
everything first then determine the most effective way to fix them ... I leave all other decisions for you
including necessary changes to the language, spec etc."). Implemented by `CHG-0502`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0013, D-0107, D-0284, D-0290, D-0292, D-0297, D-0315, D-0337, D-0339, D-0352, D-0353
Affects: `spec/06`, `spec/10`, `spec/12`, `spec/14`, `spec/15`, `spec/17`, `spec/18`, `spec/19`, `spec/21`, `spec/22`,
`spec/registry/diagnostics.md`, `spec/conformance.md`

## Problem

The previous Update's two reports came from programs written against the language rather than against its
checker, and found faults that targeted hunting had not (`CHG-0497`). So a hundred programs of 200 to 2,300
lines were written the way a user would write them, from the book and `CARD.md` alone, in ten groups (parsers
and formats, interpreters and compilers, data structures, algorithms, threads, networking on the loopback,
text and files, simulations, numerics and cryptography, systems tools). Each program's output was checked
against an independent oracle (a Python reimplementation, a library such as `sqlite3`, `zlib`, `hashlib` or
`psql`, or published vectors), and each was built and run in eleven forms that must agree: GCC and Clang, the
full reference record, `--all-checks`, AddressSanitizer with UBSan, without the compiled `std`, Clang at `-O0`,
formatted by `cobfmt`, `--report-tracking`, Windows under Wine, and five schedule seeds for threaded programs.

They produced 78 findings: 76 filed by the programs' authors as they wrote (each with a reproduction and a
workaround marked in the program), and two from the comparison of forms. Each is listed below with what was
decided; `CHG-0502` says what changed.

## Decisions

### Soundness and the checker

1. **A closure without `move` that escapes in a container is refused** (083-1). A closure that captures a
   reference parameter and is kept in a struct, variant, `Box` or collection the function returns borrows the
   parameter's own binding, which ends with the function: `diag.reference-escapes-scope`, as for a closure
   returned directly (`spec/10`).
2. **`reinterpret_ptr`, `reclaim`, `release`, `deallocate` and `copy_raw` check their argument types** (099-1).
   `reinterpret_ptr<u8>(n)` with an integer `n` made an address in safe code, which only `rawptr_from_address`
   inside `unsafe` may do; and `rawptr + x` takes an `isize`, as `[Rawptr-Offset]` already said.
3. **A view of a temporary kept in a holder is warned of, not refused** (100-1). The holder faults at the run
   only if it holds a view (an empty `Vec<StringView>` of a temporary is a correct program, and a conformance
   case is one), so the fault is not certain and R0 (D-0339) does not refuse it; the new warning
   `diag.view-of-temporary` names the temporary and the repair (bind it first), under `--check` and `-o` alike.
4. **Moving a value while a thread it owns the handle of borrows its part is refused where certain** (041-1),
   naming the `spawn`; where the run decides, the fault's notes say a thread holds the reference.
5. **An overwrite of a local certainly holding an owning variant is refused** (011-2); element places and
   `*r = v` stay the run's, and the book, `--doc Rc` and `--doc Arc` say that `Rc` and `Arc` are not quiet
   (016-1). `Rc<T>` of a quiet `T` stays not quiet: a strong handle's end can end the value, which
   `Weak::upgrade` observes (`spec/05` already says so).
6. **False refusals removed** without new syntax: the position form of `foreach` keeps nothing (002-1); a
   parameter a callee's `from` clause leaves out is only probed there (075-1); a callee's body is read, for a
   non-generic function without `unsafe`, to see that a parameter it only compares cannot reach an
   out-parameter (006-1, inference chosen over a `from` clause on parameters); `return s;` ends a holder not
   used again as the tail `s` does (069-1); `auto f = h.before;` copies the `fn` value, as `[Fn-Value-Read]`
   says (027-1); a text literal is no reference argument (017-1).
7. **`--all-checks` released an unused `foreach` binding before reading its path** (M-01): the default build
   was right; the lowering's order is fixed.

### Types, names and messages

8. **`==` between two references warns whenever the referent type has `==`** (019-1): `diag.reference-identity`
   now covers `ref<String, shared>` and every other compared type, not only type parameters; the meaning
   (identity) is unchanged.
9. **A name of `std` yields to the same name exported by one of the program's own modules** (066-1, 019-2):
   `import std;` next to `import m::header;` no longer makes `Header` ambiguous, and a future `std` that adds a
   name cannot break a program. Two program modules exporting one name stay ambiguous; `--warn-shadow` notes
   each case (`spec/17` `[Resolve-Unqualified]`).
10. **Literal typing looks at the whole context** (055-1, 039-1, 058-1, 088-2, 088-1, 092-2): an array literal
    takes its type from any typed element or the expected slice type, not from the first element; literal
    branches of an `if`/`match` operand take the other operand's type; literal operands of `wrapping_*`,
    `saturating_*` and `checked_*` take the expected result type (D-0013); `(0: T)` names a type parameter;
    `Vec::from_slice(&["a", "b"])` where `Vec<String>` is expected makes `String`s (`spec/06`, `spec/12`).
11. **A reserved type word is a name after `::`** (080-1): `fn Sim::handle(…)`. A keyword or reserved word
    used as a variable after a user type gets the message it gets after `i32` (043-1, 093-1); the reserved
    words are listed in the book and `CARD.md`.
12. **A match arm may be `_ = e`** (004-1; `spec/22`).
13. **Resolution through a module path** for associated functions of an imported type (098-2) and in a
    destructuring (034-2); an ambiguous or unbound type name is reported at the name (051-1).
14. **Messages**: a capture moved out of a closure (091-2), `<` on slices naming `slice_less`/`slice_cmp`
    (033-1), the ChaCha20 counter limit (082-1), a failed `assert` showing both sides for text and plain enums
    (092-1, `spec/18`).
15. **Declined**: reading a `Box`'s fields without `Box::get` (024-1; the owner's ruling of 2026-11-14 on
    the second ease plan: nothing a reader cannot see on the line; the message gives the written form), `?` in a function that does not return a `Result`
    (054-1: `?` keeps one meaning), a one-shot closure form (091-2: arguments to `spawn` already do it), custom
    key equality for `HashMap` (089-2: no traits; a canonical key is the documented form) and quoted-printable
    (007-1: its line rules are the caller's). Each is documented where a user looks for it.

### The runtime and `std`

16. **A fault in a thread lent nothing is contained whatever its channels carry** (050-1).
17. **No leaks** in the two programs AddressSanitizer caught (M-02).
18. **`Rc` and `Arc` chains end in the loop** as `Box` chains do (011-1).
19. **`abs` clears a float's sign bit, a NaN's too; every NaN prints `nan` under `%f`** (036-1, 036-2).
20. **The PostgreSQL client cancels a statement that outlives the timeout on a TLS connection too** (060-1).
21. **A run-time conflict or move fault says which reference is live, where it was made and which calls led to
    the access** (021-2, 041-1).
22. **New in `std`**: `Condvar` (`wait_until` returns the guard once a condition holds, so no guard crosses a
    wait) and `RwLock<T>` with `ReadGuard`/`WriteGuard` (044-1); `read_exact_or_end` (052-1);
    `NetError::NotSupported` (055-2); `File::set_len` (098-1); `modified_unix_ns` and `set_modified_unix_ns`
    (091-1); base64url, unpadded base64 and base32 (007-1); `Rc`/`Arc` `ptr_eq`, `strong_count`, `weak_count`
    (011-4); `Vec::split_off`, `Vec::drain_range` (022-1); `slice_cmp`, `slice_less` (033-1);
    `HashMap::retain`, `HashSet::retain`, `is_subset`, `symmetric_difference` (089-2).
23. **Documentation**: `--doc --find stdin` (001-1), the float grammar of `parse` (008-1), the empty byte
    literal (067-1), `S { f, .. } = x;` (034-1).

### Programs that keep paths, and build time

24. **Threads and `fn` values are described statically** (042-1, 045-1, 045-2, 088-3, 078-1, 075-2): a
    literal `None` lent to `spawn` lends nothing; a range of a view parameter carries the view's facts; a `fn`
    parameter a thread may run is checked at each caller (a named function, the caller's own marked parameter,
    or a closure that writes nothing it captures; anything else stays the run's); parts of `slice_parts` taken
    at two places do not overlap; a call through a `fn` value checks each reference argument in its
    parameter's mode; plain captures are places inside the closure's body; `join(spawn(…))` holds its handle.
    The book's chapter 13 patterns are decided.
25a. **A `Vec` of guards is a holder the static pass follows** (046): a `Vec<guard<T>>` whose `T` keeps no
    reference holds, for each guard, the shared borrow of the mutex it locked, and a reference reached through
    one of its guards (`&*v[0]`, `&v[i].x`) borrows the `Vec` too (`spec/14` §6). Moving or growing a locked
    mutex, or clearing or moving the `Vec` while such a reference lives, is refused where certain; the bank
    simulation that locks accounts in order is decided. A `Vec::pop` of an element another thread holds became
    a certain fault and is refused (`conf.vec-pop-element-held-by-other-thread`).
25. **The compiled `std` stands for every program it can** (089-1, 052-2): `std`'s unittest blocks are no
    roots of the library, and the verdict walk asks for what a fallback body asks for.
26. **Decided programs emit one direct body per function, and its returns share their cleanup** (011-3, 021-1,
    075-2): no twin bodies, a raw form equal to the plain body is a forward, and the cleanup each early `return`
    repeated is written once per block, reached by `goto` (where that saves at least eight lines); the
    generated C of the measured programs is 1 to 37 % smaller and their build up to 30 % faster.
    The remaining size of 088-4 is `printf`'s expansion (D-0297) and one instance per integer type (D-0010):
    by design.
27. **`--explore` and `--schedule-seed` pass the turn at atomic operations by design** (048-1): a spin loop
    costs more under them than in a plain run; the cost of each turn was cut, and the help and book say so.
    A program that keeps its record pays for each access through a slice lent to a thread (042-1, run-time
    part); the static decisions above remove the record from the programs that met it, and the performance
    guide says what remains.
28. **Values that hold `fn` values, and values that are not quiet, need no object in a decided program**
    (095-1, 016-2): a type that holds `fn` values has its own drop, copy and move code, which calls the
    runtime only for a slot that holds a closure; a whole assignment of a local whose type is not quiet ends
    the old value and stores the new one; a struct taken apart binds its parts; a value built where it is
    borrowed (`f(&Term::Int(v))`) belongs to its statement. `Rc<T>` stays not quiet (decision 5). The event
    simulation is 2.6 times faster, the Prolog and Lisp interpreters a tenth to a third.
    The final run of the hundred programs found that this code indexed an array of such structs wrongly
    in the C it wrote (the codec table of program 007 did not compile); corrected, with a case.
29. **A fault raised while a block's values end is reported at the block's closing `}`** (011-1), not at its
    last statement.
30. **A call through a reference to a `fn` value compiles** (found on the way): `match (&f.a) { Act::Run(g) :
    g(x), … }` stopped the compiler; it is the call `(*g)(x)`.

### What the review of the fixes found

The fixes were attacked by an independent review before the gate (305 programs written to break them, in
eleven build forms), and its findings fixed in the same Update:

31. **A thread-run `fn` parameter the body writes is not one** (decision 24's parameter fact was by name: a
    body that assigned the parameter a closure of its own, or swapped it, and then spawned it was decided and
    raced). A parameter the body assigns, borrows exclusively, drops or writes inside a closure is an ordinary
    `fn` value, whose spawn the run judges.
32. **`rotate_left` and `rotate_right` with a literal first operand** are computed in the type the checker
    gave the literal (decision 10 typed it; the lowering still used `i32`).
33. **`rawptr_of(&x)` has the type `rawptr<τ>` the specification gives it.** Without a type argument it had
    none, and fitted an `i64` or a `bool` in safe code; this was so before the round.
34. **A guard moved into a `Vec` of guards moves** (decision 25a refused the `foreach` that moves guards from
    one `Vec` to another, saying the binding was destroyed).
35. **An outer binding last mentioned in `return { … };` or in a plain block that is a tail ends there**, as
    it does in a plain block statement (`spec/14` `[Ref-Binding-Last-Use]`): the checker already judged so, and
    `--all-checks` faulted where the other forms ran.
36. **An overwrite of a local certainly holding an owning variant is refused whether or not the payload is
    quiet** (decision 5 left `Val::Str(String)` to a certain fault at the run).
37. **`--warn-shadow` says where the program's own name is used**: written bare in the module that declares
    it; a nested module that imports `std` reaches `std`'s first, as `[Resolve-Unqualified]` orders it.
38. **Kept as it is: a borrowing closure does not run on a thread.** `spawn([w]() { … })` is refused
    (`diag.spawn-borrow-closure`); the same closure stored in a `fn` value first and spawned faults at the run
    on its first use of the spawner's exclusive reference (D-0213, D-0218), and the fault is reported at the
    `join` (D-0204). A thread that waits for it in a spin loop waits for ever; the book says to wait with
    `join`, a channel or a `Condvar`. Lending such references shared was tried and not adopted: it would make
    the indirect form legal where the direct form is refused.
39. **What a spawned `fn` value's closure captured stays lent until the join** (found while looking at 38):
    the runtime let the captures go at the spawn, so the spawner's write between the thread's end and the
    `join` went through, where `spec/19` §1 lends until the join and the direct forms are refused for it. It
    faults `diag.aliasing-conflict` now.
40. **The main thread goes back to its unlocked paths at its next entry after the last thread is joined**
    (a slowdown of the parallel sort measured during the round: the switch waited for an exclusive entry
    that decision 28 had removed).

### What the second review found

A second review, after decisions 31 to 40, ran every probe of the first again (none failed) and widened each
family. Its four findings, two of them older than this Update:

41. **A destructuring with `..` ends the parts it leaves in their declared order** (a regression of decision
    29's destructuring, found before it was pushed).
42. **A call through a shared reference to a `fn` value is checked wherever it is made.** A closure that
    writes what it captured, reached through `ref<ref<fn …, shared>, shared>` or any longer chain, was called
    without the check a call through one reference has; where the closure is a known local that writes, the
    call is refused (`diag.borrow-exceeds-source`), elsewhere the run checks it in every form of build.
43. **Every value made where it is borrowed is a temporary of its statement** (older than this Update): a
    struct, array or variant literal, an array repeat, a block's value, an operator's result, `e?`. A view
    of one, kept past the statement, was decided and dangled; it is refused where certain
    (`diag.reference-escapes-scope`, also for a function that returns a holder of views of its own
    temporary) and faults at the run otherwise (`diag.destroy-while-aliased`). A holder of views made by a
    call whose every source is a temporary is warned of (new `diag.view-of-temporary`). A literal of text
    is static data, and a reference a call gives reaches what it refers to, not the temporary.
44. **A copy of an exclusive reference read out of a place holds the place, however the copy is made**
    (older than this Update; `spec/08` `[Excl-Copy-Twice]`, widened): an assignment, an argument, a result,
    a part of a literal, a capture, a branch, a block's tail, an operand of `replace` or `swap`, and whole
    bindings whose type wraps one. Only a `let` out of a known slot was compared before, and at the run a
    copy reused the token kept in the place, so two copies never met. Refused where the static pass finds
    it on every path; elsewhere each copy is an exclusive reborrow of the reference kept in the place.
45. **A reference binding lets its old copy go before a whole reassignment whose right side does not read
    it** (`spec/14` `[Ref-Reassign-Releases]`, second form), in a loop too: `r = h[i];` at each round, and
    the reborrow `r = &mut *h[i];` there, which was refused. Decision 44 without this faulted a correct
    loop at the run; found by running the fix's own probes against Update 227.
46. **A guard local given exclusively to a call may come to hold any guard the call can make or move**
    (older than this Update; found by the probes written for decision 47): after
    `replace(&mut g, lock(&n))`, `swap(&mut g, &mut h)` or a function that stores a guard through a
    `ref<guard<T>, exclusive>`, the local held `n`'s guard and the checker did not know it, so `drop(n)`
    passed and the guard dangled in every form but `--all-checks`. The local now holds, each unsure, what it
    held and what the other arguments give; refused where the mutex certainly ends first, else the run's
    (`diag.destroy-while-aliased`).
47. **`replace(&mut g, v)` gives `g`'s old guard**, so its result holds what `g` held and what `v` holds,
    not a borrow of `g`: `guard<T> old = replace(&mut g, lock(&n)); Vec::push(&mut v, g);` was refused.

### What the third review found, and the programs written for the rest of `std`

The third review ran every earlier probe again (none failed), attacked decisions 43 to 47, and then wrote
sixty realistic programs with known outputs, which found most of what follows. The hundred programs had
named 636 of `std`'s 1,085 exported items; twenty-three more programs (101 to 113, 121 to 130) were written
so that every item is used by a program that checks its result, error variants by a real failing
operation. Decisions 48, 49, 51, 53, 54 and 55 close faults older than this Update.

48. **A value moved out of a binding whose type holds a reference keeps what it owns.** A record holding a
    view and an owned part (`struct Para { StringView text; Vec<u64> nums; }`), bound to a local and pushed
    into a `Vec`, had its owned part freed when the local's block ended: the binding's end, placed after its
    last use, found the moved object by the token it had been bound with. A binding's end now ends the
    object only while the binding is still its root (runtime only).
49. **A struct holding a reference and a `fn` value moves without ending the `fn` value twice** (a table of
    named handlers crashed in every form when its rows were moved): passing, returning, assigning and
    matching such a value end the temporary's record of its references, not the value.
50. **The parts of a destructuring, and bindings in general, end in the specification's order**
    (`spec/11` `[Let-Destructure]`, `spec/14` `[Block-Exit]`): the parts `..` passes over first, last field
    first, then the named parts, last written first. A part whose end runs code was put in that order only
    when its type was declared `resource`; a plain struct with a destructor ended early, in a destructuring
    and after an ordinary `let`, and the decided lowering disagreed with `--all-checks`. A program that
    relied on the earlier order of such values sees the specification's order now.
51. **`[Excl-Copy-Twice]` holds for every place and every form of copy**: a field of an element at an index
    the run computes (`h[i].r` twice), an `Option` wrapping the reference inside a `Vec`, the binder of a
    `foreach` over `&mut h`, a closure's result. Where the static pass cannot describe the copy the function
    keeps its record, and the copy of an aggregate wrapping an exclusive reference out of a place is a
    reborrow at the run as a bare reference's is. The run's rule (`spec/08`, after the rule): a newer copy
    out of a place retires the earlier copies the thread holds in a binding, field or element, with every
    path formed through them, and a use of a retired copy is `diag.aliasing-conflict`, with the line of the
    newer copy; a copy another thread holds, or one lent to a thread not yet joined, is not retired, and
    the newer copy faults where it is made. So there are never two exclusive paths that can both be used,
    and a correct program whose earlier copy is dead (carried by a `foreach` binder, a call's or a
    closure's result, a `match`) does not fault: the first form of this decision faulted at the second
    copy, and 79 of 445 generated correct programs stopped that had run on Update 227 (found before the
    push).
52. **A copy out of a place holds the place only while the copy lives** (a fault of decision 44's first
    form, found before the push): `ref r = h[i]; *r += 5; … Vec::len(&h)` and the same through a struct's
    field are accepted as before this Update, as are a copy got through a call (`get(&mut h, 0)`,
    `*Option::unwrap(HashMap::get_mut(&mut h, k))`) or a branch, bindings that die together, and a copy
    taken again in the next round of a loop.
53. **A view of a temporary lent to a thread** (`spawn(work, view_of(&make()))`) outlived the statement and
    the thread read freed memory: refused where the frame holds the handle and the view is surely of the
    temporary, else the function keeps its record and the run stops at the statement's end; a spawn joined
    in the same statement, and views of bindings, are accepted as before. A view of a temporary sent on a
    channel is the run's alike.
54. **A cursor re-pointed past what it read is not a borrow of itself**: `r.rest = &r.rest[n .. $];` in a
    method that returns a value was refused at the call. A shared range of a shared slice takes the slice's
    facts (`spec/14` §6), and so does the exclusive form, `w.rest = &mut w.rest[n .. $];`, stored back into
    the same exclusive slice place (a local, a field, an element, or through a reference parameter): the
    range is still an exclusive access of the old slice, so a copy or reborrow of the old slice used
    afterwards, and two cursors over one buffer, are refused.
55. **Slicing and indexing reach through a reference** as the checker types them: `&line[0 .. 2]` with
    `line` a `foreach` binder over a `Vec<StringView>` passed the checker and failed in the C compiler.
    A reference to a reference is refused with the form to write.
56. **A list of exclusive references to records that hold views does not make one record borrow another**
    (`Vec::push(&mut sinks, &mut a); Vec::push(&mut sinks, &mut b);` then, after the list's block, a read of
    `a` was refused "`b` borrows `a`"): references given into a container at their depth are what the
    container holds, not what its elements' views refer to, and a write through an element that holds only
    shared references writes nothing through them (`hs[0].items += 1`).
57. **`[Ref-Reassign-Releases]` holds per field**: a struct with two reference fields may have one
    re-pointed while the other lives, where no other field's type can refer to what the field refers to.
58. **A range of an element that starts at its container's address is the element's** under `--all-checks`
    (`&r[0 .. 2]` of the first array of a `Vec` of arrays faulted; the default lowering was right).
59. **The PostgreSQL client requires `AuthenticationOk` before it accepts anything of a session**
    (`spec/21` `[Pg-Connect]`): a server that sent `ReadyForQuery` first was taken for a login. A
    `ParameterStatus`, `BackendKeyData` or `ReadyForQuery` before it, and any authentication message after
    it, is `ProtocolViolation`.
60. **`Result::err`, `Result::unwrap_err`, `Result::expect_err`**: the error side of `ok`, `unwrap` and
    `expect`.
61. **`Json::parse` and `Toml::parse` count depth alike**: 512 nested containers are read and 513 refused,
    the document's own table being no level (TOML refused the 512th).
62. **Smaller ones**: a header the program gives an `HttpClient` replaces the default of the same name (two
    `User-Agent` lines went out); a revocation list answered with a status other than 200 is
    `HttpError::UnexpectedStatus(status)`, a new variant, not `BadMessage`; `connect_with_crls` says that it
    connects twice; a field moved out of a call's result of a struct with a field the module cannot see
    says so (`diag.move-out-of-field`), not that an unnamed field "is not exported".
63. **A destructor of a part counts as the whole's** for what a value's end may store (`spec/14`,
    frame-held aggregates): a struct whose field's destructor stores into a held binding was decided and
    read a dead value in the default build; such a function keeps its record and the run stops. Found by
    the fix of decision 56, before the push.
64. **Two negative cases became correct programs under decision 45** and were reworded to keep their
    purpose (`conf.implied-check-not-carried-into-loop`, `…-past-label`: `keep` is read before it is
    re-pointed); `conf.exclusive-ref-copied-through-call-dynamic` faults at the use of the retired copy.

### What the fourth review found

The fourth review ran the third's failures again (all right in every form), attacked the run-time rules of
decisions 48, 51 and 58 (sound; no leak, no object ended twice), and wrote sixty-three more realistic
programs. Decisions 65 to 68 correct this Update's own fixes; 69 to 75 close faults and refusals older
than it.

65. **A grown `Vec` of records that hold views releases them when it ends** (a fault of decision 48's fix):
    the basic loop that parses into records, `Bk b = Bk { .room = w, .who = Vec::new() }; Vec::push(&mut
    bs, b);`, printed its result and then stopped with `diag.destroy-while-aliased` once the `Vec` had
    grown: the grown buffer was freed as plain cells and the references kept in it were never released.
66. **`foreach (e in &mut h) { **e += 5; }` over a `Vec` of exclusive references is accepted**: a binding
    that refers to all of a holder reaches through the holder's loan (`spec/08`).
67. **A reference binding is not kept alive by a binding that cannot take a path of its** (`spec/14`
    `[Ref-Binding-Last-Use]`): its own declaration when the initializer names and assigns no binding (two
    `HashMap::get_mut` lookups in a row), a binding only read or measured in the statement
    (`*t += jobs[i].weight;`, `Vec::len(&jobs)`), a shared view or plain value declared out of what it
    refers to (`StringView nm = s.name;`, `k = (*r).key;`, `Box::get(&b).key`). An assignment through a
    binding uses the binding after its right side, so `*t += *jobs[i].target;` with `t` a copy of that
    slot stays a conflict.
68. **`[Ref-Reassign-Releases]` and a reborrow made through the old value**: `a = &mut *r; r = &mut y;`
    leaves `a` borrowing what `r` referred to; the default lowering decided a later read of that and
    `--all-checks` stopped. Refused now, as the direct form is. A field re-pointed to what it already
    refers to, in a struct with a second reference field of its type, no longer stops at the run.
69. **A `from` clause may name a parameter passed by value that may hold a reference** (`spec/10`
    `[Result-Source-Form]`): a function taking a struct that holds a view, and another view, could not be
    written, each way of writing it being refused for another reason.
70. **A call through a `fn` value whose result is not kept keeps nothing** of its one argument, in a body
    whose closures capture nothing and that has no `unsafe`.
71. **A cursor's take is not a borrow of the cursor**: `&r.rest[0 .. n]` followed by re-pointing
    `r.rest`, and scanner methods that return views of bytes the holder only reaches; the bytes cannot be
    ended or written while the views live.
72. **An element of a slice held in a field is a place** (older than this Update: decided, and wrong in
    the default build): with `slice<u8, shared> p = &w.rest[0 .. 2];` live, `w.rest[0] = 9;` is refused,
    in the method, nested, `Vec` element, compound and `swap` forms too; a write after the range's last
    use is accepted and decided.
73. **A binding declared as a borrow or range of a struct's place ends at its last use** though the struct
    is mentioned later (`w.rest = &mut w.rest[1 .. $];` after a dead range was refused by every compiler).
74. **A holder of views of a temporary lent to a thread is warned of** (`diag.view-of-temporary`) where
    the frame keeps the handle; see "Not done" for what the run does.
75. **A measured vector reads no element**: `Vec::len(&h)` between two copies out of `h[i].r` and
    `h[j].r` is no conflict, so two such copies with indices the run computes are the run's (decision 51)
    where they were refused at the measure.

### What the fifth review found

The fifth review ran the fourth's failures again (all right in every form), every earlier probe in the
forms the fourth had left out (1,852 programs; no form disagrees with another), wrote seventy longer
programs (85 to 246 lines) and made 107 two-way probes of decisions 65 to 75. With it the whole case suite
was run. Decision 76 closes a hole older than this Update; 83 corrects one of this Update's own fixes; the
rest accept what ordinary programs write.

76. **An exclusive slice used whole while a range of it lives is a conflict** (older than this Update:
    decided, and wrong in the default build): with `slice<u8, shared> p = &rest[0 .. 2];` live,
    `slice_swap(rest, 0, 3)`, `fill(rest)`, a copy of `rest`, `foreach (x in rest)`, `slice_parts(rest, 2)`
    and a `spawn` given a range were accepted, and the view saw the write; across a thread it was a data
    race. Refused where certain, the run's otherwise; a whole use that only measures (`slice_len(rest)`)
    and a whole use after the range's last use are accepted and decided.
77. **A reference ends on the path that leaves, and in each arm of a `match`** (`spec/14`
    `[Ref-Binding-Last-Use]`): a branch or an arm that leaves by `return`, `break` or `continue` ends the
    references it does not mention again, though they are mentioned after the `if` or `match` on the path
    that stays; the arms of a `match` end references as the branches of an `if` do. Removing a node from a
    tree (`*out = Some(n); return h;` after the last read through `m`), and an entry removed from a cache
    on an early return, were refused. The run ends the references at the same points.
78. **Two exclusive slice fields of one type are re-pointed as two reference fields are** (decision 68
    covered references and a single slice field).
79. **A closure bound in an inner block holds what it captures until that block ends**, no longer.
80. **The owner read in the statement that last mentions its exclusive slice is refused**
    (`printf("%v %v\n", slice_len(rest), b[1]);`): a reference ends after the statement of its last
    mention, the run stopped there under `--all-checks`, and the default lowering had decided it. The
    forms agree now.
81. **A `Vec` of shared references or views ends at its last mention**, as a quiet holder does. A `Vec`
    of exclusive references holds them to its block's end (see "Not done"); where the conflict is certain
    the refusal says so and names the cures, `drop(v);` or a block of its own.
82. **A range given to a call is not a borrow of the binding it was taken through**
    (`StringView::from_utf8(&b[at + 1 .. $])` with `b` a slice binding in an inner block, or a cursor's
    field): the view made from it refers to the bytes, which cannot be ended or written while it lives.
    A cursor method that returns a `StringView` of its take and then re-points the cursor is accepted.
83. **A view made again from another view's bytes is not tied to a slice binding of the block** (a fault
    of this Update's own changes: a template scanner Update 227 compiled was refused).
84. **A view copied out of a field through a reference refers to the text, not to the struct**
    (`r.name`, `Rc::get(&p).name`, `s.name` with `s = &mut v[0]`): it may outlive the struct. A borrow of
    an owned field through a reference still refers to the struct.
85. **A scanner's `Result<StringView, E>` does not hold the cursor whatever `E` is**: a user struct or
    enum gives its field and payload types to the `from` rule, so an error enum with a payload no longer
    makes the result a borrow of the cursor.
86. **A probe argument keeps nothing**: `HashMap::entry(&mut m, &k, Vec::new())` with a local `String`
    key and values that hold views was refused, and with a temporary key warned of
    (`diag.view-of-temporary`) wrongly; the key type of a `probe<K>` holder is bound from the holder's own
    type.
87. **A guard of a mutex parameter does not make a `from` function keep the mutex**; a closure that
    captures nothing, given to a function whose result holds no reference, keeps none of the other
    arguments (`Vec::binary_search_by(v, k, …)`); a call through a `fn` parameter keeps an argument only
    where another argument's parameter of its type can receive it or the result is kept and may hold a
    reference.
88. **`Option::is_some(&b.reqs[j].car)` in a loop no longer stops the compiler**: a borrow of a part of
    an element of a struct's `Vec`, reached through a reference parameter, was taken for no borrow of the
    element when a loop's body was split in two (`impl/back/stage1a.cb`).
89. **Protocol CIR reads back a compound literal**: the closing brace of `(struct cb_note){ … }` ended a
    block for the reader, so `cobc --from-cir` refused what `--emit-cir=proto` had written for a program
    that keeps notes.

### What the sixth review found

The sixth review ran the fifth's failures again (all right in every form), attacked the rules of decisions
76 to 87 with 128 two-way probes and wrote forty-one more programs. Nothing this Update had changed was
found wrong; every finding is older than it. Decisions 90 and 91 close holes; the rest accept what
ordinary programs write.

90. **A write or borrow of a part of a `Vec` element is an access to the element** (decided, and wrong
    in the default build): with `ref<[i32; 3], shared> r = &v[j];` live, `v[k][0] = 77;` was accepted,
    for arrays in elements, structs that hold arrays, and ranges of them. Refused where the rows are
    certainly one, the run's where the run computes them; distinct literal rows stay decided. A borrow
    at a computed index holds one element, not the whole `Vec`.
91. **A closure that captures an exclusive slice uses all of it** where it is made, if it is a `move`
    closure or writes the slice or passes it on whole: a live range of the slice conflicts (decision 76's
    rule for a capture).
92. **A reference ends on a path that leaves at any depth** (decision 77 completed): an `else if`, an
    `if` or `match` nested in a branch or in a loop's body, a tail `if` or `match`. `break` and
    `continue` end the references declared inside the loop only.
93. **An owner assigned from a view of itself** (`l = String::copy(first_word(&l));`, a field the same)
    is accepted in every form: the right side is a value of its own before the old one ends. The run
    stopped where the program kept paths, and `--all-checks` alone stopped where it did not.
94. **A plain value out of a parameter the `from` clause does not name keeps nothing**
    (`Option<i64> top = Vec::pop(st);`), and **a tail `match` on a local `Option` of plain data** that
    builds a result holding a reference refers to what its arms name, not to the local. The helper "pop a
    number, else an error naming the token" was refused however its clause was written.
95. **A closure given a shared reference to an element and returning a plain value stores nothing**
    (`Vec::retain`, `HashMap::retain`, by the closure parameter's type): a container of views is not
    taken to be given the block's locals the closure captures, in a `from` function either.
96. **A cursor's take may be returned or assigned outward**: it refers to the bytes, whose owner must
    outlive it; a text dropped while the take lives is `diag.destroy-while-aliased`.
97. **An exclusive reference copied out of a field through an exclusive reference parameter reborrows
    through that field alone** (`o = e.out;` leaves `e`'s other fields usable), and **a closure in a
    loop's body ends with the round**.

### What the seventh and eighth reviews found

The seventh review ran the sixth's failures again (all right in every form), attacked the rules of decisions
90 to 97 with 245 two-way probes and wrote forty more programs; the eighth did the same for the seventh's
fixes with 191 probes and forty programs more, and was the last. Two findings were this Update's own
relaxations letting a faulty program through (98, and the closure of 104 that decision 91 had left), one
was its own cost (103's literal); the rest are older than it. Decisions 98 to 104 close holes; the rest
accept what ordinary programs write.

98. **A borrow of a plain-data binder of a `match` by value refers to the binder**, a local of the arm,
    whatever was matched: a local `Option`, `*p`, `v[0]` or `s.opt` reached through a reference, a call's
    result. `match (o) { Some(x) : &x, None : dflt, }` returned from a function was decided and read a dead
    slot (decision 94 had made a plain binder give no facts). Only a match by reference ([Match-By-Ref])
    makes the binder stand for the place.
99. **A closure that stores its reference argument, or a view read from it, in a place it captures** is
    left to the run (`Vec::any`, `position`, `sort_by`, a user function given the closure): the capture
    then refers into the container, and clearing or growing the container faults in every form. A closure
    that copies plain data out stays decided (decision 95's rule holds for what it was written for).
100. **A range or borrow of a field of a parameter the `from` clause does not name is keeping it**
    (`&d.code[0 .. 2]`): refused as `diag.result-source-kept`.
101. **A closure that captures a place holding an exclusive slice or an exclusive reference** (directly, in
    a struct, an array or an `Option`) by `move`, or borrows it and writes through it (a sub-range
    included) or hands it on, uses that place whole where it is made and while it lives: a live range or
    reborrow of what it holds conflicts (decisions 76 and 91 completed).
102. **A reference to a local does not leave the local's block through a reborrow**: `keep = h1;` with
    `h1` a `&mut` of an inner `StringView` binding (or `Some(h1)`, a struct field, a push into a `Vec`),
    read after the block, was decided and read a dead slot; it is `diag.destroy-while-aliased` at the
    block's end. A reference reassigned (`keep = &mut h0;`) holds `h0` only to its own last use.
103. **A view copied out through a reference refers where the view refers**: `out = *h1;` with `h1` a
    reference to a view binding, and `e.a` read through a `foreach` binder, refer to the text, not to the
    binding or the container, at any depth of reference; a view of a literal refers to nothing that ends
    (it is known, not unknown: a table of records with literal names stays decided). A list of names
    gathered from records may be sorted while the records live.
104. **`*s` of a slice is a type error** (`diag.type-mismatch`: a slice refers to its elements already);
    the generator stopped on it.
105. **A path of a `from` function that gives a text literal** (`Err("stack empty")`, `"unknown"`) keeps
    nothing; decision 94's helpers were refused again as soon as one path gave a literal.
106. **An element, or a field of one, assigned a copy of a view of itself**
    (`v[i] = String::copy(first_word(&v[i]));`, `rs[i].name = …`) is accepted in every form, as decision 93
    for a binding.
107. **An exclusive range argument becomes active at the call** when the later arguments only read its
    source and their values hold no borrow of it (`scale(&mut v[0 .. n], v[i])`,
    `bump(&mut v[0 .. 2], widen<u64>(v[1]))`, `fill(&mut v[0 .. k], Vec::len(&v))`): accepted in every
    form, as `Vec::push(&mut v, v[0])` is (D-0242). A later argument that writes the source, or whose
    value is a reference, view or range of it, still conflicts: refused where certain, the run's where not.
108. **Records copied out of an exclusive `Vec` parameter into a `Vec` whose last element the loop also
    updates** (the group-by loop) are accepted: the copy refers to what the records' views refer to.
109. **[Swap-Places] holds for the elements of an exclusive slice** as for a `Vec`'s
    (`swap(&mut s[i], &mut s[j]);`).
110. **Arguments carved from one exclusive slice binding meet the call-site rule as from a `Vec`**:
    `zero(&mut s[0 .. 2], &mut s[1]);` was decided and wrote one element through two exclusive paths. A
    later argument that writes the source of an exclusive range argument (`f(&mut v[0 .. n], drain(&mut v))`)
    and a borrow of a slice's element beside a live range of the slice are the run's in every form, where
    they ran silently.

### What the gate's sweep found

The gate's sweep of every program of the repository showed four conformance programs decided under Update
227 and tracked now, which the comparison made before it (the showcase, the benchmarks, the test programs)
does not cover. Each is decided again, by a rule stated with its unsound neighbours, which stay refused.

111. **An access through a holder that surely holds a reborrow of another reference is made through that
    reference's own loan** (`*h1.r = *h1.r + 1;` after `Hold h1 = Hold { .r = r1 };`): `r1`, kept to the
    end of the statement it shares with `h1` by [80], is not in the way. `r1` used between two accesses
    through `h1`, two holders of `r1`, the referent read while held and a holder copied from a holder and
    used in turn stay refused.
112. **A write to a field names that field only** (`d.count = 3;` after the text `d.lines` views has
    grown): the target's use, placed after the right side by review 4, reads no view beside it. The right
    side's own reads are read as written (`d.count = len(d.lines[0]);` stays refused), as is a later read of
    a stale view, in the function or by its caller.
113. **The one reference field of a local holder that holds nothing is static data** (`l.text` of
    `Label l = Label { .text = "fixed" };`), as the holder is (D-0290). A holder given a view of a `String`
    on any path, directly, through a reference or by a call, holds it, and the rules for it stand.
114. **A `return`'s location store kept only for lines that read no location is dropped.** The gate's
    performance guide showed `Vec::push` in a loop two instructions a round dearer under Clang (e02, 14%).
    The loop's C was unchanged: locating a block's end at its `}` [29] had left the location stores of
    an inlined function's `return`s live past the loop, where a later store used to cover them. They
    were kept for the end of the value just moved away (`if (!mv2) { … }` after `mv2 = 1;`, which cannot
    run), for the notes' table leaving, and because one `if` whole on a line made the pass read the body
    straight-line. All three are read for what they are now; the locations of [29] stand as they are.

### Not done, by decision

- The natural form of the parallel sort (042) is decided and has no bookkeeping left, and is still 1.6 to 1.8
  times its workaround: it allocates a `Vec` of parts at each level of the recursion where the workaround
  sorts each part with `sort_by`. That is the program's algorithm; the performance guide says to split once.
- A `Vec` of guards that is cleared keeps its record through `Drain::take` (so before the round), and shared
  exits skip a body that declares one name twice: neither is a finding.
- The C of a program with many generic instances (the interval tree instantiated twice, the hash maps of
  the inverted index) is what monomorphisation (D-0010) gives: its lines are the instances' bodies, `std`'s
  instances and `#line` marks. The part that was bookkeeping is gone (decision 28 and the `__raw` twins of a
  decided program).
- `*s.r += 5;` straight after `s.r = h[i];` in a loop is refused as before this Update (a field store's
  facts are those of what the field referred to); read through a copy (`t = s.r; *t += 5;`).
- An overwrite of an enum local that only perhaps holds an owning variant (`e = bx(2); e = Val::Num(3);`,
  the first value from a call) stays the run's: decision 36 refuses the certain case only.
- A `Vec` of views of a statement's temporary moved into a thread whose handle the frame keeps
  (`handle<u64> hd = spawn(work, views_of(&make()));`) stops at the statement's end only if the thread
  still holds a view then; a thread that has already finished and dropped them read nothing freed, and
  the run goes on. No schedule reads freed memory; which schedules stop differs. Holding the thread's
  values counted until the join needs the element type of every `Vec` in the type table (a change to the
  header every program is built against, and to how such a `Vec` is destroyed), and refusing every holder
  that may hold such a view refuses correct programs. The compiler warns (decision 74).
- A `Vec` of exclusive references holds them to its block's end though it is not mentioned again (a work
  list gathered, used, and then the owner read): a `Vec` ends where its block does, as every owner, and
  its end is where the loans it keeps are given back; ending them at its last mention would be a rule the
  text does not show. `drop(v);` or a block around the list says it in the text, and the refusal names
  both where the conflict is certain; where it is not, the run stops with the same message.
- A struct with two view fields of two texts in an inner block is a holder of both for the whole of it
  (a holder's facts are of the value, not of each field), and a closure that holds a reference keeps it
  on a branch that leaves: both are refusals of correct programs no ordinary program was found to write.
- A holder that owns a `Vec` and an exclusive reference lives to its block's end: the conflict of a later
  read is refused where the holder is a local used directly, and is the run's where it was passed to a
  function. The rule is one; the place of the diagnosis differs.
- A guard binding moved into a `Vec` of guards makes its function keep paths (as `Vec::push(&mut v, g)` of
  a plain `lock(&m)` binding did): a cost, not a hole; the direct `Vec::push(&mut v, lock(&m))` is decided.
- With `h0` declared outside a block, `keep = h1;` inside it (`h1` a `&mut` of `h0`), a read of `h0` after
  `keep`'s last use is refused: the copy made in the block is taken to hold `h0` to the outer binding's
  block end. A refusal of a correct program no ordinary program was found to write.
