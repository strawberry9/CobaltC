# CHG-0502 — The findings of a hundred real programs (D-0355)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.121801); Update 228
Implements: D-0355
Affects: `spec/06` 1.26.0, `spec/08` 1.10.0, `spec/10` 1.12.0, `spec/11` 1.7.0, `spec/12` 1.40.0, `spec/14` 1.57.0, `spec/15` 1.25.0, `spec/16` 1.42.0, `spec/17` 2.24.0,
`spec/18` 1.16.0, `spec/19` 1.29.0, `spec/20` 1.25.0, `spec/21` 4.100.0, `spec/22` 2.70.0,
`spec/registry/diagnostics.md` 1.82.0, `spec/conformance.md` 3.342.0; the checker, the lowering, the runtime,
`std`, `cobfmt`, the book, the guide and `CARD.md`

## What changed

The numbers in brackets are D-0355's decisions.

### The checker (`impl/front`)

1. **Refused now** [1, 2, 4, 5]: a closure without `move` that reaches the function's result inside a struct,
   variant, `Box` or collection (`diag.reference-escapes-scope`); a pointer intrinsic given an integer where a
   `rawptr` or `usize` belongs, and `rawptr + x` with `x` not an `isize` (`diag.type-mismatch`); a move of a
   local whose field holds the handle of a thread lent another of its fields (`diag.move-while-aliased`,
   naming the `spawn`); an overwrite of a local that certainly holds an owning variant of a non-quiet enum.
2. **Warned of now** [3, 8]: a holder of views of a temporary (`diag.view-of-temporary`, new); `==` between
   two references to any type `==` compares (`diag.reference-identity`).
3. **Accepted now** [6, 9–13]: the position form of `foreach` as a probe; an argument a callee only reads,
   from its `from` clause or its body; `return s;` after a holder's last use; `auto f = h.before;`; a text
   literal as an argument; a `std` name beside the same name of the program's own module; array literals typed
   by any element or by the expected slice; literal branches and literal operands of the `wrapping_*`,
   `saturating_*` and `checked_*` forms typed by their context; `(0: T)`; `Vec::from_slice(&["a", "b"])` as a
   `Vec<String>`; `fn T::handle`; a match arm `_ = e`; `Type::f` and `m::S { … } = e;` through an import.
4. **Messages** [11, 13, 14]: a reserved word after a user type, an unbound type name located at the name,
   a capture moved out of a closure, `<` on slices, a failed `assert` showing text and plain enums.
5. **Thread and `fn`-value facts** [24, 25a]: the static pass describes a literal `None` lent to `spawn`,
   ranges of a view parameter, a `fn` parameter a thread runs, parts of `slice_parts` taken at two places,
   calls through `fn` values, plain captures, `join(spawn(…))` and a `Vec` of guards. Programs 006, 017, 042,
   046 and 075 of the round, which kept their record, are decided.

### The lowering (`impl/back`, `impl/cir`)

6. `--all-checks` reads a `foreach` binding's path before the statement's ends release it [7].
7. A decided program has one direct body per function, a raw form equal to the plain body is a forward, and
   the cleanup its returns repeated is shared per block (`share_exits_nodes`) [26]. The compiled `std` stands
   for the programs its unittest roots and fallback bodies had excluded [25].
8. In a decided program a value whose type holds `fn` values and no resource is bound without an object, as a
   parameter and as a call's result.

### The runtime (`impl/cbrt`) and `std`

9. A fault in a thread lent nothing is contained whatever its channels carry [16]; the two leaks are closed
   [17]; the last `Rc` or `Arc` of a chain ends its value in `deep_drop`'s loop [18]; a float's `abs` masks the
   sign bit and `%f` prints every NaN as `nan` [19]; the PostgreSQL client's timeout cancels on TLS, and a TLS
   read keeps a partial record across a timeout [20]; `diag.aliasing-conflict` and `diag.move-while-aliased`
   raised at the run carry notes (the live reference, where it was made, the calls that reached the access, a
   thread it was lent to) [21]; reading or copying a `fn` item takes no lock, and a schedule's turn at an
   atomic operation costs less [27].
10. New in `std` [22]: `Condvar`, `RwLock`, `ReadGuard`, `WriteGuard`; `read_exact_or_end`;
    `NetError::NotSupported`; `File::set_len`, `modified_unix_ns`, `set_modified_unix_ns`; `base64_url_*`,
    the unpadded forms and `base32_*`; `Rc`/`Arc` `ptr_eq`, `strong_count`, `weak_count`; `Vec::split_off`,
    `Vec::drain_range`; `slice_cmp`, `slice_less`; `HashMap::retain`, `HashSet::retain`, `is_subset`,
    `symmetric_difference`. The ChaCha20 counter limit has its own message.

### What the reviews of the fixes found

Each review was made by a reader who had not written the fixes, with probes of its own compared across the
forms of build; each ran the earlier ones' again. Decisions [31] to [75].

- **First review** [31–37]: a thread-run `fn` parameter the body writes; `rotate_left`/`rotate_right` with a
  literal first operand; `rawptr_of(&x)` typed `rawptr<τ>`; a guard moved into a `Vec` of guards; a binding
  ending in `return { … };`; the certain overwrite of an owning variant; `--warn-shadow`'s wording. With it
  [39, 40]: a spawned `fn` value's captures stay lent until the join; the main thread returns to its unlocked
  paths after the last join.
- **Second review** [41–47]: the end order of a destructuring with `..`; a call through a shared reference
  (or a chain) to a `fn` value, checked in every form; views of a value made where it is borrowed (a literal,
  a block's value, an operator's result), refused or faulting, with the new warning `diag.view-of-temporary`;
  `[Excl-Copy-Twice]` for every form of copy (`spec/08`), with `[Ref-Reassign-Releases]`'s second form; a
  guard local given exclusively to a call (`replace`, `swap`); `replace`'s result. Decisions 43, 44 and 46
  close holes older than this Update.
- **Third review** [48–58, 63, 64]: every probe of the first two again (none failed), the rules of [43] to
  [47] attacked afresh, and sixty realistic programs with known outputs. A record holding a view and an
  owned part, bound and then pushed, lost its owned part (runtime: a binding's end ends the object only
  while the binding is its root); a struct with a reference and a `fn` field crashed when moved; the end
  order of a destructuring's parts and of plain bindings follows `spec/11` and `spec/14` whatever the type;
  `[Excl-Copy-Twice]` at an index the run computes, inside an `Option`, through a `foreach` binder and a
  closure's result, with the run's rule that a newer copy retires the earlier ones; a copy out of a place
  holds it only while the copy lives; a view of a temporary lent to a thread; cursors re-pointed past what
  they read, shared and exclusive; a range taken through a reference; lists of exclusive references to
  records holding views; `[Ref-Reassign-Releases]` per field; a destructor of a part. Decisions 48, 49, 51,
  53, 54 and 55 close faults older than this Update.
- **Fourth review** [65–75]: the third's failures again (all right), the run-time rules of [48], [51] and
  [58] attacked (sound), sixty-three more realistic programs. A grown `Vec` of records holding views
  stopped the program at its end (a fault of [48]'s fix); three correct shapes the copy rule of [44]
  refused (a `foreach` over a `Vec` of exclusive references, a copy of an element's field used beside a
  read of the container, a view copied through a reference to an element); a reborrow made through a
  reference that is then re-pointed, decided wrongly in the default build. Older than this Update: a
  write to an element of a slice held in a field while a range of it lives (decided, and wrong); a
  function taking a view-holding struct and a view, which no `from` clause could describe; calls through
  stored `fn` values; cursor takes; two `HashMap::get_mut` lookups in a row; a field re-pointed to what
  it already refers to.
- **Fifth review** [76–89]: the fourth's failures again (all right), every earlier probe in the forms
  left out before (none disagrees), seventy longer programs, 107 two-way probes of [65] to [75], and the
  whole case suite. Older than this Update: an exclusive slice used whole (an argument, a copy, `foreach`,
  `slice_parts`, `spawn`) while a range of it lives, decided and wrong in the default build, a data race
  across a thread [76]; the compiler stopping on `Option::is_some(&b.v[j].f)` in a loop [88]. A reference
  ends on the path that leaves by `return`, `break` or `continue` and per `match` arm, as it did per `if`
  branch [77]. Accepted: a view copied out of a field through a reference, a view made from a slice
  binding of an inner block, a cursor method returning a `StringView` of its take, a scanner's
  `Result<StringView, E>` with a payload error, `HashMap::entry` with a local `String` key over values
  that hold views, a `from` function that locks a mutex parameter, a search by a closure in a `from`
  function, two exclusive slice fields re-pointed, a closure's captures ending with its block
  [78, 79, 82–87]. One program Update 227 compiled had come to be refused [83]. The owner read in the
  statement that last mentions its exclusive slice is refused in every form [80]. Protocol CIR reads back
  a program that keeps notes [89].
- **Sixth review** [90–97]: the fifth's failures again (all right), 128 two-way probes of [76] to [87],
  forty-one more programs; nothing this Update changed was found wrong. Older than it: a write to a part
  of a `Vec` element (`v[k][0] = 77;`) while a shared reference to an element lives, decided and wrong in
  the default build [90]; a `move` closure capturing an exclusive slice a range of which lives [91].
  Accepted: leaving paths at any depth [92]; `l = String::copy(<a view of l>);` in every form [93]; a
  plain value out of an unnamed parameter and a tail `match` on a local `Option` in a `from` function
  [94]; `retain` with a closure that captures a local, over a container of views [95]; a cursor's take
  returned or assigned outward [96]; a field reborrowed alone through an exclusive parameter, a closure
  ending with its loop round [97].
- **Seventh and eighth reviews** [98–110]: the earlier failures again (all right), 436 two-way probes of
  [90] to [97] and of the seventh's own fixes, eighty more programs (all right in every form); the eighth
  was the last. Wrong in the default build and now refused or the run's: a borrow of a plain-data binder
  of a `match` by value returned from a function, this Update's own [94] having let it through [98]; a
  closure storing its reference argument in a capture [99]; a range of a field of a parameter `from` does
  not name [100]; a closure over a place holding an exclusive slice or reference, written through while
  a range or reborrow lives [101]; a reference to an inner local leaving its block through a reborrow
  [102]; two exclusive arguments carved from one slice binding [110]. Accepted: a view copied through a
  reference or a `foreach` binder refers to the text, a literal's view to nothing that ends [103]; a
  `from` path giving a text literal [105]; `v[i] = String::copy(<a view of v[i]>);` [106];
  `scale(&mut v[0 .. n], widen<u64>(v[1]))` in every form [107]; the group-by loop over an exclusive
  `Vec` parameter [108]; `swap(&mut s[i], &mut s[j]);` on an exclusive slice [109]. `*s` of a slice is a
  type error, where the generator stopped [104].
- **The rest of `std`** [59–62]: the hundred programs named 636 of `std`'s 1,085 exported items;
  twenty-three more (101 to 113, 121 to 130) name the rest, each checking results. They found: the
  PostgreSQL client taking `ReadyForQuery` without `AuthenticationOk` for a login; no `Result::err`,
  `unwrap_err`, `expect_err`; TOML refusing the 512th level JSON reads; two `User-Agent` lines; a missing
  revocation list reported as a malformed message (new variant `HttpError::UnexpectedStatus(u16)`).
- **The gate's sweep** [111–113]: four conformance programs decided under Update 227 were tracked; the
  comparison of decided programs made before the gate did not read the conformance suite. Decided again:
  an access through a holder that surely holds a reborrow of another reference (`*h1.r = *h1.r + 1;`);
  a write to a field, which names that field only (`d.count = 3;` beside stale views never read); the
  reference field of a local holder of literals only (`l.text` of `Label { .text = "fixed" }`). Sixteen
  programs in `checker_round10_pushsweep.case`, the unsound neighbour of each refused.
- **A dead location store** [114] (`impl/back/passes.cb`): the store of a `return`'s location is dropped
  where only the end of a value just moved away, the notes' table leaving or a one-line `if` followed
  it; `Vec::push` in a loop is back at its count under Clang (perf guide e02).

### Documentation

11. The book (chapters 4, 6, 7, 9, 10, 11, 13, 16 and appendices A and B), the guide, `CARD.md` and `--doc`
    say what the findings showed was missing or wrong [15, 23]: the reserved words, `Rc` and `Arc` not being
    quiet, the float grammar of `parse`, `--doc --find stdin`, `S { f, .. } = x;`, the declined forms and what
    to write instead, schedule exploration at atomic operations.

## Found by

The hundred programs of `stress/round10/` (D-0355): 76 findings filed by their authors, two by the comparison
of eleven build forms; the twenty-three programs written for the rest of `std` (seven findings); the reviews
above.

## Evidence

The standard gate on the commit (the run is named in the commit message). Before it: each finding's
reproduction under GCC and Clang; the 123 programs in the eleven forms with the final compiler; the set of
decided programs of the repository compared with Update 227's (none lost); `cobc --report-tracking
impl/cobc/main.cb`.
