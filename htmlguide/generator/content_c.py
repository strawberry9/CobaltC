from gen import Section, p, h3, h4, ul, ol, table, note, rules, code
from content_a import CHECK, CHECK_STD
from std_inventory import inventory_html

# ================================================================ §17

b = ""
b += p("""Modules group declarations and control which names are visible where. They introduce no
new semantics: ownership, borrowing and every other rule apply unchanged across module boundaries.""")

b += h3("Declaring modules")
b += p("""`module name { … }` encloses any declarations, including nested modules. Everything is
<em>private</em> by default: usable from its own module and the modules nested inside it. `export`
on a declaration makes it usable from outside. An exported item inside a private module is only
reachable where that module is.""")
b += p("""Each declaration adds one qualified name (`bank::fee`, `bank::Account::open`,
`Shape::Circle`), and a name may be added only once, so declaring `fee` twice in `bank` is
`diag.duplicate-item`. The same simple name in two different modules is two different names. An
associated function `fn T::name` belongs in the module that declares `T`; anywhere else it is
`diag.foreign-associated-fn`, so no program can add to, or replace, the functions of `std`'s
`Vec`.""")
b += code("""
module bank
{
    export fn fee(i32 amount) : i32
    {
        percent(amount, 2)            // a private helper is visible inside its own module
    }

    fn percent(i32 v, i32 pct) : i32
    {
        v * pct / 100
    }

    export module audit                // nested modules; both must be exported to reach `twice`
    {
        export fn twice(i32 v) : i32
        {
            fee(v) * 2                 // the enclosing module's items are in scope
        }
    }
}

fn main()
{
    std::assert(bank::fee(1000) == 20);      // qualified with ::
    std::assert(bank::audit::twice(1000) == 40);
}
""", title="Modules and visibility", expect="ok", section="s17", slug="modules")
b += code("""
module inner
{
    fn helper() : i32                 // not exported
    {
        42
    }
}

fn main()
{
    inner::helper();                  // ✗ diag.name-not-visible
}
""", title="Private by default", expect="diag.name-not-visible", section="s17", slug="not-visible")

b += h3("`import`")
b += p("""`import a::b::name;` lets `name` be used unqualified in the importing module. It creates no
alias and no copy; it only extends name lookup. There is no `import … as` renaming: if two
imports would give one name two meanings, qualify.""")
b += code("""
module maths
{
    export fn square(i32 v) : i32
    {
        v * v
    }
}

import maths::square;

fn main()
{
    std::assert(square(6) == 36);           // resolves through the import
    std::assert(maths::square(7) == 49);    // the qualified form still works
}
""", title="import", expect="ok", section="s17", slug="import")
b += p("""`import m;` naming a module does two things: `m` itself resolves, as with any import, and
every item `m` exports, including the variants of its exported enums, can be used unqualified, except
its submodules, which keep their paths (`std::text`) or are imported themselves. This
is how programs use the standard library: `import std;`. A name is looked up in a fixed order: the
module's own declarations first, then single-name imports, then module imports, then the
enclosing modules. So a module's own `printf` wins over `std::printf`, which stays reachable by its
full name. Among module imports, the program's own modules come before `std`: a name `std` exports
(`describe`, `Header`, the variant `Truncated`) gives way to one an imported module of the program
exports, and `std`'s is then written in full (`std::describe`): beside `import std;` and `import util;`, a
bare `min(1, 2)` calls `util::min` when `util` exports one. So a `std` release that gains a name
never breaks a program. The enclosing modules come last: a nested module that imports `std` gets
`std::max` for a bare `max`, not its enclosing module's `max`. If two of the program's imported modules both export a name, using that name
unqualified is `diag.ambiguous-name`; importing both is fine, so a module that gains an export never
breaks a program that does not use it. An import acts only in the module that writes it: a nested module, or
a module in a file of its own, writes its own `import std;`.""")
b += code(CHECK_STD + """
module shapes
{
    import std;

    export enum Shape
    {
        Square(i32),
        Dot,
    }

    export fn describe(Shape s)       // `std` exports a `describe` too: the program's module comes first
    {
        match (s)
        {
            Square(_) : printf("square\\n"),
            Dot       : printf("dot\\n"),
        }
    }
}

import shapes;

fn printf(str s)                      // the root's own printf is found before std::printf
{
    std::printf("> ");
    std::printf("%v", s);
}

fn main()
{
    describe(Square(2));              // shapes::describe and shapes::Shape::Square, unqualified
    printf("done\\n");
}
""", title="Importing a module", expect="ok", output="square\n> done\n", section="s17", slug="import-module")

b += h3("Re-export: `export import`")
b += p("""An `import` can be exported like any other declaration. `export import p;` in a module `M`
does what `import p;` does, and also passes on what `p` brings in as `M`'s own items: every item
the module `p` exports, or the one item `p` names. A program that imports `M` then finds those names
as if `M` had declared them, and `M::name` works too. They are the same items, not copies: a type
passed on this way is one type under two paths. This is how a library divided into modules is still
used with one import, and how `std` itself is built (§21): `import std;` brings in `std::text`,
`std::io` and the rest because `std` re-exports each of them.""")
b += code(CHECK_STD + """
module geometry
{
    export module shapes
    {
        export struct Square
        {
            export i32 side;
        }

        export fn area(Square s) : i32
        {
            s.side * s.side
        }
    }

    export module units
    {
        export fn cm(i32 n) : i32
        {
            n * 10
        }
    }

    export import geometry::shapes;        // shapes' items become geometry's
    export import geometry::units::cm;     // one item only
}

import geometry;

fn main()
{
    Square s = Square { .side = cm(2) };      // geometry::shapes::Square, through geometry
    printf("%v\\n", area(s));
    geometry::shapes::Square t = geometry::Square { .side = 1 };   // one type, two paths
    printf("%v\\n", area(t));
}
""", title="One import for a library in parts", expect="ok", output="400\n1\n", section="s17", slug="reexport")
b += p("""Only what is exported passes through: a private item never becomes reachable by being
re-exported. A name the module already has for a different item is `diag.duplicate-item`; the same
item arriving twice, or two modules re-exporting each other, is not an error.""")

b += h3("Constants as items")
b += p("""A `const` declared at a module's top level is an item like a function: it is private unless
marked `export`, it can be imported, and other modules name it by its path (`config::LIMIT`).
Constants themselves, and the `static_assert` checks built on them, are described with
declarations (§11) and with assertions (§18). The specification keeps their rules in its modules
chapter (`spec/17` §1a and §1b), because a constant is an item.""")

b += h3("A module in another file")
b += p("""A module's body can be a separate file. `module geo "./geometry.cb";` means exactly
`module geo { … }` with the file's declarations as the body: the same visibility, the same
`import`, the same lookup. The declaring file names the module; the other file's top level is
anonymous, just as an inline body is. The path is relative to the directory of the file that
writes it, so a file can itself declare file-backed modules with paths relative to its own
location, and a library moves as a unit. Use forward slashes and stay inside the tree (no leading
`/`, no `..`); anything beyond that is up to the implementation.""")
GEOMETRY = """
// geometry.cb -- the body of a module. Nothing here names the module;
// the file that declares it does. Only `export` items are visible there.
export struct Rect
{
    export f64 w;
    export f64 h;
}

export fn area(Rect r) : f64
{
    r.w * r.h
}

fn scale_factor() : f64               // private to this module
{
    1.0
}
"""
b += code(GEOMETRY, title="geometry.cb", section="s17", slug="geometry")
b += code("""
// main.cb -- run this one: `cobc --run main.cb`
module geo "./geometry.cb";           // module geo { … } with geometry.cb's items as the body

import geo::Rect;

fn main()
{
    Rect r = Rect { .w = 3.0, .h = 4.0 };
    std::assert(geo::area(r) == 12.0);      // qualified, as with any module
    // geo::scale_factor();           // ✗ diag.name-not-visible: private, exactly as in one file
}
""", title="main.cb", expect="ok", section="s17", slug="two-files", files={"geometry.cb": GEOMETRY})
b += p("""Three things are rejected before anything runs: a path that names no file
(`diag.module-file-not-found`), a file whose body would load itself again through some chain of
declarations (`diag.module-cycle`), and one file named by two declarations
(`diag.module-file-duplicate` — it would be two distinct modules and two distinct `Rect` types).
A `fn main` in a loaded file is just the item `geo::main`; the program's entry is the root file's
`main`, and a program with none is `diag.no-main`. A diagnostic inside a loaded file is reported
against that file and its own line.""")

b += h4("A library in several files")
b += p("""Files and re-export (above) together give a library that is split across files but used with
one `import`. Its root file declares the parts, keeps its helpers in a private module, and passes on
what users should see: here every exported item of `shapes`, and `cm` alone from `units`. The
helpers are usable everywhere inside the library and nowhere outside it, and the files can be
reorganized later without changing any program that imports the root.""")
LIB_ROOT = """
// geometry.cb -- the library's root: what `import geometry;` brings in
export module shapes "shapes.cb";
export module units "units.cb";
module detail "detail.cb";            // private: the library's own helpers

export import geometry::shapes;       // every exported item of shapes
export import geometry::units::cm;    // one item; units::mm keeps its path
"""
LIB_SHAPES = """
// shapes.cb
export struct Square
{
    export i32 side;
}

export fn Square::new(i32 side) : Square
{
    Square { .side = side }
}

export fn area(Square s) : i32
{
    detail::square(s.side)            // geometry's private module, visible inside geometry
}
"""
LIB_UNITS = """
// units.cb
export fn cm(i32 n) : i32
{
    n * 10
}

export fn mm(i32 n) : i32
{
    n
}
"""
LIB_DETAIL = """
// detail.cb -- exported from a private module: reachable only inside geometry
export fn square(i32 v) : i32
{
    v * v
}
"""
b += code(LIB_ROOT, title="geometry.cb", section="s17", slug="lib-root")
b += code(LIB_SHAPES, title="shapes.cb", section="s17", slug="lib-shapes")
b += code(LIB_UNITS, title="units.cb", section="s17", slug="lib-units")
b += code(LIB_DETAIL, title="detail.cb", section="s17", slug="lib-detail")
b += code("""
// main.cb -- run this one: `cobc --run main.cb`
import std;

module geometry "geometry.cb";
import geometry;

fn main()
{
    Square s = Square::new(cm(2));    // shapes and units, through one import
    printf("%v\\n", area(s));
    printf("%v\\n", geometry::units::mm(5));     // not passed on: written in full
    // geometry::detail::square(3);   // ✗ diag.name-not-visible: detail is private
}
""", title="main.cb", expect="ok", output="400\n5\n", section="s17", slug="lib-several-files",
    files={"geometry.cb": LIB_ROOT, "shapes.cb": LIB_SHAPES, "units.cb": LIB_UNITS, "detail.cb": LIB_DETAIL})

b += h3("How a name is found")
b += p("""An unqualified name is first looked up as a local variable or parameter. Failing that, in
this order: an item of the current module; an `import` in the current module whose last segment
matches; an item an imported module exports (one of the program's modules before `std`); an item
of an enclosing module, outward to the root; finally a variant: first of the
enums of this module, or else of the nearest enclosing module with one of that name, and only if
there is none, of an imported enum (again the program's before `std`'s). So your own `enum Shape { …, Empty }` keeps its bare `Empty` even
though `std`'s `ParseError` has an `Empty` too. And where a value is written, a type the earlier steps
find is passed over, since a type is no value: your `enum Report { File(u64), … }` keeps its bare
`File(n)` beside `import std;`, which exports the struct `File`, and `File` in a type position is still
`std`'s (D-0266). More than one candidate at a step is
`diag.ambiguous-name`; none at all is
`diag.unbound-name`. A qualified name `a::b::c` starts by resolving `a` the same way and then walks
into it, checking visibility at the end.""")
b += p("""Two special cases: an associated function declared as `fn Type::name(…)` is addressed as
`Type::name` (or `mod::Type::name` from outside), and an enum's variants are addressable as
`Enum::Variant` as well as bare.""")
b += code("""
fn main()
{
    does_not_exist(1);                // ✗ diag.unbound-name
}
""", title="An unbound name", expect="diag.unbound-name", section="s17", slug="unbound")

b += h3("Structs and fields across modules")
b += p("""A struct or enum declared in a module is an item like any other: export it to use it
outside. Each <em>field</em> has its own visibility too; write `export i32 x;` for fields that
callers may read and write directly, and leave the rest private to give the module full control
over its invariants.""")
b += code("""
module shapes
{
    export struct Rect
    {
        export i32 w;                 // visible to users of the module
        export i32 h;
        i32 cached_area;              // private: only this module's functions may touch it
    }
}
""", title="Field visibility")
b += code("""
module shapes
{
    export struct Rect
    {
        export i32 w;
        i32 cached_area;
    }
}

fn main()
{
    auto r = shapes::Rect { .w = 1, .cached_area = 0 };   // ✗ diag.name-not-visible: cached_area is private
}
""", title="A private field", expect="diag.name-not-visible", section="s17", slug="private-field")
b += p("""Naming a private field from outside its module — reading it, writing it, giving it in a
struct literal, or destructuring it — is `diag.name-not-visible`, the same diagnostic as for a
private function. Give the module a constructor function if callers need to build the struct.""")
b += p("""There are no read-only (`const`) fields: in CobaltC `const` means a value known before the
program runs (§11 constants), not "fixed once built". A field that other code may read but not
change is a private field with an exported function that reads it. Only the module can then change
it, which is also what keeps the module's invariant in one place.""")
b += code(CHECK_STD + """
module bank
{
    export struct Account
    {
        export u32 id;                // callers may read and write it
        i64 balance;                  // private: changed only by this module
    }

    export fn Account::open(u32 id, i64 deposit) : Account
    {
        std::assert(deposit >= 0, "an account opens with a deposit, not a debt");
        Account { .id = id, .balance = deposit }
    }

    export fn Account::balance(ref<Account, shared> a) : i64
    {
        a.balance
    }

    export fn Account::withdraw(ref<Account, exclusive> a, i64 amount) : bool
    {
        if (amount > a.balance)
        {
            return false;             // the invariant: the balance never goes below zero
        }
        a.balance -= amount;
        true
    }
}

fn main()
{
    auto acct = bank::Account::open(7, 100);
    assert(bank::Account::balance(&acct) == 100);   // read through the module
    assert(!bank::Account::withdraw(&mut acct, 500));
    assert(bank::Account::withdraw(&mut acct, 30));
    assert(bank::Account::balance(&acct) == 70);
    // acct.balance = 1000000;        // ✗ diag.name-not-visible: only bank can change it
}
""", title="A field others can read but not change", expect="ok", section="s17", slug="read-only-field")

b += h3("Retiring a name: `[[deprecated]]` and `[[removed]]`")
b += p("""A name that should no longer be used is marked where it is declared. `[[deprecated("what to
write instead")]]` before a function, a type, a constant, a static, a module, a field or a variant makes
every use of it an error (`diag.deprecated-use`) whose message is the attribute's; the program builds
again with `--allow-deprecated`, which reports each use as a warning instead, so the warnings are the
list of what is left to change. When the name is gone for good, its declaration becomes a
<em>tombstone</em>, the head and `;`: `[[removed("…")]] fn old;`. A use of it is `diag.removed-use`,
which no flag accepts, and the name stays taken, so nothing else can be declared with it. A use inside a
retired declaration itself, or in the `unittest` right after one, does not count (D-0303).""")
b += code("""
import std;

[[deprecated("call total instead")]]
fn sum(i32 a, i32 b) : i32
{
    a + b
}

fn total(i32 a, i32 b) : i32
{
    a + b
}

fn main()
{
    printf("%d\\n", sum(1, 2));     // ✗ diag.deprecated-use (static): `sum` is deprecated: call total instead
}
""", title="A deprecated name", expect="diag.deprecated-use", section="s17", slug="deprecated")
b += p("""The attributes are these two; there is no `[[nodiscard]]`, `[[inline]]` or `[[maybe_unused]]`
(`_ = e;`, the compiler and the absence of unused warnings cover those). `std` retires its names the same
way: `String::from_str` was deprecated and is now removed, since a literal is already the `String` where one is
declared and `String::copy` copies any other text (D-0305); the `String::` copies of the `StringView` text
functions went the same way, since `&s` is a view where one is declared (D-0306).""")

b += rules([
    "Start every module with everything private; export only what callers need.",
    "Prefer qualified calls (`maths::square(x)`) in code that reads like a library; `import` the handful of names you use constantly.",
    "Module boundaries are not safety boundaries: `unsafe` is lexical (§20). To confine trusted code, keep the functions that wrap it un-exported.",
    "Split a program across files with `module m \"./m.cb\";`, one file per module; keep paths relative and let the declaring file do the naming.",
])
S17 = Section("s17", "§17", "Modules and name resolution", "17-modules.md",
              "module, export and import; re-export; private by default; a module's body may be another file; a fixed lookup order for every name.", b)

# ================================================================ §18

b = ""
b += p("""There are exactly two ways for something to go wrong in CobaltC, and they never mix. A
<strong>checked fault</strong> is the language catching a violated invariant (overflow, an index out
of range, a stale reference, a conflicting borrow): it is fatal. An <strong>error value</strong> is
your program reporting an expected failure (bad input, a full buffer) through `Result` or `Option`:
it is data, and the caller decides what to do. There are no exceptions and no catch.""")

b += h3("Checked faults")
b += p("""When a run-time check fails, the current thread unwinds every open scope, running every
destructor exactly as a normal scope exit would, and the program terminates reporting the fault by
name. Nothing can intercept this within a thread. (A fault in a thread you spawned ends that thread
alone, and its failure becomes a value at the thread's boundary: §19, <a href="#s19-supervision">When a
thread fails</a>.) The point is that a fault cannot corrupt state or leak an external
resource on the way out, and that a program that reaches its end has never once violated a checked
rule.""")
b += code("""
import std;

resource struct Guarded
{
    i32 tag;
}

fn Guarded::drop(ref<Guarded, exclusive> self)
{
    // runs during unwinding, before the program terminates
}

fn divide(i32 a, i32 b) : i32
{
    a / b
}

fn main()
{
    Guarded g = Guarded { .tag = 1 };
    Vec<i32> v = Vec::new();
    divide(1, 0);                     // ✗ diag.div-by-zero (dynamic): v and g are destroyed, then the program ends
}
""", title="A fault unwinds, then terminates", expect="diag.div-by-zero", section="s18", slug="fault")
b += h3("Assertions: `assert`")
b += p("""`assert(c)` states something the program relies on at that point: when `c` is false, the
program stops with the checked fault `diag.assert-failed`, naming the line, and unwinds like any
other fault. `assert(c, "format", args…)` adds a message, formatted as `printf` formats, so the
failure can say which values were wrong. The condition is always evaluated, exactly once: there is
no build in which assertions are left out. The message, and its arguments, are only evaluated when
the condition is false, so they cost nothing while it holds. Every example in this guide checks its
own results with `assert`; a condition that is constant is checked with `static_assert` (below)
before the program runs.""")
b += p("""A failed comparison of two numbers or `bool`s shows both values (D-0322): `assert(total == 10)`
reports `assertion failed: 9 == 10`, and with a message, the message followed by `(9 == 10)`. So does
a comparison of text, or of enums (an `Option` shows its variant's name, `Some` or `None`), the
values `%v` prints, outside a generic function: `assert(name == "ant")` reports
`assertion failed: bee == ant`. A struct, or an element of a `Vec` of text, is not shown: put what
matters in the message. Each
side is evaluated once, the left first, as the comparison evaluates them. `assert(a && b)` is tested
term by term, so the failure is the first false term's, with its values when it is a comparison; `b`
is evaluated only when `a` holds, as `&&` evaluates it.""")
b += code("""
import std;

fn average(ref<Vec<u32>, shared> v) : u32
{
    u32 sum = 0;
    foreach (x in v)
    {
        sum += *x;
    }
    sum / narrow<u32>(Vec::len(v))
}

fn main()
{
    Vec<u32> v = Vec::new();
    Vec::push(&mut v, 4);
    Vec::push(&mut v, 8);
    assert(average(&v) == 6);
    usize cap = 1;
    assert(Vec::len(&v) <= cap, "%v items exceed the capacity %v", Vec::len(&v), cap);
    // ✗ diag.assert-failed (dynamic), reporting "2 items exceed the capacity 1"
}
""", title="An assertion that fails, with its message", expect="diag.assert-failed", section="s18", slug="assert")
b += h3("Requirements: `requires`")
b += p("""A condition a function needs of its arguments belongs to its caller, and a `requires` block
between the signature and the body says so: each requirement is a condition, then optionally the
fault it is (named as `fault(d)` names one) and a message (as `assert`'s), ending with `;`. They are
checked in order when the function is called, before its body runs, so a later one may rely on an
earlier one. A false one is reported at the call, the line where the mistake is, as
`diag.precondition-failed` unless the requirement names another; a function `std` calls back, or one
run by `spawn`, reports the program's call or the `spawn`. A call whose literal arguments, or
literal-bound locals, make a requirement false is rejected before the program runs. `std` states its
own preconditions this way: `Vec::remove`'s is `i < v.len, index_out_of_bounds;`.""")
b += code("""
import std;

fn average(ref<Vec<u32>, shared> v) : u32
    requires
    {
        Vec::len(v) > 0, "average of an empty list";
    }
{
    u32 sum = 0;
    foreach (x in v)
    {
        sum += *x;
    }
    sum / narrow<u32>(Vec::len(v))
}

fn main()
{
    Vec<u32> v = Vec::new();
    Vec::push(&mut v, 4);
    Vec::push(&mut v, 8);
    printf("%v\\n", average(&v));
    Vec<u32> none = Vec::new();
    printf("%v\\n", average(&none));   // ✗ diag.precondition-failed (dynamic), at this line
}
""", title="A requirement, broken by its caller", expect="diag.precondition-failed", output="6\n", section="s18", slug="requires")
b += p("""The line between the two is who must change when the condition fails. A condition on the
parameters at the top of a body is a requirement; what a function believes of its own state part-way
through, and what a test expects, stays an `assert`. A requirement states a programming error: input
from outside the program (a file, the network, C) is checked into a `Result`, never guarded by a
requirement. It costs its condition once per call, and nothing where none is written.""")
b += p("""Faults are named `diag.…` and listed in the appendix. A program that faults prints the
name, the rule that fired, what was required and what was observed, and a repair
hint.""")

b += h3("Static assertions")
b += p("""`static_assert(c)` and `static_assert(c, "why")` check a constant condition when the program
is compiled, not when it runs: a false one stops it with `diag.static-assert-failed` and shows the
message. As with `assert`, the message may carry values, `static_assert(D == 201, "D is %v", D)`,
provided they are constants too. The condition is a constant expression (the same kind a `const` has, §11), so it can use
constants, `sizeof`, `alignof`, the limits and the conversions. It is checked in every function,
called or not, and in a generic function once for each type it is used with, so
`static_assert(sizeof<T>() <= 8, "…")` limits what `T` may be. At run time it does nothing. For a
condition only known as the program runs, use `assert` (above): a `static_assert` whose condition
names a local variable, calls a function or is not a `bool` is rejected before the program runs,
with `diag.static-assert-not-constant`, which says so.""")
b += code(CHECK_STD + """
struct Header
{
    u32 magic;
    u16 version;
    u16 flags;
    u64 length;
}

const usize BUF = 4096;

// Stores a value that must fit in one machine word.
fn word<T>(T x) : T
{
    static_assert(sizeof<T>() <= 8, "word<T> needs T to fit in 8 bytes");
    x
}

fn main()
{
    static_assert(sizeof<Header>() == 16, "Header must match the C struct");
    static_assert(BUF & (BUF - 1) == 0, "BUF must be a power of two");
    assert(word(5: i64) == 5 && word(2.5) == 2.5);
}
""", title="Checked before the program runs", expect="ok", section="s18", slug="static-assert")
b += code("""
import std;

fn main()
{
    i32 x = 1;
    static_assert(x == 1);            // ✗ diag.static-assert-not-constant: x is a variable;
                                      //   write assert(x == 1), or const i32 X = 1;
}
""", title="A variable is not a constant", expect="diag.static-assert-not-constant", section="s18", slug="static-assert-variable")
b += code("""
fn word<T>(T x) : T
{
    static_assert(sizeof<T>() <= 8, "word<T> needs T to fit in 8 bytes");
    x
}

fn main()
{
    word(1: i128);                    // ✗ diag.static-assert-failed (static): an i128 is 16 bytes
}
""", title="A failed assertion", expect="diag.static-assert-failed", section="s18", slug="static-assert-fails")

b += h3("`Result`, `Option` and `?`")
b += p("""`Result<T, E>` is `Ok(T)` or `Err(E)`; `Option<T>` is `Some(T)` or `None`. Both are plain
enums of `std`, taken apart with `match`. The postfix `?` operator unwraps a `Result`: on `Ok(v)` it
yields `v`, on `Err(e)` it returns `Err(e)` from the enclosing function immediately. That function
must therefore return `Result<_, E>` with exactly the same `E`; convert first with
`Result::map_err(r, f)` if the error types differ. On an `Option`, `?` works the same way inside a
function that itself returns an `Option`: `Some(v)` gives `v`, `None` returns `None` at once, so
`usize end = checked_add(start, n)?;` reads "the sum, or give up" (D-0130). Nothing converts between
the two: in a function returning a `Result`, `Option::ok_or(o, e)` turns the `Option` into a
`Result` — `Ok(v)` from `Some(v)`, `Err(e)` from `None` — so
`u8 c = Option::ok_or(peek(p), fail(p, "expected a value"))?;` reads "the byte, or return that
error". Where a default will do, `Option::unwrap_or(o, d)` and
`Result::unwrap_or(r, d)` give the value, or `d` when there is none; the default (and `ok_or`'s
error) is evaluated either way, and one that goes unused is destroyed. `Result::ok(r)` turns a
`Result` into an `Option`, dropping the error, and `Result::err(r)` is its twin, dropping the value;
`Result::unwrap_err(r)` and `Result::expect_err(r, "…")` give the error or fault when `r` is `Ok`. Where there must be a value,
`Option::unwrap(o)` and `Result::unwrap(r)` give it or fault with `diag.unwrap-failed`, and
`Option::expect(o, "…")` and `Result::expect(r, "…")` do the same with your message.""")
b += code(CHECK_STD + """
fn main()
{
    Vec<String> names = Vec::new();
    Vec::push(&mut names, "ada");
    Vec<String> copy = Vec::clone(&names);                    // each String copied by its clone (§12)
    String first = Option::expect(Vec::pop(&mut copy), "the copy has one name");
    first = "grace";                                         // a String is quiet: the old one is destroyed
    u32 n = Result::unwrap(StringView::parse<u32>("42"));
    assert(first == "grace" && n == 42 && Vec::len(&names) == 1);
    Option<u32> none = None;
    u32 fails = Option::expect(none, "no value where one was promised");
    // ✗ diag.unwrap-failed (dynamic), reporting "no value where one was promised"
}
""", title="unwrap, expect, replacing a String, and clone_by", expect="diag.unwrap-failed", section="s18", slug="unwrap")
b += code(CHECK_STD + """
fn digit(u8 b) : Result<i32, u8>
{
    if (b > b'9' || b < b'0')         // not a digit
    {
        return Err(b);
    }
    Ok(widen<i32>(b - b'0'))
}

fn two_digits(u8 hi, u8 lo) : Result<i32, u8>
{
    i32 h = digit(hi)?;               // Err returns from two_digits right here
    i32 l = digit(lo)?;
    Ok(h * 10 + l)
}

fn main()
{
    match (two_digits(b'4', b'2'))
    {
        Ok(v)  :
        {
            assert(v == 42);
        },
        Err(_) :
        {
            assert(false, "unreachable");
        },
    }
    match (two_digits(b'4', b'x'))
    {
        Ok(_)  :
        {
            assert(false, "unreachable");
        },
        Err(e) :
        {
            assert(e == b'x');
        },
    }
}
""", title="Result and ?", expect="ok", section="s18", slug="propagate")
b += code("""
import std;

fn f() : i32
{
    Result<i32, i32> r = Ok(1);
    r?                                // ✗ diag.propagate-outside-fallible-context: f does not return Result<_, i32>
}

fn main()
{
    f();
}
""", title="? needs a matching return type", expect="diag.propagate-outside-fallible-context", section="s18", slug="propagate-ctx")
b += p("""Because `?` is just a `match` in disguise, it consumes a resource-bearing `Result` the
same way a `match` would, and the early `return` runs destructors like any other.""")
b += p("""A `Result` is never dropped silently: an expression statement whose value is a
`Result`, such as a bare call `write_all(&f, &data);`, is `diag.result-discarded`, since the error it
may carry would vanish. Handle it (`?`, `match`, `unwrap`), or say that you mean to ignore it with
`_ = e;`, which evaluates `e` and destroys the value at once. `_ = e;` works for any value, and
so does an arm's body `_ = e` (`Some(b) : _ = write_all(&f, b),`).
A thread's `Result` is no different (`[Handle-Result-Lost]`, D-0340): a `handle<Result<…>>` that may
end without `join` is refused, and one kept in a `Vec` that ends unjoined after its thread gave
`Err` stops the program with `diag.result-discarded`.

The rule behind both, and behind most of what follows (`[Certain-Fault-Refused]`, D-0340): a fault
that is certain once a path is taken is refused when the program is checked, even when whether
that path runs depends on input. The run-time checks are for what the checker cannot know.""")
b += code(CHECK_STD + """
fn check(i32 n) : Result<i32, str>
{
    if (n < 0) { Err("negative") } else { Ok(n) }
}

fn main()
{
    _ = check(-1);                    // ignored on purpose
    assert(Result::unwrap(check(2)) == 2);
}
""", title="Ignoring a Result on purpose", expect="ok", section="s18", slug="discard")
b += code("""
import std;

fn check(i32 n) : Result<i32, str>
{
    if (n < 0) { Err("negative") } else { Ok(n) }
}

fn main()
{
    check(-1);                        // ✗ diag.result-discarded: the error would vanish unseen
}
""", title="A discarded Result", expect="diag.result-discarded", section="s18", slug="result-discarded")

b += h3("Choosing a channel")
b += table(["Situation", "Use"], [
    ["Input that may legitimately be malformed, a container that may be empty, an allocation that may fail", "`Result` / `Option`; let the caller decide"],
    ["A condition that can only be false if the program is wrong (an index you computed, arithmetic on trusted values)", "let the language's checked fault fire; do not wrap it"],
    ["Recovering from overflow rather than faulting", "`checked_add` and friends return `Option` (§06)"],
    ["Recovering from allocation failure", "call `allocate` yourself; `Vec` and `Rc` treat failure as a fault"],
])

b += rules([
    "Reserve faults for bugs. If a failure is part of normal operation, return a `Result`.",
    "Use `?` to keep the happy path readable; keep error types consistent within a call chain and `map_err` at the boundaries.",
    "Trust the unwinding: a fault runs your destructors, so external handles are released even on the way down.",
])
S18 = Section("s18", "§18", "Errors and failure", "18-error-failure-semantics.md",
              "Fatal checked faults that unwind, assertions checked at run time or before the program runs, and recoverable Result values with the ? operator. Nothing in between.", b)

# ================================================================ §19

b = ""
b += p("""CobaltC's concurrency is small: threads you start and must join, and a mutex whose
contents can only be reached by locking it. The aliasing rules of §08 already forbid two threads
from touching one object in conflicting ways, so most of the work is done before this section
starts. What the primitives add is a way to <em>share mutable state on purpose</em>, safely.""")

b += h3("Threads: `spawn` and `join`")
b += p("""`spawn(f, args…)` runs `f(args…)` on a new thread and returns a `handle<R>`, where `R` is
`f`'s return type. `f` must be a named function, a `move` closure, or a closure that captures
nothing (`[]`); a closure borrowing locals of the spawning thread is rejected:
`diag.spawn-borrow-closure`. Arguments are passed exactly as for a
call: plain values are copied, resources move to the new thread, references are lent. `join(h)`
waits for the thread and returns its result, consuming the handle. The result may itself be a
reference (or carry one, in a struct or an `Option`): the handle then holds the borrow until the
`join` hands it over, so the source cannot be written meanwhile. A handle is a resource: if it is
still alive when its scope ends, the thread is joined then and its result discarded, so a thread
never outlives its handle. What a thread was lent does not end before the join, plain data
included (`[Lent-End]`): where the handle is kept outside the borrowed local's block, the end of
that block is refused, or is the fault `diag.destroy-while-aliased`. Join the thread before the
block ends. An element released by a reallocating `Vec::push` meanwhile makes the thread's next
use of it `diag.stale-binding`.""")
b += code(CHECK_STD + """
fn work(i32 n) : i32
{
    n * 2
}

fn main()
{
    auto h = spawn(work, 21);         // the handle owns the thread
    assert(join(h) == 42);            // wait and take the result

    Vec<i32> data = Vec::new();
    Vec::push(&mut data, 5);
    auto h2 = spawn(move [data]()     // a move closure carries the Vec to the other thread
    {
        Vec::len(&data)
    });
    assert(join(h2) == 1);

    {
        auto h3 = spawn(work, 1);
    }                                 // unjoined: joined automatically here, result discarded
}
""", title="spawn and join", expect="ok", section="s19", slug="spawn-join")
b += code("""
fn main()
{
    i32 x = 5;
    auto h = spawn([x](i32 n)         // ✗ diag.spawn-borrow-closure: the closure borrows x
    {
        n + x
    }, 1);
    join(h);
}
""", title="A borrowing closure cannot be spawned", expect="diag.spawn-borrow-closure", section="s19", slug="spawn-borrow")
b += p("""A reference passed to `spawn` is held by the new thread until it finishes, so the
spawning thread may not use the referent in a conflicting way before `join(h)`. Whether the thread
happened to finish first would otherwise decide the outcome; the checker rejects the program
instead.""")
b += code("""
fn read(ref<i32, shared> r) : i32
{
    *r
}

fn main()
{
    i32 x = 1;
    auto h = spawn(read, &x);         // the thread borrows x until join(h)
    i32 y = x;                        // ✓ reading alongside a shared borrow
    x = 2;                            // ✗ diag.aliasing-conflict (static): the thread may still be reading x
    join(h);
}
""", title="A thread's borrows last until join", expect="diag.aliasing-conflict", section="s19", slug="spawn-borrow-until-join")

b += h3("Sharing state: `mutex` and `guard`")
b += p("""`Mutex::new(v)` wraps a value in a `mutex<T>`. The value inside is reachable only through
`lock(&m)`, which returns a `guard<T>`: an exclusive path into the interior that exists for as long
as the guard does. `*g` is the place inside. The guard is a resource; dropping it, or letting its
scope end, unlocks the mutex. Only one guard can exist at a time; another thread's `lock` waits.
Locking a mutex your own thread already holds is a fault, `diag.mutex-reentrant-lock`, not a
deadlock.""")
b += p("""A mutex is shared between threads by passing `&m`, a `ref<mutex<T>, shared>`. Any number
of threads may hold that shared reference; it is the one case where an exclusive path (the lock
guard) is allowed to coexist with shared references to the same object, because the lock itself
serialises access.""")
b += code(CHECK_STD + """
fn worker(ref<mutex<i32>, shared> m, i32 n) : i32
{
    foreach (i in 0..n)
    {
        auto g = lock(m);             // blocks until the mutex is free
        *g += 1;
    }                                 // each iteration's guard is destroyed here, unlocking
    n
}

fn main()
{
    auto m = Mutex::new(0);
    auto h1 = spawn(worker, &m, 3);   // both threads hold a shared reference to m
    auto h2 = spawn(worker, &m, 4);
    i32 a = join(h1);
    i32 b = join(h2);
    assert(a + b == 7);
    i32 total = *lock(&m);            // a temporary guard: it lives until the semicolon
    assert(total == 7);               // whatever the interleaving, every increment was serialised
}
""", title="A counter shared by two threads", expect="ok", section="s19", slug="mutex")
b += code("""
fn main()
{
    auto m = Mutex::new(0);
    auto g1 = lock(&m);
    auto g2 = lock(&m);               // ✗ diag.mutex-reentrant-lock: this thread already holds it
}
""", title="Locking twice on one thread", expect="diag.mutex-reentrant-lock", section="s19", slug="reentrant")

b += p("""A reference taken through a guard ends with the guard. `&*lock(&m)` is a reference for the
statement it is written in, since the guard is a temporary; a reference through a bound guard lasts
until `drop(g)` or the guard's block. A reference kept longer would reach the value while another
thread holds the lock, and is refused (`diag.destroy-while-aliased`): bind the guard for as long as the
reference is needed, or copy what you need out. Where the text cannot tell (a function gave the
reference back, and it may be to an element of the locked `Vec` or to something else), the program
stops at the guard's end with the same diagnostic if the reference is still held there.""")
b += code("""import std;

fn main()
{
    mutex<String> m = Mutex::new("hello");
    ref<String, shared> r = &*lock(&m);   // the guard ends at this semicolon
    {
        guard<String> g = lock(&m);
        String::append(&mut *g, ", world");
    }
    printf("%v\\n", StringView::len(r));  // ✗ diag.destroy-while-aliased: r outlived its guard
}
""", title="A reference outliving its guard", expect="diag.destroy-while-aliased", section="s19", slug="guard-ref")
b += p("""Through a guard, a field or element of the locked value is reached directly, as through a
reference: `g.count`, `g.items[0]`, `Vec::push(&mut g.items, x)` mean `(*g).count` and so on. `*g`
is how you name the whole value.""")
b += p("""A `mutex` may also be a field: a struct holding one or more mutexes is shared by
reference like a bare one, each thread locking the field it needs (`lock(&board.scores)`). Each
mutex field is its own lock.""")
b += code(CHECK_STD + """
struct Stats
{
    u32 hits;
    Vec<u32> seen;
}

struct Board
{
    mutex<Stats> stats;
    mutex<u32> rounds;
}

fn play(ref<Board, shared> b, u32 me) : u32
{
    {
        auto g = lock(&b.stats);          // one mutex field...
        g.hits += 1;                      // g.hits is (*g).hits
        Vec::push(&mut g.seen, me);
    }
    auto r = lock(&b.rounds);             // ...and another, locked independently
    *r += 1;
    me
}

fn main()
{
    Board b = Board { .stats = Mutex::new(Stats { .hits = 0, .seen = Vec::new() }), .rounds = Mutex::new(0: u32) };
    {
        auto x = spawn(play, &b, 1);
        auto y = spawn(play, &b, 2);
        assert(join(x) + join(y) == 3);
    }
    auto g = lock(&b.stats);
    assert(g.hits == 2 && Vec::len(&g.seen) == 2 && *lock(&b.rounds) == 2);
}
""", title="A struct of mutexes shared by two threads", expect="ok", section="s19", slug="mutex-fields")

b += h3("One integer between threads: `Atomic`")
b += p("""When all the threads share is one integer (a counter, a stop flag, a sequence number, a
running maximum) a mutex is more than it needs. `Atomic<T>` from `std` (`std::sync`, D-0249) holds an
integer of up to 64 bits that threads change with no lock: `Atomic::new(v)`, then `Atomic::load(&a)`,
`Atomic::store(&a, v)`, `Atomic::swap`, `Atomic::fetch_add` and `fetch_sub` (with `_wrapping` forms),
`fetch_and`, `fetch_or`, `fetch_xor`, `fetch_max`, `fetch_min`, `fetch_update`, and
`Atomic::compare_exchange(&a, expected, new)`. `AtomicBool` is the same for a flag. Every one
takes a shared reference, like `lock`, and each is indivisible: no increment is lost, and every
thread sees all the operations in one order (sequential consistency). The `fetch_` functions give the
value they found.""")
b += p("""An atomic operation costs more than a plain read or write: each is a point where every thread
agrees on an order, and the runtime keeps its bookkeeping for the object around it. Use atomics for
counters, flags and sequence numbers, not as the storage of a large shared array: a board of cells
each an `Atomic<u8>` was many times slower than giving each thread its own rows and exchanging the
edges under a mutex.""")
b += p("""The integer itself is private to `std`, so it is never read or written any other way, and an
`Atomic` is a resource, so it is never copied. `fetch_add` faults on overflow as `+` does, and
leaves the value unchanged. State of more than one integer still belongs in a mutex: two atomics
updated one after the other can be seen half done.""")
b += code(CHECK_STD + """
fn worker(ref<Atomic<u64>, shared> hits, ref<AtomicBool, shared> stop) : u64
{
    u64 mine = 0;
    while (!AtomicBool::load(stop) && mine < 1000)
    {
        _ = Atomic::fetch_add(hits, 1);       // no lock, no lost increment
        mine += 1;
    }
    mine
}

fn main()
{
    Atomic<u64> hits = Atomic::new(0: u64);
    AtomicBool stop = AtomicBool::new(false);
    u64 done = 0;
    {
        auto a = spawn(worker, &hits, &stop);
        auto b = spawn(worker, &hits, &stop);
        done = join(a) + join(b);
    }
    AtomicBool::store(&stop, true);
    assert(Atomic::load(&hits) == done);
}
""", title="A counter and a stop flag without a lock", expect="ok", section="s19", slug="atomic")
b += p("""`compare_exchange` replaces the value only if it is still the one you read, and otherwise
tells you what it found. That is the step under every lock-free update: read, compute, try, and
start again from what the other thread left.""")
b += code(CHECK_STD + """
fn note_max(ref<Atomic<u64>, shared> best, u64 x)
{
    u64 seen = Atomic::load(best);
    while (x > seen)
    {
        match (Atomic::compare_exchange(best, seen, x))
        {
            Ok(_)    : seen = x,              // ours went in
            Err(now) : seen = now,            // another thread got there first: compare again
        }
    }
}

fn main()
{
    Atomic<u64> best = Atomic::new(0: u64);
    {
        auto a = spawn(note_max, &best, 17);
        auto b = spawn(note_max, &best, 42);
        join(a);
        join(b);
    }
    assert(Atomic::load(&best) == 42);
}
""", title="A maximum kept by several threads", expect="ok", section="s19", slug="atomic-cas")
b += p("""That loop is common enough that `std` has it: `Atomic::fetch_max(&best, x)` (and `fetch_min`).
`Atomic::fetch_update(&a, f)` is the general form: it calls `f` with the value it found, stores what
`f` gives (`Some(new)`) or leaves it (`None`), and starts again if another thread changed the value
in between, so `f` should compute only from its argument.""")

b += p("""An atomic that the whole program shares need not be passed around at all: declared `static`
at the top level, it is reached by name from any function and any thread. Its first value is a
literal of its lane type (`static Atomic<u64> HITS = 0;`, `static AtomicBool STOP = false;`), and it
is used through a shared reference, `&HITS`; only atomics can be statics (spec/17 §1a′,
`rule.module.static`).""")
b += code(CHECK_STD + """
static Atomic<u64> HITS = 0;

fn count(u64 n)
{
    for (u64 i = 0; i < n; i += 1)
    {
        _ = Atomic::fetch_add(&HITS, 1);
    }
}

fn main()
{
    {
        auto a = spawn(count, 1000);
        auto b = spawn(count, 1000);
        join(a);
        join(b);
    }
    printf("%v\\n", Atomic::load(&HITS));
}
""", title="A counter every thread reaches by name", expect="ok", output="2000\n", section="s19", slug="atomic-static")

b += h3("Waiting for an atomic to change")
b += p("""A loop that reads an atomic until it changes keeps a core busy. `Atomic::wait(&a, v)` sleeps
while `a` holds `v` instead, and returns once it holds something else; the thread that changes it
calls `Atomic::notify_one(&a)` (wake one waiter) or `Atomic::notify_all(&a)` after the change. A
notification can never be lost between the waiter's check and its sleep, and a waiter woken while the
value is still `v` simply waits again. With these an atomic is a latch, a semaphore or a one-shot
event. A wait that nothing can end is reported, as a deadlock is (`diag.deadlock`).""")
b += code(CHECK_STD + """
// A countdown latch: the main thread sleeps until every worker has finished.
fn work(ref<Atomic<u32>, shared> left, ref<Atomic<usize>, shared> total, usize n)
{
    _ = Atomic::fetch_add(total, n * n);
    if (Atomic::fetch_sub(left, 1) == 1)       // the last one out
    {
        Atomic::notify_all(left);
    }
}

fn main()
{
    Atomic<u32> left = Atomic::new(4: u32);
    Atomic<usize> total = Atomic::new(0: usize);
    Vec<handle<void>> hs = Vec::new();
    foreach (k in 1..5)
    {
        Vec::push(&mut hs, spawn(work, &left, &total, k));
    }
    while (true)
    {
        u32 n = Atomic::load(&left);
        if (n == 0)
        {
            break;
        }
        Atomic::wait(&left, n);               // sleeps until the count moves
    }
    assert(Atomic::load(&total) == 1 + 4 + 9 + 16);
    while (Vec::len(&hs) > 0)
    {
        join(Option::unwrap(Vec::pop(&mut hs)));
    }
}
""", title="Sleeping until the others are done", expect="ok", section="s19", slug="atomic-wait")
b += p("""Three smaller tools complete the set. `AtomicPtr<T>` holds a `rawptr<T>` (`load`, `store`,
`swap`, `compare_exchange`) for lock-free structures over memory from `allocate`; storing and loading
addresses is safe, reading through them is `unsafe` as always. `spin_hint()` tells the processor a
loop is spinning (its pause instruction); call it in the body of a short polling loop. `atomic_fence()`
is a full fence, for raw, volatile and C memory only: CobaltC's own operations are already sequentially
consistent, so a program without `unsafe` never needs it.""")
b += note("""Every atomic operation is sequentially consistent, and there are no relaxed, acquire or
release orders. On x86-64 a read-modify-write such as `fetch_add` costs the same in every order; only
plain stores are dearer. Keeping one order is what lets `--explore` and the language's own rules
describe every thread's behaviour as an interleaving of steps.""", kind="note", title="One memory order")

b += h3("Meeting, counting, doing once: `Barrier`, `Semaphore`, `Once`")
b += p("""Three waiting patterns come ready-made in `std::sync` (D-0260), each an atomic or two and a wait
loop, shared by reference as a `mutex` is. A `Barrier::new(n)` is a meeting point: `Barrier::wait(&b)`
blocks until `n` threads have called it, then releases them together and is ready for the next round;
it answers `true` to the last thread to arrive, so one thread of each round can report. A
`Semaphore::new(k)` is `k` permits: `acquire` takes one, waiting while there is none, `release` gives one
back, so at most `k` threads are inside at once; made with 0 permits it hands events from one thread to
another, one `release` per `acquire`; `try_acquire` takes a permit only if one is free. A `Once` does
something exactly once, by whichever thread gets there first: `Once::call(&o, f)` runs `f` on the first
caller's thread, and every other call waits for that run to finish and then returns without running `f`.
Should `f` fault, the `Once` is as it was and the next caller runs `f` again.""")
b += code(CHECK_STD + """
fn phase(ref<Barrier, shared> b, ref<Semaphore, shared> slots, ref<Once, shared> setup, ref<Atomic<u32>, shared> inside, u32 id) : u32
{
    Once::call(setup, [inside]() { Atomic::store(inside, 0); });   // one thread sets up; the rest wait for it
    u32 peak = 0;
    for (u32 round = 0; round < 3; round += 1)
    {
        Semaphore::acquire(slots);                     // at most two threads in here at once
        peak = max(peak, Atomic::fetch_add(inside, 1) + 1);
        _ = Atomic::fetch_sub(inside, 1);
        Semaphore::release(slots);
        if (Barrier::wait(b))                          // everyone finishes the round before anyone starts the next
        {
            printf("round %v done\\n", round);        // the last to arrive says so
        }
    }
    peak
}

fn main()
{
    Barrier b = Barrier::new(4);
    Semaphore slots = Semaphore::new(2);
    Once setup = Once::new();
    Atomic<u32> inside = Atomic::new(99: u32);
    Vec<handle<u32>> hs = Vec::new();
    for (u32 i = 0; i < 4; i += 1)
    {
        Vec::push(&mut hs, spawn(phase, &b, &slots, &setup, &inside, i));
    }
    u32 peak = 0;
    foreach (h in hs)
    {
        peak = max(peak, join(h));
    }
    printf("never more than two inside: %v\\n", peak <= 2);
}
""", title="Rounds, a bound and a one-time setup", expect="ok", output="round 0 done\nround 1 done\nround 2 done\nnever more than two inside: true\n", section="s19", slug="waiting-primitives")
b += p("""A barrier for more threads than will ever arrive, or an `acquire` no thread can `release`, is a
wait that cannot end, and the program reports `diag.deadlock` instead of hanging, as for any
`Atomic::wait`.""")

b += h3("Passing values: `Channel`")
b += p("""A `Channel<T>` from `std` (`std::sync`) is a queue between threads, shared by reference as a mutex is.
`Channel::new(cap)` holds at most `cap` values (at least 1). `Channel::send(&ch, v)` moves `v` in,
waiting while the channel is full; `Channel::recv(&ch)` moves the oldest value out as `Some(v)`,
waiting while it is empty. A value in a channel has one owner, the channel, so a `String` or a
`Vec` travels between threads without being shared or copied. A waiting thread uses no processor
time.""")
b += p("""`Channel::close(&ch)` says nothing more is coming: the values already sent are still
received, and then `recv` gives `None`, which is what ends a receiver's loop. A `send` after
`close` does not lose its value: it gives it back as `Err(v)`. Destroying a channel destroys the
values left in it, oldest first. The usual shape is a pool of workers: the main thread sends the
jobs, closes the channel, and joins the workers, each of which stops at `None`.""")
b += code(CHECK_STD + """
fn worker(ref<Channel<u64>, shared> jobs, ref<Channel<u64>, shared> results)
{
    while (true)
    {
        match (Channel::recv(jobs))
        {
            Some(n) : Channel::send(results, n * n),
            None    : break,                     // closed and empty: this worker is done
        }
    }
}

fn main()
{
    Channel<u64> jobs = Channel::new(4);        // at most 4 jobs waiting at once
    Channel<u64> results = Channel::new(16);
    {
        auto a = spawn(worker, &jobs, &results);
        auto b = spawn(worker, &jobs, &results);
        foreach (i in 1..11: u64)
        {
            _ = Channel::send(&jobs, i);            // waits while the channel is full
        }
        Channel::close(&jobs);                  // the workers stop once it is empty
        join(a);
        join(b);
    }
    Channel::close(&results);
    u64 total = 0;
    while (Some(sq) = Channel::recv(&results))   // None once it is closed and empty
    {
        total += sq;
    }
    assert(total == 385);                        // 1 + 4 + … + 100, whichever worker did which

    Channel<String> names = Channel::new(1);
    Channel::close(&names);
    match (Channel::send(&names, "late"))
    {
        Ok(_)  : assert(false, "unreachable"),
        Err(s) : assert(StringView::len(&s) == 4),   // closed: the value comes back
    }
}
""", title="A pool of workers", expect="ok", section="s19", slug="channel")
b += p("""A wait that can never end because no other thread exists — the main thread receiving
from an empty channel, or sending to a full one, with no spawned thread running — is a fault,
`diag.channel-deadlock`. A wait among several threads that none of them can end (two threads each
receiving from the other's channel, locks taken in opposite orders) is `diag.deadlock` (§19's
Deadlock section).""")
b += code("""
import std;

fn main()
{
    Channel<i32> ch = Channel::new(1);
    _ = Channel::send(&ch, 1);
    _ = Channel::send(&ch, 2);            // ✗ diag.channel-deadlock: full, and no one to receive
}
""", title="Waiting alone", expect="diag.channel-deadlock", section="s19", slug="channel-deadlock")

b += p("""<strong>Without waiting for ever</strong> (D-0185). `Channel::try_recv(&ch)` answers at once:
`Ok(Some(v))` a value, `Ok(None)` nothing there, `Err(())` closed and empty — three answers, because a
loop that also watches a socket or `interrupt_requested()` must tell "nothing yet" from "the
senders are done". `Channel::recv_timeout_ms(&ch, ms)` waits at most `ms` milliseconds for the same
three answers, taking a value as soon as it is sent, as `recv` does. `Channel::new(cap)` makes no
room up front: the queue grows as values are queued, so a large `cap` costs nothing until used. `cpu_count()` is how many threads the machine runs at once, the size to give a pool.""")

b += h3("Owning a share: `Arc`")
b += p("""Everything above shares by reference, and a reference does not outlive its frame: a function that
spawns a worker over a local counter and returns the handle is refused (`diag.reference-escapes-scope`,
`[Ref-Escape-Through-Facts]`, D-0340): the thread may still hold the reference when the frame ends,
as a reference returned through a binding (`StringView w = &local; w`) would. When a thread must outlive the frame that made what it shares — a pool of
workers, a server that hands its handle back — each thread owns a share instead: `Arc<T>` from
`std::memory` (D-0259) is `Rc` with atomic counts. `Arc::clone(&a)` (or `clone(&a)`) makes another handle
to the same value; handles move into threads and are dropped there, and the value is destroyed once, by
whichever handle ends last. `Arc::get(&a)` is a shared reference, so the value changes only through a
`mutex` or an `Atomic` inside it. `Arc::downgrade` gives an `ArcWeak`, which keeps the memory but not the
value, as `Weak` does for `Rc`.""")
b += code(CHECK_STD + """
struct Started
{
    handle<u64> worker;
    Arc<mutex<Vec<u64>>> log;
}

fn work(Arc<mutex<Vec<u64>>> log, u64 n) : u64
{
    u64 sum = 0;
    for (u64 i = 1; i <= n; i += 1)
    {
        sum += i;
        auto g = lock(Arc::get(&log));
        Vec::push(&mut *g, i);
    }
    sum
}

// Spawns a worker that shares the log, and returns both: the worker outlives this frame.
fn start(u64 n) : Started
{
    Arc<mutex<Vec<u64>>> log = Arc::new(Mutex::new(Vec::new()));
    handle<u64> h = spawn(work, clone(&log), n);
    Started { .worker = h, .log = log }
}

fn main()
{
    Started { worker, log } = start(10);
    u64 sum = join(worker);
    printf("sum %v, logged %v entries\\n", sum, Vec::len(&*lock(Arc::get(&log))));
}
""", title="A worker that outlives the function that started it", expect="ok", output="sum 55, logged 10 entries\n", section="s19", slug="arc")
b += note("""`Arc` carries no special bound on its value: whatever is inside is subject to the same
checks as anything reached through a shared reference. The one thing it cannot hold is an `Rc`: an `Arc`
whose value holds one is refused by `spawn` (`diag.not-thread-safe`), since two threads would update one
count that is not synchronised.""", title="Nothing special inside")
b += code("""import std;

fn churn(Rc<String> r) : usize
{
    Rc<String> c = Rc::clone(&r);
    StringView::len(Rc::get(&c))
}

fn main()
{
    Rc<String> a = Rc::new("shared across threads");
    handle<usize> h = spawn(churn, Rc::clone(&a));   // ✗ diag.not-thread-safe: an Rc's count is not atomic
    printf("%v %v\\n", join(h), StringView::len(Rc::get(&a)));
}
""", title="An Rc stays in its thread", expect="diag.not-thread-safe", section="s19", slug="rc-thread")

b += note("""The checker cannot see what a `fn` value held in a parameter, a field or a `Vec` of callbacks has
captured, so a closure that captured an `Rc` and reaches `spawn` that way is accepted when compiled. It is
caught when it runs: an `Rc` or `Weak` remembers the thread that made it, and `clone`, `get`, `downgrade`,
dropping or `upgrade` in any other thread faults with `diag.not-thread-safe` ("an Rc made in another
thread"), so two threads never update one count. An `Rc` that a thread makes and ends itself is fine, and so is
an `Arc` anywhere.""", title="The same rule, checked when the program runs")

b += h3("How threads run", anchor="s19-how-threads-run")
b += p("""Every CobaltC thread is a thread of the operating system. In a program built by `cobc`
they run at once, on as many cores as the machine has. The checks of §08 and §10 still run as the
program goes, in every thread, and two threads that use the same object meet in them: that is how
a conflict between threads is caught at the access that would have raced.""")
b += p("""To keep threads from slowing each other down, the run-time checks keep each thread's records
apart. What a thread makes, and what is moved into it, are its own; most checks on them involve no
other thread. Where threads do meet:""")
b += ul([
    "<strong>Data reached through a reference to another thread's</strong> (`spawn(f, &v)`) stays the owner's, and each access through it is checked against the owner's records too. It works, and costs a little more on every access than data the thread owns.",
    "<strong>Waiting</strong> — on `join`, on a `lock` someone else holds, on a full or empty `Channel` — stops only the waiting thread, which spins briefly before it sleeps: most waits for a lock are short. Locking, sending and receiving involve no other thread's checks.",
    "<strong>A block that only reads and writes through its guard</strong> (`{ auto g = lock(&m); *g += 1; }`, plain data inside, no early `return`) costs a lock and an unlock and no guard object: `cobc` makes none for it. The lock lives in the mutex's own state cells (its holder, whether a thread waits, whether it is poisoned): an uncontended lock and its unlock are one compare-and-swap each plus the thread's note of what it holds, which is what finds deadlocks and poisons a failed thread's mutexes, so a lock costs more than C's `pthread_mutex_lock` and unlock.",
    "<strong>Running code of the program on a value's end</strong> — a destructor you wrote, a `fn` value, a `Box` — briefly pauses the other threads' checks. Everything else the runtime does at a block's end stays within the threads involved.",
])
b += p("""So the program that runs fastest in parallel gives each thread its work: move a chunk of the
data into the thread (an argument it takes by value, which then belongs to it) and hand the result
back through `join` or a `Channel`. The performance chapter's <a href="#perf-threads">Threads</a>
section says more.""")
b += code("""
import std;

fn total(Vec<u64> chunk) : u64
{
    u64 t = 0;
    foreach (x in &chunk)
    {
        t += *x;
    }
    t
}

fn main()
{
    Vec<handle<u64>> hs = Vec::new();
    foreach (k in 0..4: u64)
    {
        Vec<u64> chunk = Vec::new();                 // made here, then moved into its thread
        foreach (i in 0..1000: u64)
        {
            Vec::push(&mut chunk, k * 1000 + i);
        }
        Vec::push(&mut hs, spawn(total, chunk));   // `chunk` now belongs to that thread
    }
    u64 sum = 0;
    while (Vec::len(&hs) > 0)
    {
        sum += join(Option::unwrap(Vec::pop(&mut hs)));
    }
    assert(sum == 7998000);                         // 0 + 1 + … + 3999
}
""", title="Each thread its own data", expect="ok", section="s19", slug="own-data")

b += h3("The guarantee", anchor="s19-guarantee")
b += p("""What a program without `unsafe` can rely on, however its threads are timed (`rule.conc.guarantee`):""")
b += ul([
    "<strong>No data races.</strong> Two threads never touch the same storage at once with one of them writing. Either something orders the two accesses (a `join`, a mutex's lock, a value sent and received), or the second access is `diag.aliasing-conflict`.",
    "<strong>One step at a time.</strong> Every run is some interleaving of the threads' steps, each step whole: a thread never sees half of another's write, and there is no reordering to reason about.",
    "<strong>Nothing undefined.</strong> An access that is not allowed is a diagnostic, in every interleaving.",
])
b += p("""A reference passed to `spawn` belongs to the new thread from the moment of the `spawn`, until
the thread ends, even before it has run a single step. Timing can still choose between two permitted
outcomes: a thread that has already finished holds nothing, so an access that would have conflicted
with it while it ran is fine afterwards. Use `join` (or a channel) to make the order part of the
program. Deadlock is not ruled out, but it is reported rather than left to hang (below).""")
b += code("""
import std;

fn bump(ref<i64, exclusive> x, ref<Channel<u8>, shared> go)
{
    _ = Channel::recv(go);                    // waits, holding x
    *x += 1;
}

fn main()
{
    Vec<i64> v = Vec::filled(4, 0: i64);
    Channel<u8> go = Channel::new(1);
    {
        auto h = spawn(bump, &mut v[0], &go);
        i64 other = v[1];                      // fine: another element
        i64 same = v[0];                       // ✗ diag.aliasing-conflict: the thread holds v[0]
        _ = Channel::send(&go, 1);
        join(h);
    }
}
""", title="Caught, whatever the timing", expect="diag.aliasing-conflict", section="s19", slug="no-race")
b += p("""<strong>An exclusive reference belongs to one thread.</strong> Copying a `ref<T, exclusive>`
copies one path, and two copies in two threads would be two writers no check could tell apart. So
`spawn` and `Channel::send` <em>lend</em> each exclusive reference they hand over: the thread gets a path
of its own, borrowed from yours, and your copy conflicts with it until that thread is done with it.
Lending the same reference to two threads at once is `diag.aliasing-conflict`, and so is writing through
your copy while it is lent. What a container keeps goes with it: give a thread a `Vec` of exclusive
slices, or lend it `&mut h`, and it may write through what it finds there. One it finds in a struct it was
lent as shared, or inside a mutex, or one you kept a copy of, belongs to the thread that made it, and using
it faults while that thread runs. To give a thread exclusive access to
something, pass the reference to `spawn`, alone or in a container you hand over, or send it through a channel.""")
b += code("""
fn bump(ref<i32, exclusive> a)
{
    *a += 1;
}

fn main()
{
    i32 x = 0;
    ref<i32, exclusive> r = &mut x;
    auto h1 = spawn(bump, r);         // r is lent to this thread until join(h1)
    auto h2 = spawn(bump, r);         // ✗ diag.aliasing-conflict: r is lent already
    join(h1);
    join(h2);
}
""", title="One exclusive reference, one thread", expect="diag.aliasing-conflict", section="s19", slug="lend-once")

b += h3("When a thread fails", anchor="s19-supervision")
b += p("""A checked fault in a thread you spawned ends <em>that thread</em>: it unwinds, its destructors
run, the threads it started are stopped and waited for (cancelled, then joined; what they report,
their own fault or the cancellation, is discarded), and its result becomes the failure — its own, never
one of theirs. The rest of the program goes on. This is what lets a server give each connection a thread and survive a bug
in one of them. Nothing continues in a state the failed check protected:""")
b += ul([
    "<strong>A mutex the thread held is poisoned.</strong> Its interior may be half-changed, so the next `lock` of it faults with `diag.mutex-poisoned`. The poison goes with the mutex: moved to another binding or into a struct's field, it stays poisoned, while a mutex made later in the same storage starts unlocked (D-0310).",
    "<strong>A thread lent an exclusive reference is not contained.</strong> Given one at `spawn`, or by locking a mutex whose contents can hold one (receiving from a `Channel` of `&mut` references, say), it may be changing data that belongs to a thread still running, so its fault ends the program at once, as a fault always did.",
    "<strong>The main thread's fault</strong> ends the program, as before.",
])
b += p("""Nobody has to ask for this. `join(h)` of a failed thread raises its failure again in the joiner,
and so does the handle's end if nobody joined it: a program that never looks at failures still fails
as a whole, one scope at a time. To take a failure as a value, use `try_join(h)`, which returns
`Result<R, ThreadFailure>`. `ThreadFailure::text` is the report the program would have printed,
`diagnostic` its `diag.…` name. `is_finished(&h)` says, without waiting, whether a thread has ended,
so one loop can accept new work and collect the threads that are done.""")
b += code("""
import std;

fn handler(usize i) : u64
{
    Vec<u64> v = Vec::filled(3, 7: u64);
    v[i]                                               // a bug when i >= 3
}

fn main()
{
    usize served = 0;
    usize failed = 0;
    foreach (i in 0..5)
    {
        match (try_join(spawn(handler, i)))
        {
            Ok(_)  : served += 1,
            Err(f) :
            {
                String d = ThreadFailure::diagnostic(&f);
                assert(d == "diag.index-out-of-bounds");
                failed += 1;
            },
        }
    }
    assert(served == 3 && failed == 2);                // the program went on after both
}
""", title="A supervisor takes failures as values", expect="ok", section="s19", slug="try-join")
b += code("""
import std;

fn handler(usize i) : u64
{
    Vec<u64> v = Vec::new();
    v[i]
}

fn main()
{
    auto h = spawn(handler, 0);
    join(h);                          // ✗ diag.index-out-of-bounds (dynamic): raised again here
}
""", title="join raises a failure nobody took", expect="diag.index-out-of-bounds", section="s19", slug="join-failed")
b += code("""
import std;

fn update(ref<mutex<i64>, shared> m, usize i)
{
    auto g = lock(m);
    *g += 1;
    Vec<i64> v = Vec::new();
    *g += v[i];                       // faults while holding the lock
}

fn main()
{
    mutex<i64> m = Mutex::new(0: i64);
    _ = try_join(spawn(update, &m, 0));
    auto g = lock(&m);                // ✗ diag.mutex-poisoned (dynamic): *g may be half-updated
}
""", title="A failed thread's mutex is poisoned", expect="diag.mutex-poisoned", section="s19", slug="poisoned")

b += h3("Stopping a thread: `cancel`")
b += p("""`cancel(&h)` asks a thread to stop. Its current wait, or its next one, ends with the fault
`diag.thread-cancelled`, contained like any other: the thread unwinds and its result is that
failure. The waits are `join`, `lock`, a channel's `send` and `recv`, `sleep_ms`, every socket
operation, and a read of standard input that waits for its next line (`read_line`, `stdin_read`), so
a handler blocked reading a client that never writes, or a thread waiting for a key, can be stopped.
A thread that never waits finishes its work, and one inside another call outside the program (a
file, a child process) is stopped at its next wait. A supervisor cancelled while it waits in `join`
cancels the thread it was joining too, and waits for it. A thread cancelled while it holds a guard unwinds like a
faulting one: the mutex is poisoned, since what it was changing may be half-changed. `ThreadFailure::is_cancelled` tells a cancellation from a bug, and a
handle whose thread you cancelled raises nothing when it ends. Together with a channel this is
"first answer wins" without a `select`: start one thread per source, all sending to one channel,
take the first value, and cancel the rest.""")
b += code("""
import std;

fn listen(ref<Channel<u8>, shared> c) : u8
{
    Option::unwrap_or(Channel::recv(c), 0)           // nobody ever sends
}

fn main()
{
    Channel<u8> c = Channel::new(1);
    auto h = spawn(listen, &c);
    cancel(&h);                                      // its wait ends at once
    match (try_join(h))
    {
        Ok(_)  : assert(false),
        Err(f) : assert(ThreadFailure::is_cancelled(&f)),
    }
}
""", title="cancel ends a wait", expect="ok", section="s19", slug="cancel")

b += h3("Deadlock")
b += p("""A wait that can never end is `diag.deadlock`, reported where it happens. A thread whose
`join` or `lock` would close a cycle (it waits on a thread that, through holders and joins, waits on
it) faults at once. And when every thread is waiting on another thread, a mutex or a channel, with
none on the clock, a socket or input, the runtime faults one thread of a cycle, or, if there is no
cycle, the threads at the ends of the chains of waits (those waiting on a channel); the threads
waiting on them then get the failure through `join`, or find the mutex poisoned. The result does
not depend on timing. A channel wait while some thread is in a socket call or asleep is never
called a deadlock: that thread may send when its call returns. Give such a wait a limit
(`recv_timeout_ms`) or `cancel` it from a supervisor. Like any fault in a spawned thread it is contained, so two deadlocked handlers in
a server are reported and the server goes on. (The main thread waiting alone on a channel is still
`diag.channel-deadlock`.)""")
b += code("""
import std;

fn waits(ref<Channel<u8>, shared> c)
{
    _ = Channel::recv(c);            // nobody will send
}

fn main()
{
    Channel<u8> c = Channel::new(1);
    auto h = spawn(waits, &c);
    join(h);                          // ✗ diag.deadlock (dynamic): every thread waits, none can go on
}
""", title="Every thread waiting", expect="diag.deadlock", section="s19", slug="deadlock")

b += h3("Exploring schedules: `--explore`")
b += p("""A result that depends on timing is easy to miss: the timing you test is rarely the one that
goes wrong. `cobc --explore N prog.cb` compiles the program once and runs it N times, each under a
different order of its threads chosen by a seed, and groups the runs by outcome (output and exit
status). One outcome is what you want; more than one means the program's result depends on timing,
and `cobc` exits with 1. Each outcome comes with a seed, and `cobc --schedule-seed S prog.cb` replays
that run exactly, as often as you need to find out why; so does setting `COBALTC_SCHEDULE_SEED=S` in
a compiled program's environment. Under a schedule the threads take turns one at a time, so
exploration needs no cores and finds orders a parallel run would rarely produce. The first outcome
shows its first eight lines of standard output and three of standard error; each other outcome shows
its lines from the first one where it differs from the first outcome's, and a cut says how many
lines are left out. A run that does not end within ten seconds, or ten times the slowest run that
ended, is stopped and reported as an outcome of its own ("did not end in time"), with its seed; the
replay command repeats `--unittest` (and its filter) when the tests were explored.""")
b += p("""A thread keeps its turn between the points where threads interact -- a `spawn`, a wait, a mutex
released, a call outside the program -- and now and then between two of the program's checks, which
is where a program whose checks all pass can end differently. A thread that is asleep or in a socket
or input call leaves the schedule until the call returns, so a program that talks to the network explores only
the orders around those calls. A call to C (`unsafe extern fn`) is not explored inside: a short one keeps
the turn, and one still running some tens of milliseconds later (a `read` of a pipe another thread of the
program is to write, say) leaves the schedule as a socket call does, so the other threads go on and the call
can return; from there the order is no longer the seed's alone, and a replay of that seed may differ.""")
b += code("""
import std;

fn bump(ref<mutex<i64>, shared> m)
{
    i64 seen = 0;
    {
        guard<i64> g = lock(m);
        seen = *g;
    }
    guard<i64> g = lock(m);
    *g = seen + 1;                    // a lost update when the other thread ran in between
}

fn main()
{
    mutex<i64> m = Mutex::new(0: i64);
    {
        auto a = spawn(bump, &m);
        auto b = spawn(bump, &m);
    }
    auto g = lock(&m);
    printf("total %v\\n", *g);
}
""", title="counter.cb: a lost update, in some orders", section="s19", slug="explore-counter")
b += code("""
$ cobc --explore 50 counter.cb
explored 50 schedules of counter.cb: 2 distinct outcomes

32 runs, exit 0 -- replay: cobc --schedule-seed 1 counter.cb
  | total 2

18 runs, exit 0 -- replay: cobc --schedule-seed 2 counter.cb
  | total 1
""", title="Two outcomes: the result depends on timing")

b += h3("Data parallelism: `slice_parts`")
b += p("""`slice_parts(&mut v, k)` splits a vector (or any exclusive slice) into `k` consecutive
runs as nearly equal as they can be, each an exclusive slice of its own. Give each run to a thread
and the threads write one vector at once, with no lock: the runs are disjoint, and the checker
proves it the way it proves any two ranges apart. The vector is usable again once every thread is
joined. A thread takes a named function here, not a closure: a closure is passed by move (§15), so it
goes to one thread, and one closure cannot run in several threads at once.""")
b += code("""
import std;

fn square_all(slice<u64, exclusive> s)
{
    for (usize i = 0; i < slice_len(s); i += 1)
    {
        s[i] = s[i] * s[i];
    }
}

fn main()
{
    Vec<u64> v = Vec::new();
    foreach (i in 0..1000: u64)
    {
        Vec::push(&mut v, i);
    }
    {
        Vec<slice<u64, exclusive>> parts = slice_parts(&mut v, cpu_count());
        Vec<handle<void>> hs = Vec::new();
        while (Vec::len(&parts) > 0)
        {
            Vec::push(&mut hs, spawn(square_all, Vec::swap_remove(&mut parts, 0)));
        }
        foreach (h in hs)
        {
            join(h);
        }
    }
    assert(v[999] == 998001);
}
""", title="Each thread one part of a vector", expect="ok", section="s19", slug="slice-parts")

b += h3("What is not provided")
b += p("""No memory orderings weaker than sequential consistency (an `Atomic` is the one lock-free
tool, above), no thread-local storage. Steps of different threads interleave at
the granularity of single operations and every operation sees a consistent state; a `join`, a
`lock`, a `send` or a `recv` that cannot proceed simply waits. `Rc<T>` is not thread-safe, and the
checker keeps it in its thread: `spawn` refuses an `Rc` or a `Weak`, or any value that holds or reaches
one, as an argument, a result or a capture (`diag.not-thread-safe`, `spec/19` `[Thread-Confined]`); one that
reaches another thread by a route the checker cannot follow (a closure held as a plain `fn` value, a
`Channel`) faults the first time that thread uses it. Across threads, share a `mutex` by
reference, pass values through a `Channel`, or own a share with an `Arc`.
`std::sync` adds a condition variable and a read-write lock, both written over `Atomic::wait` as
`Barrier` and `Semaphore` are: `Condvar::wait_until(&cv, &m, ready)` locks the mutex `m` and gives
its guard once `ready` holds of the value inside (waiting, unlocked, for a `notify_all` meanwhile:
`spec/21` `[Condvar-Wait]`, `[Condvar-Notify]`), and a `RwLock<T>` gives a `ReadGuard` to many readers
at once or a `WriteGuard` to one writer, whose references end with the guard; a waiting writer keeps
new readers out (`[RwLock-Read]`, `[RwLock-Write]`).""")
b += note("""A compiled program runs its threads in parallel on separate cores; under `--explore` or
`--schedule-seed` (above) they take turns, one at a time. A program that follows the rules gets the
same result either way. Where the language leaves an outcome to timing — writing a variable while
another thread may still be reading it through a reference is `diag.aliasing-conflict` if the thread
is still running, and fine if it has finished — each run is free to show either permitted outcome,
and two runs may differ.""", kind="note", title="Parallel or interleaved")

b += rules([
    "Every thread has an owner: the handle. Join it explicitly to get the result; let scope end join it if you do not care.",
    "Supervise threads that may fail: `try_join` takes the failure as a value; `cancel` the ones you no longer need.",
    "Lend a thread exclusive access to your data only when its failure should end the program; otherwise move the data in.",
    "Share a `mutex` by shared reference; keep each guard in the smallest block that needs it.",
    "To hand values from thread to thread, send them through a `Channel`; `close` it when the last value is sent.",
    "Move data into a thread with a `move` closure or by-value arguments; lend it with references only when the mutex rule allows.",
])
S19 = Section("s19", "§19", "Concurrency", "19-concurrency.md",
              "Threads owned by handles, a fault contained to its thread and handed over as a value, cancellation at any wait, deadlocks reported, mutexes reachable only through guards, channels, and the same aliasing rules everywhere.", b)

# ================================================================ §20

b = ""
b += p("""Everything so far is checked. This section is about the doors to the outside world:
raw addresses, manual allocation and foreign functions. CobaltC does not pretend those can be
checked; instead it makes the boundary explicit. Each trusted operation is only legal inside an
`unsafe { }` block, and the block is your signed statement that the operation's preconditions
hold.""")

b += h3("`unsafe` blocks")
b += p("""`unsafe { … }` is an ordinary block (it has a value, it opens a scope) with one extra
permission: the trusted operations listed below may appear inside it. Outside, they are rejected
with `diag.trusted-outside-unsafe`. Nothing else changes: the aliasing, ownership and initialisation
rules still apply to every ordinary access inside an `unsafe` block.""")
b += table(["Operation", "What you assert"], [
    ["`*p` (read) / `*p = v` (write) for `p : rawptr<T>`", "`p` addresses `sizeof<T>()` initialised bytes of a `T`, no live reference reaches them, and no other thread is writing them"],
    ["`p + n` (pointer offset, `n : isize`)", "the result stays within, or one past the end of, one allocation or object"],
    ["`reclaim<T>(p)`", "the bytes at `p` hold a valid `T` that no ordinary object owns; you now treat them as an object"],
    ["`release(p, n)`, `copy_raw(dst, src, n)`, `deallocate(p, n, align)`", "the ranges are valid and nothing live overlaps them; `deallocate` matches one earlier `allocate`"],
    ["an `unsafe extern fn` declaration", "the linked code has a function of this name with exactly this signature"],
    ["a call to an `unsafe extern fn`", "the foreign code honours its signature and touches only what the pointer arguments reach"],
])

b += h3("Who asserts what", anchor="s20-who-asserts")
b += p("""The standard library's own bodies use `unsafe`: `Vec::push` writes an element through a raw
pointer, `File::write` calls the operating system, `Rc::clone` reclaims its box. Those blocks are not
yours. They belong to the implementation, which must keep every one of them true to conform, and the
specification lists each of them with the fact that makes it hold (`spec/21` §0, "What `std` asserts":
for `Vec::push`, that `len < cap` after `grow` and that no element object was ever established in the
slot). So a program that writes no `unsafe` of its own has the language's guarantee unconditionally,
and the guarantee is lost only by a false claim in a block the program itself wrote.""")

b += h3("Raw pointers")
b += p("""`rawptr<T>` is an address. It has no mode, no lifetime, and no checks; it is plain and
copyable. Getting one is safe: `rawptr_of(&x)` (or `rawptr_of(&mut x)`) takes the address of a
place, and `reinterpret_ptr<U>(p)` changes the pointee type without changing the address. Using one
to reach memory is trusted.""")
b += code(CHECK_STD + """
fn read_through(rawptr<i32> p) : i32
{
    unsafe
    {
        *p                            // trusted: the caller passed a pointer to a live i32
    }
}

fn main()
{
    i32 x = 7;
    assert(read_through(rawptr_of(&x)) == 7);
    auto bytes = [1: u8, 2: u8, 3: u8];
    rawptr<u8> b = reinterpret_ptr<u8>(rawptr_of(&bytes));
    unsafe
    {
        assert(*(b + 2) == 3);         // pointer offset, in units of the pointee size
    }
}
""", title="Raw reads, writes and offsets", expect="ok", section="s20", slug="rawptr")
b += code("""
fn bad(rawptr<i32> p) : i32
{
    *p                                // ✗ diag.trusted-outside-unsafe
}

fn main()
{
    i32 x = 1;
    bad(rawptr_of(&x));
}
""", title="No unsafe block", expect="diag.trusted-outside-unsafe", section="s20", slug="no-unsafe")

b += p("""An address can also be an integer, and an integer an address: `rawptr_address(p)` gives a
`usize`, to print, align or keep, and `rawptr_from_address<T>(a)` makes a pointer from one. The second is
how a program names a device register or memory it mapped itself; nothing checks what lives at `a`, so
both are written inside `unsafe`. With the volatile accesses below, that is memory-mapped I/O.""")
b += code(CHECK_STD + """
fn main()
{
    unsafe
    {
        // A device's registers at a fixed address: a status word four bytes past the base.
        rawptr<u32> uart = rawptr_from_address<u32>(0x1000_0000);
        write_volatile(uart + 1, 0x80);
        u32 status = read_volatile(uart + 1);
        printf("%v %v\\n", status, rawptr_address(uart + 1));
    }
}
""", title="A register at an address (not run: there is no device here)", section="s20", slug="rawptr-address")

b += h3("From raw bytes back to objects: `reclaim`")
b += p("""Raw memory is not an object until you say it is. `reclaim<T>(p)` is a <em>place</em>
expression: it establishes (or re-attaches to) an object of type `T` over the bytes at `p`, and
from then on every ordinary rule applies to it. You can borrow it (`&reclaim<T>(p)`), assign to
it, or `drop` it. Reclaiming the same address twice gives the same object, so two references
obtained that way are checked against each other like any two references. This is how `Vec`
hands out references to its elements.""")
b += code(CHECK_STD + """
fn main()
{
    Vec<i32> v = Vec::new();
    Vec::push(&mut v, 7);
    auto p = rawptr_of(&v[0]);                      // the element's address; obtaining it is safe
    unsafe
    {
        auto r = &reclaim<i32>(p);    // a checked reference to the element, via its address
        assert(*r == 7);
    }
}
""", title="reclaim", expect="ok", section="s20", slug="reclaim")

b += h3("Manual allocation")
b += p("""`allocate(n, align)` returns `Result<rawptr<u8>, AllocError>`: fresh uninitialised bytes,
or `Err`. It is safe to call (failure is a value). `deallocate(p, n, align)` gives them back and is
trusted. A resource written into raw memory with `*p = v` <em>moves</em> there and is tracked; reading
`*p` of a resource type moves it back out. Plain data that holds references is tracked too: the cells
it is written to hold those references, exactly as a variable would, until they are released. The
library's `Vec::grow` in §21 is the reference example of the whole pattern.""")

SHAPES_C = """
#include <stdint.h>

int32_t area(int32_t w, int32_t h)
{
    return w * h;
}

// Fills out[0..n) with the first n squares; returns how many it wrote.
int64_t squares(int64_t *out, int64_t n)
{
    for (int64_t i = 0; i < n; i++)
    {
        out[i] = i * i;
    }
    return n;
}
"""
GEOMETRY_CB = """
import std;

extern "./shapes.c";                  // relative to this file

unsafe extern fn area(i32 w, i32 h) : i32;
unsafe extern fn squares(rawptr<i64> out, i64 n) : i64;

// u8 sides: the product always fits the C function's int32_t.
export fn rect_area(u8 w, u8 h) : i32
{
    unsafe { area(widen<i32>(w), widen<i32>(h)) }
}

// C fills storage from allocate; the count it returns is checked,
// then the values are copied out.
export fn first_squares(u8 n) : Vec<i64>
{
    Vec<i64> out = Vec::new();
    usize bytes = widen<usize>(n) * sizeof<i64>();
    rawptr<u8> raw = match (allocate(bytes, alignof<i64>()))
    {
        Ok(p)  : p,
        Err(_) :
        {
            return out;
        },
    };
    rawptr<i64> buf = reinterpret_ptr<i64>(raw);
    i64 written = unsafe { squares(buf, widen<i64>(n)) };
    if (written >= 0 && written <= widen<i64>(n))
    {
        foreach (i in 0..narrow<usize>(written))
        {
            Vec::push(&mut out, unsafe { *(buf + reinterpret<isize>(i)) });
        }
    }
    unsafe
    {
        deallocate(raw, bytes, alignof<i64>());
    }
    out
}
"""

b += h3("When a promise is false")
b += p("""An `unsafe` block's promises are not checked; that is what makes them promises. If one is
false — `*p` reads bytes that are not a valid `T`, `reclaim` claims cells another object owns, a
foreign function writes past what it was given — the program has left the language's rules at that
step. Everything it did before that step happened exactly as the rules say. From that step on, no
rule says what happens: the program may carry on, print nonsense, fault, or crash, and every one of
those is allowed. None of the guarantees in this guide — no use after free, no data race, no
out-of-bounds access — covers what comes after. A program with no `unsafe` block makes no promises,
so they cover all of it.""")
b += code("""
struct Holder
{
    Vec<i32> v;
}

fn main()
{
    Holder h = Holder { .v = Vec::new() };
    rawptr<Vec<i32>> p = reinterpret_ptr<Vec<i32>>(rawptr_of(&h));
    unsafe
    {
        auto taken = *p;              // false promise: h still owns these bytes
    }
    h.v = Vec::new();                 // from the line above on, no rule applies
}
""")
b += p("""The tools do not have to notice a broken promise, and in general they cannot. When one does,
it is encouraged to stop with a diagnostic rather than crash, since a report names the problem and a
crash does not; but that is a courtesy, not a rule. Keep `unsafe` blocks small, so that what each one
promises can be read and checked by eye.""")

b += h3("Foreign functions")
b += p("""`unsafe extern fn name(params) : ret;` declares a function provided from outside. Parameters and
result may only be integers, floats, `bool`, `void`, `rawptr<T>` and plain structs of those (below);
anything else, such as a `ref`, a `String` or an enum, is rejected (`diag.extern-non-ffi-type`), and the
message names the field that is the problem. The declaration itself says `unsafe`:
no tool can check that the C function really has that name and exactly those
types, and if it does not, every call is wrong, so the promise is marked where it is made, where a
search for `unsafe` finds it. Without `unsafe` the declaration is a syntax error. Calling it needs
`unsafe` too, for what the function does. Its result
is a <em>claim</em>: a genuine value of its declared type, but one whose relationship to anything
else (that a returned length is right, that a pointer is valid) is not established until your code
checks it. An `extern fn` is only ever called, never passed as a function value: calling a value
needs no `unsafe`, so the promise would have nowhere to be written.
A C function with a variable argument list is declared as C declares it, with `...` after its fixed
parameters: `unsafe extern fn snprintf(rawptr<u8> buf, usize n, rawptr<u8> fmt, ...) : i32;`. cobc
declares it to C with `...`, so every call follows the platform's convention for a variable argument
list (on x86-64 a `double` travels in a vector register, and the callee is told how many), whether
the function is the C library's (`printf`, `strfmon`, `open`, `ioctl`, …) or your own C code's. A call
passes the fixed arguments, of their declared types, and then any number of others, each of the type
its own text gives it (a literal's own, `i32` or `f64`; `widen<i64>(n)` for a `long`) and each of the
types a parameter may have (a plain struct passes by value), which C promotes as it promotes any
variable argument (`float` to `double`, `bool` and integers narrower than `int` to `int`); anything
else is `diag.extern-non-ffi-type` (`[Extern-Call-Variadic]`, `[Extern-Call-Variadic-Arg]`). The type of each argument must be the one the format or the function
expects, as in C: nothing checks it. A declaration without `...` is a fixed prototype, which is the
wrong call for a variadic function; for the C library's variadic functions cobc knows (the `printf`
and `scanf` families, `open`, `fcntl`, `ioctl`, `strfmon`, `error`, `syscall`, …) a declaration without
`...` is refused, `diag.extern-variadic-without-ellipsis`, and the message says to add `...`
(`[Extern-Variadic-Without-Ellipsis]`, D-0339).""")
b += p("""`std` declares two externs: `stdout_write(rawptr<u8> buf, usize len) : isize`, which
`printf` (§21) writes through, with the `unsafe` block inside `std`, and its counterpart
`stdin_read`, which `read_line` reads through. Calling conventions and how code is linked are outside the language
and documented by each implementation; a program names the C code it needs with `extern "…";`
(below).""")
b += p("""`cobc` calls real C functions, on x86-64 Linux and on Windows: an `unsafe extern fn` names a
function in the C library or the maths library by its declared name, and any FfiType crosses, pointers
and structs included.""")
b += code(CHECK_STD + """
unsafe extern fn sqrt(f64 x) : f64;          // from the maths library
unsafe extern fn labs(i64 x) : i64;          // from the C library
unsafe extern fn toupper(i32 c) : i32;

fn main()
{
    f64 root = unsafe
    {
        sqrt(2.0)
    };
    assert(root * root > 1.9999 && root * root < 2.0001);   // a claim, checked before it is trusted
    i64 distance = unsafe
    {
        labs(3 - 10)
    };
    assert(distance == 7);
    assert(unsafe { toupper(99) } == 67);                   // 'c' -> 'C'
}
""", title="Calling C functions", expect="ok", section="s20", slug="extern-libc")
b += code("""
import std;

fn main()
{
    auto msg = b"Hi\\n";                          // a byte-array literal: array<u8, 3>
    rawptr<u8> p = reinterpret_ptr<u8>(rawptr_of(&msg));
    isize written = unsafe
    {
        stdout_write(p, 3)            // the extern call; its result is a claim about how much was written
    };
}
""", title="Calling the stdout_write extern", expect="ok", output="Hi\n", section="s20", slug="extern-write")
b += code("""
import std;

unsafe extern fn takes_vec(Vec<i32> v);      // ✗ diag.extern-non-ffi-type: a Vec cannot cross the boundary

fn main()
{
}
""", title="Only plain types cross an extern boundary", expect="diag.extern-non-ffi-type", section="s20", slug="extern-nonffi")

b += h3("Your own C code")
b += p("""`extern "…";` names C or assembly code for the compiler to link, so that the program's `unsafe extern fn`
declarations can be found in it. It can go anywhere an item can, declares no name, and can be
repeated; each piece of code is linked once. The program still builds with nothing but
`cobc main.cb`.""")
b += table(["Written", "Links", "Notes"], [
    ["`extern \"./shapes.c\";`", "a C source file", "compiled on its own, with the C compiler's warnings shown"],
    ["`extern \"./cpu.S\";`, `extern \"./cpu.s\";`", "an assembly file", "assembled by the C compiler; `.S` is preprocessed first, so `#ifdef _WIN32` can pick the calling convention"],
    ["`extern \"./lib/fast.o\";`, `extern \"./lib/libfast.a\";`", "an object file or static library", "linked as it is"],
    ["`extern \"./lib/libplugin.so\";`", "a shared library", "found wherever the program is run from"],
    ["`extern \"z\";`", "an installed library", "as `cc -lz`"],
])
b += p("""A string beginning `./`, `../` or `/` is a file, and a relative path is relative to the
file it is written in, exactly as in `module m "./m.cb";`. So a module that wraps some C code can
name it next to itself, and every program that uses the module gets it linked. Anything else is a
library name. A missing file or library is reported at the line that names it.""")
b += p("""The usual shape is a module that keeps the `unsafe` calls to itself and exports safe
functions. Two things make the wrappers below safe. First, `rect_area` takes `u8` sides, so the
product always fits in the C function's `int32_t`. Second, `first_squares` lets the C function fill
storage that comes from `allocate`, because a C function may write only outside the program's live
objects (§20's rule for extern calls); the count it returns is a claim, checked before it is used,
and the values are copied into a `Vec`.""")
b += code("""
import std;

module geometry "./geometry.cb";

fn main()
{
    printf("%v", geometry::rect_area(6, 7));
    printf("\\n");
    Vec<i64> sq = geometry::first_squares(5);
    foreach (x in &sq)
    {
        printf("%v ", x);
    }
    printf("\\n");
}
""", title="main.cb", expect="ok", output="42\n0 1 4 9 16 \n", section="s20", slug="extern-code", cobc_only=True,
    files={"geometry.cb": GEOMETRY_CB, "shapes.c": SHAPES_C})
b += code(GEOMETRY_CB, title="geometry.cb")
b += code(SHAPES_C, title="shapes.c")

b += h3("A library C calls", anchor="s20-library")
b += p("""The boundary runs the other way too. An `extern fn` **with a body** is a function C calls by that
name, with C's calling convention; inside the program it is an ordinary function. Its parameters and
result are the types that cross to C (integers, floats, `bool`, raw pointers, plain structs of those),
it is not generic, and its name is its C symbol, so two such functions cannot share one, `cb_…` and
`cobalt_…` are the runtime's, and a name of C or its library (`write`, `index`, `time`, a C keyword, or one
that begins with `_`) is refused: it would take the library function's place for the whole program. A
program's own C (`extern "x.c";`) may call these functions too, on any thread. That includes a thread
the C started itself, which the runtime registers on its first call and releases when it ends. A
program with entry points keeps the runtime's locking on for the whole run. A file of such functions
with no `main` is a library.""")
b += code("""
import std;

struct Point
{
    f64 x;
    f64 y;
}

extern fn midpoint(Point a, Point b) : Point
{
    Point { .x = (a.x + b.x) / 2.0, .y = (a.y + b.y) / 2.0 }
}

extern fn checksum(rawptr<u8> data, usize len) : u32
{
    Vec<u8> bytes = unsafe { Vec::from_raw(data, len) };   // a copy; the checks cover it from here
    u32 sum = 0;
    foreach (b in &bytes)
    {
        sum = wrapping_add(sum, widen<u32>(*b));
    }
    sum
}

extern fn divide(i64 a, i64 b) : i64
{
    a / b                                                  // faults on 0, as anywhere
}
""", title="geo.cb: a library (not run: it has no main)", section="s20", slug="library")
b += p("""`cobc --lib geo.cb` writes `libgeo.a`, copies the runtime `libcbrt.a` beside it, and writes `geo.h`:
each struct that crosses as C declares it (its layout asserted), the library's own three calls, and every
entry point twice.""")
b += code("""
struct Point { double x; double y; };
COBALT_STATIC_ASSERT(sizeof(struct Point) == 16 && COBALT_ALIGNOF(struct Point) == 8, "layout of Point");

void cobalt_init(void);                      /* optional: the first call starts the runtime anyway */
void cobalt_shutdown(void);                  /* writes out what the library has printed */
int cobalt_last_fault(char *buf, size_t n);  /* the last fault a _try call contained */

struct Point midpoint(struct Point a, struct Point b);
int midpoint_try(struct Point a, struct Point b, struct Point *result);
uint32_t checksum(uint8_t *data, uint64_t len);
int checksum_try(uint8_t *data, uint64_t len, uint32_t *result);
int64_t divide(int64_t a, int64_t b);
int divide_try(int64_t a, int64_t b, int64_t *result);
""", title="geo.h, as cobc writes it (abridged)")
b += p("""A C program includes the header and links `-lgeo -lcbrt` (the header's first line gives the whole
link line for the target). Every check stays on inside the library: a C buffer is taken as a value with
`Vec::from_raw` (or given back with `copy_to_raw`), a C string with `String::from_c`, and from there on
the code is checked CobaltC. A fault inside `divide(1, 0)` reports and ends the process, as it would in a
program; a fault inside `divide_try(1, 0, &q)` is contained: the call's frames unwind, `divide_try` returns
1 with `q` untouched, and `cobalt_last_fault` gives the report. The library may be called from any C
thread, several at once. What it prints is written out as each call returns; a C program that buffers its
own `stdout` flushes it before calling in (or switches buffering off) to keep the two in order.
The header serves C++ too: its declarations have C linkage there (`extern "C"`) and the layout
asserts are spelled for either language. A struct an entry point takes through a `rawptr` is
declared in full when C can declare it, so C can make one and pass its address; one C cannot
declare (a resource, one holding a `String`) stays an incomplete `struct` for C to hold by pointer.
A C program links one CobaltC library: each library carries the runtime's start-up for its own
program, so the CobaltC code a C program calls is built as one library, its other files modules of
it.""")
b += note("""A library has no `main`, so there is nothing to run: `cobc --check geo.cb` checks it,
`cobc --unittest --run geo.cb` runs its `unittest` blocks, and `cobc --run geo.cb` stops with the
command that builds it. `cobc --lib` builds it, for Linux or, with `--target x86_64-pc-windows-gnu`,
for Windows.""")

b += h3("Structs and text across the boundary")
b += p("""A struct crosses by value when it is plain: not a resource, at least one field, and every
field an integer, a float, `bool`, a `rawptr`, another such struct, or an array of those. Every
struct is laid out as C lays out the same members in the same order (§16), so the C side declares the
same fields in the same order and the C compiler passes it by the platform's rules. Enums do not
cross (a C enum is an integer on this side), nor `bitstruct`s (pass `B::bits(b)`), nor arrays on
their own (C passes an array as a pointer), though an array field is fine.""")
b += code("""
import std;

struct DivT                                  // C's div_t: { int quot; int rem; }
{
    i32 quot;
    i32 rem;
}

unsafe extern fn div(i32 n, i32 d) : DivT;   // a struct result, by value

fn main()
{
    DivT r = unsafe
    {
        div(17, 5)
    };
    printf("%d remainder %d\\n", r.quot, r.rem);
}
""", title="A struct returned by value", expect="ok", output="3 remainder 2\n", section="s20", slug="extern-struct", cobc_only=True)
b += p("""Text is the other everyday crossing. C wants `const char *`, bytes that end at a NUL; it hands
back `char *` the same way, or `NULL` for "none". `std::ffi` covers both directions:""")
b += table(["Direction", "Write", "Notes"], [
    ["to C", "`CString::new(\"text\")?` then `CString::ptr(&c)`", "`Err(NulError)` if the text already holds a NUL; the address is valid until the `CString` is dropped, even if it is moved"],
    ["from C", "`unsafe { String::from_c(p) }`", "copies up to the NUL; `Err(Utf8Error)` if not UTF-8; `Vec::from_c_bytes` for bytes that need not be"],
    ["`NULL`", "`is_null(p)`, `null_rawptr<T>()`", "test before reading; `String::from_c` of `NULL` faults (`diag.null-pointer`)"],
])
b += p("""Taking a `CString`'s address is safe; handing it to C is the `unsafe` call. `String::from_c`
itself must sit inside `unsafe`, as a dereference does, because it reads wherever the pointer points;
for the same reason it can never be passed around as a function value.""")
b += code("""
import std;

unsafe extern fn getenv(rawptr<u8> name) : rawptr<u8>;
unsafe extern fn strchr(rawptr<u8> s, i32 c) : rawptr<u8>;

// A safe wrapper: the only `unsafe` is here, and NULL becomes `None`.
fn env(StringView name) : Option<String>
{
    CString c = Result::expect(CString::new(name), "a name has no NUL");
    rawptr<u8> p = unsafe
    {
        getenv(CString::ptr(&c))
    };
    if (is_null(p))
    {
        return None;
    }
    match (unsafe { String::from_c(p) })
    {
        Ok(s)  : Some(s),
        Err(_) : None,                       // set, but not UTF-8
    }
}

fn main()
{
    match (env("COBALTC_GUIDE_SURELY_UNSET"))
    {
        Some(v) : printf("set to %s\\n", &v),
        None    : printf("not set\\n"),
    }
    CString path = Result::expect(CString::new("docs/guide.html"), "no NUL");
    rawptr<u8> slash = unsafe
    {
        strchr(CString::ptr(&path), 47)      // '/'
    };
    String rest = Result::expect(unsafe { String::from_c(slash) }, "UTF-8");
    printf("%s\\n", &rest);
}
""", title="Text to C and back", expect="ok", output="not set\n/guide.html\n", section="s20", slug="extern-cstring", cobc_only=True)

b += h3("From claim to fact")
b += p("""Data from outside (bytes read by an extern, a pointer handed back by a library, a length
in a header) starts as a claim. The pattern for turning it into a fact is a validator that returns
`Result`: the library's `String::from_utf8(bytes)` (§21) is the canonical example. Once the
validator has accepted the bytes, the resulting `String` is guaranteed valid UTF-8 for the rest of
its life, because there is no operation that could break it.""")

b += rules([
    "Keep `unsafe` blocks tiny and wrap them in a safe function whose signature makes the precondition impossible to violate from outside.",
    "Never let a raw pointer stand in for a reference in an API. Return `ref<T, m>` (from `reclaim`), taken through a reference to whatever owns the memory, as `Vec::index_shared` takes `&v`, so the result is tied to its owner and callers get checked access.",
    "Validate external data once, at the boundary, into a type that cannot represent the invalid state.",
])
S20 = Section("s20", "§20", "Unsafe, raw pointers and FFI", "20-trust-boundaries.md",
              "unsafe blocks record what you assert; rawptr, reclaim, allocate and extern fn are the only doors to the outside.", b)

# ================================================================ §21

b = ""
b += p("""The standard library is the module `std`. It holds the `Option` and `Result` enums and
the library's error types; the containers and text types, written in CobaltC itself: `Vec<T>`,
`String`, `StringView`, `HashMap<K, V>`, `HashSet<K>`, `Queue<T>`, `PriorityQueue<T>`, `Box<T>`, `Rc<T>`, `Weak<T>` and `Channel<T>`
(§19); output, input and files: `printf`, `eprintf`, `sprintf`, `read_line`, `read_file`, `write_file`,
`File` and the directory functions; the program's arguments, `arg_count` and `arg`; and smaller helpers
such as `swap`, `replace`, `min`, `max`, `crc32` and `Rng`. A program uses it with `import std;`, or
by qualified paths such as `std::Vec`. Its source is part of the specification, which is the
language's proof that the mechanisms in this guide are enough to build real containers. A function
joins `std` when it names one very common intent, so that its name says what a loop or a `match`
would otherwise have to be read to discover; one that is only shorter, not clearer, stays out. Being
a module, it keeps its private parts private: no program can touch `Vec`'s length or buffer,
`String`'s bytes, a `HashMap`'s table or `Rc`'s count.""")
b += p("""`std` is divided into submodules by subject, and its root passes each one's items on as its
own (`export import`, §17), so `import std;` brings in everything and `std::Vec` names the same type
as `std::collections::Vec`. A program that wants one subject alone may import just that one. Four
submodules divide again, the same way: `std::crypto` into `digest`, `kdf`, `aead` and `pk`,
`std::http` into `client` and `server`, `std::database` into one submodule per database server,
`postgres` today, and `std::encoding` into one submodule per data format or encoding of bytes as
text, `json`, `hex` and `base64`. Each is
re-exported by its parent, so `sha256` is also `std::crypto::digest::sha256`, `PgConnection` is
`std::database::postgres::PgConnection` and `Json` is `std::encoding::json::Json`. One submodule is declared and not
re-exported: `std::extensions`, the area an implementation may fill with modules of its own, which the
specification leaves undefined and conformance never tests. A program reaches one only by naming it
(`import std::extensions::m;`), so its dependence on that implementation shows in its source; the
reference implementation's `std::extensions` is empty.""")
b += h3("What the library asserts, and what it does not", anchor="s21-assurance")
b += p("""A claim about `std` rests on one of four tiers, each on the one before: the language's own
guarantee (a program without `unsafe` blocks of its own has no undefined behaviour); the <em>trusted
library base</em>, the `unsafe` blocks inside `std` whose claims the implementation keeps (every one is
listed in `spec/21` §0); the conformance suite, which shows that the bodies do what its rows say on the
inputs the rows give; and, for the security-relevant modules, a <em>security profile</em>: the standard
targeted, the vectors held, what is claimed about timing, the limits on input, and what was tested
outside the suite. A green suite is evidence for the third tier and nothing more. The full table is in
`spec/21` §0 ("Security profiles"); the short form:""")
b += table(["Module", "Standard", "Constant time", "Limits on input"], [
    ["`std::crypto::digest`", "SHA-1, SHA-2, SHA-3 and SHAKE, BLAKE2b, CRC-32", "yes; `digest_eq` compares every byte", "none"],
    ["`std::crypto::kdf`", "HMAC, HKDF, PBKDF2, Argon2id", "yes, except Argon2id's data-dependent half (by design)", "Argon2id parameters are checked"],
    ["`std::crypto::aead`", "ChaCha20-Poly1305, AES-GCM", "yes (bitsliced AES, constant-time GHASH)", "key and nonce lengths are checked"],
    ["`std::crypto::pk`", "X25519, P-256/P-384, ECDSA, Ed25519, RSA", "the private operations, yes; verification, building an RSA key from its parts, and <strong>RSA key generation, no</strong>", "encodings are checked; RSA keys made from 2048 bits; no signature over SHA-1"],
    ["`std::crypto::kem`", "ML-KEM-768, ML-KEM-1024 (FIPS 203)", "yes", "lengths and the encapsulation key are checked"],
    ["`std::crypto::mldsa`", "ML-DSA-44, -65, -87 (FIPS 204)", "signing, yes, but for what the signature publishes; key generation's rejection sampling depends on the seed (by the standard)", "context at most 255 bytes; lengths are checked"],
    ["`std::crypto::lms`", "LMS/HSS verification (RFC 8554)", "not claimed (public data)", "one to eight levels"],
    ["`std::x509`", "X.509, PEM, PKCS #8 keys, ML-DSA certificates, CRLs, OCSP", "not claimed (public data)", "a chain of at most ten certificates and 100 signature checks"],
    ["`std::tls`", "TLS 1.3 client and server; ML-KEM hybrids, ML-DSA, client certificates, stapling", "the primitives'; `digest_eq` for Finished; secrets cleared", "records of at most 16 KiB (+256 encrypted); messages of at most 64 KiB (256 KiB for certificates); timeouts; a client's handshake deadline"],
    ["`std::http`", "HTTP/1.1", "—", "head 64 KiB; body `max_body` (16 MiB); `max_redirects` (10); `timeout_ms`"],
    ["`std::compress`", "DEFLATE, zlib, gzip", "—", "output at most the `max` you pass"],
    ["`std::encoding::json`", "JSON", "—", "nesting at most 512 deep; numbers are `f64`"],
    ["`std::database::postgres`", "PostgreSQL protocol 3.0, SCRAM-SHA-256", "`digest_eq` for the server signature", "messages at most 1 GiB; results at most `max_result` (16 MiB)"],
])
b += p("""Every parser in that table was also fed ten thousand mutated inputs under GCC, Clang and
AddressSanitizer, each in its own thread (the hostile-input round, D-0211): the expectation is an
`Err` or a clean `Ok` for every one, never a fault or a crash. The round found two faults, in the PEM
readers and in the HTTP client's status line, both now an `Err`.""")
b += h3("Every module and its items")
b += p("""Below is every module of `std` with every item it declares, generated from the
reference implementation's source. Names <code class="priv">in faint red</code> are not exported: they are the
module's own working parts, which a program cannot name or call, listed so that nothing in the source
is left out. Everything else is exported. An item marked <sup class="nat">n</sup> has no CobaltC body: the
compiler builds it in (`printf`, `sqrt`, `exit`, …), and its documentation is kept by hand in
`impl/std/builtins.md`. A row headed `T::` lists `T`'s
associated functions. A parent module also re-exports the submodules it lists, so their items are its
own too. Each exported name links to its entry in <a href="#stdref">the std
reference</a>, which gives its declaration, its documentation and examples.""")
b += inventory_html()
b += code("""
import std::text;
import std::io;

fn main()
{
    String s = "only text and output";
    printf("%s\\n", &s);
}
""", title="One subject at a time", expect="ok", output="only text and output\n", section="s21", slug="std-one-subject")
b += p("""This guide writes `import std;` and the short names throughout; each part below says which
submodule it lives in.""")
b += p("""<strong>The intrinsics and the text value type `str` are not part of `std`.</strong> They belong
to the language itself and need no import. This section keeps the two apart, as the specification's
tables do: the intrinsics first, then `std` at a glance, then each part of `std` in turn.""")

b += h3("Types in `std`")
b += code("""
export enum Option<T>
{
    Some(T),
    None
}

export enum Result<T, E>
{
    Ok(T),
    Err(E)
}

export struct AllocError
{
}

export struct Utf8Error
{
    export usize offset;              // where the first ill-formed sequence starts: bytes before it are UTF-8
}

export enum FileError                 // why reading or writing failed: a file, or standard input
{
    NotFound,
    Denied,
    Io,
    Utf8(Utf8Error),
    IsDirectory,                      // a directory where a file is needed
    NotDirectory,                     // a part of the path that must be a directory is not
    NoSpace,                          // the device, or the quota on it, is full
    TooManyOpen,                      // as many files open as the program or the system may have
    NotEmpty,                         // a directory to remove still holds entries
    LinkLoop,                         // symbolic links on the path loop, or chain too deep
    SameFile,                         // a copy's target is its source
    CrossDevice,                      // a rename to another file system: copy, then remove
    NameTooLong,                      // a name on the path is longer than the system allows
    InvalidName,                      // a name holding NUL, a directory renamed into itself
    NotOpenForThat,                   // a write to a file opened for reading
    ArgsTooLong                       // a command's arguments are more than the system takes
}

export enum ParseError                // why parse failed
{
    Empty,
    Invalid(usize),                   // the offset of the first byte that does not fit
    OutOfRange
}
""", title="Declared in std")

b += h3("Intrinsics: part of the language")
b += p("""Intrinsics are called like functions; their behaviour is given by rules rather than by a
body, and they need no import. Type arguments are written `name<T>(…)` where the signature needs
one. Their names are not reserved: a function or variable of your own with the same name is what the
name means, and the intrinsic is used only where there is none.""")
b += h4("Values and arithmetic")
b += table(["Intrinsic", "Purpose", "See"], [
    ["`drop(x)`", "destroy a resource now", "§07"],
    ["`wrapping_*`, `saturating_*`, `checked_*`", "alternative overflow policies", "§06"],
    ["`widen<U>`, `narrow<U>`, `checked_narrow<U>`, `narrow_wrapping<U>`, `reinterpret<U>`, `to_float<U>`, `to_int<U>`", "numeric conversions", "§06"],
    ["`count_ones(x)`, `leading_zeros(x)`, `trailing_zeros(x)`, `rotate_left(x, k)`, `rotate_right(x, k)`", "an integer's bits", "§06"],
    ["`sizeof<T>()`, `alignof<T>()`", "layout queries, in bytes", "§06, §16"],
    ["`min_value<T>()`, `max_value<T>()`", "a number type's smallest and largest value (a float's finite extremes)", "§06"],
])
b += h4("Text, slices, checks and faults")
b += table(["Intrinsic", "Purpose", "See"], [
    ["`str_len(s)`, `str_byte(s, i)`, `str_ptr(s)`", "a `str`'s byte count, one byte (bounds-checked), and the address of its bytes (safe)", "§21"],
    ["`slice_len(s)`", "a slice's number of elements (also through a reference)", "§16"],
    ["`static_assert(c)`, `static_assert(c, \"why\")`", "reject the program when the constant `c` is false", "§18"],
    ["`fault(name)`, `fault(name, msg)`", "stop with the run-time fault `diag.name` (a dynamic diagnostic, `_` for `-`, such as `index_out_of_bounds`), with `msg` if given; for code that implements containers as `std` does", "§18"],
])
b += h4("Raw memory and threads")
b += table(["Intrinsic", "Purpose", "See"], [
    ["`dangling<T>()`", "a well-aligned non-null address that must never be dereferenced; used for empty containers", "§21"],
    ["`null_rawptr<T>()`", "address 0, C's `NULL`, to pass to C or compare with; `is_null(p)` tests for it", "§20"],
    ["`rawptr_of(&x)`, `reinterpret_ptr<U>(p)`", "obtain and retype raw pointers (safe)", "§20"],
    ["`rawptr_from_address<T>(a)`, `rawptr_address(p)`", "an address as a pointer, and back (unsafe)", "§20"],
    ["`reclaim<T>(p)`, `release(p, n)`, `copy_raw(dst, src, n)`", "raw memory as objects (unsafe)", "§20"],
    ["`allocate(n, align)`, `deallocate(p, n, align)`", "raw allocation (`deallocate` is unsafe)", "§20"],
    ["`read_volatile(p)`, `write_volatile(p, v)`", "raw accesses performed exactly as written (unsafe; below)", "§20"],
    ["`Mutex::new(v)`, `lock(&m)`", "mutual exclusion", "§19"],
    ["`Atomic::new(v)`, `Atomic::fetch_add(&a, n)`", "an integer threads change without a lock", "§19"],
    ["`spawn(f, args…)`, `join(h)`", "threads", "§19"],
])
b += p("""`read_volatile(p)` and `write_volatile(p, v)` are raw accesses that the compiler must perform
exactly as written — never merged, dropped or reordered against another volatile access or a call —
for storage that changes on its own, such as a device register (D-0121). They take a `rawptr<T>` to
a plain `T`, inside `unsafe`; a `bitstruct` (§16) names the register's fields and
`Name::from_bits(read_volatile(p))` reads them.""")

b += h3("`std` at a glance")
b += p("""Everything here is an item of `std`, most of it written in CobaltC, and needs `import std;`
(or a qualified path). The containers and text types have their own parts of this section below; this
is the rest, for finding a name quickly.""")
b += h4("`Option`, `Result` and the errors")
b += table(["Function", "Purpose", "See"], [
    ["`Option::unwrap(o)`, `Option::expect(o, msg)`, `Result::unwrap(r)`, `Result::expect(r, msg)`", "the value, or the fault `diag.unwrap-failed` (with `msg`) when there is none", "§18"],
    ["`Option::unwrap_or(o, d)`, `Result::unwrap_or(r, d)`", "the value, or the default `d` when there is none", "§18"],
    ["`Option::ok_or(o, e)`", "the `Option` as a `Result`, `Err(e)` for `None`, so `?` applies to it", "§18"],
    ["`Result::ok(r)`", "the `Result` as an `Option`: `Some` of the value, `None` for an error (which is destroyed)", "§18"],
    ["`Option::is_some(&o)`, `is_none`, `Result::is_ok(&r)`, `is_err`", "which variant, without taking the value", "§18"],
    ["`Result::map_err(r, f)`", "convert a `Result`'s error type with `f`", "§18"],
    ["`FileError::text(&e)`, `ParseError::text`, `Utf8Error::text`", "a `std` error as a sentence for a person, a `str`", "§21"],
])
b += h4("Output, input and the program")
b += table(["Function", "Purpose", "See"], [
    ["`printf(\"%v\", x)`", "write a `str`, a number, a `bool`, a `String` (through `&`), a `StringView`, or an enum's variant name to standard output", "§21"],
    ["`printf(fmt, args…)`, `eprintf(fmt, args…)`, `sprintf(fmt, args…)`, `String::appendf(&mut s, fmt, args…)`", "C-style formatted output, to standard output, to standard error, as a new `String` or into one, checked when compiled", "§21"],
    ["`assert(c)`, `assert(c, fmt, args…)`", "fault with `diag.assert-failed` (and the formatted message) when `c` is false", "§18"],
    ["`flush_stdout()`", "write out what `printf` has buffered, for output watched through a pipe while the program runs", "§21"],
    ["`read_line()`", "read the next line of standard input as a `String`", "§21"],
    ["`read_all()`, `read_all_bytes()`", "the rest of standard input at once, as a `String` or as bytes", "§21"],
    ["`arg_count()`, `arg(i)`", "the number of program arguments, and argument `i` as a `String`", "§21"],
    ["`read_file(path)`, `write_file(path, text)`", "read a whole file as a `String`, or replace a file's contents; `path` and `text` are `StringView`s: a literal, or `&s` of a `String`", "§21"],
    ["`stdout_write(buf, len)`, `stdin_read(buf, len)`, `arg_bytes(i, buf, len)`", "the externs beneath them: raw bytes to standard output, from standard input, and of argument `i` (unsafe)", "§20"],
])
b += h4("Numbers")
b += table(["Function", "Purpose", "See"], [
    ["`StringView::parse<T>(&s)`", "read a whole `String` as a number of type `T`", "§21"],
    ["`min(a, b)`, `max(a, b)`", "the smaller or larger of two values of an `ordered` type (§12)", "§21"],
    ["`abs(x)`, `pow(x, n)`", "absolute value and power (`n` a `u32`) of a `number` type (§12), checked as the operators they use", "§21"],
    ["`sqrt(x)`, `floor(x)`, `ceil(x)`, `round(x)`, `trunc(x)`", "an `f32` or `f64`'s square root and its roundings to an integral value (`round`: halfway cases away from zero), exact or correctly rounded, so the same bits everywhere", "§21"],
    ["`ln(x)`, `exp(x)`, `log2(x)`, `log10(x)`, `sin(x)`, `cos(x)`, `tan(x)`, `atan2(y, x)`, `powf(x, y)`", "an `f32` or `f64`'s logarithms, exponential, trigonometry and power, from the platform's maths library (within one unit in the last place; the two operands of `atan2` and `powf` of one type)", "§21"],
])
b += p("""`abs` and `pow` are checked like the operators they use: `abs` of a signed type's minimum, or a
power that does not fit, is `diag.arith-overflow`. The floating-point functions (`std::math`) take
an `f32` or an `f64` and give the same type; an integer is converted first, `sqrt(to_float<f64>(n))`.
The logarithms, the exponential, the trigonometric functions and `powf` come from the platform's
maths library, so their last bit may differ between platforms; `sqrt` and the roundings are exact
everywhere.""")

b += h3("Text: `str`, `String`, `StringView`")
b += p("""CobaltC has three text types, which stand to each other as an array, a vector and a slice
do. A literal `"…"` is a `str`: a constant, free to copy, never freed. `String` is text you own.
`StringView` is a read-only view of text someone else owns, or of a constant.""")
b += p("""<strong>Text fits its declaration.</strong> Where the declaration says `String`, a literal is
one (this is the one place a literal allocates). Where it says `StringView`, a literal, a `str` and
`&s` of a `String` are views, and so is `&v` of a `Vec` or an array where a `slice` is declared.
Nothing turns a view or a `String` into a `str`, and a `str` variable never becomes a `String`
without `String::copy`.""")
b += p("""<strong>Write `&` on the thing you own and nowhere else:</strong> `&s` for a `String`, `&v` for a
`Vec`; a view, a slice, a `str`, a literal or a reference you already hold is passed as it is.
`[lo..hi]` is written only where a part is meant: `&s[2..5]`, never `&s[0..$]` for the whole.""")
b += p("""All three compare with `==` and `<` by their bytes, in any combination. Functions that read
text take a `StringView`; a `String`-keyed map is asked with any text and allocates only when it
inserts.""")
b += code(CHECK_STD + """
fn shout(StringView t) : String
{
    String out = StringView::to_ascii_upper(t);
    String::append(&mut out, "!");
    out
}

fn main()
{
    str fixed = "ready";                      // a constant
    String owned = "set";                     // a literal where a String is declared: one copy, owned
    StringView part = &owned[0..2];           // a view of part of it
    HashMap<String, i32> seen = HashMap::new();
    HashMap::insert(&mut seen, "go", 1);
    printf("%v %v %v %v\\n", &shout(fixed), &shout(&owned), &shout(part), HashMap::contains(&seen, "go"));
    printf("%v %v\\n", fixed == "ready", &owned < "tea");
}
""", title="The three text types in one program", expect="ok", output="READY! SET! SE! true\ntrue true\n", section="s21", slug="text-three-types")

b += h3("`str`")
b += p("""<strong>`str` is a text constant, `String` is text you own.</strong> Fixed text you write in
your program is a `str`; text you build, receive or keep ownership of is a `String` (below). The
end of this section compares them side by side.""")
b += p("""A string literal `"…"` is a value of type `str`: a sequence of bytes that is valid UTF-8
by construction, because the literal syntax has no way to write an arbitrary byte. A `str` is not a
reference and not a resource. It behaves exactly like an integer: copying it is free, nothing owns
it, nothing frees it, and you can pass it, store it in a struct or a `Vec<str>`, compare it with
`==`, and hand it to another thread without any annotation. Its bytes are reached with `str_len`
and `str_byte`; `&t[lo..hi]` is a `StringView` of part of it, which never ends. Escapes are `\\n \\r \\t \\0 \\\\ \\"` and
`\\u{…}` for a Unicode scalar value; a literal must close on its own line. Adjacent literals are
one literal, as in C, so longer text is written a line at a time: `"one\\n" "two\\n"` is the
single `str` `"one\\ntwo\\n"`, and a long `printf` format can be split the same way.""")
b += p("""`printf("%v", s)` writes a `str` to standard output. It prints numbers, `bool` and `String`
too (see "Printing: `printf`" below). The `unsafe` block that reaches the `stdout_write` extern is inside `std`, so a
program that only prints never writes `unsafe` itself.""")
b += code(CHECK_STD + """
struct Named
{
    str name;
    i32 n;
}

fn shout(StringView s)               // a reader of text takes a view; a str is one
{
    printf("%v!\\n", s);
}

fn main()
{
    str greeting = "hello";
    str again = greeting;             // copied, not moved: greeting stays valid
    assert(str_len(greeting) == 5);
    assert(str_byte(greeting, 0) == 104);
    assert(greeting == again);
    static_assert("caf\\u{e9}" != "cafe");     // \\u{e9} is é, two bytes
    assert(str_len("caf\\u{e9}") == 5);
    auto named = Named { .name = greeting, .n = 1 };
    auto copy = named;                // a struct of plain values is plain
    assert(copy.name == "hello");
    Vec<str> words = Vec::new();
    Vec::push(&mut words, greeting);
    Vec::push(&mut words, "world");
    shout(words[1]);
    printf("%v\\n", greeting);
}
""", title="str values", expect="ok", output="world!\nhello\n", section="s21", slug="str")
b += code("""
fn main()
{
    str s = "hi";
    u8 b = str_byte(s, 2);            // ✗ diag.index-out-of-bounds (dynamic): two bytes, 0 and 1
}
""", title="str_byte is bounds-checked", expect="diag.index-out-of-bounds", section="s21", slug="str-oob")
b += p("""A byte literal `b"…"` is different: it is an `array<u8, N>`, exactly the array you
would have written by hand, and admits `\\xNN` for any byte value (and only ASCII characters
otherwise). Use it where bytes are the honest type, such as data handed to `stdout_write` or to a
validator. Where a `slice<u8, shared>` is declared it is a slice of bytes that live as long as the
program, as any array literal written out as literals is (D-0314): a binding, a struct's field or
an argument can hold a magic number or a table without a named constant. A byte literal holds at least one byte: `b""` is a syntax error, and no bytes are `&Vec::new()` where a slice is wanted (or `Vec::new()` where a `Vec<u8>` is). A named constant's
parts are borrowed the same way, `&K[0..2]`. A borrowed literal given where a shared slice is taken,
`&[1, 2, 3]`, has the slice's element type as well (`[Coerce-Slice-Literal-Borrowed]`, D-0344): `Vec<u8> v = Vec::from_slice(&[1, 2, 3]);`
makes three bytes, and an element that does not fit, `&[1, 300]`, is refused.""")
b += code(CHECK_STD + """
const array<u8, 4> ELF = b"\\x7fELF";

struct Format
{
    str name;
    slice<u8, shared> magic;
}

fn starts_with(slice<u8, shared> data, slice<u8, shared> magic) : bool
{
    if (slice_len(data) < slice_len(magic))
    {
        return false;
    }
    foreach (i in 0..slice_len(magic))
    {
        if (data[i] != magic[i])
        {
            return false;
        }
    }
    true
}

fn main()
{
    array<Format, 2> known = [
        Format { .name = "zip", .magic = b"PK\\x03\\x04" },
        Format { .name = "elf", .magic = &ELF },
    ];
    slice<u8, shared> file = b"PK\\x03\\x04rest";
    foreach (f in &known)
    {
        printf("%v %v\\n", f.name, starts_with(file, f.magic));
    }
}
""", title="Static bytes where a slice is declared", expect="ok", output="zip true\nelf false\n", section="s21", slug="byte-literal-slice")

b += h3("`Vec<T>`")
b += p("""<em>In `std::collections`.</em>""")
b += p("""A growable array with a raw buffer, a length and a capacity. It is a `resource` whose
destructor destroys each element and frees the buffer. A plain element is copied when read
(`v[i]`); a resource element is only borrowed, or moved out by `pop` or `remove`, never copied (so
`Vec<Vec<i32>>` works without any special support).""")
b += table(["Function", "Signature", "Notes"], [
    ["`Vec::new`", "`() : Vec<T>`", "`T` from the expected type or written `Vec<i32>::new()`; allocates nothing"],
    ["`Vec::len`", "`(ref<Vec<T>, shared>) : usize`", ""],
    ["`Vec::push`", "`(ref<Vec<T>, exclusive>, T)`", "moves a resource element in; grows 0 → 4 → 8 → …, which relocates elements"],
    ["`Vec::reserve`", "`(ref<Vec<T>, exclusive>, usize n)`", "room for `n` more elements, so the next `n` pushes do not grow it; the elements are unchanged (D-0129)"],
    ["`Vec::pop`", "`(ref<Vec<T>, exclusive>) : Option<T>`", "`None` when empty; moves a resource element out"],
    ["`Vec::insert`", "`(ref<Vec<T>, exclusive>, usize i, T)`", "puts the value at `i` (`i ≤ len`), moving the later elements up one"],
    ["`Vec::remove`", "`(ref<Vec<T>, exclusive>, usize i) : T`", "takes the element at `i` out, moving the later elements down one"],
    ["`Vec::swap_remove`", "`(ref<Vec<T>, exclusive>, usize i) : T`", "takes the element at `i` out and moves the last element into its place: no other element moves, the order is not kept"],
    ["`Vec::retain`", "`(ref<Vec<T>, exclusive>, fn(ref<T, shared>) : bool keep)`", "keeps the elements `keep` accepts, in order, and destroys the rest (D-0181)"],
    ["`Vec::dedup`", "`(ref<Vec<T>, exclusive>)`", "removes each element equal to the one before it, so a sorted `Vec` keeps one of each value (`T` must be `eq`, D-0181)"],
    ["`Vec::index_shared`", "`(ref<Vec<T>, shared>, usize) : ref<T, shared>`", "bounds-checked: `diag.index-out-of-bounds`"],
    ["`Vec::index_exclusive`", "`(ref<Vec<T>, exclusive>, usize) : ref<T, exclusive>`", "as above, for writing"],
    ["`v[i]`, `&v[i..j]`", "indexing and slicing (§16)", "`v[i]` reads through `index_shared`, writes through `index_exclusive`; `$` is `Vec::len(&v)`"],
    ["`Vec::clear`", "`(ref<Vec<T>, exclusive>)`", "destroys every element, first to last; keeps the buffer for reuse"],
    ["`Vec::truncate`", "`(ref<Vec<T>, exclusive>, usize n)`", "keeps the first `n` elements and destroys the rest, last first; `n` past the length changes nothing"],
    ["`Vec::clone`", "`(ref<Vec<T: clone>, shared>) : Vec<T>`", "a copy, element by element, each by `clone` (§12): `Vec<String>`, `Vec<Vec<u8>>`, …"],
    ["`Vec::clone_by`", "`(ref<Vec<T>, shared>, fn(ref<T, shared>) : T) : Vec<T>`", "a copy made by the function, one element at a time, when the copy wanted is not the type's own `clone`"],
    ["`Vec::from_slice`", "`(slice<T: clone, shared>) : Vec<T>`", "a new `Vec` of the slice's elements, each by `clone`: `Vec::from_slice(&bytes[4..$])`"],
    ["`Vec::filled`", "`(usize n, T x) : Vec<T>`", "`n` copies of `x` by `clone`: `Vec::filled(80, b' ')`, `Vec::filled(3, Vec::filled(4, 0: u8))`; `T: clone`"],
    ["`Vec::from_fn`", "`(usize n, fn(usize) : T) : Vec<T>`", "`f(0)`, `f(1)`, …, `f(n - 1)`, any `T`: a grid is `Vec::from_fn(rows, [](usize r) : Vec<u8> { Vec::filled(cols, 0) })`"],
    ["`Vec::append`", "`(ref<Vec<T>, exclusive>, Vec<T> b)`", "moves `b`'s elements onto the end, in order; `b` is consumed"],
    ["`Vec::split_off`", "`(ref<Vec<T>, exclusive>, usize at) : Vec<T>`", "moves the elements from `at` on into a new `Vec`, in order; `v` keeps the first `at`; any `T`, resources included; `at > len` is `diag.index-out-of-bounds`"],
    ["`Vec::drain_range`", "`(ref<Vec<T>, exclusive>, usize lo, usize hi) : Vec<T>`", "removes the elements `lo` up to `hi` and returns them in a new `Vec`; the later ones move down; any `T`; `lo <= hi <= len` required"],
    ["`Vec::extend_from`", "`(ref<Vec<T>, exclusive>, slice<T, shared>)`", "copies a slice's elements onto the end by `clone`: `Vec::extend_from(&mut out, &bytes)`; `T: clone`"],
    ["`Vec::position`", "`(ref<Vec<T>, shared>, fn(ref<T, shared>) : bool) : Option<usize>`", "the first index whose element satisfies the test, or `None`; a closure may capture the key it looks for"],
    ["`Vec::index_of`, `Vec::contains`", "`(ref<Vec<T>, shared>, ref<T, shared>) : Option<usize>` / `: bool`", "the first index equal to the value, or whether there is one; `T: eq` — a number, `bool`, `str`, `String`, or a struct or enum of integers, `bool`s and text, with no float field (D-0271); a struct with a float field takes `position`"],
    ["`Vec::reverse`", "`(ref<Vec<T>, exclusive>)`", "the order inverted in place, by swaps; nothing is destroyed"],
    ["`slice_cmp`, `slice_less`", "`(slice<T, shared>, slice<T, shared>) : i32` / `: bool`", "the lexicographic order of two slices of numbers (`T: ordered`): -1, 0 or 1; a prefix goes first. `<` does not compare slices or vectors; `Vec::sort_by(&mut keys, [](ref<Vec<u8>, shared> x, ref<Vec<u8>, shared> y) : bool { slice_less(x, y) })` sorts `Vec<u8>` keys"],
    ["`slice_eq`", "`(slice<T, shared>, slice<T, shared>) : bool`", "the same length and equal elements in order; `T: eq`. `==` does not compare vectors (they are resources): `slice_eq(&a, &b)`"],
    ["`Vec::push_le(&mut v, x)`, `Vec::push_be`", "`(ref<Vec<u8>, exclusive>, T: integer)`", "`x`'s bytes onto a byte `Vec`, least (`le`) or most (`be`) significant first; any width, signed as two's complement (D-0119)"],
    ["`read_le<T>(&v, at)`, `read_be<T>`", "`(slice<u8, shared>, usize) : T`", "the `T` whose bytes start at `at`; `diag.index-out-of-bounds` when fewer than `sizeof<T>()` remain"],
    ["`crc32(&v)`", "`(slice<u8, shared>) : u32`", "CRC-32/IEEE, the checksum of zlib, gzip and PNG; `crc32` of `\"123456789\"`'s bytes is `0xCBF43926` (§21 of the specification writes the algorithm out)"],
])
b += p("""When you know how many elements are coming, say so first: `Vec::reserve(&mut v, n)`
makes room for `n` more at once, so filling the `Vec` allocates and copies once instead of every
time it doubles. `String::reserve(&mut s, n)` does the same for bytes. Neither changes what the
program computes: no function reports a capacity, the length and the elements stay as they were,
and reserving room that is already there does nothing. Like a `push` that grows, a `reserve` that
grows moves the elements, so a reference into the old cells is stale afterwards. `std`'s own
builders (`String::copy`, `String::clone`, `Vec::from_slice`) already reserve what they
need.""")
b += code(CHECK_STD + """
fn main()
{
    Vec<u32> squares = Vec::new();
    Vec::reserve(&mut squares, 1000);         // one allocation for all of them
    foreach (i in 0..1000: u32)
    {
        Vec::push(&mut squares, i * i);
    }
    assert(Vec::len(&squares) == 1000 && squares[999] == 998001);

    String line = String::new();
    String::reserve(&mut line, 80);
    foreach (i in 0..10)
    {
        String::append(&mut line, "-=-=-=-=");
    }
    assert(StringView::len(&line) == 80);
}
""", title="Room in advance", expect="ok", section="s21", slug="reserve")
b += code(CHECK_STD + """
fn main()
{
    Vec<i32> v = Vec::new();
    foreach (i in 0..9: i32)          // crosses two growth boundaries (4 and 8)
    {
        Vec::push(&mut v, i * i);
    }
    assert(Vec::len(&v) == 9);
    assert(*Vec::index_shared(&v, 8) == 64);
    {
        auto slot = Vec::index_exclusive(&mut v, 0);
        *slot = 100;                  // write through an exclusive element reference
    }                                 // slot must be gone before v is borrowed again
    assert(*Vec::index_shared(&v, 0) == 100);
    match (Vec::pop(&mut v))
    {
        Some(x) :
        {
            assert(x == 64);
        },
        None    :
        {
            assert(false, "unreachable");
        },
    }
    Vec<Vec<i32>> nested = Vec::new();
    Vec::push(&mut nested, v);        // v moves into the outer Vec
    assert(Vec::len(Vec::index_shared(&nested, 0)) == 8);
}                                     // nested is destroyed: each inner Vec, then the outer buffer
""", title="Using Vec", expect="ok", section="s21", slug="vec")
b += code("""
import std;

fn main()
{
    Vec<i32> v = Vec::new();
    Vec::push(&mut v, 1);
    Vec::index_shared(&v, 5);         // ✗ diag.index-out-of-bounds (dynamic)
}
""", title="Vec bounds", expect="diag.index-out-of-bounds", section="s21", slug="vec-oob")
b += p("""The helpers of D-0112 name the loops programs kept writing: filling, building by index,
joining, searching and reversing. `filled` and `extend_from` copy plain elements; `from_fn` and
`append` are the forms for resources.""")
b += code(CHECK_STD + """
fn main()
{
    Vec<u8> row = Vec::filled(4, b'.');                                   // "...."
    Vec<Vec<u8>> grid = Vec::from_fn(3, [](usize r) : Vec<u8> { Vec::filled(4, b'.') });
    grid[1][2] = b'#';
    Vec<String> names = Vec::from_fn(3, [](usize i) : String { sprintf("n%d", i) });

    Vec<String> more = Vec::new();
    Vec::push(&mut more, "x");
    Vec::append(&mut names, more);                                        // more is consumed
    Vec::extend_from(&mut row, &grid[1]);                           // copies bytes
    assert(Vec::len(&names) == 4 && Vec::len(&row) == 8 && row[6] == b'#');

    String key = "n1";
    assert(Vec::index_of(&names, &key) == Some(1));
    assert(Vec::contains(&row, b'#') && !Vec::contains(&row, b'?'));
    assert(Vec::position(&names, [key](ref<String, shared> s) : bool { *s == key }) == Some(1));
    Vec::reverse(&mut names);
    assert(names[0] == "x");
}
""", title="Filling, joining, searching, reversing", expect="ok", section="s21", slug="vec-helpers")
b += p("""A `String` in hand is searched and split by the `StringView` functions: `&s` is its view wherever a
`StringView` is declared (D-0302), so `StringView::find(&s, t)`, `starts_with`, `ends_with`, `contains`, `replace`,
`trim` and `split` take it as it is. And a map keyed by `String` can be asked with a literal: where a
`ref<String, shared>` is declared, a literal (or any `str`) is a reference to a `String` of its text that
never ends, so `HashMap::get(&m, "apple")`, `contains` and `remove` find the entry a `String` of the same
text would, without building one (D-0308).""")
b += code(CHECK_STD + """
fn main()
{
    String line = "  name = Ada, born = 1815  ";
    assert(StringView::trim(&line) == "name = Ada, born = 1815");
    assert(StringView::find(&line, "born") == Some(14) && StringView::ends_with(&line, "  "));

    HashMap<String, i64> fields = HashMap::new();
    foreach (part in StringView::split(&line, ","))
    {
        Vec<StringView> kv = StringView::split(part, "=");
        match (StringView::parse<i64>(StringView::trim(kv[1])))
        {
            Ok(n)  : { HashMap::insert(&mut fields, String::copy(StringView::trim(kv[0])), n); },
            Err(_) : {},
        }
    }
    assert(HashMap::contains(&fields, "born") && !HashMap::contains(&fields, "name"));
    match (HashMap::get(&fields, "born"))
    {
        Some(y) : assert(*y == 1815),
        None    : assert(false),
    }
    assert(HashMap::remove(&mut fields, "born") == Some(1815) && HashMap::len(&fields) == 0);
}
""", title="Text and maps without extra Strings", expect="ok", section="s21", slug="str-lookups")
b += p("""Binary data: `Vec::push_le` and `Vec::push_be` write an integer's bytes in a fixed order and
`read_le`/`read_be` read them back, so a file header or a network message never spells a shift by
hand; all four are in `std::collections`. `crc32`, the CRC-32/IEEE checksum those formats use
(D-0119), is in `std::crypto` beside the hashes, but it only catches accidents: anyone can make
data with a chosen CRC, so use a hash or a MAC against tampering (D-0177). A `bitstruct` (§16)
crosses into bytes the same way, through `Name::bits(v)`.""")
b += code(CHECK_STD + """
fn main()
{
    Vec<u8> header = Vec::new();
    Vec::push_be(&mut header, 0x89504E47: u32);          // a PNG signature's first four bytes, big-endian
    Vec::push_le(&mut header, 640: u16);                 // a little-endian width
    Vec::push_le(&mut header, -1: i8);
    assert(Vec::len(&header) == 7 && header[0] == 0x89 && header[4] == 0x80 && header[5] == 2);
    assert(read_be<u32>(&header, 0) == 0x89504E47 && read_le<u16>(&header, 4) == 640);
    assert(read_le<i8>(&header, 6) == -1);
    String text = "123456789";
    assert(crc32(StringView::as_bytes(&text)) == 0xCBF43926);
}
""", title="Bytes in a fixed order, and a checksum", expect="ok", section="s21", slug="bytes-crc32")
b += p("""A `Vec` can hold references. While it does, they count as live borrows: the referent
cannot be written past them, and a stored `&mut` is the only way in until the element is popped or
the `Vec` is destroyed.""")
b += code(CHECK_STD + """
fn main()
{
    i32 a = 10;
    i32 x = 1;
    Vec<ref<i32, shared>> readers = Vec::new();
    Vec::push(&mut readers, &a);
    assert(*readers[0] == 10);

    Vec<ref<i32, exclusive>> writers = Vec::new();
    Vec::push(&mut writers, &mut x);
    *writers[0] = 7;                                 // write through the stored reference
    Vec::pop(&mut writers);                          // the Vec lets go of it
    assert(x == 7);
    x = 8;                                           // x is free again
}
""", title="A Vec of references", expect="ok", section="s21", slug="vec-refs")
b += code("""
import std;

fn main()
{
    i32 x = 1;
    Vec<ref<i32, exclusive>> writers = Vec::new();
    Vec::push(&mut writers, &mut x);
    x = 5;                            // ✗ diag.aliasing-conflict: the Vec still holds &mut x
    *writers[0] = 7;                  //   and is used again here
}
""", title="Writing past a stored borrow", expect="diag.aliasing-conflict", section="s21", slug="vec-refs-conflict")
b += note("""`Vec::push` is written in CobaltC: a `resource struct` with a `rawptr<T>`, an
`unsafe` write of the new element at `ptr + len`, and a private `grow` that calls `allocate`,
`copy_raw` and `deallocate`. Reading it in the specification is the best way to see how the
pieces of §07 and §20 fit together.""", kind="tip")

b += h3("Random numbers")
b += p("""<em>In `std::random`.</em>""")
b += p("""`Rng` is a general-purpose pseudo-random generator — for simulations, games, sampling,
randomised tests, shuffling — whose sequence the specification fixes (xoshiro256** seeded through
splitmix64, `spec/21` `[Rng]`, so a test in another language can reproduce it), so a program that seeds it
with a constant prints the same numbers on every machine; seed it with
`Rng::from_os()` for a fresh sequence each run. `below(&mut r, n)` is unbiased, `unit_f64` is in `[0, 1)`.
It is <strong>not suitable for cryptographic purposes</strong>: its output is predictable from a few values, so
never use it for keys, tokens, nonces, passwords, or anything an adversary must not guess (D-0120).""")
b += table(["Function", "Does"], [
    ["`Rng::new(s)`, `Rng::next_u64(&mut r)`, `Rng::below(&mut r, n)`, `Rng::unit_f64(&mut r)`", "a general-purpose pseudo-random generator (xoshiro256**, fixed by the specification): the same seed gives the same numbers everywhere; `below` is unbiased in `0 .. n`. It is not suitable for cryptographic purposes — keys, tokens, nonces, anything an adversary must not predict (D-0120)"],
    ["`Rng::shuffle(&mut r, &mut v)`, `uuid_v4()`", "a slice put in random order (Fisher-Yates; the same seed, the same order everywhere); a version-4 UUID as text, from the operating system's secure source (D-0181)"],
])
b += code(CHECK_STD + """
fn main()
{
    Rng r = Rng::new(42);
    assert(Rng::next_u64(&mut r) == 1546998764402558742);      // the specification's check value
    Rng dice = Rng::new(7);
    u64 total = 0;
    foreach (k in 0..100)
    {
        total += Rng::below(&mut dice, 6) + 1;                  // a die: 1 .. 6
    }
    assert(total >= 100 && total <= 600);
    f64 x = Rng::unit_f64(&mut dice);
    assert(x >= 0.0 && x < 1.0);
}
""", title="A reproducible random sequence", expect="ok", section="s21", slug="rng")
b += p("""For anything secret, take bytes from the operating system's cryptographically secure source
instead (`std::random`): `os_random_bytes(&mut buf)` fills a slice, `os_random_u64()` gives one
number. These are what keys, session tokens and nonces are made of. `Rng::from_os()` seeds an `Rng`
from them, which makes its sequence differ between runs but not secret: the sequence is still
`Rng`'s. Every system `cobc` compiles for has such a source; if one did not, the call would be the
fault `diag.entropy-unavailable`, never a quiet fall back to the clock.""")
b += code(CHECK_STD + """
fn main()
{
    Vec<u8> token = Vec::filled(16, 0: u8);
    os_random_bytes(&mut token);
    String hex = String::new();
    foreach (byte in &token)
    {
        String::appendf(&mut hex, "%02x", *byte);
    }
    assert(StringView::len(&hex) == 32);
    Rng shuffle = Rng::from_os();                    // differs each run; not for secrets
    assert(Rng::below(&mut shuffle, 52) < 52);
}
""", title="A session token", expect="ok", section="s21", slug="os-random")
b += h3("`String`")
b += p("""<em>In `std::text`.</em>""")
b += p("""A `String` is a `Vec<u8>` that is known to be valid UTF-8: owned, heap-allocated text,
a resource. `String::new()` makes an empty one, `String::copy` copies any text (a `str`
value, a view, a part of a text; valid already, so nothing is checked), `String::clone(&s)` copies a
whole `String`, and `String::from_utf8` validates bytes that came from anywhere else. Owned text from
a literal is the literal itself, wherever a `String` is declared or fixed: `String s = "text";`,
`s = "text";`, a struct literal's `String` field, an argument whose parameter is a `String`, the value
a function or a closure declared `: String` returns, `Some("text")` where an `Option<String>` is
expected, an element of an `array<String, N>` (D-0149, D-0304), and a literal argument whose generic
parameter the other arguments make a `String`: `Result::unwrap_or(arg(0), "default")`,
`Vec::push(&mut names, "x")` for a `Vec<String>` (D-0162). That is the one place a literal
allocates, and the word `String` in a declaration nearby says so; a `str` <em>variable</em> is never
made a `String` without `String::copy`, and `auto s = "text";` is a `str`. (`String::from_str`,
which wrote the same thing a second way, was removed, D-0305.) It changes only through functions that keep it valid UTF-8 — `append` and
`appendf` add text, `push_ascii` an ASCII byte, `truncate` cuts at a character boundary, `clear`
empties it — so the guarantee holds for its whole life. `from_utf8` is the trust-transition pattern of §20 in
miniature.""")
b += table(["Function", "Signature"], [
    ["`String::new`", "`() : String` (empty)"],
    ["`String::from_utf8`", "`(Vec<u8>) : Result<String, Utf8Error>`"],
    ["`StringView::from_utf8`", "`(slice<u8, shared>) : Result<StringView, Utf8Error>` -- the same check, and a view of the bytes instead of a copy"],
    ["`String::into_bytes`", "`(String) : Vec<u8>` (gives the bytes back, consuming the string)"],
    ["`String::append`", "`(ref<String, exclusive>, T)` for any `T` `%v` takes: adds what `printf(\"%v\", x)` would write"],
    ["`String::clone`", "`(ref<String, shared>) : String` (a copy with the same bytes)"],
    ["`String::reserve`", "`(ref<String, exclusive>, usize n)`: room for `n` more bytes; the text is unchanged (D-0129)"],
    ["`a == b`, `a < b`", "any two texts, of any of the three types, compared by their bytes (`s == \"x\"`, `s < v`, `t == s`), a `String` borrowed for it, not moved"],
    ["`String::less`, `StringView::less`", "`(ref<String, shared>, ref<String, shared>) : bool`: byte order, a prefix first, as `a < b` (§12); `Vec::sort(&mut v)` sorts text"],
    ["`StringView::to_ascii_lower`, `StringView::to_ascii_upper`", "`(ref<String, shared>) : String`: a copy with ASCII letters changed; other bytes as they are"],
    ["`String::truncate`", "`(ref<String, exclusive>, usize n)`: keeps the first `n` bytes (`n` at or beyond the length changes nothing); `n` inside a character faults `diag.not-char-boundary`"],
    ["`String::push_ascii`", "`(ref<String, exclusive>, u8)`: adds one ASCII byte; one of 128 or more faults `diag.not-ascii`"],
    ["`String::clear`", "`(ref<String, exclusive>)` (empties it, keeping the buffer)"],
])
b += p("""For bytes, `std` has the ASCII tests and conversions a parser needs: `ascii_is_digit(b)`,
`ascii_is_alpha`, `ascii_is_alnum`, `ascii_is_upper`, `ascii_is_lower`, `ascii_is_space` (a space,
tab, newline, carriage return, vertical tab or form feed) take a `u8` and give a `bool`;
`ascii_to_lower(b)` and `ascii_to_upper(b)` give the `u8` with an ASCII letter's case changed.
Unicode case is not provided.""")
b += code(CHECK_STD + """
fn main()
{
    assert(ascii_is_digit(b'7') && !ascii_is_alpha(b'7') && ascii_is_space(b'\\t'));
    assert(ascii_to_upper(b'q') == b'Q');
    String shout = StringView::to_ascii_upper(&String::copy("caf\\u{e9} au lait"));
    assert(shout == "CAF\\u{e9} AU LAIT");
}
""", title="ASCII helpers", expect="ok", section="s21", slug="ascii")
b += code(CHECK_STD + """
fn main()
{
    String owned = "caf\\u{e9}";                      // a str's bytes, copied; no validation needed
    assert(StringView::len(&owned) == 5);                // 5 bytes: é is two of them
    assert(StringView::char_count(&owned) == 4);         // but 4 characters
    assert(Vec::len(&StringView::chars(&owned)) == 4);   // each a view of its bytes

    Vec<u8> good = Vec::new();
    Vec::push(&mut good, 226);        // the three bytes of U+20AC, the euro sign
    Vec::push(&mut good, 130);
    Vec::push(&mut good, 172);
    String s = match (String::from_utf8(good))     // good moves in
    {
        Ok(v)  : v,
        Err(_) :
        {
            return;
        },
    };
    assert(StringView::len(&s) == 3);
    Vec<u8> back = String::into_bytes(s);          // and out again
    assert(Vec::len(&back) == 3);

    Vec<u8> bad = Vec::new();
    Vec::push(&mut bad, 226);         // a truncated sequence
    Vec::push(&mut bad, 130);
    match (String::from_utf8(bad))
    {
        Ok(_)  :
        {
            assert(false, "unreachable");
        },
        Err(e) :
        {
            assert(e.offset == 0);
        },
    }
}
""", title="Validating bytes into a String", expect="ok", section="s21", slug="string")

b += h3("`StringView`: part of a `String`, without copying")
b += p("""<em>In `std::text`.</em>""")
b += p("""`&s[i..j]` on a `String` gives a `StringView`: a read-only view of the bytes `i` to `j`,
with no copy. Positions are byte positions, `$` is the length, and both ends must fall on a
character boundary (cutting through a multi-byte character is `diag.not-char-boundary`). A view
prints with `%s`, compares with `==` to another view or a `str`, and can be sliced again,
`&v[1..$]`. It borrows its `String` exactly as a slice borrows a `Vec`: while the view lives, the
`String` cannot be changed, and a view cannot outlive it. `String::copy(v)` copies it into a
`String` of its own when it must.""")
b += table(["Function", "Result"], [
    ["`StringView::len(v)`", "its length in bytes"],
    ["`StringView::of(t)`", "a view of a `str` `t`; a literal where a view is expected is one already (D-0134)"],
    ["`StringView::as_bytes(v)`", "the view's bytes as a `slice<u8, shared>`, not a copy: what a hash, a MAC or a socket write takes (D-0163)"],
    ["`StringView::find(v, t)`", "`Option<usize>`: where the text of the view `t` first occurs"],
    ["`StringView::starts_with(v, t)`, `ends_with`", "`bool`"],
    ["`StringView::trim(v)`, `trim_start`, `trim_end`", "the view without ASCII white space at its ends"],
    ["`StringView::split(v, \",\")`", "a `Vec<StringView>` of the parts, each a view of the same `String`"],
    ["`StringView::chars(v)`", "a `Vec<StringView>` of its characters, in order, one view each (D-0128)"],
    ["`StringView::char_count(v)`", "how many characters it holds (`len` counts bytes; D-0193)"],
    ["`StringView::contains(v, t)`", "`bool`: whether the text of `t` occurs in `v` (D-0139)"],
    ["`StringView::replace(v, from, to)`", "a new `String`: `v` with every occurrence of `from` replaced by `to`, left to right, no overlap; an empty `from` occurs nowhere"],
    ["`StringView::join(&parts, sep)`, `String::join(&strings, sep)`", "a new `String`: the parts with `sep` between each two; the inverse of `split`"],
    ["`StringView::parse<T>(v)`", "a number of type `T`, the whole text or an error; `StringView::parse<T>(&s)` for a `String`"],
    ["`String::copy(v)`, `String::append(&mut s, v)`", "the text copied into a `String`"],
    ["`StringView::find(&s, t)` and the rest, for a `String s`", "`&s` is the view of `s` where a `StringView` is declared (D-0302), so each `StringView::` function takes a `String` as `&s`; `&s` is that view where nothing declares one. The `String::` copies of these functions were removed (D-0306), and `String::len`, `chars`, `char_count`, `code_point` and `parse` were removed too (D-0308): `StringView::len(&s)` and the rest"],
])
b += p("""Text that a function only reads is a `StringView` throughout `std`: a file's path, the text
to search for, the text to write (D-0134). A `String` passes `&s`: where a `StringView` is
declared, `&s` is its whole-string view, `&s[0..$]` (D-0302), and a `ref<String, shared>` in hand
passes itself the same way. A literal passes itself: a `str` literal where a `StringView` is expected
is a view of it, and since a `str` never ends, neither does the view; so does a `str` held in a
variable (`StringView::of(t)` spelled out). The borrow is still written: `&mut s` is not a view, and
a `String` by value is not one either. (`split`'s separator is text too: `split` returns views of its
first argument alone, and its declaration says so with `from v`, §10.)""")
b += code(CHECK_STD + """
fn main()
{
    String text = "the cat sat on the mat";
    String word = "sat";
    assert(StringView::find(&text, &word) == Some(8));         // a String to search for
    assert(StringView::find(&text, "mat") == Some(19));        // a literal: already a view
    str w = "on";
    assert(StringView::find(&text, w) == Some(12));        // a str: a view of it
    StringView label = "fixed";                            // a view of a literal, for the whole run
    printf("%s %d\\n", label, StringView::len(label));
}
""", title="Views of a String, of a literal, of a str", expect="ok", output="fixed 5\n", section="s21", slug="views-of-text")
b += code(CHECK_STD + """
// The first word of a line: a view into the line itself.
fn first_word(ref<String, shared> s) : StringView
{
    StringView t = StringView::trim(s);
    match (StringView::find(t, " "))
    {
        Some(i) : &t[0..i],
        None    : t,
    }
}

fn main()
{
    String line = "  set width=80, height = 24  ";
    assert(first_word(&line) == "set");

    StringView args = StringView::trim(&line[6..$]);     // "width=80, height = 24"
    i64 area = 1;
    foreach (field in StringView::split(args, ","))
    {
        match (StringView::find(field, "="))
        {
            Some(eq) :
            {
                StringView value = StringView::trim(&field[eq + 1..$]);
                match (StringView::parse<i64>(value))
                {
                    Ok(n)  : { area *= n; },
                    Err(_) : { assert(false, "unreachable"); },
                }
            },
            None     : { assert(false, "unreachable"); },
        }
    }
    assert(area == 1920);
    printf("%s -> %d\\n", args, area);
}
""", title="Reading fields out of a line", expect="ok", output="width=80, height = 24 -> 1920\n", section="s21", slug="stringview")
b += p("""Three questions come up so often that they have their own names (D-0139). `contains` is
`find` with a yes-or-no answer. `replace` makes a new `String` with every occurrence of one text
replaced by another, scanning left to right so occurrences never overlap; the empty text occurs
nowhere, so replacing it changes nothing. `join` is the inverse of `split`: the parts with a
separator between each two, from a slice of views (what `split` gives) or a slice of `String`s
(what a program builds). Each takes its texts as `StringView`s, so a literal, a `String` as `&s`
and another view all serve.""")
b += code(CHECK_STD + """
fn main()
{
    String path = "/usr/local/lib/cobaltc";
    assert(StringView::contains(&path, "/local/") && !StringView::contains(&path, "bin"));

    String windows = StringView::replace(&path, "/", "\\\\");          // a new String; path unchanged
    printf("%s\\n", &windows);
    String aaa = "aaa";
    printf("%s\\n", &StringView::replace(&aaa, "aa", "b"));            // left to right, no overlap: "ba"

    Vec<StringView> parts = StringView::split(&path, "/");          // "", "usr", "local", "lib", "cobaltc"
    printf("%s\\n", &StringView::join(&parts[1..$], " > "));
    assert(StringView::join(&parts, "/") == path);        // join undoes split

    Vec<String> names = Vec::new();
    Vec::push(&mut names, "ada");
    Vec::push(&mut names, "grace");
    printf("%s\\n", &String::join(&names, ", "));
}
""", title="contains, replace and join", expect="ok", output="\\usr\\local\\lib\\cobaltc\nba\nusr > local > lib > cobaltc\nada, grace\n", section="s21", slug="string-replace-join")
b += code(CHECK_STD + """
fn main()
{
    String name = "ada";
    StringView v = &name;
    String::push_ascii(&mut name, b'!');   // ✗ diag.aliasing-conflict (static): v still views name
    assert(v == "ada");
}
""", title="The viewed String cannot change", expect="diag.aliasing-conflict", section="s21", slug="stringview-held")
b += h4("Going through the characters")
b += p("""`foreach` does not take a `String` itself, and there is no `char` type; `StringView::chars(&s)`
gives the characters instead: a `Vec<StringView>`, one view per character, in order. A character is
one to four bytes of UTF-8 (`é` is two, most emoji four), so `Vec::len` of it counts characters where
`StringView::len` counts bytes. Each view is text like any other: it prints, compares with `==` to a
`str`, is matched by text patterns, and appends to a `String`; and like any view it borrows the
`String` while it is in use. `StringView::chars(v)` does the same for a view, such as a word from
`split`. Building the `Vec` is one allocation; there is no form that visits the characters without
it, because `foreach` walks only the collections the language defines and there is no iterator
protocol for a library to plug into (D-0128 explains). Where that matters, walk
`StringView::as_bytes(&s)` instead.""")
b += code(CHECK_STD + """
fn main()
{
    String s = "caf\\u{e9} \\u{1F600}!";
    foreach (c in StringView::chars(&s))
    {
        printf("[%v]", c);
    }
    printf("\\n%v characters in %v bytes\\n", Vec::len(&StringView::chars(&s)), StringView::len(&s));

    // Reversed by characters, so the two-byte é and the four-byte emoji stay whole.
    Vec<StringView> cs = StringView::chars(&s);
    Vec::reverse(&mut cs);
    String back = String::new();
    foreach (c in &cs)
    {
        String::append(&mut back, *c);
    }
    printf("%v\\n", &back);

    // Positions and text patterns work on each character.
    foreach (i, c in StringView::chars(&s))
    {
        match (c)
        {
            "\\u{e9}" : printf("\\u{e9} is character %v\\n", i),
            "!"      : printf("! is character %v\\n", i),
            _        : {},
        }
    }
}
""", title="The characters of a String", expect="ok",
     output="[c][a][f][\u00e9][ ][\U0001F600][!]\n7 characters in 11 bytes\n!\U0001F600 \u00e9fac\n\u00e9 is character 3\n! is character 6\n",
     section="s21", slug="string-chars")

b += p("""<strong>Lines, words, prefixes and code points</strong> (D-0181). `lines` splits text at
`\n`, dropping a `\r` before it and giving no empty line after a final newline; `split_whitespace`
gives the words between runs of ASCII whitespace, none empty; `strip_prefix(v, t)` and
`strip_suffix` give the rest of the text as `Some(view)` when it begins (or ends) with `t`, and
`None` otherwise, which is how `--name=value` is read. `code_point(v)` is the number of the first
character (`None` for empty text), and `String::push_code_point(&mut s, cp)` appends one as UTF-8,
turning a surrogate or a value above U+10FFFF into U+FFFD so the `String` stays valid. Each exists on
a `String` as `&s` (`StringView::lines(&s)`, …). `StringView::parse<bool>` reads exactly `true` or `false`.
A `foreach` over a call of `lines`, `split` (its separator a literal), `split_whitespace` or `chars`
finds each part as it reaches it and makes no `Vec` (D-0287, guide chapter P); bind the `Vec` first only to take its
length or index it, as the example's `words` does.""")
b += code("""
import std;

fn main()
{
    String config = "name = demo\\r\\nlevel = 3\\n\\n# a comment\\nflags = loud fast\\n";
    foreach (line in StringView::lines(&config))
    {
        if (StringView::starts_with(line, "#") || StringView::len(line) == 0)
        {
            continue;
        }
        Vec<StringView> words = StringView::split_whitespace(line);
        printf("%v -> %v word(s)\\n", words[0], Vec::len(&words) - 2);
    }
    foreach (a in ["--level=7", "--quiet", "file.txt"])
    {
        match (StringView::strip_prefix(a, "--level="))
        {
            Some(v) : printf("level %v\\n", Result::unwrap_or(StringView::parse<u32>(v), 0)),
            None    : printf("other: %s\\n", a),
        }
    }
    String s = "é";
    printf("U+%04X\\n", Option::unwrap_or(StringView::code_point(&s), 0));
    String t = String::new();
    String::push_code_point(&mut t, 0x1F600);
    printf("%v has %v bytes\\n", &t, StringView::len(&t));
}
""", title="Lines, words, prefixes and code points", expect="ok",
     output="name -> 1 word(s)\nlevel -> 1 word(s)\nflags -> 2 word(s)\nlevel 7\nother: --quiet\nother: file.txt\nU+00E9\n\U0001F600 has 4 bytes\n",
     section="s21", slug="lines-words")

b += h3("Which text type?")
b += p("""Rust programmers will recognise the pair, and C programmers may wonder why there are two
text types at all. The reason is that a constant should not have to be managed. If `"hi"` were a
`String`, every literal would be a heap allocation with an owner: it would be moved, destroyed at
scope end, and allocated again on every pass through a loop, all for text that never changes. So a
literal is a `str`, which behaves like the number `5`. `String` is kept for text that really does
need an owner.""")
b += table(["", "`str`", "`String`", "`StringView`", "`b\"…\"`"], [
    ["What it is", "a text constant", "owned text", "a read-only view of text someone else owns, or of a constant", "raw bytes"],
    ["Made by", "a literal, a `const`", "a literal where a `String` is declared; `String::copy(t)`; `String::from_utf8(bytes)`; `sprintf`", "`&s`, `&s[i..j]`, a literal or a `str` where a view is declared", "`b\"hello\"`"],
    ["Type", "`str`", "`String`", "`StringView`", "`array<u8, N>`"],
    ["Ends", "never", "with its owner", "at its last use", "as any array"],
    ["Allocates", "never", "yes", "never", "no (an ordinary array)"],
])
b += p("""They stand to each other as an array, a vector and a slice do. <strong>Text fits its
declaration</strong> (D-0312): where a declaration says `String`, a literal is one (the one place a
literal allocates); where it says `StringView`, a literal, a `str` and `&s` of a `String` are views,
as `&v` of a `Vec` is a slice where a `slice` is declared. Nothing turns a view or a `String` into a
`str`, and a `str` variable never becomes a `String` without `String::copy`. Those are the
language's only two coercions, and each is exactly the expression you could have written yourself
(`&s[0..$]`, `&v[0..$]`).""")
b += p("""<strong>Why `str` is a type of its own.</strong> CobaltC has no lifetime parameters, so a
signature cannot say "this text lives for the whole program" the way Rust's `&'static str` does; a
type says it instead. A `StringView` always views something that ends (a `String`, a buffer, a
parameter), and the checker follows it there: a struct with a `StringView` field holds a reference
and must end no later than the text it views, and a function with two reference parameters that
returns a view, or a value holding one, names its source with `from` (D-0319). A `str` views
nothing that ends. It is a plain value in a `const`, in a table, in a struct field (the struct
stays plain: copied like a number, kept as long as you like) and in a result: `fn name(Color c) :
str` needs no `from` clause whatever it takes. Without `str`, each of those would be a `String`,
allocated and owned for text that never changes, or a view tied to something that must outlive
it.""")
b += p("""The price is that nothing becomes a `str`: not a `String`, not a view. Text read or built at
run time can never be passed where a `str` is declared, and that decides the type of a parameter.""")
b += table(["Type", "Use it for"], [
    ["`str`", "constants and tables; fields and results that only ever hold text written in the program: a name, a label, a keyword, an error's description"],
    ["`StringView`", "every parameter that only reads text while the call runs, to parse, search, compare, print or copy it; a field or result that refers to text owned elsewhere"],
    ["`String`", "text built or received at run time that has to be kept"],
])
b += p("""A `str` parameter is right in two cases: the function keeps the text after it returns
(`Args::flag(&mut a, "loud", "l", "shout")` stores the names in `a`; views would make `Args` hold
references into its caller's text), or the parameter is a message or a label every caller writes as
a literal (`Option::expect(o, "no config")`). Anywhere else, take a `StringView`: `fn parse(str s)`
cannot parse a line read from a file, while `fn parse(StringView s)` takes `"42"`, a `str`, `&line`
and `&line[3..5]` alike, at no extra cost.""")
b += rules([
    "Write `&` on the thing you own and nowhere else: `&s` for a `String`, `&v` for a `Vec`; a view, a slice, a `str`, a literal or a reference you already hold is passed as it is.",
    "A function that only reads text takes a `StringView`, as `std`'s do: a caller passes `\"key\"`, a `str`, a view or `&s`, and nothing is copied.",
    "All three compare with `==` and `<` by their bytes, in any combination (`name == \"sha256\"`, `s < v`).",
    "A `String`-keyed map is asked with any text and allocates only when `entry` inserts: `HashMap::get(&m, \"k\")`, `HashMap::get(&m, word)`; an integer key is asked by its value, `HashMap::get(&counts, 7)`, a struct key by `&pos`.",
    "Bytes from outside the program stay `Vec<u8>` until `String::from_utf8` accepts them; bytes that are not text use `b\"…\"`.",
])
b += p("""<strong>Unicode.</strong> All three are UTF-8 bytes, and `std` works on them as bytes: lengths
and indices count bytes, `==` and the orderings compare bytes, and `StringView::chars` hands out the code
points when you need them. `std` has no Unicode tables (D-0226): case mapping is ASCII only
(`StringView::to_ascii_lower`), there is no normalization, so `"é"` and `"e\\u{301}"` are different strings, and no
splitting into user-perceived characters. A program that needs those brings its own tables.""")
b += p("""In a generic function the conversion must be the same in every instantiation: one body cannot
view `&k` for a `String` and keep it for an integer. A generic lookup takes the key's probe instead,
`probe<K>`: a view for a `String` key, the key itself for a number, `bool` or `str`, a reference
otherwise. `StringView::split(v, sep)` takes any text as its separator: its parts are views of `v`,
and its declaration says so, `: Vec<StringView> from v`.""")
b += h3("Printing: `printf`")
b += p("""<em>In `std::io` (`printf`, `eprintf`, `flush_stdout`) and `std::text` (`sprintf`, `String::appendf`).</em>""")
b += p("""`printf` is the one way a program writes output. It is C's, with one difference that matters: the format is checked against its
arguments when the program is compiled. The format must be a string literal; each `%` specifier
must match its argument's type and there must be exactly one argument per specifier, or the
program is rejected (`diag.type-mismatch`, or `diag.format-invalid` for a malformed specifier). So
a `printf` can never misprint or crash at run time. `sprintf(fmt, args…)` returns the same text as a
new `String` (C's `sprintf` without a buffer to overflow), and `String::appendf(&mut s, fmt, args…)`
adds it to an existing one. `eprintf(fmt, args…)` writes the same text to standard error, for
messages that are not the program's output. There is no `println`; end a line with `\\n`.""")
b += p("""Standard output is buffered, so printing line by line is fast. The text reaches the
screen, a pipe or a file in pieces, but never later than the next `eprintf`, the next read of
standard input, the start of a child that shares standard output (`Command::status`), and the
program's end, however it ends. On a terminal each line also appears as soon as it is complete. So
the two streams keep the program's order, and a prompt is shown before the program waits for the
answer. Call `flush_stdout()` only when standard output goes to a pipe or a file and someone watches
it while the program runs: a progress line, a log.""")
b += p("""A write to standard output that the system refuses (a full disk) does not stop the program,
but it is not lost silently either: a program that would end with status 0 ends with 1, and says on
standard error that its output was not all written, after a fault's report if it ends by a fault
(`[Print-Failure]`). When the reader of a pipe has gone, as `head` goes once it has its lines, the program
ends there, as `exit(1)` ends it: its destructors run and nothing is said (`[Print-Reader-Gone]`), so
`prog | head -3` stops at once, as a C program does. A program started with standard output, error or
input closed (`prog >&-`) gets the null device in its place, so a file it opens never receives what it
prints; a write to a standard output closed that way counts as refused.""")
b += table(["Specifier", "Takes", "Prints"], [
    ["`%d` `%i`", "any integer type", "decimal; no `%ld`/`%lld`/`%zu` needed, the type is known"],
    ["`%u`", "any integer type", "the bits in the value's own width as an unsigned decimal, as C (`-1: i32` is `4294967295`)"],
    ["`%x` `%X` `%o` `%b`", "any integer type", "hex, octal, binary (`#` adds `0x`, `0X`, `0o`, `0b`)"],
    ["`%f` `%e` `%g` (and `%F` `%E` `%G`)", "`f32`, `f64`", "fixed, exponent, or shortest of the two, 6 digits by default"],
    ["`%s`", "`str`, `&String`, `StringView`, `bool`", "the text"],
    ["`%v`", "any of the above", "the value as CobaltC writes it (below)"],
    ["`%%`", "nothing", "a `%`"],
])
b += p("""Flags, a width and a precision work as in C: `%-8s` pads on the right, `%05d` pads with
zeros, `%+d` always shows a sign, `%.2f` rounds to two decimals, `%8.3f` does both. `%v` takes a
width and `-` but not `0`, `+` or a precision, since it writes each value in one fixed form: for
`%09` or `%.3`, use the specifier of the value's own kind (`%09d`, `%.3f`, `%016x`). Widths count
characters, so text in any language lines up; to size a column to its text, count the characters
too, `Vec::len(&StringView::chars(&s))`, since `StringView::len` counts bytes. There is no `%c`. A `*` in place of the width or
the precision takes it from the next argument, which must be a `usize`: `printf("%*d", w, n)`,
`printf("%.*s", n, &s)`.""")
b += code("""
import std;

fn main()
{
    usize w = 6;
    printf("[%*d]\\n", w, 42);
    printf("[%-*s]\\n", w, "ab");
    printf("[%.*f]\\n", 2: usize, 3.14159);
}
""", title="Computed widths", expect="ok", output="[    42]\n[ab    ]\n[3.14]\n", section="s21", slug="printf-star")
b += code("""
import std;

fn main()
{
    String item = "widget";
    u32 qty = 12;
    f64 price = 3.5;
    printf("%-8s|%5d|%8.2f|%#06x\\n", &item, qty, price, 255);
    printf("%.1f%% done, %e left\\n", 99.5, 0.00042);
    String line = sprintf("%s x %d", &item, qty);
    String::appendf(&mut line, " = %.2f", price * 12.0);
    printf("%v\\n", &line);
}
""", title="printf, sprintf and appendf", expect="ok",
     output="widget  |   12|    3.50|0x00ff\n99.5% done, 4.200000e-04 left\nwidget x 12 = 42.00\n",
     section="s21", slug="printf")
b += code("""
import std;

fn main()
{
    printf("%d items\\n", "twelve");   // ✗ diag.type-mismatch: %d takes an integer
}
""", title="Checked when compiled", expect="diag.type-mismatch", section="s21", slug="printf-mismatch")
b += code("""
import std;

fn main() : u8
{
    if (arg_count() != 1)
    {
        eprintf("usage: greet NAME\\n");   // to standard error, not mixed into the output
        return 2;
    }
    match (arg(0))
    {
        Ok(name) :
        {
            printf("hello, %s\\n", &name);
        },
        Err(e)   :
        {
            eprintf("greet: the name is not UTF-8 (byte %d)\\n", e.offset);
            return 1;
        },
    }
    0
}
""", title="Errors go to standard error: `cobc --run greet.cb` with no argument", expect="ok", output="",
     section="s21", slug="eprintf", args=[], status=2)

b += h4("`%v`: any value")
b += p("""`%v` is not C's: it writes a value the way CobaltC writes it, whatever its type, so
`printf("%v\\n", x)` needs no thought about `x`. It takes any of the types below, and nothing else:
a struct or a `Vec` is a static type error, so printing a composite value means printing its
parts; an enum prints its variant's name. It takes a width and `-`, but no precision.""")
b += table(["Argument", "Written as", "Examples"], [
    ["`str`", "its bytes", "`printf(\"%v\", \"hi\")` → `hi`"],
    ["any integer type", "decimal, `-` if negative", "`-42`, `18446744073709551615`"],
    ["`f32`, `f64`", "the shortest digits that read back as the same value", "`0.1`, `1.0`, `0.3333333333333333`, `1.0e21`, `1.0e-7`, `NaN`, `inf`"],
    ["`bool`", "`true` or `false`", ""],
    ["`ref<String, shared>`", "the string's bytes", "`printf(\"%v\", &s)`"],
    ["`StringView`", "its text", "`printf(\"%v\", word)`"],
    ["an enum, or a reference to one", "its variant's name (not its payload)", "`Some`, `Mul`, `NotFound`"],
])
b += p("""A float prints as few digits as identify it exactly: `0.1` prints as `0.1`, even though
the stored value is slightly more than a tenth, and reading the printed text back gives the same
value. A whole number keeps a `.0`, so floats and integers look different. Between 0.000001 and
10<sup>21</sup> the number is written out in full; beyond that range it gets an exponent. An `f32` chooses
its digits as an `f32`, so `0.1: f32` also prints `0.1`. This is the rule JavaScript and Python
use. An infinity prints as `inf` or `-inf` and a NaN as `NaN`, with no sign (lower case for the
infinities, a capital `N` twice for the NaN); `StringView::parse` reads exactly those spellings back.
`%f`, `%e` and `%g` are C's here: `inf`, `-inf`, and `nan` for every NaN, whatever its sign bit.""")
b += p("""`%v`'s argument type is checked where the `printf` is, and a generic function can print
its own `T`. The check happens for each type the function is used with, so `show` below
accepts numbers and text, and would be rejected for a struct.""")
b += code("""
import std;

fn show<T>(T x)                       // T is checked where show is used
{
    printf("%v\\n", x);
}

fn main()
{
    show(-42);
    show(max_value<u64>());
    show(true);
    show(0.1);
    show(1.0);
    show(1.0 / 3.0);
    show(0.1: f32);
    show(1000000000000000000000.0);
    f64 zero = 0.0;
    show(zero / zero);

    String name = "owned text";
    printf("%v", &name);                     // a String through a reference: name stays usable
    printf("\\n");
    printf("x = %v, y = %v\\n", 3, 4.5);
}
""", title="Printing values", expect="ok", output="-42\n18446744073709551615\ntrue\n0.1\n1.0\n0.3333333333333333\n0.1\n1.0e21\nNaN\nowned text\nx = 3, y = 4.5\n", section="s21", slug="print")
b += code("""
import std;

fn main()
{
    String s = "text";
    printf("%v", s);                         // ✗ diag.type-mismatch (static): a String prints through &s
}
""", title="A String prints through a reference", expect="diag.type-mismatch", section="s21", slug="print-string-value")
b += code("""
import std;

struct Point
{
    i32 x;
    i32 y;
}

fn main()
{
    printf("%v", Point { .x = 1, .y = 2 });  // ✗ diag.type-mismatch (static): print the fields instead
}
""", title="Composite values are not printable", expect="diag.type-mismatch", section="s21", slug="print-struct")
b += p("""Raw bytes are not text, so `printf` does not take a `u8` as a character or a `Vec<u8>`:
a `u8` prints as a number. To write bytes, use the `stdout_write` extern the way `std` does, around an
`unsafe` block. `put` writes one byte and `print_bytes` a whole `Vec<u8>`:""")
b += code(CHECK_STD + """
// Write one byte to standard output.
fn put(u8 b)
{
    auto buf = [b];                   // an array<u8, 1>
    rawptr<u8> p = reinterpret_ptr<u8>(rawptr_of(&buf));
    unsafe
    {
        stdout_write(p, 1);           // trusted: p points at one valid byte
    }
}

fn print_bytes(ref<Vec<u8>, shared> v)
{
    foreach (b in v)
    {
        put(*b);
    }
}

fn main()
{
    put(b'a');                        // the byte of `a`
    printf("%v", b'a');               // a u8 prints as a number: 97
    put(b'\\n');
    Vec<u8> v = Vec::new();
    Vec::push(&mut v, b'o');
    Vec::push(&mut v, b'k');
    Vec::push(&mut v, b'\\n');
    print_bytes(&v);
}
""", title="Printing bytes", expect="ok", output="a97\nok\n", section="s21", slug="print-bytes")
b += code("""
import std;

fn main()
{
    str t = "hi";
    String s = t;                     // ✗ diag.type-mismatch (static): t is a str value;
                                      // String::copy(t) makes the String
}
""", title="A str value is not a String", expect="diag.type-mismatch", section="s21", slug="str-not-string")
b += code(CHECK_STD + """
fn main()
{
    String s = "hi";                  // ✓ a literal where a String is declared is that String (D-0149)
    str t = "there";
    String u = String::copy(t);  // ✓ the explicit, allocating bridge for a str value
    assert(StringView::len(&s) == 2 && StringView::len(&u) == 5);
}
""", title="The bridge is explicit for a value, implied for a literal", expect="ok", section="s21", slug="str-to-string")

b += h3("Reading input")
b += p("""<em>In `std::io`.</em>""")
b += p("""`read_line()` reads the next line of standard input. It returns a
`Result<Option<String>, FileError>`:""")
b += table(["Result", "Meaning"], [
    ["`Ok(Some(line))`", "the next line, without its `\\n` (a final `\\r\\n` is removed whole); a last line with no `\\n` counts too"],
    ["`Ok(None)`", "the input has ended (and every later call says so again)"],
    ["`Err(Utf8(e))`", "the line is not valid UTF-8; `e.offset` is the bad byte's position in the line, and the next call reads the line after it"],
    ["`Err(Io)`", "the input could not be read"],
])
b += p("""A line ends at `\\n`, and a `\\r` just before it is removed with it, so a line typed
on Windows reads the same as one typed on Linux. The line is a
`String` that has already been checked, so a program that reads never writes `unsafe`, and `?`
passes a `FileError` up to the caller: the same error a file gives (D-0134), whose `NotFound` and
`Denied` never come from standard input, so a `match` that names `Io` and `Utf8` ends with `_`.
Underneath is the `stdin_read` extern, the counterpart of `stdout_write`, which you can call
yourself inside `unsafe` to read raw bytes.""")
b += p("""A program reads standard input from the terminal or from a pipe, for example
`printf 'ada\\nlin\\n' | cobc --run greet.cb`. Standard output is flushed before each read, so a prompt
printed with `printf` appears before the program waits.""")
b += code("""
import std;

// Greets every line of input; blank lines are skipped.
fn greet_all() : Result<usize, FileError>
{
    usize count = 0;
    while (Some(name) = read_line()?) // None: the end of input; an error goes back to main
    {
        if (StringView::len(&name) > 0)
        {
            printf("hello, %v\\n", &name);
            count += 1;
        }
    }
    Ok(count)
}

fn main()
{
    match (greet_all())
    {
        Ok(n)  :
        {
            printf("%v greeted\\n", n);
        },
        Err(e) :
        {
            match (e)
            {
                Io      :
                {
                    printf("could not read input\\n");
                },
                Utf8(u) :
                {
                    printf("not UTF-8 at byte %v\\n", u.offset);
                },
            }
        },
    }
}
""", title="Reading lines")
b += p("""A program that needs all of its input before it can start, to sort it or parse it as one
document, takes it at once with `read_all()` (a `String`, `Err(Utf8(e))` when it is not text) or
`read_all_bytes()` (a `Vec<u8>`, any bytes). Each gives what is left after any `read_line` calls,
line ends exactly as they came, and an empty result at the end of input.""")
b += code("""
import std;

fn before(ref<StringView, shared> a, ref<StringView, shared> b) : bool
{
    ((*a) < (*b))
}

// Sorts the lines of its input: `sort` in a few lines.
fn main() : u8
{
    String all = match (read_all())
    {
        Ok(s)  : s,
        Err(e) :
        {
            eprintf("sort: %s\\n", FileError::text(&e));
            return 1;
        },
    };
    Vec<StringView> lines = StringView::split(&all, "\\n");
    if (Vec::len(&lines) > 0 && StringView::len(lines[Vec::len(&lines) - 1]) == 0)
    {
        Vec::pop(&mut lines);                       // the empty piece after the last line end
    }
    Vec::sort_by(&mut lines, before);
    foreach (l in &lines)
    {
        printf("%s\\n", *l);
    }
    0
}
""", title="All of the input at once")

b += h3("Program arguments")
b += p("""<em>In `std::env`.</em>""")
b += p("""`arg_count()` is the number of arguments the program was started with, and `arg(i)`
is argument `i` as a `Result<String, Utf8Error>`. Argument 0 is the first one after the program:
`cobc --run prog.cb a b` and `./prog a b` both give `a` and `b`, and the program's own name
is not an argument. Each argument is checked on its own, so one that is not UTF-8 is an `Err`
without affecting the others. `arg(i)` with `i ≥ arg_count()` faults `diag.index-out-of-bounds`,
as indexing a `Vec` does. Underneath is the `arg_bytes` extern, which
you can call inside `unsafe` for an argument's raw bytes.""")
b += code("""
import std;

fn main()
{
    foreach (i in 0..arg_count())
    {
        match (arg(i))
        {
            Ok(a)  : printf("%v: %v\\n", i, &a),
            Err(e) : printf("%v: not UTF-8 at byte %v\\n", i, e.offset),
        }
    }
}
""", title="Listing the arguments: `cobc --run args.cb one two`", expect="ok", output="0: one\n1: two\n",
     section="s21", slug="list-args", args=["one", "two"])

b += h3("Command-line options: `Args`")
b += p("""<em>In `std::env`.</em>""")
b += p("""A tool declares its options as it reads them (D-0184): `Args::flag(&mut a, "loud", "l", help)`
says whether `--loud` or `-l` was given and takes every such argument; `Args::option(&mut a, "times",
"n", "N", help)` gives the value of `--times=3`, `--times 3` or `-n 3` (the last one, or `None`), and
`Args::options` every value of a repeated option; each call also adds a line to `Args::help(&a)`.
`Args::finish(&mut a)` then gives what is left — the positional arguments, in order, with everything
after `--` among them — or an `Err` naming the first option nobody declared, or an option missing its
value, for the program to print. A lone `-` is an argument. `Args::new(usage)` reads the program's own
arguments; `Args::from(items, usage)` takes any `Vec<String>`.""")
b += code("""
import std;

fn main() : u8
{
    Args a = Result::unwrap(Args::new("greet [options] NAME..."));
    bool loud = Args::flag(&mut a, "loud", "l", "shout");
    bool help = Args::flag(&mut a, "help", "h", "show this help");
    usize times = Result::unwrap_or(StringView::parse<usize>(&Option::unwrap_or(Args::option(&mut a, "times", "n", "N", "how many times"), "1")), 1);
    if (help)
    {
        printf("%v", &Args::help(&a));
        return 0;
    }
    Vec<String> names = match (Args::finish(&mut a))
    {
        Ok(rest) : rest,
        Err(m)   :
        {
            eprintf("greet: %v\\n", &m);
            return 2;
        },
    };
    foreach (i in 0..times)
    {
        foreach (n in &names)
        {
            printf("%v, %v!\\n", if (loud) { "HELLO" } else { "hello" }, n);
        }
    }
    0
}
""", title="A tool with options", expect="ok", args=["--loud", "-n", "2", "world"],
     output="HELLO, world!\nHELLO, world!\n", section="s21", slug="args")
b += p("""Run with `--help` the same program prints:""")
b += code("""
Usage: greet [options] NAME...

Options:
  -l, --loud     shout
  -h, --help     show this help
  -n, --times N  how many times
""", title="Its help text")
b += p("""Declaring one name or one letter twice is a fault at the second declaration (`-v` for both
`--verbose` and `--version` would let the first take every `-v`). A git-style tool, whose command has
options of its own, first calls `Args::command(&mut a, "-C")` (`[Args-Command]`): it takes the first argument that is
neither an option nor the value of one of the options named there (the global ones that take a
value), and everything after it, so `tool -v commit -m hi` gives the command `commit -m hi`, and the
program's declarations read only `-v`. The command's options are then read from
`Args::from(cmd, "tool commit -m MSG")`, whose `finish` gives the command first.""")

b += h3("Numbers and text")
b += p("""<em>In `std::text`.</em>""")
b += p("""`String::append(&mut s, x)` adds to `s` exactly what `printf("%v", x)` would write, for the same
types: a `str`, any integer, `f32`/`f64`, `bool`, a `StringView`, or another `String` through `&`. So a line can be
built piece by piece and printed, or kept, once. `StringView::parse<T>(&s)` goes the other way: it reads the
whole `String` as a number of type `T`, any integer type, `f32` or `f64`, and returns a
`Result<T, ParseError>`.""")
b += table(["Result", "Meaning"], [
    ["`Ok(v)`", "the whole text is a number, and it fits in `T`"],
    ["`Err(Empty)`", "the text is empty"],
    ["`Err(Invalid(k))`", "byte `k` cannot continue a number (`\"12x4\"` → 2), or the text ends too early (`\"-\"` → 1)"],
    ["`Err(OutOfRange)`", "a number, but not one `T` can hold (`\"300\"` as `u8`)"],
])
b += p("""Parsing is strict: an optional `+` or `-`, then digits, and for a float an optional fraction and
exponent (`2.5e-3`), or `inf` or `NaN`. No spaces anywhere; `read_line` removes a Windows line’s
`\\r\\n` whole, so its lines parse, but a `\\r` from any other source is `Invalid`. Floats are rounded correctly, and every float `%v` writes parses back to
the same value. To take a line apart first, split, trim or search it as views (`StringView::split(&s, …)`,
`trim`, `find`, the `StringView` functions above) and parse a piece with `StringView::parse<T>`.""")
b += code("""
import std;

// Adds up its arguments: `cobc --run sum.cb 1.5 2 x` reports the `x`.
fn main() : u8
{
    f64 total = 0.0;
    foreach (i in 0..arg_count())
    {
        String a = Result::unwrap_or(arg(i), String::new());
        match (StringView::parse<f64>(&a))
        {
            Ok(v)  : total += v,
            Err(_) :
            {
                String msg = String::new();
                String::append(&mut msg, "argument ");
                String::append(&mut msg, i);
                String::append(&mut msg, " is not a number: ");
                String::append(&mut msg, &a);
                String::append(&mut msg, "\\n");
                printf("%v", &msg);
                return 1;
            },
        }
    }
    String line = String::new();
    String::append(&mut line, "total ");
    String::append(&mut line, total);
    String::append(&mut line, "\\n");
    printf("%v", &line);
    0
}
""", title="Parsing arguments, building a line: `cobc --run sum.cb 1.5 2 0.25`", expect="ok", output="total 3.75\n",
     section="s21", slug="sum-args", args=["1.5", "2", "0.25"])

b += p("""<strong>Numeric helpers</strong> in `std::math` (D-0181): `clamp(x, lo, hi)` holds a value within
bounds; `gcd(a, b)` is the greatest common divisor, never negative; `is_nan(x)` and `is_finite(x)`
ask about a float (an integer is always finite); and `asin`, `acos` and `atan` join the
floating-point functions. `Vec::sort` orders `f32` and `f64` too, with every NaN last.""")

b += h3("Files")
b += p("""<em>In `std::fs`.</em>""")
b += p("""`read_file(path)` reads a whole file as a `String`; `write_file(path, text)` makes the
file hold exactly `text`, creating it or replacing what it held. Both take the path, and the text,
as a `StringView` (D-0134): a literal, `read_file("notes.txt")`, or a `String`'s whole-string view,
`read_file(&path)` for a path that came from `arg`. They return a `Result` whose error is a
`FileError`: `NotFound`,
`Denied`, `Utf8(e)` for a file that is not valid UTF-8 (with the offset of the first bad byte), or
`Io` for anything else. A relative path is relative to the directory the program runs in. Both
tools read and write files. `FileError::text(&e)` is the error as a sentence for a person
("not found", "permission denied", …), as `ParseError::text` and `Utf8Error::text` are for
theirs (D-0117); `%v` of an error prints its variant's name instead. A parser's error in a file a
person wrote is best placed: `ParseError::describe(&e, &text)` gives `line 3, column 1: unexpected '}'`.""")
b += table(["Function", "Signature"], [
    ["`read_file`", "`(StringView path) : Result<String, FileError>`"],
    ["`write_file`", "`(StringView path, StringView text) : Result<void, FileError>`"],
])
b += p("""These two handle the whole file at once; `File`, below, reads and writes one in pieces.""")
b += code("""
import std;

fn main() : u8
{
    String text = "first line\\nsecond line\\n";
    if (Err(_) = write_file("notes.txt", &text))
    {
        printf("cannot write notes.txt\\n");
        return 1;
    }
    String back = Result::unwrap_or(read_file("notes.txt"), String::new());
    printf("%v", &back);
    match (read_file("no-such-file.txt"))
    {
        Ok(_)         : printf("?\\n"),
        Err(NotFound) : printf("no-such-file.txt: not found\\n"),   // a pattern inside a pattern
        Err(_)        : printf("no-such-file.txt: cannot read it\\n"),
    }
    0
}
""", title="Writing a file and reading it back", expect="ok", output="first line\nsecond line\nno-such-file.txt: not found\n",
     section="s21", slug="files")

b += h3("Open files: `File`")
b += p("""<em>In `std::fs`.</em>""")
b += p("""A `File` is an open file, for what `read_file` cannot do: bytes that are not text, files
too large to hold, appending to a log. It is a resource, like `Vec`: it has one owner, can move to
another thread, and its destructor closes it. `close` closes it too, and reports whether that
worked (for a written file, whether the bytes were stored); after `close` the `File` is gone,
so it cannot be used again. Every operation returns a `Result` whose error is a `FileError`.""")
b += table(["Function", "Does"], [
    ["`File::open(path)`", "open for reading; the file must exist (`path` a `StringView`, as for `read_file`)"],
    ["`File::create(path)`", "open for writing, empty: created, or its contents discarded"],
    ["`File::append(path)`", "open for writing at the end, created if missing"],
    ["`File::open_rw(path)`", "open for reading and writing, created if missing, contents kept"],
    ["`File::read_line(&mut f)`", "the next line without its `\\n` (nor a `\\r` before it), `None` at the end (as `read_line`)"],
    ["`File::read(&mut f, &mut buf, max)`", "append up to `max` bytes to a `Vec<u8>`; how many, 0 at the end"],
    ["`File::read_to_end(&mut f, &mut buf)`", "append the rest of the file to a `Vec<u8>`"],
    ["`File::write(&mut f, &bytes[i..j])`, `File::write_text(&mut f, text)`", "write all of a slice of bytes, or text (a `StringView`: a literal, or `&s` of a `String`)"],
    ["`File::printf(&mut f, \"format\", …)`", "write formatted text, as `printf` formats it"],
    ["`File::seek(&mut f, pos)`, `File::len(&f)`", "move to byte `pos` (a `u64`); the length in bytes"],
    ["`File::set_len(&mut f, len)`", "cut the file to `len` bytes, or extend it with zero bytes (`[Set-Len]`); the position stays where it was"],
    ["`File::create_new(path)`", "`Ok(Some(file))` on a new file, `Ok(None)` when something is already there: a lock or pid file that two programs race for (D-0181)"],
    ["`File::create_private(path)`", "as `create_new`, a file only its owner may read or write (mode 0600 on Unix, whatever the umask): for a token, a key, a session (`[Private-Files]`)"],
    ["`File::flush(&mut f)`, `File::position(&f)`", "make everything written durable (`fsync`) — flush, then rename, for a file that must survive a crash; the byte the next read or write starts at (D-0181)"],
    ["`File::close(f)`", "close it and say whether that worked"],
    ["`read_bytes(path)`, `write_bytes(path, &bytes[i..j])`", "`read_file` and `write_file` for bytes: a `Vec<u8>`"],
])
b += p("""Reading is buffered, so `read_line` is quick, and `File::read` fills up to what was asked for.
Writing is buffered too (D-0201), so writing a file line by line is fast. The program itself always
sees what it wrote: the bytes reach the file before the same file's next operation, before any
other file operation of the program (opening, `read_file`, `file_info`, removing, renaming), before a
child process starts, and when the program ends, however it ends. Another program watching the file
while yours runs sees them at those points; `File::flush` writes them out at once.""")
b += code("""
import std;

fn main()
{
    File log = Result::expect(File::create("app.log"), "cannot create the log");
    foreach (i in 1..4)
    {
        _ = File::printf(&mut log, "event %v\\n", i);   // `_ =`: the result is not needed
    }
    _ = File::close(log);

    File input = Result::expect(File::open("app.log"), "cannot open the log");
    printf("%v bytes\\n", Result::unwrap_or(File::len(&input), 0));
    while (Ok(Some(line)) = File::read_line(&mut input))   // stops at the end, or an error
    {
        printf("read: %s\\n", &line);
    }
    _ = File::seek(&mut input, 6);
    Vec<u8> bytes = Vec::new();
    _ = File::read(&mut input, &mut bytes, 1);
    printf("byte 6 is %v\\n", bytes[0]);
}
""", title="Writing a log, reading it line by line, and seeking", expect="ok",
     output="24 bytes\nread: event 1\nread: event 2\nread: event 3\nbyte 6 is 49\n",
     section="s21", slug="file-handle")

b += h3("Directories, the environment and the clocks")
b += p("""<em>Directories, paths and file metadata in `std::fs`; the environment in `std::env`; the clocks in `std::time`.</em>""")
b += p("""Files live in directories, which a program can make, list and clean up; it can also read its
environment and measure time. Paths are `StringView`s, as for files, and failures are `FileError`s.""")
b += table(["Function", "Does"], [
    ["`make_dir(path)`", "make a directory: `Ok(true)` made, `Ok(false)` one was already there"],
    ["`remove_file(path)`, `remove_dir(path)`", "remove a file, or an empty directory"],
    ["`rename(from, to)`", "move a file or directory, replacing a file at `to`"],
    ["`list_dir(path)`", "the names in a directory, sorted: a `Vec<String>`; `list_dir_bytes(path)` gives them as bytes, a name that is not UTF-8 among them"],
    ["`path_kind(path)`", "`File(len)`, `Dir` or `Other`, a link followed; `Err(NotFound)` when nothing is there"],
    ["`read_link(path)`", "`Some(target)` when `path` is a symbolic link (not followed), `None` when it is not: a walker skips links with it (`[Read-Link]`)"],
    ["`make_temp_dir(prefix)`", "a new directory under `temp_dir()` that only its owner may use, its name `prefix` and a random UUID"],
    ["`env_var(name)`", "`Ok(Some(value))`, or `Ok(None)` when the variable is not set"],
    ["`current_dir()`", "the working directory, which relative paths start from"],
    ["`monotonic_ns()`, `unix_seconds()`", "a clock for measuring time (never goes back), and the date"],
    ["`sleep_ms(ms)`", "the calling thread does nothing for at least `ms` milliseconds; other threads run meanwhile (D-0124)"],
    ["`make_dir_all(path)`, `remove_dir_all(path)`", "make a directory and any missing ones above it; remove a directory and everything in it"],
    ["`copy_file(from, to)`", "copy a file, replacing one at `to`; the number of bytes copied"],
    ["`file_info(path)`", "a `FileInfo`: `kind` (as `path_kind`'s), `len`, `modified_unix` (seconds since 1970), `modified_unix_ns` (the same in nanoseconds) and `readonly`"],
    ["`set_modified_unix_ns(path, ns)`", "set the time of the last change of what is at `path`, in nanoseconds since 1970 (`[Set-Modified]`): a build tool's test, an archive's extraction"],
    ["`set_current_dir(path)`", "change the working directory, for the whole program"],
    ["`temp_dir()`, `home_dir()`", "the system's directory for temporary files; the user's home directory, if known"],
    ["`current_exe()`, `hostname()`", "the running program's own executable, for the files installed beside it; the machine's name, for a log line (D-0181)"],
])
b += p("""`FileInfo` has no mode or owner, and there is no `chmod`: a tool that writes archives gives
the files a mode of its own. `File::set_len` shortens a file in place; a file that must change as a
whole, never seen half written, is written to a new file and renamed over the old one (`rename`
replaces it at once). A file that holds a secret is made with `File::create_private`, and temporary
files go in a directory of `make_temp_dir`'s: a fixed name under `temp_dir()` is one another user of
the machine can make first, or point elsewhere with a link.""")
b += p("""Paths have their own functions, because a path's grammar is the operating system's: `/` on
Unix, `\\` (and `/`) on Windows, where `C:\\` starts an absolute path. They read the text alone and
never touch the file system, except `path_canonical`, which asks the system where a path really
leads (following links; the path must exist). Use `path_join` rather than gluing with `sprintf`:
it puts in the right separator, only one, and an absolute tail replaces the base.""")
b += table(["Function", "Gives"], [
    ["`path_join(base, tail)`", "`base` and `tail` with one separator between, as a `String`"],
    ["`path_parent(p)`, `path_file_name(p)`", "`Some` part, or `None`: `/a/b` and `c.txt` of `/a/b/c.txt`"],
    ["`path_stem(p)`, `path_extension(p)`", "`archive.tar` and `gz` of `archive.tar.gz`; `.bashrc` has a stem and no extension"],
    ["`path_is_absolute(p)`, `path_normalize(p)`", "whether `p` starts from a root; `p` with `.` and `x/..` removed, by the text alone"],
    ["`path_canonical(p)`", "the absolute path the system resolves `p` to"],
])
b += code("""
import std;

fn main() : u8
{
    DateTime day = DateTime::from_unix(1791022620);
    String name = sprintf("app-%d-%02d-%02d.log", day.year, day.month, day.day);
    String top = match (make_temp_dir("guide-logs-"))   // new, and no other user's
    {
        Ok(d)  : d,
        Err(_) : return 1,
    };
    String dir = path_join(&top, "2026");
    if (Err(_) = make_dir_all(&dir))
    {
        return 1;
    }
    String log = path_join(&dir, &name);
    if (Err(_) = write_file(&log, "started\\n"))
    {
        return 1;
    }
    String stem = Option::unwrap_or(path_stem(&log), String::new());
    String ext = Option::unwrap_or(path_extension(&log), String::new());
    printf("%s: stem %s, extension %s, absolute %v\\n", &name, &stem, &ext, path_is_absolute(&log));
    match (file_info(&log))
    {
        Ok(i)  : printf("%u bytes, written in the last minute: %v\\n", i.len, unix_seconds() - i.modified_unix < 60),
        Err(e) : printf("file_info: %s\\n", FileError::text(&e)),
    }
    _ = remove_dir_all(&top);
    String up = path_normalize("logs/2026/../2025/./app.log");
    printf("normalized: %s\\n", &up);
    0
}
""", title="A log file's name and place", expect="ok",
     output="app-2026-10-03.log: stem app-2026-10-03, extension log, absolute true\n8 bytes, written in the last minute: true\nnormalized: logs/2025/app.log\n",
     section="s21", slug="paths")
b += code("""
import std;

fn kind(StringView p) : str
{
    match (path_kind(p))
    {
        Ok(File(_))   : "file",
        Ok(Dir)       : "directory",
        Ok(Other)     : "other",
        Err(NotFound) : "missing",
        Err(_)        : "error",
    }
}

fn main() : u8
{
    if (Err(_) = make_dir("work"))
    {
        return 1;
    }
    _ = write_file("work/notes.txt", "remember\\n");
    _ = rename("work/notes.txt", "work/old.txt");
    match (list_dir("work"))
    {
        Ok(names) :
        {
            foreach (n in &names)
            {
                printf("%s\\n", n);
            }
        },
        Err(_)    : return 1,
    }
    printf("notes.txt: %s, old.txt: %s\\n", kind("work/notes.txt"), kind("work/old.txt"));
    _ = remove_file("work/old.txt");
    _ = remove_dir("work");
    printf("work: %s\\n", kind("work"));
    u64 t0 = monotonic_ns();
    printf("time goes forward: %v\\n", monotonic_ns() >= t0);
    0
}
""", title="Making, listing and removing", expect="ok",
     output="old.txt\nnotes.txt: missing, old.txt: file\nwork: missing\ntime goes forward: true\n",
     section="s21", slug="directories")

b += h3("Dates and times")
b += p("""<em>In `std::time`.</em>""")
b += p("""A `DateTime` is a moment in UTC to the second: `year` (an `i64`), `month`, `day`, `hour`,
`minute` and `second`, all fields a program can read. It converts to and from the seconds of
`unix_seconds()` and to and from ISO 8601 text, the form logs, file names and protocols use. The
one time zone `std` knows is the machine's own: `DateTime::to_local` shifts a moment into it for
showing to a person; there are no named zones and no other zone's rules.""")
b += table(["Function", "Does"], [
    ["`DateTime::now()`, `DateTime::from_unix(s)`", "the moment now, or `s` seconds after 1970-01-01T00:00:00Z (before it when negative); every `i64` is a moment"],
    ["`DateTime::new(y, mo, d, h, mi, s)`", "`Some` moment, or `None` when the fields name none (a 30 February, an hour 24, a second 60)"],
    ["`DateTime::to_unix(&t)`", "the seconds since 1970; a `DateTime` written by hand with impossible fields is the fault `diag.invalid-datetime`"],
    ["`DateTime::to_iso(&t)`, `DateTime::from_iso(text)`", "`2026-10-03T10:17:00Z` as a `String`, and back; `from_iso` also takes a date alone, as its midnight, and gives a `ParseError` for anything else"],
    ["`DateTime::weekday(&t)`, `Weekday::text(&w)`", "the day of the week, `Monday` … `Sunday`, and its name"],
    ["`DateTime::eq(&a, &b)`, `DateTime::less(&a, &b)`", "the same moment; earlier (fits `Vec::sort_by`)"],
    ["`unix_ms()`", "the wall clock in milliseconds since 1970"],
    ["`DateTime::to_local(&t)`", "the same moment written in the machine's local time, daylight saving included, by the operating system's rule"],
    ["`DateTime::to_iso_local(&t)`", "the moment as local ISO 8601 text with its offset, `2024-03-10T03:30:00-04:00`: what a local log line wants (`[To-Iso-Local]`)"],
    ["`local_offset_seconds(unix)`", "how many seconds local time is ahead of UTC at that moment (negative when behind)"],
])
b += p("""<strong>Measure elapsed time with `monotonic_ns()`, never with the wall clock.</strong> The wall
clock is whatever the computer's owner or its time service last set it to, and it can jump backwards
while a program runs; `unix_seconds()`, `unix_ms()` and `DateTime::now()` say what time it is,
`monotonic_ns()` how long something took.""")
b += code("""
import std;

fn main() : u8
{
    DateTime launch = DateTime::from_unix(1791022620);
    String text = DateTime::to_iso(&launch);
    Weekday w = DateTime::weekday(&launch);
    printf("%s, a %s\\n", &text, Weekday::text(&w));
    DateTime due = match (DateTime::from_iso("2026-12-24"))
    {
        Ok(t)  : t,
        Err(e) :
        {
            printf("bad date: %s\\n", ParseError::text(&e));
            return 1;
        },
    };
    i64 days = (DateTime::to_unix(&due) - DateTime::to_unix(&launch)) / 86400;
    printf("%d whole days to %d-%02d-%02d\\n", days, due.year, due.month, due.day);
    match (DateTime::from_iso("2026-02-29"))
    {
        Ok(_)  : printf("a leap day?\\n"),
        Err(e) : printf("2026-02-29: %s\\n", ParseError::text(&e)),
    }
    0
}
""", title="Dates as text and back", expect="ok",
     output="2026-10-03T10:17:00Z, a Saturday\n81 whole days to 2026-12-24\n2026-02-29: out of range\n",
     section="s21", slug="dates")

b += p("""<strong>Local time is for showing, not for keeping.</strong> Store and log UTC, convert with
`DateTime::to_local` as the last step before printing, and print a local value by its fields: it is a
plain `DateTime` that knows nothing of its zone, so `to_iso` of it would end in `Z` and `to_unix` of it
is not the moment. For text, `DateTime::to_iso_local(&now)` writes the local time with its offset
(`2024-03-10T03:30:00-04:00`), which names the same moment as `to_iso`'s. The offset depends on the machine and on the moment (clocks change twice a year
in many zones), so this program's output differs from place to place:""")
b += code("""
import std;

fn main() : u8
{
    DateTime now = DateTime::now();
    DateTime here = DateTime::to_local(&now);
    i64 offset = local_offset_seconds(DateTime::to_unix(&now));
    str sign = if (offset < 0) { "-" } else { "+" };
    i64 magnitude = if (offset < 0) { 0 - offset } else { offset };
    printf(
        "%s UTC is %04d-%02d-%02d %02d:%02d:%02d here (UTC%s%02d:%02d)\\n",
        &DateTime::to_iso(&now),
        here.year,
        here.month,
        here.day,
        here.hour,
        here.minute,
        here.second,
        sign,
        magnitude / 3600,
        magnitude % 3600 / 60,
    );
    0
}
""", title="Showing a moment in local time (output depends on the machine)")

b += p("""<strong>Milliseconds and HTTP dates</strong> (D-0181). A log line or a JSON document wants the
moment to the millisecond: `iso_from_unix_ms(unix_ms())` writes `2026-10-07T12:34:56.789Z`, and
`unix_ms_from_iso(text)` reads it back (`from_iso` reads the same text and drops the fraction).
`DateTime::to_http_date(&t)` writes the form HTTP headers carry, `Sun, 06 Nov 1994 08:49:37 GMT`, and
`DateTime::from_http_date(text)` reads it and the two older forms a server may still send.""")

b += h3("Running other programs")
b += p("""<em>In `std::process`.</em>""")
b += p("""A `Command` names a program and its arguments; running it starts a child process. There is
<strong>no shell</strong> in between: each `arg` reaches the program exactly as written, spaces,
quotes, `$` and `;` included, so text from a user can be passed as an argument without any way to
run something else. A program that wants a shell's features runs one by name, `/bin/sh` with `-c`,
and then quoting is its own business.""")
b += table(["Function", "Does"], [
    ["`Command::new(program)`, `Command::arg(&mut c, a)`", "a command; one more argument"],
    ["`Command::current_dir(&mut c, dir)`, `Command::env(&mut c, name, value)`, `Command::clear_env(&mut c)`", "where the child starts; an environment variable for it; start it with no inherited variables"],
    ["`Command::output(&c)`, `Command::output_with_input(&c, input)`", "run to the end; an `Output` with `status`, `stdout` and `stderr` (bytes)"],
    ["`Command::status(&c)`", "run to the end with this program's own input and output; the status"],
    ["`Command::spawn(&c)`", "start it and return a `Child` at once, its three streams piped to this program"],
    ["`Child::write_input`, `close_input`, `read_output`, `read_output_line`, `read_error`", "talk to a running child, as to a `File`"],
    ["`Child::wait(&mut ch)`, `try_wait`, `kill`", "wait for the end (its status), ask without waiting, or end it at once"],
])
b += p("""A status is the program's exit code, or minus the signal that ended it (`-9` after `kill`
on Unix). Failing to start is a `FileError`, as every input and output failure is: `NotFound`
when there is no such program, and `Io` for an environment name that is empty or holds `=`. Dropping a
`Child` closes its pipes but leaves it running, like a job sent to the background; `wait` for it if
it should finish first (on Unix a dropped child is reaped all the same once it ends, so it leaves no
zombie). `wait` does not read the child's output: a pipe holds only so much (64 KiB on Linux), and a
child that writes more stops until it is read, so read its output before `wait`, or use `output`,
which reads both streams while it waits.""")
b += code("""
import std;

fn main() : u8
{
    Command c = Command::new("/bin/sh");
    Command::arg(&mut c, "-c");
    Command::arg(&mut c, "echo \\"$1 world\\"; echo oops >&2; exit 3");
    Command::arg(&mut c, "sh");
    Command::arg(&mut c, "hello; echo injected");   // one argument, never run as a command
    match (Command::output(&c))
    {
        Ok(o)  :
        {
            String out = Result::unwrap_or(String::from_utf8(Vec::clone(&o.stdout)), String::new());
            printf("status %d, said: %s", o.status, &out);
            printf("and %u bytes on standard error\\n", Vec::len(&o.stderr));
        },
        Err(e) :
        {
            printf("could not run it: %s\\n", FileError::text(&e));
            return 1;
        },
    }
    Command gone = Command::new("no-such-program-anywhere");
    if (Err(NotFound) = Command::output(&gone))
    {
        printf("no-such-program-anywhere: not found\\n");
    }
    0
}
""", title="Capturing a program's output", expect="ok",
     output="status 3, said: hello; echo injected world\nand 5 bytes on standard error\nno-such-program-anywhere: not found\n",
     section="s21", slug="process")
b += h4("Stopping cleanly")
b += p("""Pressing Ctrl-C, or the system asking a service to stop (SIGTERM), ends a program on the
spot. A server that should finish the request in hand and close its files first calls
`watch_interrupts()`: from then on an interrupt only sets a flag, and `interrupt_requested()` reads
it. There is no callback; the program's own loop looks at the flag, often enough. A blocking socket
call returns early on an interrupt the program has not yet seen (a listener's `accept` and a socket's
`read` give `Err(TimedOut)`): one that arrives while it waits, or before it began but after the
program last asked `interrupt_requested()`. Once the program has asked and seen `true`, the calls of
its clean shutdown (the last replies, a query that tidies up) wait as usual, until another interrupt
arrives; `TcpListener::set_accept_timeout_ms` bounds how long a quiet server waits before looking
again. A socket call waiting when an interrupt comes returns early even if another thread has seen
the flag since. A second interrupt before the program has looked at the first (it is blocked in
`read_line`, say, or a long computation) ends it at once, as without `watch_interrupts`: pressing
Ctrl-C twice always stops a program.""")
b += p("""To end the program from anywhere, `exit(status)` (D-0150): the calling thread's scopes and
frames are unwound and every destructor runs, as they do when a fault ends the program, standard
output is flushed, and the process ends with `status`, with no diagnostic. Other threads take no
further steps, and a value that may be lent to one of them is left as it is, its destructor not run:
the thread may have stopped half-way through changing it. If that destructor matters (a file with
unwritten text, say), end the thread first: `join` it, or `cancel` it. `exit` has type `never`, so it can stand in for any value: `None : exit(2)` in a
`match` arm, or `exit(1)` as a statement after an error message. Returning from `main` is still the
ordinary way to end; `exit` is for the place that knows the program is over and is not `main`.
A helper that prints a message and ends the program declares its result `: never` (D-0340):
`fn die(StringView msg) : never { eprintf("%s\\n", msg); exit(1) }`. Every path of its body must end
in `exit`, another `: never` call or a loop without `break`, or it is `diag.never-returns`; a call of
it fits any arm, as `exit` does: `Err(_) : die("bad input")` in a `match` that gives a `String`.""")
b += code("""
import std;

resource struct Lock
{
    i32 id;
}

fn Lock::drop(ref<Lock, exclusive> self)
{
    printf("lock %d released\\n", self.id);
}

fn check(i32 value) : i32
{
    Lock inner = Lock { .id = 2 };
    if (value < 0)
    {
        eprintf("negative input\\n");
        exit(3);                             // inner and outer are released first
    }
    value * 2
}

fn main() : u8
{
    Lock outer = Lock { .id = 1 };
    i32 r = check(-5);
    printf("never printed %d\\n", r);
    0
}
""", title="Ending the program with its destructors run", expect="ok", status=3, output="lock 2 released\nlock 1 released\n", section="s21", slug="exit")
b += code("""
import std;

fn main()
{
    watch_interrupts();
    u64 handled = 0;
    while (!interrupt_requested() && handled < 3)
    {
        handled += 1;                       // one unit of work: a request, a job, a file
    }
    printf("handled %u, stopping cleanly\\n", handled);
}
""", title="A loop that stops when asked", expect="ok", output="handled 3, stopping cleanly\n",
     section="s21", slug="interrupts")

b += p("""<strong>Also</strong> (D-0181): `Child::read_error_line(&mut ch)` reads the child's standard error a
line at a time, as `read_output_line` does its output; `Child::terminate(&mut ch)` asks it to stop
(SIGTERM on Unix, which a program may catch to finish cleanly) where `kill` ends it at once; and
`process_id()` is this program's own number, for a pid file. `kill` and `terminate` signal the child
alone: a `sh -c "…"` killed leaves the commands it started running. `Child::kill_tree(&mut ch)` (D-0205)
ends the child and every process it started, and theirs (on Linux, found from `/proc`; on Windows with
`taskkill /T`). A process that left the tree first, a daemon that forked twice and now has init as its
parent, is not reached.""")
b += p("""<strong>Streaming between processes</strong> (D-0195). A `Child`'s pipes all belong to it, and
every call borrows it exclusively, so one thread cannot write a child's input while another reads
its output. `Child::take_input(&mut ch)` and `Child::take_output(&mut ch)` move a pipe out into a
`ChildInput` or `ChildOutput` of its own (`None` if it was already taken): give one to a thread
(`spawn(pump, out_a, in_b)`) and keep reading the other child here. `ChildInput::write`,
`ChildOutput::read` and `read_line` work as the `Child`'s own calls do; dropping an end closes it, and
an end outlives its `Child`.""")

b += h3("Cryptography, and bytes as text")
b += p("""<em>In `std::crypto`, with hexadecimal and base64 in `std::encoding::hex`, `std::encoding::base64` and `std::encoding::base32`.</em>""")
b += note("""Implemented to the standards `spec/21` §0 names, tested against their published vectors and against OpenSSL and Python's `cryptography` on loopback and in sweeps, fuzzed continuously (`impl/fuzz`); not independently audited.""", "warn", "Assurance")
b += p("""`sha256(data)` is the SHA-256 digest of some bytes, 32 of them as an `array<u8, 32>`;
`hmac_sha256(key, data)` is a message authentication code under a key, the way a webhook body,
a session cookie or a signed request is protected. Both come in a streaming form for a message that
arrives in pieces: `Sha256::new()`, `Sha256::update(&mut h, piece)` as often as needed,
`Sha256::finish(h)`; `HmacSha256` the same. A `Sha256` is a plain value, so a copy of a half-done
computation continues on its own. Everything is written in CobaltC (the spec lists it).""")
b += p("""<strong>Check a MAC with `digest_eq`, never with `==`.</strong> `digest_eq(a, b)` compares every byte
whatever the first difference, so how long the check takes says nothing about how many leading bytes
a sender guessed right. A digest is shown with `to_hex` and read back with `from_hex`; bytes that
must travel as text go through `base64_encode` and `base64_decode` (RFC 4648, padded; `base64url_*`, `*_unpadded` and `base32_*` are the other forms of the RFC). Random keys
come from `os_random_bytes`. A secret is rarely used as it arrives: `hkdf_sha256(salt, secret, info, len)`
derives `len` bytes of key material from it, bound to what they are for by `info`, so one secret
never keys two purposes (RFC 5869; TLS 1.3's key schedule is this function). When a protocol or
a file format names its hash, `hash(kind, data)`, `Hasher`, `hmac(kind, key, data)`, `Hmac` and the
`hkdf_*_with(kind, …)` forms take a `HashKind` (`Sha2_256`, `Sha2_384` or `Sha2_512`) at run time;
the SHA-256 forms are the same functions with `Sha2_256`.""")
b += p("""<strong>Encrypting.</strong> `chacha20_poly1305_seal(key, nonce, aad, plaintext)` encrypts and
authenticates (RFC 8439): a 32-byte key, a 12-byte nonce that must never repeat under one key, and
`aad`, data sent in the clear but protected from change; the result is the ciphertext and a 16-byte
tag. `chacha20_poly1305_open` gives the plaintext back, or `None` if a single bit of the message, the
tag or the `aad` was changed, and never any part of a refused message. <strong>Agreeing on a
key.</strong> Each side makes `x25519_private_key()` (a `SecretBytes`: cleared when it is dropped, read with
`SecretBytes::as_slice`), sends `x25519_public_key(private)`, and
computes `x25519(private, &their_public)`: both get the same 32 bytes, which nobody who
saw only the public keys can (RFC 7748); `None` means the other side sent a key that must be refused.
Feed the shared secret to `hkdf_sha256`, never use it as a key directly. <strong>The NIST
alternatives.</strong> `aes_gcm_seal` and `aes_gcm_open` are the same pair with AES-GCM (NIST SP
800-38D), for formats and protocols that require it: the key is 16, 24 or 32 bytes (AES-128, AES-192
or AES-256), the nonce 12. `p256_private_key`, `p256_public_key` and `p256_ecdh` agree on a key over
the P-256 curve; the public key is 65 bytes, and `None` means a key that must be refused. Where you
choose, X25519 agrees on a key faster than P-256; the two AEADs run at about the
same speed (AES-128-GCM and ChaCha20-Poly1305). All of these take the same steps
whatever the secret bytes are, so their timing reveals nothing but lengths; a key or nonce of the
wrong length is the fault `diag.crypto-length`.""")
b += code("""
import std;

fn main()
{
    SecretBytes alice = x25519_private_key();
    SecretBytes bob = x25519_private_key();
    array<u8, 32> alice_public = x25519_public_key(SecretBytes::as_slice(&alice));
    array<u8, 32> bob_public = x25519_public_key(SecretBytes::as_slice(&bob));
    array<u8, 32> shared = Option::unwrap(x25519(SecretBytes::as_slice(&alice), &bob_public));
    Vec<u8> nothing = Vec::new();
    Vec<u8> key = hkdf_sha256(&nothing, &shared, b"example key", 32);
    Vec<u8> nonce = Vec::filled(12, 0: u8);
    Vec<u8> sealed = chacha20_poly1305_seal(&key, &nonce, b"header", b"attack at dawn");
    // Bob derives the same key from his side of the exchange.
    array<u8, 32> bobs = Option::unwrap(x25519(SecretBytes::as_slice(&bob), &alice_public));
    Vec<u8> bob_key = hkdf_sha256(&nothing, &bobs, b"example key", 32);
    match (chacha20_poly1305_open(&bob_key, &nonce, b"header", &sealed))
    {
        Some(p) : printf("bob reads: %s\\n", &Result::unwrap_or(String::from_utf8(p), String::new())),
        None    : printf("refused\\n"),
    }
    sealed[0] = sealed[0] ^ 1;
    printf(
        "changed in transit: %s\\n",
        if (Option::is_none(&chacha20_poly1305_open(
            &bob_key,
            &nonce,
            b"header",
            &sealed,
        ))) { "refused" } else { "accepted" },
    );
}
""", title="A key exchange and an encrypted message", expect="ok",
     output="bob reads: attack at dawn\nchanged in transit: refused\n", section="s21", slug="aead")
b += table(["Function", "Does"], [
    ["`sha256(data)`, `Sha256::new()`, `Sha256::update(&mut h, data)`, `Sha256::finish(h)`", "the SHA-256 digest, in one call or in pieces: an `array<u8, 32>`"],
    ["`hmac_sha256(key, data)`, `HmacSha256::new(key)`, `update`, `finish`", "HMAC-SHA-256 under `key` (any length; a long key is hashed first)"],
    ["`digest_eq(a, b)`", "the same bytes, compared in a time that depends only on the lengths"],
    ["`hkdf_sha256(salt, ikm, info, len)`, `hkdf_extract(salt, ikm)`, `hkdf_expand(prk, info, len)`", "HKDF (RFC 5869): `len` bytes of key material derived from a secret, bound to `info`; at most 8160 bytes from one extracted key"],
    ["`chacha20_poly1305_seal(key, nonce, aad, plaintext)`, `chacha20_poly1305_open(key, nonce, aad, sealed)`", "authenticated encryption (RFC 8439): ciphertext and tag; the plaintext back, or `None` for anything changed"],
    ["`chacha20(key, nonce, counter, data)`, `poly1305(key, message)`", "the stream cipher and the one-time MAC the AEAD is built from"],
    ["`aes_gcm_seal(key, nonce, aad, plaintext)`, `aes_gcm_open(key, nonce, aad, sealed)`, `aes_encrypt_block(key, block)`", "AES-GCM (SP 800-38D) with a 16-, 24- or 32-byte key, as the ChaCha20-Poly1305 pair; the bare AES block cipher (FIPS 197)"],
    ["`x25519_private_key()`, `x25519_public_key(private)`, `x25519(private, their_public)`", "key agreement (RFC 7748): a key pair (the private key a `SecretBytes`), and the shared secret, `None` for a public key that must be refused"],
    ["`p256_private_key()`, `p256_public_key(private)`, `p256_ecdh(private, their_public)`", "key agreement over P-256: a private key (a `SecretBytes`), a 65-byte public key, and the 32-byte shared secret, `None` for a key that must be refused"],
    ["`sha512(data)`, `sha384(data)`, `Sha512`, `Sha384`", "the 64- and 48-byte SHA-2 digests, one-shot or streaming"],
    ["`hash(kind, data)`", "the digest by a `HashKind`: `Sha2_256`, `Sha2_384` or `Sha2_512`"],
    ["`rsa_verify_pkcs1v15(&key, kind, digest, sig)`, `rsa_verify_pss(&key, kind, digest, sig)`", "whether an RSA signature (PKCS #1 v1.5, or PSS with a digest-length salt) is the key's over that digest"],
    ["`ecdsa_verify(curve, public_key, digest, sig)`", "whether a DER ECDSA signature on `P256` or `P384` is the key's over that digest"],
    ["`hkdf_expand_label(secret, label, context, len)`", "TLS 1.3's key-schedule step (RFC 8446 §7.1)"],
    ["`Hasher::new(kind)`, `hmac(kind, key, data)`, `Hmac::new(kind, key)`, `hkdf_with(kind, salt, ikm, info, len)`, `hkdf_extract_with`, `hkdf_expand_with`, `hkdf_expand_label_with`", "the same over a `HashKind` chosen at run time (SHA-256, SHA-384 or SHA-512); results are `Vec<u8>`"],
    ["`ed25519_private_key()`, `ed25519_public_key(private)`, `ed25519_sign(private, message)`, `ed25519_verify(public, message, sig)`", "Ed25519 (RFC 8032): 32-byte keys (the private one a `SecretBytes`), 64-byte deterministic signatures over the whole message"],
    ["`ec_private_key(curve)`, `ec_public_key(curve, private)`, `ecdh(curve, private, their_public)`, `ecdsa_sign(curve, private, digest)`", "P-256 or P-384 keys (the private one a `SecretBytes`), key agreement, and a DER ECDSA signature over a digest with an RFC 6979 nonce"],
    ["`rsa_generate_key(bits)`, `RsaPrivateKey::new(n, e, d, p, q)`, `RsaPrivateKey::public_key(&key)`, `rsa_sign_pkcs1v15(&key, kind, digest)`, `rsa_sign_pss(&key, kind, digest)`", "an RSA key (2048 to 8192 bits), and signatures in the two encodings the verify functions check; signing over `Sha1` is the fault `diag.crypto-disallowed`"],
    ["`sha3_256(data)`, `sha3_224`, `sha3_384`, `sha3_512`; `shake128(data, n)`, `shake256(data, n)`, `Shake::new128()`, `Shake::new256()`, `absorb`, `squeeze`", "SHA-3 digests and SHAKE output of any length (FIPS 202)"],
    ["`MlKemKey::generate(params)`, `MlKemKey::encapsulation_key(&k)`, `ml_kem_encapsulate(params, ek)`, `MlKemKey::decapsulate(&k, ciphertext)`", "ML-KEM-768 or -1024 (FIPS 203): a ciphertext and a 32-byte shared secret (a `SecretBytes`); `None` for a wrong length"],
    ["`MlDsaKey::generate(params)`, `MlDsaKey::public_key(&k)`, `MlDsaKey::sign(&k, message, context)`, `ml_dsa_verify(params, public, message, context, sig)`", "ML-DSA-44, -65 or -87 (FIPS 204): hedged signatures with a context of up to 255 bytes"],
    ["`lms_verify(public, message, sig)`", "whether an LMS or HSS signature (RFC 8554) is the key's; no signing"],
    ["`SecretBytes::from_slice(bytes)`, `SecretBytes::random(n)`, `SecretBytes::as_slice(&s)`, `SecretBytes::eq(&a, &b)`, `zeroize(&mut buffer)`", "secret bytes cleared when they end, compared in constant time; clearing a buffer the program owns (`std::memory`)"],
    ["`hash_password(password)`, `verify_password(stored, password)`", "Argon2id password storage as a PHC string, and its check"],
    ["`argon2id(password, salt, passes, memory_kib, lanes, len)`, `pbkdf2(kind, password, salt, iterations, len)`", "the raw key-derivation functions (RFC 9106, RFC 8018)"],
    ["`blake2b(data, len)`, `Blake2b::new(len)`, `Blake2b::new_keyed(key, len)`, `update`, `finish`", "BLAKE2b (RFC 7693): a digest of 1 to 64 bytes, optionally keyed"],
    ["`to_hex(bytes)`, `from_hex(text)`", "lowercase hexadecimal and back (`ParseError` for a non-digit or an odd count)"],
    ["`base64_encode(bytes)`, `base64_decode(text)`", "base64 with `=` padding and back (`ParseError` for a bad character or length)"],
    ["`base64_encode_unpadded`, `base64_decode_unpadded`", "base64 with no `=` (a lone last character is a `ParseError`)"],
    ["`base64url_encode`, `base64url_decode`, `base64url_encode_unpadded`, `base64url_decode_unpadded`", "RFC 4648 §5, the alphabet with `-` and `_`: padded, and as JWTs and WebAuthn write it, unpadded; each alphabet refuses the other's two characters"],
    ["`base32_encode`, `base32_decode`, `base32_encode_unpadded`, `base32_decode_unpadded`", "RFC 4648 §6 base32 (capital `A`-`Z` and `2`-`7`), padded to eight characters or not, as one-time-password secrets are written (`std::encoding::base32`, `[Base32]`)"],
])
b += code("""
import std;

fn main()
{
    array<u8, 32> d = sha256(b"abc");
    printf("%s\\n", &to_hex(&d));
    array<u8, 32> mac = hmac_sha256(b"Jefe", b"what do ya want for nothing?");
    printf("%s\\n", &to_hex(&mac));
    array<u8, 32> again = hmac_sha256(b"Jefe", b"what do ya want for nothing?");
    printf("verified: %v\\n", digest_eq(&mac, &again));
    printf("%s\\n", &base64_encode(b"foobar"));
}
""", title="A digest, a MAC, and their text forms", expect="ok",
     output="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad\n5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843\nverified: true\nZm9vYmFy\n",
     section="s21", slug="crypto")

b += p("""<strong>Signatures.</strong> Three families, each with a key pair, a signing function and a
verifying one. <em>Ed25519</em> (RFC 8032) is the simplest and the one to choose where you can:
`ed25519_private_key()` (a `SecretBytes`), `ed25519_public_key(private)`, `ed25519_sign(private,
message)` gives 64 bytes, `ed25519_verify(&public, message, &sig)` says whether they are
that key's signature of that message. Signing is deterministic: the same key and message give the
same bytes, and no random number is involved that could repeat. <em>ECDSA</em> on `P256` or `P384`
(what certificates and TLS mostly carry): `ec_private_key(curve)` (a `SecretBytes`), `ec_public_key(curve, k)`
(the uncompressed point, 65 or 97 bytes), `ecdsa_sign(curve, &k, &digest)` (a DER
signature over the digest made with `hash`; the nonce is derived from the key and the digest as
RFC 6979 says, so it too is deterministic) and `ecdsa_verify(curve, public, digest, sig)`; the same
keys do key agreement with `ecdh(curve, &k, &their_public)`, of which the `p256_*`
functions are the P-256 case. <em>RSA</em>: `rsa_generate_key(2048)` makes an `RsaPrivateKey`
(in seconds; fewer than 2048 bits is the fault `diag.crypto-length`, `[Rsa-Generate]`), or `RsaPrivateKey::new(n, e, d, p, q)` builds one
from numbers read elsewhere (`None` if they do not fit together); `rsa_sign_pkcs1v15(&key, kind,
&digest)` and `rsa_sign_pss(&key, kind, &digest)` sign the digest in the two standard
encodings, `RsaPrivateKey::public_key(&key)` gives the `RsaPublicKey` that `rsa_verify_pkcs1v15` and
`rsa_verify_pss` check with. Ed25519, ECDSA and RSA signing take the same steps whatever the key
(`[Constant-Time]`). RSA signing is not blinded, and building an `RsaPrivateKey` from its numbers is
not constant-time, so build a key once, not where an attacker can time it. An RSA signature is checked
against the public key before it leaves. Verification
uses only public values and answers `false` for anything malformed.""")
b += p("""<strong>Keys in files.</strong> Keys travel in the encodings every tool writes, in
`std::x509`: a public key as a SubjectPublicKeyInfo (`CertKey::from_der`, `from_pem`, `to_der`,
`to_pem`), a private key as PKCS #8 (`PrivateKey::from_der`, `from_pem`, `to_der`, `to_pem`), where
`from_pem` also reads the older `RSA PRIVATE KEY` and `EC PRIVATE KEY` blocks. A `PrivateKey` is
`RsaPrivate`, `EcPrivate`, `Ed25519Private` or `MlDsaPrivate`, moved and not copied (`PrivateKey::clone`
copies one), its secret parts cleared when it is dropped; `PrivateKey::public_key(&key)` is its `CertKey`, and
`sign(&key, &scheme, message)` signs a whole message under a `SignatureScheme` the way
`verify_signature` checks it, hashing first where the scheme says so. A certificate's key is a
`CertKey` too, so a program can check a signature against a certificate it parsed.""")
b += code("""
import std;

fn main()
{
    SecretBytes private = ed25519_private_key();
    array<u8, 32> public = ed25519_public_key(SecretBytes::as_slice(&private));
    array<u8, 64> sig = ed25519_sign(SecretBytes::as_slice(&private), b"release 1.4.0");
    printf("genuine: %v\\n", ed25519_verify(&public, b"release 1.4.0", &sig));
    printf("altered: %v\\n", ed25519_verify(&public, b"release 1.4.1", &sig));
    // The same key, written the way openssl would.
    PrivateKey key = Ed25519Private(private);
    String pem = PrivateKey::to_pem(&key);
    printf("%s", &pem[0..27]);
    printf("\\nread back: %v\\n", Result::is_ok(&PrivateKey::from_pem(&pem)));
}
""", title="Signing a release note", expect="ok",
     output="genuine: true\naltered: false\n-----BEGIN PRIVATE KEY-----\nread back: true\n", section="s21", slug="sign")
b += p("""<strong>Passwords.</strong> Store `hash_password(&password)`, a text like
`$argon2id$v=19$m=19456,t=2,p=1$…$…` that records the Argon2id parameters and the random salt beside
the result; check a login with `verify_password(stored, &attempt)`. Argon2id (RFC 9106) costs
memory as well as time (19 MiB and two passes here, the OWASP recommendation), so a stolen table
cannot be searched at hardware speed; the parameters can be raised later and old entries still
verify, since each carries its own. Never store a plain `sha256` of a password, salted or not. For
the formats that predate Argon2, `pbkdf2(kind, password, salt, iterations, len)` is PBKDF2 over
HMAC, and `argon2id(password, salt, passes, memory_kib, lanes, len)` is the raw function.
`blake2b(data, len)` (RFC 7693, up to 64 bytes, `Blake2b::new_keyed` for a keyed MAC) is the fast
hash Argon2 is built on. `hash_password` touches 19 MiB of memory twice, word by word.""")

b += p("""<strong>SHA-1</strong> is there too (`Sha1`, `sha1`, and `Sha1` as a `HashKind` for `hmac`,
`pbkdf2` and `Hasher`, D-0181), because older protocols still require it: RFC 6238's one-time
passwords default to HMAC-SHA-1, and git names its objects by it. It is legacy — collisions have been
made — so it is for checking what others produce, never for a new signature.""")

b += h4("SHA-3 and SHAKE")
b += p("""`sha3_256(data)` (and `sha3_224`, `sha3_384`, `sha3_512`) is the SHA-3 digest of FIPS 202
(`[Sha3]`): a different construction from SHA-2, for formats that name it and as a second family
should one ever weaken. SHAKE128 and SHAKE256 give as many bytes as asked: `shake256(data, n)` in one
call, or `Shake::new256()`, `Shake::absorb(&mut s, piece)` as often as needed, then
`Shake::squeeze(&mut s, n)` as often as needed (`[Shake]`). Squeezing in pieces gives the same bytes
as one squeeze; absorbing after the first squeeze is a fault, since the output would no longer be a
function of everything absorbed. A `Shake` is a plain value, so a copy continues on its own.
`conf.sha3-vectors` (`impl/conformance/21-standard-library-semantics/crypto_sha3_ok.cb`) shows each.""")

b += h4("Secrets in memory: `SecretBytes` and `zeroize`")
b += p("""A key that is freed with its bytes still in it can turn up later in a core dump, in memory
the allocator hands to other code, or in what a read past a bound shows. `SecretBytes` (in
`std::memory`) holds bytes and overwrites them with zeros when it ends, on every path
(`[Secret-Bytes]`): `SecretBytes::from_slice(bytes)` copies some in,
`SecretBytes::random(n)` draws `n` from the system's generator, `SecretBytes::as_slice(&s)` lends them
to a function that takes `slice<u8, shared>`, `SecretBytes::eq` compares two in a time that depends
only on their lengths, and `SecretBytes::clone` is the only way to copy one: assignment moves it.
`zeroize(&mut buffer)` clears a buffer of plain values the program owns, by stores the C compiler may
not leave out as dead (`[Zeroize]`). Every private key `std` makes is a `SecretBytes`, or clears
itself the same way (`RsaPrivateKey`, `MlDsaKey`, `MlKemKey`, `PrivateKey`), and a TLS stream clears
its traffic keys (`[Tls-Secrets]`). What a library can promise has an edge: a copy the program makes
(a `Vec` filled from `as_slice`, the array `Sha256::finish` returns) is the program's to clear, and
copies the C compiler keeps in registers are out of reach. Keep secrets in a `SecretBytes` and
pass them by `as_slice`, and there is nothing else to clear.""")
b += code("""
import std;

fn main() : u8
{
    array<u8, 6> x = [1, 2, 3, 4, 5, 6];
    zeroize(&mut x[1..4]);
    printf("bytes: %v %v %v %v %v %v\\n", x[0], x[1], x[2], x[3], x[4], x[5]);
    array<u32, 3> w = [7, 0xFFFFFFFF, 9];
    zeroize(&mut w[1..3]);
    printf("words: %v %v %v\\n", w[0], w[1], w[2]);
    Vec<u8> none = Vec::new();
    zeroize(&mut none);
    SecretBytes a = SecretBytes::from_slice(b"secret");
    SecretBytes b = SecretBytes::clone(&a);
    SecretBytes c = SecretBytes::from_slice(b"secreT");
    SecretBytes d = SecretBytes::from_slice(b"secrets");
    printf("length %v, byte %v\\n", SecretBytes::len(&a), SecretBytes::as_slice(&a)[2]);
    printf("equal to its clone %v, to other bytes %v, to a longer one %v\\n", SecretBytes::eq(&a, &b), SecretBytes::eq(&a, &c), SecretBytes::eq(&a, &d));
    SecretBytes r = SecretBytes::random(48);
    SecretBytes s = SecretBytes::random(48);
    printf("random: %v bytes, two draws equal %v\\n", SecretBytes::len(&r), SecretBytes::eq(&r, &s));
    SecretBytes e = SecretBytes::from_slice(&none);
    printf("empty: length %v, equal to an empty draw %v\\n", SecretBytes::len(&e), SecretBytes::eq(&e, &SecretBytes::random(0)));
    0
}
""", title="Clearing memory and holding a secret (the case conf.secret-bytes)", expect="ok",
     output="bytes: 1 0 0 0 5 6\nwords: 7 0 0\nlength 6, byte 99\nequal to its clone true, to other bytes false, to a longer one false\nrandom: 48 bytes, two draws equal false\nempty: length 0, equal to an empty draw true\n",
     section="s21", slug="secretbytes")

b += h4("Post-quantum: ML-KEM, ML-DSA and LMS")
b += p("""X25519, ECDH, ECDSA, Ed25519 and RSA all fall to a large enough quantum computer, and traffic
recorded today can be decrypted then. Three NIST standards replace them where that matters (D-0348).
<strong>ML-KEM</strong> (FIPS 203, `std::crypto::kem`) agrees on a key by encapsulation rather than
by exchange: the receiver makes `MlKemKey::generate(MlKem768)` (or `MlKem1024`) and publishes
`MlKemKey::encapsulation_key(&k)`; the sender calls `ml_kem_encapsulate(MlKem768, &ek)`, which gives a
ciphertext to send and a 32-byte `shared_secret` (a `SecretBytes`); the receiver gets the same secret
from `MlKemKey::decapsulate(&k, &ciphertext)` (`[MlKem-Keys]`, `[MlKem-Encapsulate]`,
`[MlKem-Decapsulate]`). A ciphertext that was not made for the key still decapsulates, to a
different secret and in the same time, so nothing about the key leaks through a refusal; feed the
secret to `hkdf_sha256` as you would X25519's. `None` means an input of the wrong length, or an
encapsulation key that fails FIPS 203's check. A key can be kept as its 64-byte seed
(`MlKemKey::seed`, `MlKemKey::from_seed`). `conf.ml-kem-exchange` runs NIST's and Wycheproof's vectors
and an exchange.""")
b += p("""<strong>ML-DSA</strong> (FIPS 204, `std::crypto::mldsa`) signs: `MlDsaKey::generate(MlDsa65)`
(or `MlDsa44`, `MlDsa87`), `MlDsaKey::public_key(&k)`, `MlDsaKey::sign(&k, message, context)` and
`ml_dsa_verify(MlDsa65, &public, message, context, &sig)` (`[MlDsa-Keys]`, `[MlDsa-Sign]`,
`[MlDsa-Verify]`). The context, up to 255 bytes and usually empty, binds a signature to what it is
for. Signing is hedged: two signatures of one message differ, each made with fresh randomness beside
the key, and `sign_deterministic` gives the repeatable form. Keys and signatures are large (a
public key of 1312 to 2592 bytes, a signature of 2420 to 4627), the price of the security. ML-DSA
signing takes no branch on the key's secret values beyond what FIPS 204 itself publishes; key
generation draws two secret vectors by rejection, as the standard does, which is recorded as known.
Certificates carry ML-DSA keys and signatures (RFC 9881), and `PrivateKey::MlDsaPrivate` reads and
writes them in PKCS #8.""")
b += code("""
import std;

fn show(str name, MlDsaParams p, usize set)
{
    MlDsaKey key = MlDsaKey::generate(p);
    SecretBytes seed = MlDsaKey::seed(&key);
    Vec<u8> pk = MlDsaKey::public_key(&key);
    MlDsaKey again = Option::unwrap(MlDsaKey::from_seed(p, SecretBytes::as_slice(&seed)));
    MlDsaKey copy = MlDsaKey::clone(&key);
    Vec<u8> none = Vec::new();
    Vec<u8> sig = Option::unwrap(MlDsaKey::sign(&copy, b"message", &none));
    usize got = match (MlDsaKey::params(&key))
    {
        MlDsa44 : 44,
        MlDsa65 : 65,
        MlDsa87 : 87,
    };
    printf(
        "%s: public key %v bytes, signature %v bytes; seed %v bytes, lengths %v, set %v, same key from the seed %v, clone signs %v\\n",
        name,
        ml_dsa_public_key_len(p),
        ml_dsa_signature_len(p),
        SecretBytes::len(&seed),
        Vec::len(&pk) == ml_dsa_public_key_len(p) && Vec::len(&sig) == ml_dsa_signature_len(p),
        got == set,
        slice_eq(&MlDsaKey::public_key(&again), &pk),
        ml_dsa_verify(p, &pk, b"message", &none, &sig),
    );
}

fn main() : u8
{
    show("ML-DSA-44", MlDsa44, 44);
    show("ML-DSA-65", MlDsa65, 65);
    show("ML-DSA-87", MlDsa87, 87);
    0
}
""", title="An ML-DSA key of each size (the case conf.mldsa-key-parts)", expect="ok",
     output="ML-DSA-44: public key 1312 bytes, signature 2420 bytes; seed 32 bytes, lengths true, set true, same key from the seed true, clone signs true\nML-DSA-65: public key 1952 bytes, signature 3309 bytes; seed 32 bytes, lengths true, set true, same key from the seed true, clone signs true\nML-DSA-87: public key 2592 bytes, signature 4627 bytes; seed 32 bytes, lengths true, set true, same key from the seed true, clone signs true\n",
     section="s21", slug="mldsa")
b += p("""<strong>LMS</strong> (RFC 8554, SP 800-208, `std::crypto::lms`) is a hash-based signature
used for firmware and software updates, whose security rests on the hash alone. `lms_verify(public,
message, sig)` checks one, one to eight HSS levels over SHA-256 or SHAKE256 (`[Lms-Verify]`); it
answers `false` for anything malformed, never a fault. There is no signing: an LMS key may sign each
one-time key once only, and keeping that state across crashes and copies is the signer's, not a
library's.""")
b += p("""<strong>Old algorithms, refused for new work.</strong> `rsa_sign_pkcs1v15`, `rsa_sign_pss` and
`sign` with an RSA scheme over `Sha1` are the fault `diag.crypto-disallowed` before anything is
computed (`[Crypto-Disallowed]`, NIST SP 800-131A); sign over `Sha2_256`, `Sha2_384` or `Sha2_512`.
Checking an old SHA-1 signature still works, since others made them. `rsa_generate_key` makes keys of
2048 to 8192 bits; a 1024-bit key read from a file still loads and signs.""")

b += h3("Big integers")
b += p("""<em>In `std::math`.</em>""")
b += p("""A `BigUint` is an unsigned integer of any size: `add`, `sub`, `mul`, `div_rem` (a `BigDivision`
of `quotient` and `remainder`), `rem`, `mod_pow`, `mod_inverse`, `clone`, shifts, `eq` and `less`, and conversions to and from
big-endian bytes and decimal text. It owns its digits, so it is a resource: reassign one with
`overwrite`, and take a division apart by destructuring. Its operations take time that depends on the
numbers, so it is for public values, never for a secret key.""")
b += code("""
import std;

fn main()
{
    BigUint f = BigUint::from_u64(1);
    for (u64 i = 2; i <= 30; i += 1)
    {
        overwrite(&mut f, BigUint::mul(&f, &BigUint::from_u64(i)));
    }
    printf("30! = %s\\n", &BigUint::text(&f));
    BigDivision { quotient, remainder } = BigUint::div_rem(&f, &BigUint::from_u64(1000000007));
    printf("mod 1000000007 = %s\\n", &BigUint::text(&remainder));
}
""", title="Thirty factorial", expect="ok", output="30! = 265252859812191058636308480000000\nmod 1000000007 = 109361473\n", section="s21", slug="biguint")

b += h3("Statistics")
b += p("""<em>In `std::stats`.</em>""")
b += p("""Descriptive statistics over a slice of numbers of any numeric type (D-0267). `sum(&v)` adds
in the slice's own type, checked, so an integer sum that does not fit faults as `+` does. `mean`,
`variance` and `stddev` (of the population: divided by the count), `sample_variance` and
`sample_stddev` (divided by one less, for a sample of a larger population), `median`,
`percentile(data, p)` (`p` from 0 to 100, interpolated between the two sorted values it falls between,
as spreadsheets do), `minimum` and `maximum` each convert the values to `f64` and give an
`Option<f64>`: `None` for an empty slice, and for a sample statistic of fewer than two values, because
no data is ordinary input rather than a bug. `describe(data)` gives the count, minimum, maximum, mean,
standard deviation and median as one `Summary`. Sums go left to right and the variance takes two
passes, so the same data always gives the same result. A NaN among the values makes a mean a
NaN, sorts last for the median, and is passed over by `minimum` and `maximum`.""")
b += code("""
import std;

fn main()
{
    array<f64, 7> scores = [71.5, 88.0, 64.0, 92.5, 79.0, 88.0, 55.5];
    printf("mean %.2f, stddev %.2f (sample %.2f)\\n",
           Option::unwrap(mean(&scores)),
           Option::unwrap(stddev(&scores)),
           Option::unwrap(sample_stddev(&scores)));
    printf("median %v, quartiles %v and %v\\n",
           Option::unwrap(median(&scores)),
           Option::unwrap(percentile(&scores, 25.0)),
           Option::unwrap(percentile(&scores, 75.0)));
    Vec<i64> sizes = Vec::new();
    Vec::push(&mut sizes, 4096);
    Vec::push(&mut sizes, 512);
    Vec::push(&mut sizes, 1_048_576);
    printf(
        "%v bytes in %v files, the largest %v\\n",
        sum(&sizes),
        Vec::len(&sizes),
        Option::unwrap(maximum(&sizes)),
    );
    Vec::clear(&mut sizes);
    printf("%v\\n", Option::is_none(&describe(&sizes)));
}
""", title="Scores and sizes", expect="ok",
     output="mean 76.93, stddev 12.80 (sample 13.83)\nmedian 79.0, quartiles 67.75 and 88.0\n1053184 bytes in 3 files, the largest 1048576.0\ntrue\n",
     section="s21", slug="stats")

b += h3("Certificates")
b += p("""<em>In `std::x509`.</em>""")
b += note("""Implemented to the standards `spec/21` §0 names, tested against certificates, keys, CRLs and OCSP responses OpenSSL and Go made and against the system's root bundle, fuzzed continuously (`impl/fuzz`); not independently audited.""", "warn", "Assurance")
b += p("""`Certificate::parse(der)` reads an X.509 certificate; `certificates_from_pem(text)` reads every
certificate in PEM text. A `TrustStore` holds the roots a chain may end at: `TrustStore::system()` reads
the operating system's bundle on Unix (on Windows, pass a bundle to `TrustStore::from_pem_file`).
`verify_chain(&leaf, &intermediates, &roots, host, &now, &policy)` decides whether a server's certificates
prove it is `host` under a `CertPolicy` (`CertPolicy::standard()` for general use: which signature
algorithms, key sizes and curves are accepted, and whether revocation status is required): the leaf names the host (a DNS name, a one-label wildcard, or an IP address; never
the common name), every certificate is in date and signed by the next, every issuer is a CA, and the
chain ends at a root. The error says why not: `HostMismatch`, `Expired`, `UnknownAuthority` and so on.
The policy's profiles are `CertPolicy::standard()`, `cnsa1()`, `cnsa2()` (ML-DSA-87 only, status
required) and `ism()`; a key below the policy's size is `WeakKey`, an algorithm it does not list
`UnsupportedAlgorithm` (`[Cert-Policy]`). No profile accepts a SHA-1 signature. Certificates with
ML-DSA keys and signatures (RFC 9881) are read and verified like any other.""")
b += h4("Revocation: CRLs and OCSP")
b += p("""A certificate can be withdrawn before it expires. Two kinds of signed statement say so: a
certificate revocation list (CRL) that its issuer publishes, and an OCSP response about one
certificate, which a TLS server can staple to its handshake. `Crl::parse(der)` and
`crls_from_pem(text)` read lists (`[Crl-Parse]`), gathered in a `CrlStore`; `OcspResponse::parse(der)`
reads a response (`[Ocsp-Parse]`). `verify_chain_with(&leaf, &intermediates, &roots, host, &now,
&policy, usage, &crls, staple)` is `verify_chain` with them: it takes the usage (`ServerAuth`, or
`ClientAuth` for a client's certificate, where the host is not consulted), and for each certificate
of the path it asks the lists and, for the leaf, the stapled response, whether it is revoked
(`[Verify-Chain-With]`, `[Crl-Status]`, `[Ocsp-Status]`). A list or response counts only when its
issuer's signature verifies, the policy accepts its algorithm, and it is current: data that is
stale, or says nothing of when it ends, establishes nothing, even when it lists the certificate. A
revoked certificate is `Revoked` under any policy; a policy that requires status (`cnsa2`) refuses a
path whose status is not established with `StatusUnknown`; otherwise the result's `status_checked`
says whether it was. Nothing here fetches: `HttpClient::fetch_crls` does, within bounds (see HTTP
below), and a TLS server staples. A staple covers the leaf only, so a profile that requires status
of a chain with an intermediate needs that intermediate's CRL. `conf.x509-crl`, `conf.x509-ocsp` and
`conf.x509-policy` show each case.""")

b += h3("TLS")
b += p("""<em>In `std::tls`.</em>""")
b += note("""Implemented to RFC 8446 and the ML-KEM and ML-DSA drafts for TLS, tested against its vectors, against OpenSSL's `s_client` and `s_server`, and against OpenSSL 4.1.1 and Go 1.27.5 with every profile on loopback (`impl/fuzz/interop`), fuzzed continuously (`impl/fuzz`); not independently audited.""", "warn", "Assurance")
b += p("""`TlsStream::connect(addr, server_name, &roots, &config)` opens a TLS 1.3 connection: it checks the
server's certificate chain against `roots` and `server_name`, and then `read`, `read_exact`, `write`
and `close` carry data encrypted and authenticated. `TlsStream::client(tcp, …)` does the same over a
`TcpStream` the program connected and configured itself (its timeouts apply). `config` is a `TlsConfig`: the key-exchange groups, cipher suites and signature
schemes offered, the `CertPolicy` for certificates, and whether their revocation status is asked for.
`TlsConfig::standard()` is the one for general use: post-quantum key exchange first (X25519MLKEM768,
then the other hybrids and ML-KEM alone), the classical groups after it, AES-256-GCM first, and ML-DSA,
ECDSA, Ed25519 and RSA-PSS signatures. `TlsConfig::cnsa1()` is CNSA 1.0 (P-384, AES-256-GCM, ECDSA on
P-384 or RSA-PSS of at least 3072 bits), `TlsConfig::cnsa2()` CNSA 2.0 (ML-KEM-1024, AES-256-GCM,
ML-DSA-87, the status of every certificate required), `TlsConfig::ism()` the Australian ISM's choices
(ML-KEM-1024 first, ML-DSA-87 or ML-DSA-65, ECDSA, RSA-PSS). `TlsStream::info(&s)` says what a
connection negotiated (group, suite, scheme, whether the key exchange was post-quantum, whether status
was established). Only TLS 1.3 is spoken; a
failure is a `TlsError` saying whether it was the network, the certificate, the handshake or an
alert. The example is shown, not run: it needs the network.""")
b += code("""
import std;

fn main() : u8
{
    TrustStore roots = match (TrustStore::system())
    {
        Ok(t)  : t,
        Err(_) : return 1,
    };
    IpAddr ip = Result::unwrap(IpAddr::parse("1.1.1.1"));
    TlsStream s = match (TlsStream::connect(SocketAddr::new(ip, 853), "cloudflare-dns.com", &roots, &TlsConfig::standard()))
    {
        Ok(s)  : s,
        Err(e) :
        {
            eprintf("tls: %s\\n", TlsError::text(&e));
            return 1;
        },
    };
    // … a DNS-over-TLS query: a 2-byte length, then the DNS message …
    _ = TlsStream::close(&mut s);
    0
}
""", title="Connecting to a DNS-over-TLS resolver (needs the network)")

b += p("""<strong>Serving TLS</strong> (D-0186). `TlsStream::server(tcp, &key, &chain, &config)` performs the
handshake as the server, with a `PrivateKey` (RSA, P-256, P-384, Ed25519 or ML-DSA, read with
`PrivateKey::from_pem`) and the server's certificate chain (`certificates_from_pem`, the server's
own certificate first); the configuration's first suite and group that the client offers, and the key's signature scheme, are
chosen, and a client that cannot agree is answered with an alert. Afterwards `read_line`, `read`,
`write` and `close` work as on the client side, and `peer_certificate` (the server's certificate on a client; on a server the client's, when the
configuration asked for one with `client_roots` and the client sent it, else `None`) is there for pinning. `TcpStream::try_clone` has no counterpart
on a `TlsStream`: its record keys are one state. The example is shown, not run: it needs a key and
a certificate (`openssl req -x509 -newkey ed25519 -nodes -subj /CN=localhost -addext
subjectAltName=DNS:localhost` makes a self-signed pair for development).""")
b += code("""
import std;

fn main() : u8
{
    PrivateKey key = Result::unwrap(PrivateKey::from_pem(&Result::unwrap(read_file("server.key"))));
    Vec<Certificate> chain = certificates_from_pem(&Result::unwrap(read_file("server.crt")));
    TcpListener l = Result::unwrap(TcpListener::bind(Result::unwrap(SocketAddr::parse("0.0.0.0:8443"))));
    while (true)
    {
        TcpStream tcp = Result::unwrap(TcpListener::accept(&mut l));
        TlsStream s = match (TlsStream::server(tcp, &key, &chain, &TlsConfig::standard()))
        {
            Ok(s)  : s,
            Err(e) :
            {
                eprintf("handshake: %s\\n", TlsError::text(&e));
                continue;
            },
        };
        while (Some(line) = Result::unwrap_or(TlsStream::read_line(&mut s), None))
        {
            _ = TlsStream::write_text(&mut s, "echo: ");
            _ = TlsStream::write_text(&mut s, &line);
            _ = TlsStream::write_text(&mut s, "\\n");
        }
        _ = TlsStream::close(&mut s);
    }
    0
}
""", title="A TLS echo server (needs a key and a certificate)")
b += h4("Choosing what a connection accepts: `TlsConfig`")
b += p("""Pass `&TlsConfig::standard()` unless a rule you must follow names a profile. It offers
post-quantum key exchange first and still connects to servers that have none, so it costs nothing
where the peer is classical and protects recorded traffic where it is not. `TlsConfig::cnsa1()`,
`cnsa2()` and `ism()` offer only what their documents allow and refuse a peer that offers nothing
else: a connection under them either meets the profile or fails. A `TlsConfig` is a plain struct
whose lists can be edited, in order of preference (`[Tls-Config]`); a configuration that permits
nothing, or repeats an entry, is `Err(PolicyRefused)` before anything is sent. `TlsStream::info(&s)`
tells what was negotiated: the group, the suite, the signature scheme, whether the key exchange was
post-quantum and whether the certificates' status was established (`[Tls-Info]`).""")
b += p("""<strong>Post-quantum key exchange.</strong> The hybrid groups X25519MLKEM768, SecP256r1MLKEM768
and SecP384r1MLKEM1024 join ML-KEM to a classical exchange, so the key is safe while either part is;
ML-KEM-768 and ML-KEM-1024 can also be used alone (`[Tls-Hybrid-Groups]`). A server keeps its own
order of preference and asks the client again (a HelloRetryRequest) only to connect at all or to gain
a post-quantum group. Handshakes can be signed with ML-DSA (`[Tls-MlDsa]`): a server with an ML-DSA
key and certificate serves a client that lists ML-DSA, as `standard` and `cnsa2` do.""")
b += p("""<strong>Client certificates.</strong> A server whose configuration has `client_roots` asks
every client for a certificate and verifies it for client authentication; with
`require_client_certificate` a client that sends none is refused (alert 116), without it the client
is let in and the program sees that `peer_certificate` is `None` (`[Tls-Client-Certificate]`). A
client presents one when its configuration's `identity` is a `ClientIdentity` (its `PrivateKey` and
chain). On the server's stream `peer_certificate` and `peer_chain` give what the client sent
(`[Tls-Peer-Chain]`).""")
b += p("""<strong>Revocation status and stapling.</strong> A client asks for a stapled OCSP response
(`request_status`, on in every profile) and checks it, and the CRLs in its configuration's `crls`,
with the chain; a server sends the response in its configuration's `staple` when asked
(`[Tls-Status-Request]`). Under `cnsa2` a server certificate whose status is not established is
refused (`StatusUnknown`); under any profile a revoked one is.""")
b += p("""<strong>Bounds and alerts.</strong> A handshake message, a record and the number of records
that carry nothing are bounded (`[Tls-Limits]`), and every refusal tells the peer why with the
standard alert before the error is returned (`[Tls-Alerts]`). A client that must not wait for a slow
server for ever uses `TlsStream::client_until(tcp, name, &roots, &config, deadline_ns, timeout_ms)`,
which bounds the whole handshake by a `monotonic_ns` deadline however the server spaces its bytes
(`[Tls-Client-Until]`); a server uses `TlsStream::server_until(tcp, &key, &chain, &config,
deadline_ns, timeout_ms)` the same way, so a client that sends its ClientHello a byte at a time cannot
hold a handshake past the deadline (`[Tls-Server-Until]`), and an `HttpServer` does so for every https
connection, within its `handshake_timeout_ms` (30 s unless set). The record keys, traffic secrets and ephemeral keys are cleared before their memory is released
(`[Tls-Secrets]`).""")

b += h3("HTTP")
b += p("""<em>In `std::http`.</em>""")
b += note("""Implemented to RFC 9110 and RFC 9112, tested against curl and Python's servers on loopback, fuzzed continuously (`impl/fuzz`); not independently audited.""", "warn", "Assurance")
b += p("""`http_get(url)` fetches a URL and `http_post(url, content_type, body)` posts to one; each gives
a `Response` with its `status`, `reason`, `headers` and whole `body`, or an `HttpError` saying what
went wrong (the network, TLS, a malformed URL or message, a limit). Both follow redirects (within one origin as they come; a redirect from `https` to `http` is refused
with `InsecureRedirect` unless the client's `allow_insecure_redirect` is set, and any `http` URL with
`InsecureUrl` when its `https_only` is; a 307 or 308 to another origin is followed only for a GET or
HEAD without a body; once a redirect leaves an origin the request's own headers are not sent on), decode
chunked bodies and speak `https` through `std::tls` with the system roots. A program that makes more
than one request, or wants a timeout, a header on every request or a smaller body limit, keeps an
`HttpClient` and calls `HttpClient::send(&mut client, &request)`: the roots are loaded once, at the
first `https` request. `Url::parse` takes a URL apart (`scheme`, `host`, `port`, `path`, `query`),
`percent_encode` and `percent_decode` handle the escaping, `find_header` (or
`Response::header`) finds a header whatever its case, and `Response::text` gives the body as a `String`
(an error when it is not UTF-8). HTTP/1.1 only and one connection per request, unless the
client's `keep_alive` is set (D-0195): then the connection stays open while the server allows, and
the next request to the same host and port goes on it (a server for such a client must not count
on one connection per request). If that connection turns out closed before any answer, a GET, HEAD,
PUT, DELETE, OPTIONS or TRACE is sent again on a fresh one; a POST is not -- the server may have acted
on it -- and is `ConnectionClosed` for the program to decide. No compression and no cookies; what a server sends compressed it sends only when asked, so plain
requests get plain bodies.""")
b += p("""<strong>Serving.</strong> `HttpServer::bind(addr)` listens; `HttpServer::accept(&mut server)`
gives each client's `HttpConnection`, on which `HttpConnection::request(&mut c)` parses the next
request (`Ok(None)` once the client is done, or when it sends nothing more within the server's
`timeout_ms`: an idle keep-alive connection ends quietly) and `HttpConnection::respond(&mut c, status, &headers,
body)` writes the answer with the right `Content-Length`, reason phrase and `Connection` header,
keeping the connection open when the client asked for that. A malformed request is an `Err` the
program answers with 400: among them one whose length is ambiguous (two `Content-Length` fields that
differ, one that is not digits, two `Transfer-Encoding` fields), one with two `Host` fields, and one
with a control byte in its target or a field, the forms a proxy and a server could read two ways (or 413 for one over `max_body`); the connection then closes. Handle each
connection in its own thread with `spawn`, as the example does; `HttpServer::bind` speaks plain HTTP and
`bind_tls` https (below). The example is hermetic: its client and server are the same program.""")
b += code("""
import std;

fn serve(HttpConnection c) : u8
{
    while (true)
    {
        Vec<Header> headers = Vec::new();
        Vec::push(&mut headers, Header::new("Content-Type", "text/plain"));
        match (HttpConnection::request(&mut c))
        {
            Ok(Some(req)) :
            {
                if (req.url == "/health")
                {
                    _ = HttpConnection::respond(&mut c, 200, &headers, b"ok\\n");
                }
                else if (req.method == "POST" && req.url == "/echo")
                {
                    _ = HttpConnection::respond(&mut c, 200, &headers, &req.body);
                }
                else
                {
                    _ = HttpConnection::respond(&mut c, 404, &headers, b"no such page\\n");
                }
            },
            Ok(None) : return 0,
            Err(_)   :
            {
                _ = HttpConnection::respond(&mut c, 400, &headers, b"bad request\\n");
                return 1;
            },
        }
    }
    0
}

fn accept_two(HttpServer s) : u8
{
    for (usize i = 0; i < 2; i += 1)
    {
        match (HttpServer::accept(&mut s))
        {
            Ok(c)  : { _ = join(spawn(serve, c)); },
            Err(_) : return 1,
        }
    }
    0
}

fn main()
{
    HttpServer s = Result::unwrap(HttpServer::bind(SocketAddr::new(IpAddr::localhost_v4(), 0)));
    String base = sprintf("http://127.0.0.1:%u", HttpServer::local_addr(&s).port);
    auto server = spawn(accept_two, s);
    match (http_get(&sprintf("%s/health", &base)))
    {
        Ok(r)  : printf("%u %s: %s", r.status, &r.reason, &Result::unwrap_or(Response::text(&r), String::new())),
        Err(e) : printf("error: %s\\n", HttpError::text(&e)),
    }
    match (http_post(&sprintf("%s/echo", &base), "text/plain", b"hello there"))
    {
        Ok(r)  : printf("%u, %s echoed %v bytes: %s\\n", r.status, Option::unwrap_or(Response::header(&r, "content-type"), StringView::of("?")), Vec::len(&r.body), &Result::unwrap_or(Response::text(&r), String::new())),
        Err(e) : printf("error: %s\\n", HttpError::text(&e)),
    }
    printf("server thread: %u\\n", join(server));
}
""", title="A health check and an echo, served and fetched", expect="ok",
     output="200 OK: ok\n200, text/plain echoed 11 bytes: hello there\nserver thread: 0\n", section="s21", slug="http")

b += p("""<strong>https, forms and compressed bodies.</strong> `HttpServer::bind_tls(addr, key, chain, config)`
(`TlsConfig::standard()` for the defaults) makes the same server speak https (D-0186): each connection's TLS handshake is done by its first
`request` (or `respond`), on the thread that handles the connection, so a client that connects and
never finishes the handshake holds up only its own connection; a client that fails it is
`Err(HttpTlsFailure(_))` from that call, and `accept`'s error is an `HttpError`. A request's query
string and a form body are read with `Url::query_pairs(&url)` and `form_decode(text)`, each a
`Vec<Param>` (`name`, `value`, compared exactly) searched with `find_param`, the pairs split at `&`
only (a `;` is part of a value, as browsers and Python read it); `form_encode` writes one (D-0181).
`respond` refuses (`Err(BadMessage)`, nothing written) a header whose value holds a CR, an LF or
another control byte, so a value taken from the request, such as a redirect's `Location`, cannot
split the response; the client refuses such a header, and `Url::parse` a URL with a space or a
control byte, before anything is sent. The client offers `Accept-Encoding: gzip, deflate`
and decodes a body a server sends that way, dropping the header, so `r.body` is always the plain
bytes (D-0183). A header a program pushes to `client.headers` under the name of a default one
(`User-Agent`, `Accept-Encoding`, in any case) replaces the default, so one line goes out; `Host`,
`Content-Length`, `Connection` and `Transfer-Encoding` are fixed, written by `send` itself.""")
b += code("""
import std;

fn main()
{
    Vec<Param> form = form_decode("name=Ada+Lovelace&note=100%25&tag=x&tag=y");
    foreach (p in &form)
    {
        printf("%v = %v\\n", &p.name, &p.value);
    }
    printf("%v\\n", Option::unwrap_or(find_param(&form, "note"), StringView::of("-")));
    printf("%v\\n", &form_encode(&form[0..2]));
    Url u = Result::unwrap(Url::parse("https://example.org/search?q=cobalt%20c&page=2"));
    printf("%v\\n", Option::unwrap_or(find_param(&Url::query_pairs(&u), "q"), StringView::of("-")));
}
""", title="Query strings and form bodies", expect="ok",
     output="name = Ada Lovelace\nnote = 100%\ntag = x\ntag = y\n100%\nname=Ada+Lovelace&note=100%25\ncobalt c\n",
     section="s21", slug="forms")

b += p("""<strong>Redirects, https and certificate lists</strong> (D-0348). An `HttpClient`'s `tls` is the
`TlsConfig` of its https connections (`TlsConfig::standard()` from `HttpClient::new`), and a
response's `tls` says what its connection negotiated and its `url` which URL finally answered;
on the server, `HttpConnection::tls_info` and `peer_certificates` say the same of a client
(`[Http-Tls-Config]`, `[Http-Peer-Certificates]`). A redirect never steps from https down to http
unless `allow_insecure_redirect` is set (`[Http-Insecure-Redirect]`), and with `https_only` no http
URL is fetched at all (`[Http-Https-Only]`). Once a redirect leaves the origin (scheme, host and
port), none of the program's headers follow it, the client's or the request's, so a token meant for
one site never reaches another; and a 307 or 308 that would carry a request's body to another origin
is not followed, its response is the result (`[Http-Redirect-Cross-Origin]`). `fetch_crl(&mut client,
url, max_bytes, max_ms)` fetches one certificate revocation list within a byte bound and a bound on
the whole time, and `fetch_crls(&mut client, &chain, &mut store)` adds to a `CrlStore` the first list
that parses from each certificate's distribution points; neither verifies anything, since
`verify_chain_with` does (`[Http-Fetch-Crl]`); a list's answer that is not 200 is
`Err(UnexpectedStatus(n))`, not a malformed message. `connect_with_crls(&mut client, addr, name)` does the
whole sequence for a TLS client: it connects, and when the server's status is not established by a
staple or by the lists the configuration already holds, it fetches the lists the server's chain names
into `client.tls.crls` and connects again verifying with them, so the stream it gives is then a
second connection to `addr` (a new TCP connection and handshake; the first shows the chain whose lists
are needed, and is closed before any data is written on it, which a server that accepts a single
connection must allow for); whether status is required is the policy's (`[Http-Connect-With-Crls]`).""")

b += h3("Migrating from Update 220", anchor="s21-migrate-221")
b += p("""Update 221 (D-0348) made the post-quantum transition in `std`, and some of it changes what a
program writes. Most changes below are refused by the compiler (an argument added, a type changed, a
variant added) or fault where they apply, so the program itself shows where to edit; the last rows
change what a run does with no change to its source. The right column is the new spelling. Where a
function gained a configuration or a policy, the `standard()` one keeps the old meaning, with
post-quantum key exchange and revocation checking added where the peer offers them.""")
b += table(["Before", "Now"], [
    ['`verify_chain(&leaf, &mids, &roots, host, &now)`', '`verify_chain(&leaf, &mids, &roots, host, &now, &CertPolicy::standard())`'],
    ['`TlsStream::connect(addr, name, &roots)`', '`TlsStream::connect(addr, name, &roots, &TlsConfig::standard())`'],
    ['`TlsStream::client(tcp, name, &roots)`', '`TlsStream::client(tcp, name, &roots, &TlsConfig::standard())`'],
    ['`TlsStream::server(tcp, &key, &chain)`', '`TlsStream::server(tcp, &key, &chain, &TlsConfig::standard())`'],
    ['`HttpServer::bind_tls(addr, key, chain)`', '`HttpServer::bind_tls(addr, key, chain, TlsConfig::standard())`'],
    ['`PgConnection::connect_with(url, &roots, ms)`', '`PgConnection::connect_with(url, &roots, ms, &TlsConfig::standard())`'],
    ['`Response { .status, .reason, .headers, .body }` (a literal)', 'two more fields: `.url = String::new(), .tls = None`'],
    ['`array<u8, 32> k = x25519_private_key();` (also `ed25519_private_key`, `p256_private_key`)', '`SecretBytes k = x25519_private_key();` and `SecretBytes::as_slice(&k)` where the bytes are used'],
    ['`Vec<u8> k = ec_private_key(curve);`', '`SecretBytes k = ec_private_key(curve);`, `SecretBytes::len(&k)`, `SecretBytes::as_slice(&k)`'],
    ['`EcPrivateKey { .curve, .scalar = vec }`, `&k.scalar` as bytes', '`.scalar = SecretBytes::from_slice(&vec)`; `SecretBytes::as_slice(&k.scalar)`'],
    ['`Ed25519Private(array)`', '`Ed25519Private(SecretBytes)` (what `ed25519_private_key()` now returns)'],
    ['a `PrivateKey` or an `RsaPrivateKey` copied by assignment or by passing it twice', 'moved; `PrivateKey::clone(&k)`, `RsaPrivateKey::clone(&k)` copy on purpose'],
    ['a `match` on `PrivateKey` with three arms', 'a fourth, `MlDsaPrivate(k)`; on `CertKey`: `MlDsaPublic(k)`; on `SignatureScheme`: `MlDsa(p)`'],
    ['a `match` on `TlsError`, `HttpError`, `CertError` naming every variant', 'new variants: `TlsError::PolicyRefused`; `HttpError::InsecureRedirect`, `InsecureUrl`; `CertError::WeakKey`, `Revoked`, `StatusUnknown`'],
    ['`rsa_generate_key(bits)` with 1024 ≤ bits < 2048', 'faults `diag.crypto-length`: 2048 to 8192'],
    ['`rsa_sign_pkcs1v15(&k, Sha1, d)`, `rsa_sign_pss(&k, Sha1, d)`, `sign(&key, &RsaPkcs1(Sha1), m)`', 'faults `diag.crypto-disallowed`: sign over `Sha2_256`, `Sha2_384` or `Sha2_512`'],
    ['an `https` → `http` redirect followed by `HttpClient::send` / `http_get`', '`Err(InsecureRedirect)` unless `client.allow_insecure_redirect = true`'],
    ['a 307/308 to another origin followed for a request with a body', 'not followed: the 3xx response is the result'],
    ['request headers sent on to another origin after a redirect', 'not sent (only `User-Agent`, `Accept-Encoding` as `HttpClient::new` made them)'],
    ["`TlsStream::peer_certificate` on a server's stream: always `None`", "the client's certificate when the configuration asked for one and the client sent it"],
    ['TLS behaviour, no source change', "the client offers X25519MLKEM768 first (a larger ClientHello); alert 40's text changed; `CertError::WrongUsage`'s text changed"],
])

b += h3("JSON")
b += p("""<em>In `std::encoding::json`.</em>""")
b += p("""`Json::parse(text)` reads a JSON document (RFC 8259) into a tree of `Json` values — `JsonNull`,
`JsonBool`, `JsonNumber` (an `f64`), `JsonText`, `JsonArray` and `JsonObject` (its members in order) —
and `Json::text(&j)` writes one back compact, `Json::pretty(&j)` indented. Reading a tree:
`Json::get(&j, "key")` and `Json::at(&j, i)` give a reference to a member or an element, or `None`,
and `as_text`, `as_i64`, `as_f64`, `as_bool`, `as_array`, `as_object` and `is_null` ask what a value is.
Building one: `Json::set(&mut obj, "key", value)` and `Json::push(&mut arr, value)`. An object's
members are a list searched in order, so for one of many thousands of keys append the members with
`Json::push_member` (no search: the keys must be new) and look keys up through one
`Json::key_index(&obj)`, a `HashMap` from each key to its member's position. A document that is
not JSON is `Err(Invalid(byte))`, nothing at all `Err(Empty)`, a number beyond `f64` or nesting past
512 levels `Err(OutOfRange)`. Every escape is handled, surrogate pairs included; a whole number is
written without a fraction; a NaN or an infinity, which JSON cannot carry, is written `null`
(D-0182).""")
b += code("""
import std;

fn main()
{
    Json j = Result::unwrap(Json::parse("{\\"name\\": \\"Ada\\", \\"born\\": 1815, \\"langs\\": [\\"Analytical\\", \\"Engine\\"]}"));
    StringView name = Option::unwrap_or(Json::as_text(Option::unwrap(Json::get(&j, "name"))), StringView::of("?"));
    i64 born = Option::unwrap_or(Json::as_i64(Option::unwrap(Json::get(&j, "born"))), 0);
    printf("%v, born %v, knew", name, born);
    foreach (l in Option::unwrap(Json::as_array(Option::unwrap(Json::get(&j, "langs")))))
    {
        printf(" %v", Option::unwrap_or(Json::as_text(l), StringView::of("?")));
    }
    printf("\\n");
    Json out = JsonObject(Vec::new());
    Json::set(&mut out, "name", JsonText("Ada"));
    Json langs = JsonArray(Vec::new());
    Json::push(&mut langs, JsonText("Analytical"));
    Json::set(&mut out, "langs", langs);
    Json::set(&mut out, "ok", JsonBool(true));
    printf("%v\\n%v\\n", &Json::text(&out), &Json::pretty(&out));
    match (Json::parse("{\\"a\\": [1, 2,]}"))
    {
        Err(Invalid(at)) : printf("not JSON at byte %v\\n", at),
        _                : {},
    }
}
""", title="Reading and writing JSON", expect="ok",
     output="Ada, born 1815, knew Analytical Engine\n{\"name\":\"Ada\",\"langs\":[\"Analytical\"],\"ok\":true}\n{\n  \"name\": \"Ada\",\n  \"langs\": [\n    \"Analytical\"\n  ],\n  \"ok\": true\n}\nnot JSON at byte 12\n",
     section="s21", slug="json")

b += h3("TOML")
b += p("""<em>In `std::encoding::toml`.</em>""")
b += p("""`Toml::parse(text)` reads a TOML 1.0 document (the format of `Cargo.toml` and most configuration
files) into a tree of `Toml` values — `TomlString`, `TomlInteger` (an `i64`, exact), `TomlFloat`,
`TomlBool`, `TomlDateTime`, `TomlArray` and `TomlTable` (its members in order) — and `Toml::text(&t)`
writes one back: a table's plain members first, then its sub-tables under `[headers]` and arrays of
tables under `[[headers]]`; comments are not kept. The whole language is read: tables and arrays of
tables, dotted keys, inline tables, the four string forms, integers in four bases with underscores,
`inf` and `nan`, and the four date-time forms, which a `TomlDateTime` carries with its `kind`
(`TomlOffsetDateTime`, `TomlLocalDateTime`, `TomlLocalDate`, `TomlLocalTime`) and
`TomlDateTime::text` writes back. Reading a tree is as for JSON — `Toml::get(&t, "key")`,
`Toml::at(&t, i)`, the `as_` functions — with `Toml::lookup(&t, "server.ports.1")` for a dotted path
(an index where the value is an array; `Json::lookup` does the same, D-0268). Building one:
`Toml::set` and `Toml::push`. A document the format refuses — a key or table defined twice, a value
added to a table a header or an inline table has closed, a bad escape, a month 13 — is
`Err(Invalid(byte))`, with the byte of the offending key or value; an integer beyond `i64` is
`Err(OutOfRangeAt(byte))`, which `ParseError::describe(&e, &text)` places (`line 2, column 13:
99999999999999999999 is out of range`), as it places a JSON number beyond `f64`.
`Toml::describe_error(&e, &text)` makes a message of an error with TOML's reason and place: `line 2,
column 1: a is defined twice`, ``line 3, column 1: `port` is already a value, so `port.tls` cannot
make it a table``, `line 2, column 13: 99999999999999999999 is out of range for an integer (…)`. The
reader passes the
public toml-test suite for TOML 1.0.""")
b += code("""
import std;

fn main()
{
    String source = "title = \\"Service\\"\\n\\n[server]\\nhost = \\"example.org\\"\\nports = [80, 443]\\nstarted = 2026-10-18T09:30:00Z\\n\\n[[routes]]\\npath = \\"/\\"\\n[[routes]]\\npath = \\"/api\\"\\nlimit = 1_000\\n";
    Toml cfg = Result::unwrap(Toml::parse(&source));
    StringView host = Option::unwrap_or(Toml::as_text(Option::unwrap(Toml::lookup(&cfg, "server.host"))), StringView::of("localhost"));
    i64 port = Option::unwrap_or(Toml::as_i64(Option::unwrap(Toml::lookup(&cfg, "server.ports.1"))), 8080);
    TomlDateTime started = Option::unwrap(Toml::as_datetime(Option::unwrap(Toml::lookup(&cfg, "server.started"))));
    printf("%v:%v, started %v\\n", host, port, &TomlDateTime::text(&started));
    foreach (r in Option::unwrap(Toml::as_array(Option::unwrap(Toml::get(&cfg, "routes")))))
    {
        i64 limit = match (Toml::get(r, "limit"))
        {
            Some(v) : Option::unwrap_or(Toml::as_i64(v), 100),
            None    : 100,
        };
        printf("route %v limit %v\\n", Option::unwrap(Toml::as_text(Option::unwrap(Toml::get(r, "path")))), limit);
    }
    Toml::set(&mut cfg, "title", TomlString("Service 2"));
    printf("%v", &Toml::text(&cfg));
    match (Toml::parse("a = 1\\na = 2"))
    {
        Err(Invalid(at)) : printf("not TOML at byte %v\\n", at),
        _                : {},
    }
    str twice = "a = 1\\na = 2";
    match (Toml::parse(twice))
    {
        Err(e) : printf("%v\\n", &Toml::describe_error(&e, twice)),
        Ok(_)  : {},
    }
}
""", title="Reading a configuration file", expect="ok",
     output="example.org:443, started 2026-10-18T09:30:00Z\nroute / limit 100\nroute /api limit 1000\ntitle = \"Service 2\"\n\n[server]\nhost = \"example.org\"\nports = [80, 443]\nstarted = 2026-10-18T09:30:00Z\n\n[[routes]]\npath = \"/\"\n\n[[routes]]\npath = \"/api\"\nlimit = 1000\nnot TOML at byte 6\nline 2, column 1: a is defined twice\n",
     section="s21", slug="toml")

b += h3("Compression")
b += p("""<em>In `std::compress`.</em>""")
b += p("""`deflate(data)` and `inflate(data, max)` are DEFLATE (RFC 1951), the format under zip, PNG and
git; `zlib_deflate`/`zlib_inflate` wrap it with zlib's header and Adler-32 (RFC 1950), and
`gzip`/`gunzip` with gzip's header and CRC-32 (RFC 1952), so a `.gz` file or an HTTP body is one call
away. Decompression takes a `max`, the most it may produce, and answers `Err(Oversize)` beyond it — a
small stream can expand without bound, so a limit is always there; `Truncated` is a stream cut short
and `Corrupt(byte)` one that is not what it claims, a wrong checksum included. Compression uses one
fixed strategy, so every implementation writes the same bytes, and reads everything other tools
write; `adler32` is there beside `crc32` (D-0183).""")
b += code("""
import std;

fn main()
{
    String text = String::new();
    foreach (i in 0..20)
    {
        String::append(&mut text, "the same line again and again\\n");
    }
    Vec<u8> packed = gzip(StringView::as_bytes(&text));
    printf("%v bytes became %v\\n", StringView::len(&text), Vec::len(&packed));
    Vec<u8> back = Result::unwrap(gunzip(&packed, 1 << 20));
    printf("round trip: %v\\n", Vec::len(&back) == StringView::len(&text) && digest_eq(&back, StringView::as_bytes(&text)));
    match (gunzip(&packed[0..10], 1 << 20))
    {
        Err(e) : printf("cut short: %s\\n", CompressError::text(&e)),
        Ok(_)  : {},
    }
}
""", title="gzip and back", expect="ok", output="600 bytes became 52\nround trip: true\ncut short: compressed data ends early\n",
     section="s21", slug="compress")

b += h3("Databases")
b += p("""<em>In `std::database::postgres`, re-exported by `std::database`.</em>""")
b += note("""Implemented to the PostgreSQL protocol 3.0 and SCRAM-SHA-256, tested against a PostgreSQL server on loopback, fuzzed continuously (`impl/fuzz`); not independently audited.""", "warn", "Assurance")
b += p("""A PostgreSQL client, speaking the server's own wire protocol over `std::net` and `std::tls`, with
SCRAM-SHA-256 from `std::crypto`; nothing is linked, so a program that talks to a database still
needs only a C compiler. `PgConnection::connect(url)` opens a connection from a
`postgres://user:password@host:port/database` URL (the port 5432 and the database the user's name
when left out), encrypting with TLS and verifying the server's certificate against the system roots
unless the URL says `?sslmode=disable`; `connect_with(url, &roots, timeout_ms, &config)` takes its own
`TrustStore` (a self-signed server's issuer, say), timeout and TLS configuration, and
`PgConnection::tls_info(&c)` says what the connection negotiated (`None` without TLS). There is no unverified TLS: a URL with
`?sslmode=require` (as hosting services hand out) is refused with `UrlParameter`, whose text says to
write `verify-full` or `disable`, and so is any other query parameter; a URL without the password
the server asks for is `NoPassword`, not a failed login.""")
b += p("""`PgConnection::query(&mut c, sql, &params)` runs one statement with `$1`, `$2`, … bound to
the `PgValue`s given (`Null`, `Text`, `Int`, `Float`, `Bool`, `Bytes`): a parameter is sent beside
the statement, never spliced into it, so no quoting is ever needed. The `PgResult` has the
`columns` (name and type OID), the `rows` (each cell `Some(text)` as the server prints the value,
or `None` for NULL; read it with `PgRow::get(&row, i)` and parse it with `StringView::parse<T>`),
the `affected` count and the command `tag`. `execute` is `query` for a statement without rows,
giving the count; `run_script` runs a file of `;`-separated statements without parameters, for
schemas and migrations. Transactions are statements: `execute(&mut c, "BEGIN", &none)` and
`"COMMIT"` or `"ROLLBACK"`.""")
b += p("""An error the server reports is `Err(Server(e))` with its `severity`, SQLSTATE `code`, `message`,
`detail`, `hint` and `position`; the connection stays usable after it, as it does after a result
over `max_result` (16 MiB by default, `ResultTooLarge`), after a statement given more than the
protocol's 65 535 parameters (`TooManyParameters(n)`, nothing sent: insert in batches), and after a `COPY`, which this client does
not do (`Unsupported`). A network or protocol failure closes the connection, and every later call
gives `Disconnected`; so does a `FATAL` error (an administrator ending the session), given as
`Server(e)`, and a `SET client_encoding` to anything but UTF-8 (`Unsupported`), since text here is
UTF-8. A reply that does not come within the timeout (30 s from `connect`) cancels the statement and
waits once more, so the error, or the result of a statement that finished first, is what the server
did; `PgConnection::set_timeout_ms(&mut c, ms)` gives a long statement more time (0 for none). Notices the server sends collect in
`c.notices` for the program to read and clear. `PgError::text(&e)` is a `String` saying what
went wrong, the server's message included. One connection serves one thread; a program that
queries from several keeps one per thread.""")
b += table(["Function", "Does"], [
    ["`PgConnection::connect(url)`, `connect_with(url, &roots, timeout_ms, &config)`", "open a connection (30 s timeout for connecting and for each read and write, a reply included; the system roots), or with the roots and timeout given"],
    ["`PgConnection::set_timeout_ms(&mut c, ms)`", "the timeout for each later read and write (0: none), for statements that take longer"],
    ["`PgConnection::query(&mut c, sql, &params)`", "one statement with `$n` bound to the `PgValue`s: its `PgResult` (`columns`, `rows`, `affected`, `tag`)"],
    ["`PgConnection::execute(&mut c, sql, &params)`", "the same, giving only the affected count"],
    ["`PgConnection::run_script(&mut c, sql)`", "several `;`-separated statements, no parameters, results dropped, the first error given"],
    ["`PgConnection::parameter(&c, name)`, `c.notices`, `c.max_result`", "a setting the server reported at startup (`server_version`, …); the notices received; the most a result may take"],
    ["`PgRow::get(&row, i)`, `PgResult::column(&res, name)`", "a cell's text (`None` for NULL or past the end); a column's index by name"],
    ["`PgConnection::close(&mut c)`", "tell the server goodbye and close (a dropped connection is just closed)"],
    ["`PgUrl::parse(text)`, `PgValue::text(&v)`", "the URL taken apart; the text a parameter is sent as"],
])
b += code("""
import std;

fn main() : u8
{
    PgConnection c = match (PgConnection::connect("postgres://app:secret@db.internal/shop"))
    {
        Ok(c)  : c,
        Err(e) :
        {
            eprintf("connect: %s\\n", &PgError::text(&e));
            return 1;
        },
    };
    Vec<PgValue> none = Vec::new();
    if (Err(e) = PgConnection::run_script(&mut c, "CREATE TABLE IF NOT EXISTS orders (id serial PRIMARY KEY, item text, qty int)"))
    {
        eprintf("schema: %s\\n", &PgError::text(&e));
        return 1;
    }
    Vec<PgValue> order = Vec::new();
    Vec::push(&mut order, Text("widget"));
    Vec::push(&mut order, Int(3));
    match (PgConnection::execute(&mut c, "INSERT INTO orders (item, qty) VALUES ($1, $2)", &order))
    {
        Ok(n)  : printf("inserted %v\\n", n),
        Err(e) : printf("insert: %s\\n", &PgError::text(&e)),
    }
    Vec<PgValue> at_least = Vec::new();
    Vec::push(&mut at_least, Int(2));
    match (PgConnection::query(&mut c, "SELECT id, item, qty FROM orders WHERE qty >= $1 ORDER BY id", &at_least))
    {
        Ok(res) :
        {
            foreach (row in &res.rows)
            {
                StringView item = Option::unwrap_or(PgRow::get(row, 1), StringView::of("?"));
                i64 qty = Result::unwrap_or(StringView::parse<i64>(Option::unwrap_or(PgRow::get(row, 2), StringView::of("0"))), 0);
                printf("%s x %v\\n", item, qty);
            }
        },
        Err(Server(e)) : printf("%s: %s\\n", &e.code, &e.message),
        Err(e)         : printf("query: %s\\n", &PgError::text(&e)),
    }
    PgConnection::close(&mut c);
    0
}
""", title="Orders in a PostgreSQL table (needs a server)")
b += p("""Without a server the pieces can still be seen: the URL's defaults and the text each parameter
is sent as.""")
b += code("""
import std;

fn main()
{
    PgUrl u = Result::unwrap(PgUrl::parse("postgresql://app@db.internal"));
    printf("%s@%s:%u/%s tls=%v\\n", &u.user, &u.host, u.port, &u.database, match (u.sslmode) { Disable : false, VerifyFull : true });
    Vec<PgValue> params = Vec::new();
    Vec::push(&mut params, Int(-7));
    Vec::push(&mut params, Float(0.5));
    Vec::push(&mut params, Bool(true));
    Vec::push(&mut params, Bytes(Vec::from_slice(b"\\x00\\xff")));
    Vec::push(&mut params, Null);
    foreach (v in &params)
    {
        printf("%s\\n", &Option::unwrap_or(PgValue::text(v), "NULL"));
    }
}
""", title="A URL's defaults and the parameters' text", expect="ok",
     output="app@db.internal:5432/app tls=true\n-7\n0.5\nt\n\\x00ff\nNULL\n", section="s21", slug="postgres")

b += p("""A cell read as a value: `PgRow::get_i64(&row, i)`, `get_f64`, `get_bool`, `get_bytes` (D-0181)
and `get_datetime` (a `timestamptz`, `timestamp` or `date` as a `DateTime`, by `DateTime::from_iso`)
give `None` for NULL, for a column past the end, and for text of another form; `get` still gives the
text. A `Json` number is an `f64`: `Float(2.0)` is sent as `2`, so a whole number goes into an
`integer` column too (`Int(Option::unwrap(Json::as_i64(v)))` says so outright).""")

b += h3("Networking")
b += p("""<em>In `std::net`.</em>""")
b += p("""TCP connections, UDP datagrams and name resolution, over IPv4 and IPv6. Addresses are values:
an `IpAddr` (`V4` or `V6`) and a port make a `SocketAddr`, read from text with `SocketAddr::parse`
(`"127.0.0.1:8080"`, `"[::1]:8080"`) or built with `SocketAddr::new(IpAddr::localhost_v4(), 8080)`;
`resolve(host, port)` asks the system's resolver.""")
b += p("""<strong>Sockets block.</strong> `accept` waits for a connection, `read` for bytes, `connect`
for the other side. A server handles many connections at once by giving each its own thread:
`spawn` a function with the accepted `TcpStream` moved into it, and use a `Channel` (§19) where
threads must talk. Every socket can have timeouts; a call that waits longer gives
`Err(TimedOut)`, and the socket is still usable. There is no TLS, and nothing is added to what you
send: the bytes that arrive are exactly the bytes written, in order, in pieces of any size, so a
protocol needs its own framing — lines, read with `read_line`, are the simplest.""")
b += table(["Function", "Does"], [
    ["`TcpListener::bind(addr)`, `TcpListener::local_addr(&l)`", "listen at `addr` (port 0: any free port); where it listens"],
    ["`TcpListener::accept(&mut l)`, `set_accept_timeout_ms(&mut l, ms)`", "the next connection, a `TcpStream`; give up after `ms` with `Err(TimedOut)`"],
    ["`TcpStream::connect(addr)`, `connect_timeout(addr, ms)`", "connect to a listener"],
    ["`TcpStream::read_line(&mut s)`, `read(&mut s, &mut buf, max)`, `read_exact(&mut s, &mut buf, n)`", "as `File`'s: a line, what has arrived (0: the peer has finished), exactly `n` bytes"],
    ["`TcpStream::write(&mut s, data)`, `write_text(&mut s, text)`, `printf(&mut s, fmt, …)`", "send all of it"],
    ["`TcpStream::shutdown_write(&mut s)`", "tell the peer nothing more is coming (it reads 0), and keep reading"],
    ["`set_read_timeout_ms`, `set_write_timeout_ms`, `set_nodelay`", "per-stream timeouts (0: none); send small writes at once"],
    ["`UdpSocket::bind(addr)`, `send_to(&mut u, data, to)`, `recv_from(&mut u, max)`", "datagrams: one message each, with its sender in the `Datagram`"],
    ["`UdpSocket::try_clone(&u)`", "a second handle on the same socket: one thread waits in `recv_from` while another sends on the clone"],
    ["`UdpSocket::connect(&mut u, to)`, `send(&mut u, data)`, `recv(&mut u, max)`", "a socket talking to one peer: `recv` drops datagrams from anyone else (D-0181)"],
    ["`TcpStream::try_clone(&s)`", "a second handle on the same connection, for one thread to read while another writes; the connection closes when the last handle is dropped (D-0185)"],
    ["`TcpStream::set_keepalive(&mut s, on)`", "have the system probe an idle connection, so a vanished peer is noticed (D-0181)"],
])
b += code("""
import std;

// One connection: each line back in capitals, until the client finishes.
fn serve(TcpStream s) : u32
{
    u32 lines = 0;
    while (Ok(Some(line)) = TcpStream::read_line(&mut s))
    {
        String up = StringView::to_ascii_upper(&line);
        if (Err(_) = TcpStream::printf(&mut s, "%s\\n", &up))
        {
            break;
        }
        lines += 1;
    }
    lines
}

// Accepts `n` connections, each served by its own thread.
fn listen(TcpListener l, usize n) : u32
{
    Vec<handle<u32>> served = Vec::new();
    for (usize i = 0; i < n; i += 1)
    {
        if (Ok(s) = TcpListener::accept(&mut l))
        {
            Vec::push(&mut served, spawn(serve, s));
        }
    }
    u32 total = 0;
    while (Some(h) = Vec::pop(&mut served))
    {
        total += join(h);
    }
    total
}

fn ask(SocketAddr at, StringView word) : String
{
    match (TcpStream::connect(at))
    {
        Ok(c)  :
        {
            _ = TcpStream::printf(&mut c, "%s\\n", word);
            match (TcpStream::read_line(&mut c))
            {
                Ok(Some(answer)) : answer,
                _                : "(no answer)",
            }
        },
        Err(e) : String::copy(NetError::text(&e)),
    }
}

fn main() : u8
{
    TcpListener l = match (TcpListener::bind(SocketAddr::new(IpAddr::localhost_v4(), 0)))
    {
        Ok(l)  : l,
        Err(e) :
        {
            printf("bind: %s\\n", NetError::text(&e));
            return 1;
        },
    };
    SocketAddr at = TcpListener::local_addr(&l);
    auto server = spawn(listen, l, 3);
    foreach (word in ["alpha", "beta", "gamma"])
    {
        String answer = ask(at, word);
        printf("%s -> %s\\n", word, &answer);
    }
    printf("the server answered %u lines\\n", join(server));
    0
}
""", title="An echo server and its clients in one program", expect="ok",
     output="alpha -> ALPHA\nbeta -> BETA\ngamma -> GAMMA\nthe server answered 3 lines\n",
     section="s21", slug="echo-server")
b += p("""A server that runs until it is stopped combines this with `watch_interrupts` (above): give
the listener an accept timeout, and the accept loop looks at the flag between waits.""")
b += code("""
import std;

fn main() : u8
{
    watch_interrupts();
    TcpListener l = match (TcpListener::bind(SocketAddr::new(IpAddr::localhost_v4(), 0)))
    {
        Ok(l)  : l,
        Err(_) : return 1,
    };
    TcpListener::set_accept_timeout_ms(&mut l, 50);
    u32 waits = 0;
    while (!interrupt_requested() && waits < 3)      // a real server: while (!interrupt_requested())
    {
        match (TcpListener::accept(&mut l))
        {
            Ok(s)         : printf("a client\\n"),    // spawn a thread for it here
            Err(TimedOut) : waits += 1,              // nobody came: look at the flag again
            Err(e)        :
            {
                printf("accept: %s\\n", NetError::text(&e));
                return 1;
            },
        }
    }
    printf("closing the listener and stopping\\n");
    0
}
""", title="A server loop that can be stopped", expect="ok", output="closing the listener and stopping\n",
     section="s21", slug="server-loop")

b += h3("Sorting and searching")
b += p("""<em>In `std::collections`.</em>""")
b += p("""`Vec::sort(&mut v)` puts a `Vec` in order: integers by value, `false` before `true`, text by
its bytes, and a struct or enum of these field by field in declaration order (an enum by the order
its variants are declared in, then by payload). For any other order, or any other element type, `Vec::sort_by(&mut v, less)` takes a
function that says whether its first argument goes before its second. Both are stable: elements
that are equal keep the order they had. In a sorted `Vec`, `Vec::binary_search(&v, &key)` gives
`Ok(i)`, the first position holding the key, or `Err(i)`, where it would go
(`binary_search_by` takes the same `less`).""")
b += code(CHECK_STD + """
struct Player
{
    String name;
    u32 score;
}

fn higher(ref<Player, shared> a, ref<Player, shared> b) : bool
{
    a.score > b.score                 // higher scores first
}

fn main()
{
    Vec<String> names = Vec::new();
    Vec::push(&mut names, "mira");
    Vec::push(&mut names, "ada");
    Vec::push(&mut names, "lin");
    Vec::sort(&mut names);
    assert(&names[0] == "ada" && &names[2] == "mira");
    String who = "lin";
    assert(Result::unwrap_or(Vec::binary_search(&names, &who), 99) == 1);
    String bob = "bob";
    assert(match (Vec::binary_search(&names, &bob))
    {
        Ok(_)  : false,
        Err(i) : i == 1,              // between "ada" and "lin"
    });

    Vec<Player> ps = Vec::new();
    Vec::push(&mut ps, Player { .name = "a", .score = 3 });
    Vec::push(&mut ps, Player { .name = "b", .score = 9 });
    Vec::push(&mut ps, Player { .name = "c", .score = 3 });
    Vec::sort_by(&mut ps, higher);
    assert(ps[0].score == 9);
    assert(&ps[1].name == "a" && &ps[2].name == "c");   // equal scores keep their order
}
""", title="Sorting and searching", expect="ok", section="s21", slug="sorting")

b += h3("`HashMap<K, V>` and `HashSet<K>`")
b += p("""<em>In `std::collections`.</em>""")
b += p("""`HashMap<K, V>` maps keys to values; `HashSet<K>` holds a set of keys. A key is an integer,
a `bool`, a `str`, a `String`, or a struct whose fields (an enum whose payloads) are all keys:
`struct Pos { i32 x; i32 y; }` keys a grid. Any other key type (a float, an array, a struct with a
float field) is a static type error, and the message names the field that is not a key. The map
owns its keys and values. Lookups take the key's <em>probe</em>, so they copy nothing: a
`String` key is asked with any text (`"k"`, a `str`, a view, `&s`), a number, `bool` or `str` key
by its value (`HashMap::get(&counts, 7)`), and a struct key by reference (`&pos`).""")
b += table(["Function", "Does"], [
    ["`HashMap::new()`, `HashMap::len(&m)`", "an empty map; the number of entries"],
    ["`HashMap::insert(&mut m, k, v)`", "adds `k`; if it was present, replaces its value and returns the old one as `Some`"],
    ["`HashMap::entry(&mut m, k, fresh)`", "the value for the key `k` probes as an exclusive reference, adding a copy of the key with `fresh` first if it is absent (only then is a `String` key made)"],
    ["`HashMap::get(&m, k)`, `HashMap::get_mut(&mut m, k)`", "`Some` reference to the value, or `None`"],
    ["`HashMap::contains(&m, k)`", "whether the key is present"],
    ["`HashMap::remove(&mut m, k)`", "removes the key and returns its value; every other entry keeps its order; quick in any order of removals (the later entries move down together, after many removals)"],
    ["`HashMap::swap_remove(&mut m, k)`", "the same, fast: the last entry moves into the removed one's place (D-0134)"],
    ["`HashMap::retain(&mut m, keep)`, `HashSet::retain(&mut s, keep)`", "keeps the entries (keys) `keep` accepts, in their order, and destroys the rest; `keep(&key, &value)` for a map, `keep(&key)` for a set; the table is rebuilt, so linear time"],
    ["`HashMap::key_at(&m, i)`, `HashMap::value_at(&m, i)`", "entry `i`, for `i < len`, in insertion order"],
    ["`HashMap::clear(&mut m)`", "removes every entry, destroying keys and values; the map stays usable"],
    ["`HashMap::clone(&m)`, `HashSet::clone(&s)`, `clone(&m)`", "a copy of a map or set whose contents are `clone` (§12); `Rc::clone` shares instead"],
    ["`HashSet::new`, `len`, `insert`, `contains`, `remove`, `swap_remove`, `key_at`, `clear`", "the same for a set; `insert` and the removals say whether anything changed"],
    ["`HashSet::union(&a, &b)`, `HashSet::intersection(&a, &b)`, `HashSet::difference(&a, &b)`", "a new set of the keys in either, in both, or in `a` but not `b`, copied with `clone`; `a` and `b` are unchanged. The result keeps `a`'s order, and `union` adds `b`'s new keys after it (D-0138)"],
    ["`HashSet::is_subset(&a, &b)`, `HashSet::symmetric_difference(&a, &b)`", "whether every key of `a` is in `b`; a new set of the keys in exactly one of the two (`a`'s own first, then `b`'s), copied with `clone`"],
])
b += p("""Entries are kept in the order they were added, so `foreach (k, v in &m)` (§14) visits
them in that order, whatever the keys hash to.
`key_at` and `value_at` reach entry `i` directly. `remove` keeps that order: it leaves the
removed entry's place empty, and the later entries move down together once many places are empty,
so emptying a map one key at a time from its first entry on is as quick as from its last back
(until then `key_at` and `value_at` count past the empty places, in logarithmic time);
`swap_remove` fills the gap with the last entry instead, for a map whose order does not matter.""")
b += code("""
import std;

fn main()
{
    array<str, 9> words = ["the", "cat", "and", "the", "hat", "and", "the", "bat", "sat"];
    HashMap<String, u32> counts = HashMap::new();
    foreach (w in words)
    {
        *HashMap::entry(&mut counts, w, 0) += 1;           // 0 if new, then + 1
    }
    foreach (word, n in &counts)                        // insertion order
    {
        printf("%-4s %d\\n", word, n);
    }

    String cat = "cat";
    match (HashMap::get(&counts, &cat))
    {
        Some(n) : printf("cat: %d\\n", *n),
        None    : printf("no cat\\n"),
    }

    HashSet<u32> seen = HashSet::new();
    u32 x = 7;
    while (HashSet::insert(&mut seen, x))                 // false once x comes round again
    {
        x = x * x % 10;
    }
    printf("%d distinct, back to %d\\n", HashSet::len(&seen), x);
}
""", title="Counting words, and a set", expect="ok",
     output="the  3\ncat  1\nand  2\nhat  1\nbat  1\nsat  1\ncat: 1\n3 distinct, back to 1\n",
     section="s21", slug="hashmap")
b += p("""<strong>An ordered map or set.</strong> `std` has no tree-ordered map or set (D-0227: a second map
type to learn, for a need no program has shown). The idiom is the one above plus a sort: copy the keys
into a `Vec` (`String::clone` for text keys, `*k` for plain ones), `Vec::sort` it, and look each key up
again, or walk the sorted `Vec` beside the map. The map keeps insertion order for everything else, so
the sort costs only when an ordered view is wanted, and `Vec::binary_search` on the sorted keys answers
"is it there, and where" without the map.""")
b += code("""
import std;

fn main()
{
    HashMap<String, u32> ages = HashMap::new();
    HashMap::insert(&mut ages, "mia", 31);
    HashMap::insert(&mut ages, "ada", 36);
    HashMap::insert(&mut ages, "zed", 28);
    HashMap::insert(&mut ages, "bo", 44);

    Vec<String> names = Vec::new();                 // the keys, copied out
    foreach (name, age in &ages)
    {
        Vec::push(&mut names, String::clone(name));
    }
    Vec::sort(&mut names);                           // text sorts by its bytes
    foreach (name in &names)
    {
        printf("%s %d\\n", name, *Option::unwrap(HashMap::get(&ages, name)));
    }

    HashSet<i32> seen = HashSet::new();
    HashSet::insert(&mut seen, 30);
    HashSet::insert(&mut seen, -4);
    HashSet::insert(&mut seen, 12);
    Vec<i32> sorted = Vec::new();
    foreach (k in &seen)
    {
        Vec::push(&mut sorted, *k);
    }
    Vec::sort(&mut sorted);
    foreach (k in &sorted)
    {
        printf("%d ", *k);
    }
    printf("\\n");
}
""", title="An ordered view of a map and a set", expect="ok",
     output="ada 36\nbo 44\nmia 31\nzed 28\n-4 12 30 \n",
     section="s21", slug="ordered-keys")
b += code(CHECK_STD + """
struct Pos
{
    i32 x;
    i32 y;
}

enum Tile
{
    Wall,
    Door(u8),
}

fn main()
{
    HashMap<Pos, Tile> grid = HashMap::new();
    HashMap::insert(&mut grid, Pos { .x = 0, .y = -1 }, Wall);
    HashMap::insert(&mut grid, Pos { .x = 2, .y = 3 }, Door(7));
    Pos at = Pos { .x = 2, .y = 3 };
    match (HashMap::get(&grid, &at))
    {
        Some(Door(k)) : assert(*k == 7),
        _             : assert(false),
    }
    HashSet<Tile> seen = HashSet::new();      // an enum of keys is a key too
    HashSet::insert(&mut seen, Door(7));
    assert(HashSet::contains(&seen, &Door(7)) && !HashSet::contains(&seen, &Wall));
}
""", title="A struct as a key", expect="ok", section="s21", slug="hashmap-struct-key")
b += code("""
import std;

fn main()
{
    HashMap<f64, str> m = HashMap::new();   // ✗ diag.type-mismatch (static): f64 is not a key type
}
""", title="A float is not a key", expect="diag.type-mismatch", section="s21", slug="hashmap-float-key")
b += code("""
import std;

fn show(str name, ref<HashSet<str>, shared> s)
{
    printf("%-13s", name);
    foreach (i in 0..HashSet::len(s))
    {
        printf(" %s", *HashSet::key_at(s, i));
    }
    printf("\\n");
}

fn main()
{
    HashSet<str> monday = HashSet::new();
    HashSet<str> tuesday = HashSet::new();
    foreach (n in ["Ann", "Bo", "Cy", "Di"])
    {
        HashSet::insert(&mut monday, n);
    }
    foreach (n in ["Cy", "Ed", "Ann"])
    {
        HashSet::insert(&mut tuesday, n);
    }
    show("either day:", &HashSet::union(&monday, &tuesday));
    show("both days:", &HashSet::intersection(&monday, &tuesday));
    show("monday only:", &HashSet::difference(&monday, &tuesday));
}
""", title="Set operations", expect="ok",
     output="either day:   Ann Bo Cy Di Ed\nboth days:    Ann Cy\nmonday only:  Bo Di\n",
     section="s21", slug="hashset-set-ops")

b += h3("`Queue<T>` and `PriorityQueue<T>`")
b += p("""<em>In `std::collections`.</em>""")
b += p("""A `Queue<T>` hands elements back in the order they arrived: `push_back` adds at the back,
`pop_front` takes from the front, each in constant time. It works at the other ends too
(`push_front`, `pop_back`), and `front` and `back` look without taking. A `Vec` with a growing
`head` index does the same job, but its storage never shrinks, and `Vec::remove(&mut v, 0)` moves
every other element on each call.""")
b += p("""A `PriorityQueue<T>` hands back the least element first, whatever order they arrived in.
`PriorityQueue::new()` orders by the elements' own order, the one `Vec::sort` uses (numbers,
`bool`, text, and structs of them field by field), so a struct whose first field is the
priority needs no comparison function. `PriorityQueue::new_by(less)` takes the order as a
function, as `Vec::sort_by` does; for the largest first, pass one that answers "greater".
Elements the order calls equal come out in the order they went in, so equally urgent work is
first come, first served.""")
b += table(["Function", "Does"], [
    ["`Queue::new()`, `Queue::len(&q)`", "an empty queue; the number of elements"],
    ["`Queue::push_back(&mut q, x)`, `Queue::push_front(&mut q, x)`", "adds `x` at the back, or before the front"],
    ["`Queue::pop_front(&mut q)`, `Queue::pop_back(&mut q)`", "takes the front (or back) element as `Some`, or `None` when empty"],
    ["`Queue::front(&q)`, `Queue::back(&q)`", "`Some` reference to the front (or back) element, or `None`; the queue stays as it is"],
    ["`Queue::clear(&mut q)`", "destroys every element, front to back; the queue stays usable"],
    ["`PriorityQueue::new()`, `PriorityQueue::new_by(less)`", "an empty queue in the elements' own order, or in `less`'s"],
    ["`PriorityQueue::push(&mut q, x)`, `PriorityQueue::len(&q)`", "adds `x`; the number of elements"],
    ["`PriorityQueue::pop(&mut q)`", "takes the least element as `Some` (of equals, the earliest pushed), or `None` when empty"],
    ["`PriorityQueue::peek(&q)`, `PriorityQueue::clear(&mut q)`", "`Some` reference to the element `pop` would take; destroys every element"],
])
b += p("""Both own their elements and destroy what is left when they end. A reference from `front`,
`back` or `peek` borrows the queue, so the queue cannot change while it is in use. Neither has
`foreach` or `q[i]`: a queue is read at its ends.""")
b += code("""
import std;

fn link(ref<Vec<Vec<usize>>, exclusive> adj, usize a, usize b)
{
    Vec::push(&mut (*adj)[a], b);
    Vec::push(&mut (*adj)[b], a);
}

fn main()
{
    Vec<Vec<usize>> adj = Vec::new();
    foreach (_ in 0..7)
    {
        Vec::push(&mut adj, Vec::new());
    }
    link(&mut adj, 0, 1);
    link(&mut adj, 0, 2);
    link(&mut adj, 1, 3);
    link(&mut adj, 2, 3);
    link(&mut adj, 3, 4);
    link(&mut adj, 4, 5);

    // Breadth first: everyone one step from 0, then two steps, ...
    Vec<u32> steps = Vec::filled(7, max_value<u32>());
    Queue<usize> todo = Queue::new();
    steps[0] = 0;
    Queue::push_back(&mut todo, 0);
    while (Some(u) = Queue::pop_front(&mut todo))
    {
        foreach (v in &adj[u])
        {
            if (steps[*v] == max_value<u32>())
            {
                steps[*v] = steps[u] + 1;
                Queue::push_back(&mut todo, *v);
            }
        }
    }
    foreach (i, s in &steps)
    {
        if (*s == max_value<u32>())
        {
            printf("%d: unreachable\\n", i);
        }
        else
        {
            printf("%d: %d steps\\n", i, *s);
        }
    }
}
""", title="Breadth-first search with a Queue", expect="ok",
     output="0: 0 steps\n1: 1 steps\n2: 1 steps\n3: 2 steps\n4: 3 steps\n5: 4 steps\n6: unreachable\n",
     section="s21", slug="queue-bfs")
b += code("""
import std;

struct Road
{
    usize to;
    u32 km;
}

struct Visit                                   // ordered by dist, then node: a key
{
    u32 dist;
    usize node;
}

fn road(ref<Vec<Vec<Road>>, exclusive> map, usize a, usize b, u32 km)
{
    Vec::push(&mut (*map)[a], Road { .to = b, .km = km });
    Vec::push(&mut (*map)[b], Road { .to = a, .km = km });
}

fn main()
{
    Vec<Vec<Road>> map = Vec::new();
    foreach (_ in 0..5)
    {
        Vec::push(&mut map, Vec::new());
    }
    road(&mut map, 0, 1, 7);
    road(&mut map, 0, 2, 2);
    road(&mut map, 2, 1, 3);
    road(&mut map, 1, 3, 4);
    road(&mut map, 2, 3, 9);
    road(&mut map, 3, 4, 1);

    // Dijkstra: always settle the nearest place not yet settled.
    Vec<u32> best = Vec::filled(5, max_value<u32>());
    PriorityQueue<Visit> frontier = PriorityQueue::new();     // least first
    PriorityQueue::push(&mut frontier, Visit { .dist = 0, .node = 0 });
    while (Some(at) = PriorityQueue::pop(&mut frontier))
    {
        if (at.dist >= best[at.node])
        {
            continue;                                         // reached sooner already
        }
        best[at.node] = at.dist;
        foreach (r in &map[at.node])
        {
            PriorityQueue::push(&mut frontier, Visit { .dist = at.dist + r.km, .node = r.to });
        }
    }
    foreach (i, d in &best)
    {
        printf("to %d: %d km\\n", i, *d);
    }
}
""", title="Shortest routes with a PriorityQueue", expect="ok",
     output="to 0: 0 km\nto 1: 5 km\nto 2: 2 km\nto 3: 9 km\nto 4: 10 km\n",
     section="s21", slug="priority-queue-dijkstra")
b += code("""
import std;

struct Task
{
    u8 urgency;
    str what;
}

fn more_urgent(ref<Task, shared> a, ref<Task, shared> b) : bool
{
    a.urgency > b.urgency
}

fn main()
{
    PriorityQueue<Task> inbox = PriorityQueue::new_by(more_urgent);   // largest first
    PriorityQueue::push(&mut inbox, Task { .urgency = 1, .what = "tidy desk" });
    PriorityQueue::push(&mut inbox, Task { .urgency = 5, .what = "server down" });
    PriorityQueue::push(&mut inbox, Task { .urgency = 3, .what = "review" });
    PriorityQueue::push(&mut inbox, Task { .urgency = 5, .what = "disk full" });
    while (Some(t) = PriorityQueue::pop(&mut inbox))
    {
        printf("%d %s\\n", t.urgency, t.what);                  // equal urgency: first come, first served
    }
}
""", title="Largest first, and ties in arrival order", expect="ok",
     output="5 server down\n5 disk full\n3 review\n1 tidy desk\n",
     section="s21", slug="priority-queue-by")

b += h3("`Rc<T>`")
b += p("""<em>In `std::memory`.</em>""")
b += p("""Shared ownership as a library: a reference-counted box. `Rc::clone` makes another handle
to the same box; the value is destroyed when the last handle is dropped. Access is read-only (a
shared reference); put a `mutex` inside if you need mutation: there is no `RefCell`, and `Rc<mutex<T>>` (`lock(Rc::get(&r))`) is its idiom, with `Atomic<T>` for a shared counter or flag. `Rc` is not thread-safe.
A `Weak<T>`, from `Rc::downgrade`, keeps the box but not the value: `Weak::upgrade` is
`Some(Rc)` while a strong handle exists, else `None`. It is for a parent pointer, a cache or an
observer list, where an `Rc` would make a cycle (D-0125). `Arc<T>` and `ArcWeak<T>` are the same
with atomic counts, for handles that cross threads (D-0259, §19).""")
b += table(["Function", "Signature"], [
    ["`Rc::new`", "`(T) : Rc<T>`"],
    ["`Rc::clone`", "`(ref<Rc<T>, shared>) : Rc<T>`"],
    ["`Rc::get`", "`(ref<Rc<T>, shared>) : ref<T, shared>`"],
    ["`Rc::downgrade`", "`(ref<Rc<T>, shared>) : Weak<T>`"],
    ["`Rc::ptr_eq`", "`(ref<Rc<T>, shared>, ref<Rc<T>, shared>) : bool`: whether two handles are to the same value (identity, not equality of the values)"],
    ["`Rc::strong_count`, `Rc::weak_count`", "`(ref<Rc<T>, shared>) : usize`: the handles of each kind to the value"],
    ["`Weak::upgrade`", "`(ref<Weak<T>, shared>) : Option<Rc<T>>`"],
    ["`Weak::clone`", "`(ref<Weak<T>, shared>) : Weak<T>`"],
    ["`Arc::new`, `Arc::clone`, `Arc::get`, `Arc::downgrade`, `Arc::ptr_eq`, `Arc::strong_count`, `Arc::weak_count`", "as `Rc`'s, with `Arc<T>` and `ArcWeak<T>` (the counts are snapshots: other threads change them)"],
    ["`ArcWeak::upgrade`, `ArcWeak::clone`", "as `Weak`'s"],
])
b += code(CHECK_STD + """
fn main()
{
    Vec<i32> payload = Vec::new();
    Vec::push(&mut payload, 42);
    auto a = Rc::new(payload);        // payload moves into the box; count = 1
    auto b = Rc::clone(&a);           // count = 2
    assert(Vec::len(Rc::get(&b)) == 1);
    drop(a);                          // count = 1; the box survives
    assert(Rc::get(&b)[0] == 42);
    drop(b);                          // count = 0: the Vec is destroyed, then the box is freed
}
""", title="Reference counting", expect="ok", section="s21", slug="rc")

b += h3("`Box<T>`")
b += p("""<em>In `std::memory`.</em>""")
b += p("""A value on the heap with exactly one owner: `Rc` without the count. `Box::new(v)` moves `v`
in; `Box::get(&b)` and `Box::get_mut(&mut b)` borrow it; `Box::into_inner(b)` moves it back out; `Box::clone(&b)` copies a box whose value is `clone`;
destroying the `Box` destroys the value. A `Box` is not read through: a field of its value is `Box::get(&n.kids[i]).label`, and a write `Box::get_mut(&mut n.kids[i]).label = x;`, so the indirection stays on the line (`n.kids[i].label` is refused, and the message gives this form). Its main use is a type that contains itself, which needs
something holding a pointer between it and itself: a struct that contains itself directly has no
size, and is rejected with `diag.recursive-type`.""")
b += code(CHECK_STD + """
struct Node
{
    i32 value;
    Option<Box<Node>> next;           // Option<Node> here would be diag.recursive-type
}

fn main()
{
    Option<Box<Node>> list = None;
    list = Some(Box::new(Node { .value = 1, .next = list }));   // each node owns the next
    list = Some(Box::new(Node { .value = 2, .next = list }));

    Box<i32> counter = Box::new(41);
    *Box::get_mut(&mut counter) += 1;
    assert(*Box::get(&counter) == 42);
    i32 n = Box::into_inner(counter);  // the value back; the Box's memory is freed
    assert(n == 42);
}                                     // list: both nodes destroyed, the outer one first
""", title="A list that owns its nodes", expect="ok", section="s21", slug="box")
b += p("""Destroying a chain of `Box`es does not use a stack frame per node when each `Box` is the
last thing its node destroys (its first-declared resource field, as `next` above): the next node is
destroyed by a loop, in the same order. So a list of a million nodes goes out of scope like any
other value.""")
b += code("""
import std;

struct Node
{
    i32 value;
    Option<Node> next;                // ✗ diag.recursive-type (static): Node would contain itself
}

fn main()
{
}
""", title="A type cannot contain itself", expect="diag.recursive-type", section="s21", slug="box-recursive")

b += h3("`swap` and `replace`")
b += p("""<em>In `std::core`.</em>""")
b += p("""A value cannot be moved out of something you hold only by reference, since that would leave
a hole. So two values behind references are exchanged by `swap(&mut a, &mut b)`, and one is
exchanged for a new value by `replace(&mut r, v)`, which returns the old one. Two elements of the
same `Vec` or slice are exchanged by `Vec::swap(&mut v, i, j)` or `slice_swap(s, i, j)`, which also
handle `i == j`; `swap(&mut s[i], &mut s[j])` is accepted too, for a slice as for a `Vec`. Nothing is copied or destroyed: each value just changes place.
`overwrite(&mut r, v)` is `replace` for when the old value is not wanted: it stores `v` and
destroys what was there. Each place is written as an assignment through the reference would
write it, so a live reference that conflicts with either place, such as a shared reborrow
`auto s = &*r` still in use, makes the exchange fault with `diag.aliasing-conflict`.""")
b += code(CHECK_STD + """
// Sorts any run of Strings by length: the elements are resources, so
// they are exchanged, never copied out.
fn sort_by_len(slice<String, exclusive> s)
{
    for (usize i = 1; i < slice_len(s); i += 1)
    {
        usize j = i;
        while (j > 0 && StringView::len(&s[j - 1]) > StringView::len(&s[j]))
        {
            slice_swap(s, j - 1, j);
            j -= 1;
        }
    }
}

struct Pair
{
    String left;
    String right;
}

fn main()
{
    Vec<String> words = Vec::new();
    foreach (w in ["pear", "fig", "banana", "kiwi"])
    {
        Vec::push(&mut words, String::copy(w));
    }
    sort_by_len(&mut words);
    assert(StringView::len(&words[0]) == 3 && StringView::len(&words[$ - 1]) == 6);

    Pair p = Pair { .left = "L", .right = "RR" };
    swap(&mut p.left, &mut p.right);
    String old = replace(&mut p.left, "new");   // old is "RR"
    assert(StringView::len(&old) == 2 && StringView::len(&p.left) == 3);
}
""", title="Sorting Strings, and exchanging fields", expect="ok", section="s21", slug="swap")

b += p("""An empty slot is filled by plain assignment: a `None` owns nothing, so `*slot = Some(...)`
writes over it (§07). To put a value where one may already be, use `replace`, which hands the old
one back to you.""")
b += code(CHECK_STD + """
struct Node
{
    i64 val;
    Option<Box<Node>> next;
}

// Appends at the tail: walk to the empty link, then fill it.
fn push_back(ref<Option<Box<Node>>, exclusive> head, i64 v)
{
    ref<Option<Box<Node>>, exclusive> slot = head;
    while (true)
    {
        match (&mut *slot)
        {
            Some(b) : { slot = &mut Box::get_mut(b).next; },
            None    : { break; },
        }
    }
    *slot = Some(Box::new(Node { .val = v, .next = None }));   // slot holds None: nothing to lose
}

fn main()
{
    Option<Box<Node>> list = None;
    push_back(&mut list, 1);
    push_back(&mut list, 2);
    i64 sum = 0;
    ref<Option<Box<Node>>, shared> cur = &list;
    while (true)
    {
        match (cur)
        {
            Some(*b) : { sum += b.val; cur = &b.next; },   // b: the node in the box
            None     : { break; },
        }
    }
    assert(sum == 3);
}
""", title="Filling an empty link", expect="ok", section="s21", slug="replace-fill")

b += rules([
    "`Vec<T>` for sequences, `Option<T>` for maybe-absent values, `Result<T, E>` for fallible calls, `Box<T>` for one value on the heap (a recursive type's link), `Rc<T>` when two owners are genuinely needed.",
    "Library functions take `&v` or `&mut v`; match the mode to what you need.",
    "Hold element references briefly; any `push` or `pop` may invalidate them (§10).",
])
S21 = Section("s21", "§21", "The standard library, std", "21-standard-library-semantics.md",
              "import std; Option, Result, the intrinsics, str and printf, and Vec, String, HashMap, HashSet, Queue, PriorityQueue, Rc and Box written in CobaltC.", b)

# ================================================================ §22

b = ""
b += p("""This section is the syntax in one place: the tokens, the declarations, the statements,
the expressions, and the handful of places where the grammar needs a tie-break rule. It is meant
for looking things up; the semantics are in the earlier sections.""")

b += h3("Lexical structure")
b += ul([
    "<strong>Comments:</strong> `// to end of line` and `/* block */` (block comments do not nest).",
    "<strong>Source text</strong> is UTF-8. The characters that reorder how text is displayed (U+202A–U+202E, U+2066–U+2069) are refused anywhere in it, so the order a reader sees is the order the compiler reads; in a string literal write them as `\\u{202E}` (`spec/22` `[Bidi-Controls]`).",
    "<strong>Identifiers:</strong> ASCII letters, digits and `_`, not starting with a digit.",
    "<strong>Integer literals:</strong> decimal digits (two or more do not start with `0`: `0755` is refused, as C would read it as octal), or hexadecimal, octal or binary after `0x`, `0o`, `0b`, optionally `: type` (`255: u8`, `0xFF: u8`). No sign: `-` is an operator. <strong>Float literals:</strong> `1.5`, `0.25: f32`, `1.0e-7`. <strong>Digit separators:</strong> a `_` between two digits is ignored (`1_000_000`, `0xFFFF_0000`). <strong>Booleans:</strong> `true`, `false`. <strong>Unit value:</strong> `()`.",
    "<strong>String literals:</strong> `\"…\"`, type `str`. Escapes `\\n \\r \\t \\0 \\\\ \\\"` and `\\u{hex}`; any other source character stands for itself. A literal must close on its own line. <strong>Byte literals:</strong> `b\"…\"`, type `array<u8, N>` (a slice of static bytes where a `slice<u8, shared>` is declared); the same escapes except `\\xNN` in place of `\\u{…}`, ASCII characters only, at least one byte. <strong>Byte character literals:</strong> `b'a'`, one ASCII character or escape: an unsigned integer literal, `u8` unless its context gives another unsigned type. <strong>No character literals</strong> (a `char` type).",
    "<strong>Keywords:</strong> `fn struct bitstruct enum resource match if else while for foreach return auto const static module import export unsafe extern unittest break continue move mut true false as void` (`as` is reserved and unused). <strong>Built-in type words,</strong> reserved as well: `i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize f32 f64 bool str ref rawptr array handle mutex guard slice simd`. None of them can name a variable, field, parameter or function (`diag.syntax-error`, which says whether it is a keyword or the name of a built-in type); after `::` in an associated function's name a type word is allowed, so `fn Sim::handle(…)` is a function called `handle`. `in`, `shared`, `exclusive`, `from`, `requires` and the bounds (`eq`, `ordered`, `number`, `integer`, `clone`, `plain`) are words only where the grammar expects them and are ordinary names elsewhere; the library's names (`Vec`, `Option`, `Some`, `drop`) are not reserved.",
    "Whitespace and newlines are insignificant between tokens; brace placement is a matter of style.",
])

b += h3("Types")
b += table(["Type syntax", "Meaning"], [
    ["`i32`, `u8`, `f64`, `bool`, …", "built-in scalars"],
    ["`str`", "text value (§21)"],
    ["`void`", "the unit type (its value is written `()`)"],
    ["`ref<T, shared>`, `ref<T, exclusive>`", "references"],
    ["`rawptr<T>`", "raw pointer"],
    ["`array<T, N>`", "fixed array, `N` a constant expression (§16)"],
    ["`slice<T, shared>`, `slice<T, exclusive>`", "a borrowed run of elements (§16)"],
    ["`fn(T1, T2) : R`, `fn(T1)`", "function type (result `void` if omitted)"],
    ["`handle<T>`, `mutex<T>`, `guard<T>`", "concurrency types"],
    ["`Name`, `Name<T1, T2>`, `mod::Name`", "a declared struct or enum, optionally instantiated"],
])

b += h3("Declarations")
b += code("""
// Functions. `export` makes an item visible outside its module.
fn name(T1 p1, T2 p2) : R                   // return type after a colon
{
    body
}

fn name(T1 p1)                              // no return type: returns void
{
    body
}

export fn name<T, U>(T x) : U               // generic, exported
{
    body
}

fn Type::name(ref<Type, shared> self)       // associated function, called as Type::name(...)
{
    body
}

fn Type::drop(ref<Type, exclusive> self)    // the destructor of Type
{
    body
}

// Foreign functions: parameters and result must be scalars, void or rawptr.
unsafe extern fn name(rawptr<u8> buf, usize len) : isize;

// Structs and enums. `resource` marks a type that manages something.
struct Name<T>
{
    T field;                                // fields end with ;
    export i32 visible;                     // field visibility is per field
}

resource struct Name
{
    i32 field;
}

enum Name<T>
{
    Variant(T),                             // with a payload
    Other                                   // without
}

// Modules and imports.
module name
{
    items
}

export module name
{
    items
}

module name "./path/to/file.cb";            // the same, with that file's items as the body (§17);
                                            // `export module name "…";` as for the inline form

import path::to::item;
""", title="Declaration forms")

b += h3("Statements and blocks")
b += code("""
T x = e;                 // typed local
auto x = e;              // inferred local
T x;                     // uninitialised local (must be assigned before use)
Name { f1, f2 } = e;     // destructuring: every field
e;                       // expression statement

{                        // a block; no ; needed after it
    statements
}

if (c)
{
    statements
}
else if (c2)
{
    statements
}
else
{
    statements
}

while (c)
{
    statements
}

match (e)                // a comma after each arm (optional after the last)
{
    A(x) : e1,
    B : e2,
    _ : e3,
}

unsafe
{
    statements
}
""", title="Statement forms")
b += p("""A block is `{ statement* expr? }`: zero or more statements, then an optional trailing
expression that is the block's value. `if`, `while`, `match`, `unsafe` and plain blocks may stand
as statements without a semicolon, and their value is discarded. When one appears as the initialiser
of a declaration or the right side of an assignment, the enclosing statement still ends with `;`.""")

b += h3("Expressions")
b += table(["Form", "Example"], [
    ["literals and names", "`42`, `3.5`, `true`, `()`, `x`, `mod::item`"],
    ["string and byte literals", "`\"hello\\n\"` (a `str`), `b\"\\x00\\xff\"` (an `array<u8, 2>`)"],
    ["struct literal", "`Point { .x = 1, .y = 2 }`, `Box<i32> { .value = 5 }`"],
    ["array literal", "`[1, 2, 3]`, `[0; 256]` (256 copies of `0`)"],
    ["enum variant", "`Some(5)`, `None`, `Shape::Dot`"],
    ["field, index, call", "`p.x`, `a[i]`, `f(x, y)`, `Vec::len(&v)`, `identity<i64>(5)`"],
    ["borrow, deref", "`&x`, `&mut x`, `*r`"],
    ["operators", "see the precedence table in §13"],
    ["propagate", "`e?`"],
    ["block, if, match, unsafe", "as values: `i32 x = if (c) { 1 } else { 2 };`"],
    ["closure", "`[a, b](i32 x) { a + b + x }`, `move [v]() { Vec::len(&v) }`"],
    ["control", "`return e`, `return`, `break`, `continue`"],
])

b += h3("Reading the grammar in tricky spots")
b += ul([
    "<strong>Declaration or expression?</strong> A statement that begins with a type name, `fn`, `auto`, or the name of a struct or enum is a declaration; otherwise it is an expression. `Point p = …` declares; `p.x = 1;` assigns.",
    "<strong>`[` starts a closure or an array.</strong> It is a closure only if the closing `]` is immediately followed by `( … ) {`. Otherwise it is an array literal.",
    "<strong>Generic call or comparison?</strong> `name<T>(…)` with a type inside the angle brackets is always a generic instantiation. Comparisons are non-associative, so `a < b > c` is never a comparison.",
    "<strong>Conditions are always parenthesised</strong>, which is why `if (Point { .x = 1 } == p) { … }` needs no special rule.",
    "<strong>A pattern as a condition.</strong> `if (Some(x) = e)` and `while (Some(x) = e)` are read as a pattern followed by one `=` when the condition begins `Name(`, `m::Name` or a literal; `Some(x) == e` is a comparison, and `x = e` (a bare name) the assignment it is everywhere, which is not a `bool`.",
    "<strong>`Name { f1, f2 } = e;`</strong> (bare identifiers in braces) is destructuring; `Name { .f = e }` is a literal.",
    "<strong>`bitstruct Name : u32 { f : 6; … }`</strong> declares a struct of bit fields (§16): the widths fill the backing type exactly, low bit first.",
    "<strong>`struct Name align(64) { … }`</strong> raises a struct's alignment to a power of two up to 4096 (§16); `align` is not reserved.",
    "<strong>`&mut`</strong> is two tokens, one operator. `x = y = z` assigns right to left.",
])

b += h3("Restrictions and deliberate absences")
b += p("""Things the grammar does not provide, each a considered decision recorded in the
specification:""")
b += ul([
    "no character literals (`b'x'` is a byte: a `u8`, or the unsigned type its context asks for), no indexing or slicing of a `str`; no `switch` (a `match` on an integer, §16, is the checked form); no `goto`",
    "no `import … as` renaming; no method-call syntax (`v.push(x)` — final, `CHG-0132`); no operator overloading",
    "patterns in `match` are `_`, a name (a binder or a constant), a literal, a variant, a variant with a pattern for its payload, a struct pattern (`P { a, .. }`, which takes the value apart, §16), and a variant with fields (`E::V { a, .. }`, D-0324), nothing else (no ranges, alternatives or guards); destructuring takes a struct apart whole: every field named, or `..` for the rest (destroyed as usual), and `field : name` renames one",
    "no partial initialisation of aggregates",
    "no lifetime annotations: a function returning a reference borrows from its one reference parameter, or, with several, from those its `from` clause names (§10); a result whose parts come from different arguments cannot be described",
    "no user-declared bounds on generic type parameters: only the six built-in ones (`eq`, `ordered`, `number`, `integer`, `clone`, `plain`), on a function's parameters; a struct or enum satisfies `clone` by its fields, and `eq` and `ordered` when it is a key type (D-0271), never `number` or `integer`",
    "no `mut` qualifier on bindings (the keyword is reserved for `&mut`)",
    "no moving a resource out of a field of a live struct; move the whole struct, or take it apart (a field of a temporary may be moved out; the rest ends with the statement)",
    "no spawning a closure that borrows; use `move`",
])

b += h3("What an implementation must document")
b += p("""The width of `isize`/`usize`; byte order; enum discriminant width; struct padding; the
value of `dangling<T>()`; the encoding of function values; the address `str_ptr` gives for a
`str`'s bytes and whether equal values share one; and the form in which faults and diagnostics are
reported. Everything else is fixed by the language.""")
S22 = Section("s22", "§22", "Surface syntax reference", "22-surface-syntax.md",
              "Tokens, declarations, statements and expressions on one page, with the tie-break rules a reader needs.", b)

# ================================================================ Appendix

b = ""
b += p("""Every diagnostic has a stable name. <em>Static</em> means the program is rejected before
it runs; <em>dynamic</em> means a checked fault terminates the program; <em>both</em> means the same
rule is applied statically where the checker can see the problem and dynamically otherwise.""")
b += table(["Diagnostic", "Phase", "Meaning", "Usual fix"], [
    ["`diag.syntax-error`", "static", "the text is not a CobaltC program by the grammar", "correct the text there; the message names what was expected and what was found"],
    ["`diag.unbound-name`", "static", "a name resolves to nothing", "declare it, fix the spelling, or `import` it"],
    ["`diag.ambiguous-name`", "static", "two imports or two enums supply the same name", "qualify it"],
    ["`diag.name-not-visible`", "static", "the item is private to another module", "mark it `export` or move the use"],
    ["`diag.module-file-not-found`", "static", "`module m \"…\";` names no readable file", "fix the path (relative to the declaring file) or create the file"],
    ["`diag.module-cycle`", "static", "a file's module body loads itself again, directly or through other files", "move the shared items into a third file both name"],
    ["`diag.module-file-duplicate`", "static", "one file is named by two `module` declarations", "declare it once; reach it by qualified path or `import`"],
    ["`diag.const-not-constant`", "static", "a `const`'s initializer is not a constant expression, or a constant depends on itself", "use only constants in it (a local `const` helps), or compute the value in a function"],
    ["`diag.static-assert-failed`", "static", "a `static_assert` condition is false, for the program or for one instantiation", "fix what the assertion guards, or the assertion"],
    ["`diag.static-assert-not-constant`", "static", "a `static_assert` condition (or message argument) is not a `bool` constant expression", "check run-time values with `assert`; name compile-time values with `const`"],
    ["`diag.duplicate-item`", "static", "two declarations add the same qualified name, or an entry point (`extern fn` with a body) takes a name C, its library or the runtime has", "rename one, or move it into a module; rename the entry point (a module does not change its C name)"],
    ["`diag.instantiation-unbounded`", "static", "a generic function's instantiations do not end: a type argument nested over 64 deep or of over 4,096 parts, or a generic type whose fields hold it at a larger argument (`spec/16` `[Type-Recursion-Expanding]`)", "pass the larger value as a type the function already has (a `Vec`, a `Box` of one type)"],
    ["`diag.type-too-deep`", "static", "a type nests more than 64 type constructors (`[Type-Depth]`): one the program writes, or an expression's (`Some(` written 64 times around a value); a reference or slice at its outside is not counted", "give the inner part a name of its own: a struct or an enum that holds it nests 1 wherever it is written"],
    ["`diag.duplicate-local`", "static", "a name declared twice in one block (a function's parameters and a loop's or pattern's names count as declared in the block they govern)", "assign to the existing variable, or choose another name; an inner block may shadow it"],
    ["`diag.foreign-associated-fn`", "static", "`fn T::name` in a module that does not declare `T` (for example `fn Vec::first_or` outside `std`)", "declare a plain function, or put it in `T`'s module"],
    ["`diag.no-main`", "static", "no `fn main()` at the root module (a `main` inside a module is just `m::main`)", "declare `fn main()` at the root, or run the file that has one"],
    ["`diag.div-overflow`", "both", "`min / -1` or `min % -1` for a signed type", "`checked_div`, or widen first"],
    ["`diag.transfer-without-authority`", "both", "a move from a binding that no longer holds its resource (already moved or destroyed)", "move from the current holder"],
    ["`diag.type-mismatch`", "static", "an operand or argument has the wrong type", "convert explicitly; fix the types"],
    ["`diag.unbounded-type-parameter`", "static", "arithmetic, comparison, field access or a call on a bare `T`", "use a concrete type"],
    ["`diag.cannot-infer-type-parameter`", "static", "a generic argument is fixed by nothing", "write `name<T>(…)` or declare the variable's type"],
    ["`diag.break-outside-loop`, `diag.return-outside-fn`", "static", "misplaced control statement", "move it"],
    ["`diag.capture-list-mismatch`", "static", "the closure's `[…]` does not equal its free variables", "add or remove names"],
    ["`diag.stale-binding`", "both", "use of a moved-from, dropped, or dead binding or reference", "use the current owner; re-fetch after a move or reallocation"],
    ["`diag.use-of-uninitialized`", "static", "a read on a path with no prior write", "initialise on every path; initialise aggregates whole"],
    ["`diag.reference-escapes-scope`", "static", "a reference stored or returned beyond its referent's block", "return an owned value"],
    ["`diag.lifetime-elision-ambiguous`", "static", "a reference or view returned from a function with no reference parameter; or a reference, a view or a value holding them (`Option<ref<T, shared>>`, `Vec<StringView>`) returned from one with two or more and no `from` clause", "with several, name the parameters it may come from (`from a`, `from a, b`) or take the others by value; with none, return an owned value"],
    ["`diag.result-source-invalid`", "static", "a `from` clause naming something other than a reference parameter, or one twice, or on a result holding no reference", "name once each reference parameter the result may come from, or drop the clause"],
    ["`diag.result-source-kept`", "static", "a reference parameter the `from` clause does not name, kept rather than probed", "only compare, measure or search it; or name it in the clause"],
    ["`diag.aliasing-conflict`", "both", "a read or write while a conflicting reference is live; a closure argument that captures what another argument writes", "end the earlier borrow first; pass the captured value as the closure's parameter"],
    ["`diag.borrow-exceeds-source`", "both", "`&mut` taken through a shared reference; at run time, a closure that writes what it captured, called through a shared reference", "take `ref<T, exclusive>`"],
    ["`diag.write-through-shared`", "static", "assignment through a shared reference", "as above"],
    ["`diag.destroy-while-aliased`", "both", "`drop` or scope exit while a reference or guard is live; a reference through a guard kept past the guard", "let the reference's holder end first; bind the guard as long as the reference is needed"],
    ["`diag.move-while-aliased`", "both", "a move while a reference is live", "end the reference before moving"],
    ["`diag.move-out-of-field`", "static", "moving a resource out of a live struct's field or through a reference", "move the whole container, or match a reference (`match (&e)`)"],
    ["`diag.borrow-of-non-place`, `diag.borrow-of-temporary`", "static", "`&` applied to a value or temporary", "bind it first"],
    ["`diag.no-destroy-authority`, `diag.transfer-without-authority`", "both", "destroying or moving something this thread does not own", "destroy in the owning thread, once"],
    ["`diag.overwrite-of-live-resource`", "both", "assigning over a resource that is still owned and is not quiet (its end runs a destructor or releases something)", "`overwrite(&mut x, v)`, or `drop` first"],
    ["`diag.unwrap-failed`", "dynamic", "`unwrap` or `expect` of a `None` or an `Err`", "`match`, or `unwrap_or` with a default"],
    ["`diag.assert-failed`", "dynamic", "an `assert` condition is false (the formatted message, if any, is shown)", "the condition names what was assumed; find why it did not hold"],
    ["`diag.read-of-resource`", "static", "a resource used where a copy would be made (`==`, a value read)", "move it or take a reference"],
    ["`diag.text-join`", "static", "`+` with a text operand: `+` does not join text", "`String::append(&mut s, t)`, `String::appendf`, or `sprintf(\"%s%s\", a, b)`"],
    ["`diag.bad-destructor-signature`, `diag.direct-destructor-call`", "static", "`drop` declared wrongly or called by hand", "`fn T::drop(ref<T, exclusive> self)`; use `drop(x)`"],
    ["`diag.destructor-on-plain-type`", "static", "`T::drop` declared for a type that is not a resource", "declare the type `resource struct T`; an enum has no destructor, so wrap it in a `resource struct`"],
    ["`diag.arith-overflow`", "both", "`+ - *` or negation left the type's range", "widen, or use `wrapping_`/`saturating_`/`checked_`"],
    ["`diag.div-by-zero`, `diag.div-overflow`", "both", "division by zero; `MIN / -1`", "test first or `checked_div`"],
    ["`diag.shift-amount-out-of-range`", "both", "shift by the bit width or more", "mask the amount"],
    ["`diag.narrowing-overflow`", "both", "`narrow` or `to_int` of a value that does not fit, or a value too wide for a `bitstruct` field", "`checked_narrow` or `narrow_wrapping`, or a wider target, for an integer; for a float (`to_int`), test its range first"],
    ["`diag.result-discarded`", "both", "an expression statement whose value is a `Result`, so its error would vanish; a `handle<Result<…>>` that may end unjoined; at run time, one in a container that ended unjoined after `Err`", "handle it (`?`, `match`, `unwrap`), or write `_ = e;` to ignore it on purpose"],
    ["`diag.literal-out-of-range`", "static", "a literal that does not fit its type", "fix the literal or its type"],
    ["`diag.recursive-type`", "static", "a struct or enum contains itself by value", "put the recursive part behind `Box<T>`, `Rc<T>` or `Vec<T>`"],
    ["`diag.index-out-of-bounds`", "both", "array or `Vec` index, or `str_byte` position, at or past the length", "check the index first"],
    ["`diag.not-ascii`", "dynamic", "`String::push_ascii` given a byte of 128 or more", "build the bytes in a `Vec<u8>` and check them with `String::from_utf8`"],
    ["`diag.not-char-boundary`", "dynamic", "a `StringView` bound inside a character's UTF-8 encoding", "move the bound to a character's start, e.g. with `StringView::find`"],
    ["`diag.non-exhaustive-match`", "static", "a variant with no arm and no `_`", "add arms"],
    ["`diag.unreachable-arm`", "static", "an arm whose every value an earlier arm already takes (arms are tried in order)", "remove it, or move it before the arm that shadows it"],
    ["`diag.propagate-outside-fallible-context`", "static", "`?` in a function whose return type is not `Result<_, E>` with the same `E`", "change the return type or `map_err`"],
    ["`diag.format-invalid`", "static", "a `printf`-family format that is not a string literal, or a malformed `%` specifier", "fix the specifier; write `%%` for a literal `%`"],
    ["`diag.spawn-borrow-closure`", "static", "`spawn` given a closure that borrows", "add `move`"],
    ["`diag.not-thread-safe`", "both", "`spawn` given an `Rc` or `Weak`, or a value that holds or reaches one; at run time, an `Rc` or `Weak` used in a thread other than its maker's", "share an `Arc`, or make the `Rc` inside the thread"],
    ["`diag.mutex-reentrant-lock`", "dynamic", "locking a mutex this thread already holds", "release the guard first"],
    ["`diag.channel-zero-capacity`", "dynamic", "`Channel::new` given a capacity of 0", "give the number of values it may hold; 1 for a hand-over"],
    ["`diag.channel-deadlock`", "dynamic", "the program's only running thread waits on a full or empty channel that is not closed", "send or receive from another thread, or `close` the channel first"],
    ["`diag.stack-exhausted`", "dynamic", "calls nested deeper than the stack the implementation provides", "recurse less deeply: a loop, or an explicit stack in a `Vec`"],
    ["`diag.trusted-outside-unsafe`", "static", "a raw or extern operation outside `unsafe`", "wrap it in `unsafe` after checking the precondition"],
    ["`diag.extern-non-ffi-type`", "static", "an `unsafe extern fn` with a non-FFI parameter or result", "pass scalars or `rawptr`"],
    ["`diag.alloc-failure`", "dynamic", "`Vec` or `Rc` could not allocate", "call `allocate` yourself if you need to recover"],
    ["`diag.slice-of-whole`", "warning", "a warning of `--check`: `&x[0..$]` (or `&mut x[0..$]`) at a position whose declared type is a slice or a `StringView`, where `[Coerce-Slice]` or `[Coerce-Text]` makes the plain borrow, the view, the slice or the reference the same thing", "write `&x` (`&mut x`); a view, a slice, a `str` or a reference as it is"],
    ["`diag.text-copy-literal`", "warning", "a warning of `--check`: `String::copy(\"…\")` where a `String` is declared", "write the literal"],
    ["`diag.text-copy-whole`", "warning", "a warning of `--check`: `String::copy(&s)` of a whole `String`", "write `String::clone(&s)`, which says a whole `String` is copied"],
    ["`diag.handle-discarded`", "warning", "a warning: `_ = spawn(…);` or a `spawn(…);` statement, whose handle ends at once and so waits for the thread on that line", "keep the handle (or push it onto a `Vec` of handles) and `join` it later"],
    ["`diag.extern-variadic-without-ellipsis`", "static", "a C library function that takes a variable argument list (`snprintf`, `open`, `ioctl`, …) declared without `...` (`[Extern-Variadic-Without-Ellipsis]`)", "declare its fixed parameters and then `...`, as C does"],
    ["`diag.static-assigned`", "static", "a `static` assigned (`S = …`) or destroyed (`drop(S)`); it lives as long as the program (`[Static-Not-Assigned]`)", "change it through what it holds: `Atomic::store(&S, x)`"],
    ["`diag.type-annotation-needed`", "static", "`cobc` cannot take a generic call's or variant's type arguments from what is written (`u8 x = Result::unwrap_or(Ok(5), 7);`: nothing fixes the error type, `[Lower-Uninferable]`)", "write the type where the value is declared, or on the call or variant (`Ok<u8, str>(…)`)"],
    ["`diag.thread-affine-moved`", "static", "a guard passed to `spawn` or captured by a spawned closure (`[Thread-Confined]`, D-0340)", "pass `&m` and call `lock(m)` in the thread"],
    ["`diag.never-returns`", "static", "a function declared `: never` that can return (`[T-Never-Fn]`, D-0340)", "end every path with `exit(…)` or another `: never` call"],
    ["`diag.no-effect`", "warning", "a warning: a statement whose value is its only effect, such as `count == count + 1;` or `x;`", "assign with `=`, or discard a value on purpose with `_ = …;`"],
    ["`diag.reference-identity`", "warning", "a warning: `x == v` of two references to a type `==` compares (a `String`, a number, a `T: eq`) compares where they refer, not the values", "`*x == *v` for the values"],
    ["`diag.comparison-constant`", "warning", "a warning: an unsigned value compared with `0` so that the result is always the same (`i >= 0`)", "count down with `while (i > 0) { i -= 1; … }`"],
    ["`diag.match-arm-break`", "warning", "a warning: `break;` ending, after its work, the block of a `match` arm for a literal value inside a loop, which leaves the loop (C's `switch` habit)", "delete it (an arm never runs on into the next); to leave the loop, write `break` without `;` as the block's value"],
    ["`diag.view-of-temporary`", "warning", "a warning: a holder of views made, or given, only views of a temporary (`split_whitespace(&Option::unwrap(make()))`, `vlist(&H { … })`), which end with the statement; the run stops there if it holds any", "bind the value first and take the views of the binding"],
    ["`diag.deprecated-use`", "static", "this item is deprecated", "write what the message says instead; meanwhile `--allow-deprecated` accepts the program and reports each use as a warning"],
    ["`diag.removed-use`", "static", "this item was removed", "write what the message says instead; no flag accepts a removed name"],
    ["`diag.unittest-name`", "static", "this test's name cannot be used", "name each test of a module differently, say what it checks, or leave the name out"],
    ["`diag.precondition-failed`", "both", "a requirement of the called function does not hold", "establish the condition before the call, or test it and take another path"],
    ["`diag.requires-misplaced`", "static", "this function cannot have a `requires` block", "check the condition in the body with `assert`, or in the caller"],
    ["`diag.invalid-datetime`", "dynamic", "this date and time do not exist", "make it with `DateTime::new`, which returns `None` for such fields, or with `DateTime::from_unix`/`from_iso`"],
    ["`diag.entropy-unavailable`", "dynamic", "the operating system gave no secure random bytes", "run where the system provides secure randomness; never substitute a clock or a fixed seed for keys"],
    ["`diag.hkdf-length`", "dynamic", "HKDF cannot produce more than 8160 bytes", "derive at most 8160 bytes from one pseudorandom key; derive more keys with different `info`"],
    ["`diag.crypto-length`", "dynamic", "a key, nonce or digest of the wrong length, or an RSA key size outside 2048 to 8192 bits", "pass keys and nonces of the algorithm's sizes (a key from `hkdf_expand` with `len` 32, a nonce of 12 bytes, a digest from `hash` of the `HashKind` named); generate RSA keys of 2048 bits or more"],
    ["`diag.crypto-disallowed`", "dynamic", "an RSA signature asked for over SHA-1", "sign over `Sha2_256`, `Sha2_384` or `Sha2_512`; SHA-1 signatures are still verified, never made"],
    ["`diag.kdf-parameters`", "dynamic", "the key-derivation parameters are out of range", "pass the parameters the standard allows; `hash_password` chooses them itself"],
    ["`diag.null-pointer`", "dynamic", "C's `NULL` where an address was required", "test with `is_null` first; C functions return `NULL` for \"none\""],
    ["`diag.barrier-zero-parties`", "dynamic", "a barrier needs at least one party", "give the number of threads that meet at the barrier"],
    ["`diag.thread-cancelled`", "dynamic", "this thread was cancelled", "none is needed when the stop was meant: the thread's failure is contained, and its joiner or handle sees it; to let a thread finish, do not cancel it"],
    ["`diag.mutex-poisoned`", "dynamic", "a thread failed while holding this lock", "find that fault (`try_join` gives it); keep a lock's block short, so that little can fail inside it"],
    ["`diag.deadlock`", "dynamic", "these threads would wait for each other forever", "take locks in one order; send before waiting to receive; store and notify before waiting on an atomic another thread waits to see change; join a thread only after giving it what it waits for"],
])
APPX = Section("appx", "A", "Appendix: diagnostics", None,
               "Every named diagnostic, what it means, and the usual fix.", b)
APPX.group = "Appendix"

SECTIONS = [S17, S18, S19, S20, S21, S22, APPX]
