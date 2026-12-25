# Performance: advice measured with cobc (2026-10-05, re-measured twice on
# 2026-10-06 after the two compiler rounds that closed most of the gaps, and
# again on 2026-10-08 after the Vec rounds, D-0188 to D-0191, and on
# 2026-10-10 after the compile-time discharge rounds, D-0199 and D-0200;
# the slice-length section on 2026-11-13, stress/perfguide/slice_lengths;
# every piece of advice re-checked on 2026-11-29 against the Update 218 compiler by
# instruction counts (times not re-taken; the figures are no longer printed,
# the advice and the size of a gap in words are what the page keeps;
# stress/u218/perf/CLAIMS.md has the evidence);
# stress/perfguide/FINDINGS.md and results.txt have the figures). The figures come from
# a measurement round of small A/B programs, each variant in its own
# function, built with cobc -O2 under GCC and Clang (which agreed within a
# few per cent unless stated), median of five runs on the benchmark machine
# that bench/RESULTS.md describes. Ratios, not absolute times, are quoted:
# they are what carries over to another machine.

from gen import Section, p, h3, h4, ul, ol, table, note, rules, code
from content_a import CHECK_STD

b = ""
b += p("""This chapter is about making compiled programs fast. Every piece of advice in it was
measured: a small program written two or more ways, each way built by `cobc` at its default `-O2`
under GCC and under Clang, and compared by the instructions it ran and by its time; the advice is
checked again with each release. The chapter gives no figures, because they change with every release and
every machine: it says which way is faster and, in words, by how much, so you know whether a change is
worth making. To measure your own program, use `perf stat ./prog` (instructions and time),
`cobc --report-tracking prog.cb` (where the compiler left checks to the run), `cobc --report-guards prog.cb`
(which loops it guards) and `cobc -v` (what it decided); `bench/RESULTS.md` has the benchmark programs
and the machine they were measured on. The compiler proves more with each release, so a gap described
here may close; where that is likely, the text says so.""")

b += h3("A workflow by stage", anchor="perf-workflow")
b += table(["Stage", "Command", "What it costs and gives"], [
    ["Writing", "`cobc --check prog.cb` or `cobc --check src/`",
     "Every check made before a program starts: syntax, names, types, ownership, exhaustive matches. Nothing runs and no C is compiled, so it takes seconds even for a large program, and a program that reads input, writes files or serves the network is checked without doing so."],
    ["Trying it", "`cobc --run -O0 prog.cb`",
     "`-O0` makes the C compiler's work short, at the price of a slow program: right while you only care whether it behaves correctly."],
    ["Measuring and shipping", "`cobc -o prog prog.cb` (`-O2`, the default)",
     "What users run. Measure only this: `-O0` keeps exactly the work `-O2` removes, so a comparison made at `-O0` says nothing about the real build."],
])
b += p("""Beyond `-O2`: `--cc clang` and `--cc gcc` choose the C compiler, and neither wins everywhere
(`bench/RESULTS.md` has the comparison); `-march=native` lets the C compiler use every instruction
your processor has, at the cost of an executable that may not run on an older one. To see where the
time goes, `perf stat ./prog` counts instructions and `perf record ./prog` then `perf report` names
the functions; `cobc --keep-c` keeps the generated C, in which every run-time check is a visible
line (\"Reading the C that `cobc` generates\" in the Introduction).""")

b += h3("Where the time goes", anchor="perf-costs")
b += p("""A compiled CobaltC program makes every check the specification requires, except those the
compiler proves can never fail. Two kinds of check cost very differently:""")
b += ul([
    "<strong>Cheap checks</strong>, a compare and a branch the processor predicts: an index against a length, an addition for overflow. In a tight loop they cost a modest share of the loop's time.",
    "<strong>Tracking</strong>, which the runtime library does for a value the compiler cannot reason about: it records each reference and access path as it is made, checks each access against the others (§08–§09), and retires them at the end of their statement or scope. This costs many times a plain access: in a loop that does little else, tens of times.",
])
b += p("""So the advice that matters most is not about saving checks: it is about writing code whose
values the compiler can see through, so that tracking is left out. The sections below are in order
of how much they saved in the measurements. Most of them matter only in a program that keeps tracking
somewhere: in a program the compiler decided (next paragraphs), the forms they tell apart cost
about the same, and `cobc --report-tracking` says whether yours is one.""")
b += p("""A program none of whose conflicts are left to the run, because the compiler refutes or proves every
one of them before it runs, is <em>decided</em>, and `cobc` builds it with no tracking at all: no
record of references, nothing retired at the end of a statement (D-0284). The outcome is the one
the tracked build gives. A program stops being decided as soon as one function leaves a conflict to
the run: an overlap that depends on values, a reference sent through a channel or kept behind a mutex, a
reference to a local stored where a parameter reaches, a thread whose handle leaves the frame that lent
it something, a value holding references put into raw storage. A `Vec` of views or a struct
holding references may be passed on, returned and filled by a callee, and the program stays decided.
`cobc` warns when it builds a program that is not ("warning: the program is not decided: it keeps a record
of references as it runs and can run many times slower", with the function, the line and the reason; under
`--run`, only on a terminal), `cobc --decided` refuses to build it, and `cobc -v` says which either way: "lowered pathless", or "kept paths" with the file and line of the first such conflict.
A decided program is lowered knowing it, and `-v` says "lowered pathless and decided": a view, or any
value that only holds references, is then plain data with no runtime record at all (D-0285). A value
passed to a function or returned from one goes as its bytes, with no runtime record of its own
(D-0286), and a parameter or result the function only reads, borrows or hands on is bound with none
either. The same holds for nearly every local of a decided program: a value of a recursive type, a
local that is assigned, matched, sliced or moved, a struct or variant built as the result, a
reference parameter -- none of them has a runtime object, and where the generated C still asked for a
record that nothing could read, the record is removed.""")
b += p("""A decided program keeps almost no cleanup bookkeeping either (D-0315). A value whose end frees
memory alone goes from the call that makes it to the binding, argument or field that takes it with no
runtime object, and generated C frees it where its scope ends; the temporaries a statement borrows end
where the statement ends; a `fn` parameter the function only calls, and a local whose type has a
destructor of its own, are noted in a table the runtime reads only if a fault comes, so they end in the
order the rules give; and a statement stores its location for a fault only before a call that may read
it.""")
b += p("""Threads are decided too when what they are lent is held by a handle a binding of the lending frame
keeps until `join` (D-0289): no thread outlives the frame that holds its handle, so the compiler
checks the lender's accesses against the lend as it would any borrow, and a lock takes no record
either. A worker pool is decided too: a local `Vec` of handles holds what every thread pushed onto
it was lent (`Vec::push(&mut hs, spawn(work, &shared))`), and a handle taken out of it by `foreach`
or `Vec::pop` holds it as well, until it is joined (CHG-0384), and so does the call in
`join(spawn(…))` or `try_join(spawn(…))`. A range of a `StringView` parameter lent to a thread
(`spawn(count, &text[a..b])`) holds what the view reaches, as a slice's range does, and an
`Option::None` given to a thread lends nothing.
A thread may run a `fn` parameter (`spawn(f, x)`, or `f` handed on to a function that does): the
compiler marks such parameters and checks each caller's argument instead, which is decided when it is
a named function, such a parameter of the caller's own, or a closure written at the call that holds no
exclusive reference and writes nothing it captures without `move`. A function that assigns such a
parameter, borrows it `mut` or swaps it anywhere in its body runs something no caller gave, so there
the parameter is like any other `fn` value. A `move` closure may keep a handle while the closure
stays in the frame (D-0356, decision 107). A handle returned or stored through a reference while it
lends, a `Vec` of handles given to another function, or a thread that runs any other `fn` value (one
read from a field or a local, or a closure that writes what it captures) leaves the program to the
run. Two ranges of one slice lent at once are told apart when their bounds are literals, or
when one range ends where the other starts at the same local (`spawn(work, &mut s[0..mid], …)` and
`spawn(work, &mut s[mid..n], …)`), a local declared once in the function, outside every loop and
closure, that nothing assigns, borrows or captures without `move`: it has one value in the frame, so
the two ranges share no element (report 311). Other computed bounds (`[0..mid]` beside `[mid + 1..n]`,
or a `mid` the function writes) cannot be told apart: the function's accesses to `s` are checked as it
runs, and with threads each check is shared between them, which can make a recursive split far slower
than no threads at all. `slice_parts(s, 2)` gives disjoint parts as slices of their own in any case,
and parts taken out of its `Vec` at two places (two `Vec::pop` calls) are told apart, lent to threads or
used one after the other;
`--report-tracking` names such an access ("an access to `s` that only values decide").""")
b += p("""A local that keeps references in data, such as the `Vec<StringView>` that `StringView::split` gives or
a struct of views built and read in one function, is checked the same way (D-0290): it holds what
was stored into it, and a view read out of it holds that, so writing the text while the `Vec`
is still to be used is refused, or left to the run when the `Vec` may hold nothing. A `Vec` whose end
only frees memory, and a struct that owns nothing, hold what they keep until their last use; a holder
whose end runs a destructor or unlocks, until its scope ends. A `Vec` of lock guards
(`Vec<guard<T>>`, `T` keeping no reference) is such a local too: each guard pushed into it holds the
shared borrow of the mutex it locked, so moving a mutex, or growing the `Vec` that holds the mutexes,
while the guards' `Vec` lives is refused, and a reference reached through one of its guards borrows
the `Vec` as well.""")
b += p("""A call given such a local exclusively may store into it what its other arguments give. An argument
given shared gives itself and every reference the callee could form into a part of it (`*slot =
&v[0]` given `&v`). One given exclusively, such as the output in `inflate_codes(&mut reader, out, …)`
beside a reader that keeps a slice, gives its parts only when the callee's body may store one there.
The compiler keeps a summary of what each function stores, including through the functions it
calls (`spec/14` §6, <em>Calls</em>). A callee that stores nothing from the output adds
nothing to the reader, so clearing the output afterwards is still decided. When a callee does store
a part (`*slot = &v[0]` given `&mut v`), the caller is refused or left to the run when it changes `v`
while `slot` is still used. The run then faults as it does with `--all-checks`.""")
b += p("""The same holds for a handle wrapped in the value a binding takes (`Option<handle<T>> h = if (go) {
Some(spawn(…)) } else { None }`), for a reference `call(…)?` gives, and for a slice lent whole to a
thread, such as the parts `slice_parts` gives (D-0291): each holds what it was formed from, and the
compiler checks the frame's accesses against it. A reference or slice binding may end while a
thread or a closure still holds a copy of it. The copy keeps the loan, so a write to what the binding
referred to, after the loop that lent it, is still checked. A copy of a lent slice, an element of
one and a reborrow of one are followed too.""")
b += p("""A program that is not decided no longer pays for every reference (D-0292). A function the
compiler decided forms its references with no record at all, in any program: `&x`, `&s.f`, `&*p` cost a
check against the references the run does record on that value, which is nothing when there are none,
and after that nothing — and since D-0293 the nothing is no call either: the generated C tests the
reference's kind, and an owner's binding a one-byte mark, before it would call the runtime. The record is kept only where it is needed: a reference stored into data
becomes a holder as it is stored, a reference arriving in a function that left a conflict to the run
is recorded as it arrives, an element reference is light too once the element's object persists
(D-0295), and views, lock guards and what a thread is lent are recorded everywhere. A slice is recorded once, when
it is formed; in a function the compiler decided, a slice bound by `let` is then indexed directly, an element
reference bound by `let` is the element's address, `m[i][j] += x` reaches the inner element at once, and an
element reached through a reference the caller handed down is not checked against the record again at each
access (D-0353). So a program that keeps paths for one function pays for that function,
not for all of them. What still costs in the others is forming a slice or view, each time one is formed: a
loop that forms a slice of a few elements on every turn pays more for the forming than for the elements,
and is better given one slice before the loop.""")
b += p("""To see where your own program still pays for tracking, run `cobc --report-tracking prog.cb`. It
compiles nothing: for a decided program it says so, and lists by line the frames, statement scopes
and objects its generated C still writes for an unwind (D-0315), for most decided programs none;
otherwise it names the first conflict left to
the run, then lists the lines whose generated C still calls the runtime's tracking, with the
kinds of call on each, lines inside a loop first. A line inside a loop is the one to look at; a
line that runs once (a binding, a move into a call) costs next to nothing. The sections below say
how to rewrite what it finds.""")
b += p("""To see the decision itself, and keep it, run `cobc --certificate cert.txt prog.cb` (D-0299): the
file names each function body the static pass decided, each conflict it left to the run, the
checks made when a call is made, and the compiler's verdict for the program. It is the record of
what the compiler proved before it left checks out. `spec/ASSURANCE.md` says what each kind of evidence the project keeps establishes.""")
b += p("""The part of the compiler that decides is named Injunoo (D-0356). It follows every reference a
function makes (where it was borrowed, which values hold it at each point, where it is last used) and judges
each access against the references live there: a certain conflict is refused, and one that only values
could settle, or a reference it cannot follow, leaves the function to the run. Before a function counts as
decided, what Injunoo found for it is checked against its rules by a separate part of the compiler; a function that does not pass is left to the run.""")
b += p("""The warning and `--report-tracking` give the reason a function was left, and the place. "An element of
`v` that only values decide" says that two indices may be equal. `Injunoo: perhaps:` before a sentence
says that only values decide: for "`v[j]` is written at 8:5 while `first` may still refer to it (borrowed at
7:30)", the reference made at line 7, column 30 may still be used when line 8 writes what it may refer to. Go to the two places and ask whether the reference is needed after the second. Usually it is
not: copy a small value out (`i64 first = v[i];` for `&v[i]`), or take the reference after the write. Where two
parts of one slice never meet, take them with `slice_parts`, which the compiler can tell apart. Where
references go through a channel or stay behind a mutex, send or keep owned values (`String` for `StringView`).
Only the first reason is given, so ask again after each repair.""")
b += p("""Build a program whose speed matters with `--decided`. One line in a function that is seldom
called can take the decision from the whole program, and the option turns that into an error on the day the
line is written. Leave it off while a program is being shaped: one that is not decided is as safe, and gives
the same results.""")
b += p("""The other direction is `cobc --all-checks prog.cb`: it compiles the program with every proof about a function's reference parameters switched off, so every access through a parameter is checked where it is made. It is slower, and it exists for comparison: a program must behave the same both ways, and the project's test battery runs its whole file suite under it (D-0209).""")

b += h3("Loop over a splitter's call", anchor="perf-parts")
b += p("""A `Vec` of views is still made: an allocation, and a view stored for each part. The
commonest text loop, `foreach (l in StringView::lines(v))`, would make one; written that way, with
the splitter's call as the loop's collection, it makes none: the loop walks the text and finds each
part as it reaches it, a view of the text like any other (D-0287). That covers `split`, `lines`,
`split_whitespace` and `chars`, of a `StringView` or a `String` (`split` with its separator written
as a literal; another separator, a `StringView` or `&s`, makes the `Vec`). The parts, their order and the
program's outcome are the `Vec`'s; only the `Vec` is not made. Binding the result first
(`Vec<StringView> words = StringView::split_whitespace(l);`), to take its length or index it, keeps
the `Vec` and its cost: every part of the text is held in memory at once, where the loop over the call
holds one. In the test, a word count over a large text used a small fraction of
the memory with the loops over the calls (D-0287).""")
b += code("""
import std;

fn main()
{
    String text = "the quick fox\\njumps over\\n\\nthe dog\\n";
    usize lines = 0;
    usize words = 0;
    usize longest = 0;
    foreach (l in StringView::lines(&text))
    {
        lines += 1;
        foreach (w in StringView::split_whitespace(l))
        {
            words += 1;
            if (StringView::len(w) > longest)
            {
                longest = StringView::len(w);
            }
        }
    }
    printf("%v lines, %v words, longest %v\\n", lines, words, longest);
}
""", title="Counting words without a Vec", expect="ok", output="4 lines, 7 words, longest 5\n", section="perf", slug="perf-parts")

b += h3("Keep hot vectors confined", anchor="perf-confined")
b += p("""`cobc` proves a `Vec` <em>confined</em> when nothing but its own name can ever reach it.
A confined `Vec`'s accesses compile to plain C with bounds and overflow checks and no tracking. A
local `Vec`, or one a function takes by value, stays confined when it is:""")
b += ul([
    "made where it is declared (`Vec::new()`, or a function's result), or received as a parameter `Vec<T> v`;",
    "used through `Vec::push`, `Vec::len`, `Vec::pop`, `Vec::reserve`, `Vec::swap`, `Vec::reverse`, `Vec::insert`, `Vec::remove`, `Vec::truncate`, `Vec::clear`, `Vec::sort`, `Vec::contains`, `Vec::index_of`, `Vec::binary_search`, indexing (`v[i]`, `v[i] = x`, `v[i].f += x`) and `foreach`, also `foreach (p in &mut v)` writing `p.f`;",
    "passed as `&v` or `&mut v` to functions that themselves use it only in those ways (the compiler checks each such function), and in no other argument of the same call;",
    "at most moved out at the end: as the function's result (also inside a struct or `Ok(…)` built as the result), or into a call as its last use, such as `overwrite(&mut h.v, v)`.",
])
b += p("""A <strong>shared</strong> reference to an element, held across the loop
(`ref<i64, shared> first = &v[0];`), leaves the loop's reads as fast as before: a read cannot clash
with a shared reference. Writes to the vector and pushes onto it are then checked, since one of
them could. What loses confinement altogether is an <strong>exclusive</strong> reference to an
element (`&mut v[i]` kept in a binding), `&mut v` handed to a function that may keep a path to it,
a closure that names `v`, or moving `v` to another binding; then every access in the loop is
tracked: in a summing loop that costs several times as much as the plain loop, and far more still
when the access is made through a closure that names `v`. In a decided program these forms cost the
same as the plain one.""")
b += p("""A vector that is a field of a local struct (`h.v`) is confined the same way while the function
uses it only by indexing (`h.v[i]`, `h.v[i] = x`, `h.v[i].f += x`) and `Vec::len(&h.v)`, and never
uses `h` whole (moving it, borrowing it, capturing it); the struct's other fields are used freely.
Where the function also pushes to `h.v`, borrows an element of it or hands it on, indexing it there
is tracked; then hand it to a helper (`sum_helper(&h.v)`), loop over it with
`foreach (x in &h.v)`, or move it out for the loop and back (`replace` then `overwrite`), each of
which is as fast as a local. Confinement is decided per function: one function's use of a vector
does not slow another function down.""")
b += p("""A function that takes a <strong>struct by reference</strong> and loops over the struct's
vectors (the shape of most programs: `fn restock(ref<Inventory, exclusive> inv, …)`) runs as plain
code too, wherever the struct lives, when that reference is the function's only one, its other
parameters are plain values, and it uses each such vector only in the ways listed above (no
`&inv.counts` handed to another function, no element borrowed and kept). The function then
checks once, as it starts, that no element of those vectors is borrowed elsewhere, and otherwise
runs its checked code, which faults where §08 says it must. Its other fields (`inv.owner`,
`inv.total`) are used freely. Through such a reference, a write
`v[i] = v[i] + 1`, `pop` and `push` cost about what the same loops over a local `Vec` cost.""")
b += code(CHECK_STD + """
struct Inventory
{
    String owner;
    Vec<i64> counts;
    Vec<u8> flags;
    i64 total;
}

// One reference, to a struct whose vectors it only indexes, pushes,
// swaps and measures: checked once as it starts, then plain code.
fn restock(ref<Inventory, exclusive> inv, i64 amount)
{
    for (usize i = 0; i < Vec::len(&inv.counts); i += 1)
    {
        if (inv.counts[i] < 3)
        {
            inv.counts[i] += amount;
            inv.flags[i] = 1;
        }
        inv.total += inv.counts[i];
    }
    Vec::push(&mut inv.counts, amount);
    Vec::push(&mut inv.flags, 0);
    Vec::swap(&mut inv.counts, 0, Vec::len(&inv.counts) - 1);
}

fn main()
{
    Inventory inv = Inventory { .owner = "shop", .counts = Vec::new(), .flags = Vec::new(), .total = 0 };
    foreach (i in 0..8: i64)
    {
        Vec::push(&mut inv.counts, i % 5);
        Vec::push(&mut inv.flags, 0);
    }
    restock(&mut inv, 10);
    printf("%s: %v items, total %v, first %v\\n", &inv.owner, Vec::len(&inv.counts), inv.total, inv.counts[0]);
}
""", title="Functions over a struct that owns vectors", expect="ok", output="shop: 9 items, total 73, first 10\n", section="perf", slug="perf-struct-vec")
b += p("""These forms cost the same, or one of them less: a local `Vec` indexed; the same `Vec` passed as `&v` to
a helper that indexes it; a `Vec` field of a local struct indexed in the loop (`h.v[i]`); the field
passed to that helper (`sum_helper(&h.v)`) or moved out for the loop and back; and a local `Vec` while a
shared reference to one element is held. A local `Vec` that is moved to another binding after the loop
costs more than twice as much as the plain loop.""")

b += p("""<strong>Predicates.</strong> `Vec::retain`, `Vec::position` and `Vec::binary_search_by` run
as plain loops when the function they are given is a closure literal written at the call or a named
function, provided it only reads the elements it is given (`Vec::sort_by` does so for a closure
literal). A `fn` value holding a named function is called through the value for each element, which
costs several times as much per element. A closure stored in a variable first
(`fn(…) : bool p = [lim](…) { … };`) is tested when the call starts: one that only reads what it is
given is called with bare element addresses, which in a program that keeps paths costs ten times the literal's
per-element cost or more, and in a decided program several times; one that may keep what
it is given is lent each element through the runtime, and costs more. Writing the closure at the call is
fastest.""")

b += h3("Updating elements", anchor="perf-elements")
b += p("""Every way of updating the elements of a `Vec` of structs compiles to the element's address
and a few plain instructions, as long as the vector is confined: `v[i].x += v[i].vx`,
`foreach (p in &mut v) { p.x += p.vx; }`, a call that receives one element, `step(&mut v[i])`, and
an element named for a block, `ref<P, exclusive> p = &mut v[i];` (provided the rest of that block
uses `p` and not `v`). In the test all four cost about the same, in a program that keeps paths as in
a decided one. Choose whichever reads best:""")
b += code(CHECK_STD + """
struct Particle
{
    i64 x;
    i64 vx;
}

fn main()
{
    Vec<Particle> ps = Vec::new();
    foreach (k in 0..1000: i64)
    {
        Vec::push(&mut ps, Particle { .x = k, .vx = k % 7 - 3 });
    }
    foreach (t in 0..100)
    {
        foreach (p in &mut ps)              // plain code: the loop holds ps for its length
        {
            p.x += p.vx;
            if (p.x < 0 || p.x > 1000)
            {
                p.vx = -p.vx;
            }
        }
    }
    printf("%v %v\\n", ps[0].x, ps[999].x);
}
""", title="Updating a Vec of structs", expect="ok", output="294 803\n", section="perf", slug="perf-step")

b += h3("Functions that take references", anchor="perf-refs")
b += p("""A function that takes a reference (`ref<T, …>`) or a slice runs as plain code, with no
tracking inside it, when `cobc` can see that nothing else can clash with that reference while the
call runs. It can see it in three cases: the reference is the function's only one; all its
references are `shared`; or, the usual shape of code that builds something from its input, some
are `exclusive` and the rest `shared` and every one is to plain data. In the third case the function
checks once, as it starts, that its arguments do not overlap, and then runs unchecked; where they
do overlap (`count(&mut c, &c.buf[0..4])`), it runs the checked code instead, which faults where
§08 says it must. Plain data is numbers, `bool` and `char`, and arrays, structs and enums of them;
not a `String`, a `Vec`, a `Box` or a reference. And in every case the body must use each reference
only directly:""")
b += ul([
    "through it: reads and writes of the value, its fields and its elements, and `slice_len`;",
    "never handed to another function, kept in a variable or a struct, or borrowed from (an only reference may still be handed whole to a function that returns plain data or nothing);",
    "beside parameters that are plain values, in the third case.",
])
b += p("""Written like this, a function that updates one struct of plain counters from a slice
(`fn feed(ref<Acc, exclusive> a, slice<u8, shared> data)`) costs about the same as one that takes the
counters by value and returns them (`fn feed(Acc a, slice<u8, shared> data) : Acc`). Reading each byte
through a helper (`a.sum += byte_at(data, i)`) makes the loop in a program that keeps paths ten times
slower or more, and so does a struct that also holds a `Vec`. In a decided program all four cost about
the same.""")
b += p("""So keep the loop over the input in the function itself, and keep the state it updates in a
struct of plain fields. Where that state belongs to something larger (a struct that also holds a
`String` or a `Vec`), pass the plain part alone, as `count(&mut r.counts, …)` does here:""")
b += code(CHECK_STD + """
struct Counts
{
    u64 bytes;
    u64 newlines;
    u64 sum;
}

struct Report
{
    String name;
    Counts counts;
}

// One exclusive reference to plain data beside a shared slice, each used
// only directly: checked once as the call starts, then plain code.
fn count(ref<Counts, exclusive> c, slice<u8, shared> data)
{
    for (usize i = 0; i < slice_len(data); i += 1)
    {
        c.bytes += 1;
        c.sum = wrapping_add(c.sum, widen<u64>(data[i]));
        if (data[i] == 10)
        {
            c.newlines += 1;
        }
    }
}

fn main()
{
    Vec<u8> data = Vec::new();
    foreach (k in 0..1000)
    {
        Vec::push(&mut data, narrow_wrapping<u8>(k * 7));
    }
    Report r = Report { .name = "input", .counts = Counts { .bytes = 0, .newlines = 0, .sum = 0 } };
    count(&mut r.counts, &data);    // the struct holds a String: pass only its plain part
    count(&mut r.counts, &data[0..10]);
    printf("%v: %v bytes, %v newlines, sum %v\\n", &r.name, r.counts.bytes, r.counts.newlines, r.counts.sum);
}
""", title="State and input", expect="ok", output="input: 1010 bytes, 4 newlines, sum 126831\n", section="perf", slug="perf-refs")

b += h3("Tell the C compiler a slice's length", anchor="perf-lengths")
b += p("""Every index is checked against its slice's length, and the C compiler removes a check it can
prove always passes. When a loop's bounds come from the slice itself (`i < slice_len(s)`) it can.
When they come from somewhere else, such as a constant, a grid's width and height or a row stride,
it cannot by itself: a slice parameter's length is a number it knows nothing about. In a loop that
reads several neighbours of each cell, those checks can be half the work.""")
b += p("""So `cobc` tells it (D-0320). A loop whose bounds are known before the program runs, and which
indexes slices it never rebinds, is emitted twice: under a test of the slices' lengths
(`if (src.len >= 65535 && dst.len >= 65279)`, one past the largest index the loop can form), the copy
in which the C compiler proves the checks and removes them; otherwise the same loop. Both copies keep
every check, so nothing the program does can change. Given a short slice it runs the loop as written
and faults at the first index out of range, as it always did.""")
b += p("""In a test blur of a large grid over two slice parameters, the guard took the instructions
per cell to about half of what the same loop ran with bounds known only when the program ran. An `assert`
of the lengths before the loop, or `ref<array<u32, CELLS>, …>` parameters, give the C compiler no more
than the guard does.""")
b += ul([
    "What the guard needs: the loops' bounds made from literals, `const`s, locals bound to such values that nothing assigns, and the variables of the loops around them, through tests such as `x < B`, `x <= B` and `x + 1 < B`; indices made from those with `+`, `*`, and `-`, `/` and `%` of constants; slices the loop does not write, borrow or declare again. `simd_load` and `simd_store` count their lanes.",
    "`cobc --report-guards prog.cb` lists each loop that indexes a slice: its guard, as `slice_len(s) >= N` tests, or the index that has none and the name in it that is not kept below a value known before the run (`first_row`, where a loader stores rows `first_row + row` of a grid), and whether the guard is used (CHG-0449). A guard that asks for more than a slice has is never taken: `at < WORDS` where the loop reads `now[at + 1]` asks for `WORDS + 1`. `cobc --keep-c` shows the test itself before each loop.",
    "A loop whose bounds are known only when the program runs is not guarded. Where its bound is the slice's own length, say so: in `foreach (i in 0..slice_len(s))` the C compiler proves `s[i]` from the loop alone.",
    "An `assert` of the length is no longer needed for speed; it stays the way to stop early with a message of your own (`assert(slice_len(s) >= n, \"need %v cells\", n)`). If you write one, write `>=`: Clang draws nothing from `==`, and the loop then runs close to twice the instructions.",
    "The rest of the difference from the C is the overflow checks on the additions, which C does not make. They are what `+` means, so keep them unless wrapping is what you mean (§06). With `wrapping_add` in their place, the build ran the same instructions as the C under both compilers.",
    "Whether every check goes also depends on how the indices are written. An index the loop only adds to, and loop bounds as tight as the accesses (`p < LANES - 1` where the body reads `p + 1`), are the forms the C compiler proves best. `perf stat` on the build, or `cobc --keep-c` and the disassembly, shows whether it did.",
])
b += code(CHECK_STD + """
const usize W = 16;
const usize H = 16;
const usize CELLS = W * H;

// The loops' bounds are constants: `cobc` tests the slices' lengths once,
// before the loop, and the C compiler removes every index check in the copy
// it then runs (D-0320). A short slice faults where it always would.
fn blur(slice<u32, shared> src, slice<u32, exclusive> dst)
{
    for (usize y = 1; y < H - 1; y += 1)
    {
        for (usize x = 1; x < W - 1; x += 1)
        {
            usize i = y * W + x;
            dst[i] = (src[i - W] + src[i - 1] + src[i] + src[i + 1] + src[i + W]) / 5;
        }
    }
}

fn main()
{
    Vec<u32> a = Vec::filled(CELLS, 0);
    Vec<u32> b = Vec::filled(CELLS, 0);
    a[8 * W + 8] = 100000;
    foreach (pass in 0..10)
    {
        blur(&a, &mut b);
        blur(&b, &mut a);
    }
    printf("%v %v %v\\n", a[8 * W + 8], a[8 * W + 12], a[2 * W + 2]);
}
""", title="A loop the compiler guards", expect="ok", output="1947 733 15\n", section="perf", slug="perf-lengths")

b += h3("Text in hot code", anchor="perf-text")
b += p("""`std` takes text it only reads as a `StringView` (D-0134), and that is the right choice in hot
code too. A view made from a `String` (`&s` where a `StringView` is declared) for a function that only
reads it costs nothing to make: the function is given the text's address and length, and the view's checks
are decided before the run. For a function of your own that a hot loop calls millions of times:""")
b += table(["Write", "Rather than"], [
    ["`fn f(StringView s)`, with one view made before the loop and passed each time, or `f(&text)` with a view made at each call", "`fn f(String s)` called as `f(String::clone(&text))`: an allocation and a copy at every call, many times the cost of the call"],
])
b += ul([
    "A function that only reads its `StringView` (indexes it, takes its length, hands it to `std`'s readers) costs nothing to call, whether the view is made at the call or once before the loop: it is passed as its address and length. Copying the text to pass a `String` costs an allocation and a copy each time.",
    "To process input line by line, use a `read_line` loop: `read_all` followed by `StringView::split` was somewhat slower over the same input, and held the whole input and every line's view in memory at once, about ten times the memory.",
    "Calls to `std` that take a view cost per call, not per byte (in the test a call on a text ten times as long cost the same).",
])

b += h3("Building and writing text", anchor="perf-output")
b += table(["Write", "Rather than"], [
    ["`String::append(&mut out, i)` then `String::append(&mut out, \",\")`", "`sprintf(\"%v,\", i)` and append that: slightly slower, a `String` made and freed for each piece"],
    ["the same appends, one `String`", "a `Vec<String>` of pieces (each made by `sprintf`), then `String::join`: roughly three times as slow"],
])
b += p("""`String::append` formats a number or a `bool` straight into the `String`, with no
intermediate text, so build output with it. Standard output is buffered (§21), so `printf` per line is a
fast way to write many lines: in the test, many lines through one `printf` each were not slower than
the same lines built into one `String` and printed once. Printing as you go keeps no text in memory;
build one `String` when you need the text itself.""")

b += h3("Choose the collection by what you do most", anchor="perf-collections")
b += table(["Operation", "Fast", "Slow"], [
    ["Take elements from the front, in order", "`Queue::pop_front`, or `Vec::reverse` once then `Vec::pop`", "`Vec::remove(&mut v, 0)`, which moves every remaining element: the cost grows with the square of the length, and is many times the fast forms' even for a few thousand elements"],
    ["Test membership in a large set", "`Vec::sort` once then `Vec::binary_search`, or `HashSet::contains`", "`Vec::contains`, which compares element by element: ten times slower or more with some thousands of keys, and worse as the set grows"],
    ["Fill a `Vec` whose size you know", "`Vec::filled(n, x)`, then write the elements", "pushing one by one (with or without `Vec::reserve` first, which saves nothing measurable): the same with GCC, a little slower with Clang"],
    ["A fixed table a hot function consults", "an `array` literal (`[0, 1, 2, …]`), which allocates nothing", "a function that builds and returns a `Vec` (or a `Vec` of `Vec`s) each time it is called: many times slower"],
])
b += p("""Counting with a `HashMap<String, …>`: `*HashMap::entry(&mut counts, w, 0) += 1` looks the
word up by its view and makes a `String` only for a word it has not seen, so counting a text makes
one `String` per distinct word.""")

b += h3("Threads", anchor="perf-threads")
b += p("""Each running thread keeps its own share of the compiled program's runtime checks, so threads
doing their own work run in parallel (§19). To keep a thread's work its own:""")
b += ul([
    "Move what a thread works on into it (`spawn(count, chunk)` with `chunk` a `Vec` you no longer need): it then belongs to the thread. A thread that reads the spawner's data through a reference shares it. Read it through a shared reference *parameter* the function never rebinds or borrows (`fn band(ref<Vec<Row>, shared> rows, …)`), and hand its fields and elements on only to functions that keep nothing of them: `cobc` then reads through it with bounds checks alone, since nothing can change what it reaches while the call runs, and several threads read one structure at once. A reference kept past the call, or stored in a struct, is tracked as usual, and threads that form such references into one structure take turns on its records.",
    "Hand results back as the thread's result, through `join`, or through a `Channel`, rather than writing into a structure every thread locks.",
    "Split the work once, into as many parts as there are threads to run them (`slice_parts(s, n)`), give each part to one thread and combine the results after the joins, rather than starting two more threads at every level of a recursion (a merge sort that spawns for each half): each `spawn` and `join` has a fixed cost, a recursive split pays it at every level, and its threads soon outnumber the cores.",
    "A pool of workers that take their jobs from a `Channel` can take closures (`Channel<fn() : u64>`, each worker running `while (Some(job) = Channel::recv(jobs)) { … job() … }`): in a decided program a closure through a channel costs about twice what a number sent the same way does, the difference being the closure's own allocation and its end.",
    "Keep large shared data out of atomics: an `Atomic` per cell of a large board made four threads barely faster than one, while private rows per thread with the edge rows exchanged under a mutex ran many times faster and scaled. Atomics are for counters and flags.",
    "Keep a lock's block to reads and writes through its guard (`{ auto g = lock(&m); *g += 1; }`): such a block is a lock and an unlock and no guard object. The lock is in the mutex itself: an uncontended lock and unlock are one atomic compare-and-swap each, with the thread's note of what it holds, a little dearer than C's `pthread_mutex_lock` and unlock. Giving the guard to a function, or returning from inside the block, makes the guard an object, which costs more for each lock.",
    "A thread per connection is a sound design for a server. Each thread is an operating-system thread with a reserved, mostly uncommitted stack, and a finished thread is reused by the next `spawn`. A test server held ten thousand connections at once, each its own supervised thread, with no failures and no slower round trips than with a thousand. An idle connection costs nothing while it waits: on Linux its thread sleeps in the kernel until data arrives or it is cancelled.",
])

b += h3("Arithmetic and plain values", anchor="perf-arith")
b += ul([
    "Every `+`, `-` and `*` on integers is checked for overflow (§06). Where wrapping around is what you mean (hashes, checksums, random number generators), say so with `wrapping_add`, `wrapping_mul` and their relatives: a tight sum ran faster, and Clang executed less than half the instructions. Never use them to avoid a check on arithmetic that should not overflow: the check is what turns a wrong result into a diagnostic.",
    "Pass a struct by whichever reads best. A 64-byte struct of eight `i64` passed to a function that reads it cost the same copied as through a `ref<…, shared>`.",
])

b += h3("When nothing else is enough", anchor="perf-c")
b += p("""A kernel that must run at the speed of hand-written C can be hand-written C:
`extern \"./kernel.c\";` links it and `unsafe extern fn` declares it (§20). That code is outside every
guarantee CobaltC makes: its memory safety, its aliasing and its arithmetic are yours to get right,
and its declaration is an unchecked claim. Measure first.""")

b += rules([
    "Measure the `-O2` build, never `-O0`.",
    "Keep a hot `Vec` a local (or a parameter it owns) that only its own name reaches; across a loop, hold shared element references only, never an exclusive one.",
    "Index a struct's `Vec` field (`h.v[i]`) where the function only indexes it; where it also pushes to it or hands it on, loop with `foreach` or a helper.",
    "Give a function over a struct's vectors the struct as its only reference, and keep its uses of the vectors to indexing and the `Vec` calls listed above.",
    "In a function that takes references, use them only directly: loop over a slice in the function itself, and update plain state through one `exclusive` reference (or pass it by value).",
    "Give a hot loop over a slice bounds known before the run (literals, `const`s) or the slice's own length, so that its index checks can be proved.",
    "Make a `StringView` once, outside a hot loop; passing it on is free.",
    "Build text with `String::append`; `printf` per line is fine.",
    "Write a child process's input in large pieces (`ChildInput::write`, `Child::write_input`): each write goes straight to the pipe and wakes the child, so a write per line costs a system call and a wake-up each, and large pieces cost far less. Nothing is buffered, so a program that writes a line and then waits for the child's answer works as written.",
    "Never `Vec::remove(&mut v, 0)` in a loop over a long `Vec`; for membership in a large set, sort once and `Vec::binary_search`, or use a `HashSet`.",
    "Make a `Vec` of a known size with `Vec::filled`, then write its elements.",
    "Say `wrapping_` only where wrapping is the meaning.",
])

PERF = Section("perf", "P", "Performance", None,
               "Measured advice for fast compiled programs: what costs time in cobc's output, and how to write code the compiler can see through.",
               b)
PERF.group = "Practice"

SECTIONS = [PERF]
