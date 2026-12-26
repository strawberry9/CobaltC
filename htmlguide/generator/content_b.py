from gen import Section, p, h3, h4, ul, ol, table, note, rules, code
from content_a import CHECK, CHECK_STD

# ================================================================ §12

b = ""
b += p("""CobaltC's type system is deliberately plain: every type is exactly what it is declared to
be, nothing converts to anything else, and generics are templates instantiated with concrete types.
What it gives you in return is that the type of every expression is decidable from the text, and
that a function signature is a complete statement of what the function may do with its
arguments.""")

b += h3("The built-in types")
b += table(["Type", "Values", "Resource?"], [
    ["integers, `f32`, `f64`, `bool`", "numbers and truth values (§06)", "no"],
    ["`str`", "text: a valid UTF-8 byte sequence, written `\"…\"`; a whole value like an integer, not a reference and not owned (§21)", "no"],
    ["`void` (type) / `()` (value)", "the unit type; the type of assignments, of `if` without `else`, of loops and of functions with no return type. Written `void` in type position and `()` as a value.", "no"],
    ["`ref<T, shared>`, `ref<T, exclusive>`", "references (§09)", "no"],
    ["`rawptr<T>`", "raw addresses (§20)", "no"],
    ["`array<T, N>`", "N values of `T` in a row, `N` a constant expression (§16)", "if `T` is"],
    ["`slice<T, shared>`, `slice<T, exclusive>`", "a borrowed run of elements of an array or `Vec` (§16)", "no"],
    ["`fn(T1, T2) : R`", "function values", "no"],
    ["`handle<T>`, `mutex<T>`, `guard<T>`", "threads and locks (§19)", "yes"],
    ["`struct`, `enum`", "user-declared aggregates (§16)", "if marked `resource` or any part is"],
    ["`bitstruct`", "named runs of bits packed into one unsigned integer, `u8` to `u128` (§16)", "no"],
    ["`never`", "the type of `return`, `break` and `continue`: an expression that never yields a value, accepted wherever any type is expected; written only as a function's result, `fn die(…) : never` (D-0340)", "n/a"],
])

b += h3("Nominal, exact, two coercions")
b += p("""Two types are the same only if they have the same name and the same type arguments.
`ref<i32, shared>` and `ref<i32, exclusive>` are different types. There is no subtyping, and no
implicit conversion between types — not between integer widths, not from `T` to `ref<T, m>`, not
from `Option<T>` to `T` — with two exceptions, which the rules call coercions. Both are about a
value fitting the type declared for its position: <strong>text</strong> (a literal, a `str` value
or `&s` of a `String` is the `String` or the `StringView` declared, §21) and
<strong>sequences</strong> (`&v` of a `Vec` or an array is the slice declared, and an array literal
of literals is a slice of static data, §16). Each coercion is exactly the expression you could have
written yourself, and the same positions still reject an `i32` where an `i64` is declared, or any
other typed value. A literal is not a third exception but a different thing: it has no type of its
own until its position gives it one, so `u64 x = 5;` types the literal rather than converting a
value.""")
b += code("""
fn takes_i64(i64 x) : i64
{
    x
}

fn main()
{
    i32 y = 5;
    takes_i64(y);                     // ✗ diag.type-mismatch: i32 is not i64; write takes_i64(widen<i64>(y))
}
""", title="No implicit widening, even for arguments", expect="diag.type-mismatch", section="s12", slug="arg-mismatch")
b += p("""A bare integer literal is the one flexible thing: `takes_i64(5)` is fine, because the
literal takes its type from the parameter (§06).""")

b += h3("Equality")
b += p("""`==` and `!=` are defined for numbers, `bool`, `()`, `str` (bytewise), references (identity), raw pointers
(address), and for structs, arrays and enums whose parts are all comparable (element by element;
enums must have the same variant and equal payloads). They are not defined for function values or
for anything that is a resource, with one exception: two `String`s compare by their text.""")
b += p("""`<` `<=` `>` `>=` order numbers, `bool` (`false` before `true`), and text: two `str`s, two
`String`s or two `StringView`s, by their bytes, a prefix first (for UTF-8 that is code point
order). A `String` operand is not copied or moved: it is borrowed for the comparison, as `&s` would
be, so it stays usable afterwards.""")
b += code(CHECK_STD + """
fn main()
{
    String a = "app";
    String b = "apple";
    assert(a != b && a < b);          // text order: a prefix first
    assert("b" > "abc");
    assert(false < true);
    String c = a;                     // a was only borrowed by the comparisons; it can still move
    assert(c == "app");
}
""", title="Comparing text and truth values", expect="ok", section="s12", slug="compare-text")

b += h3("Generics")
b += p("""Functions, structs and enums can take type parameters. Generics are <em>monomorphic</em>:
each use with a different set of concrete types is a separate copy of the declaration, compiled
as if you had written it out with those types: `identity(5)` and
`identity(2.5)` below call two functions, one for `i32` and one for `f64`. So there is no run-time type
information, no boxing and no indirect call at call sites; the cost is one copy per combination
of types used. Inside a generic body a value of a type parameter `T` can be stored, passed, returned,
referenced and moved. To do more with it — compare it, add it — give `T` a bound (below).""")
b += code(CHECK_STD + """
struct Box<T>
{
    T value;
}

enum Maybe<T>
{
    Just(T),
    Nothing
}

fn identity<T>(T x) : T
{
    x                                 // all a bare T can do: be moved around
}

fn boxed<T>(T x) : Box<T>
{
    Box { .value = x }                // the field type is T, so this is fine
}

fn main()
{
    assert(identity(5) == 5);          // T := i32, from the argument
    assert(identity<i64>(5) == 5);     // T given explicitly: name<Type>(...)
    Box<i32> b = Box { .value = 7 };   // Box's T from the declared type
    assert(b.value == 7);
    Box<Vec<u8>> c = boxed(Vec::new());   // both T's from the declared type of c
    assert(Vec::len(&c.value) == 0);
}
""", title="Generic declarations", expect="ok", section="s12", slug="generics")
b += h3("Bounds")
b += p("""A function's type parameter may carry one of six bounds, written after a colon:
`fn max<T: ordered>(T a, T b) : T`. Each of the first four names a fixed set of types and the
operators every one of them has, and each includes the ones before it; `clone` says a value of `T`
can be copied (below); `plain` that its bytes mean the same anywhere (§20):""")
b += table(["Bound", "Satisfied by", "Allows on a `T`"], [
    ["`eq`", "integers, floats, `bool`, `str`, `String`; and every <em>key type</em>: a struct or enum whose fields (payloads) are all integers, `bool`, `str`, `String` or such types (D-0110, D-0271)", "`==` `!=`"],
    ["`ordered`", "the same", "also `<` `<=` `>` `>=`"],
    ["`number`", "integers, floats", "also `+ - * / %`, unary `-`, `+=` and the like; integer literals"],
    ["`integer`", "integers", "also `& | ^ ~`, `<<` `>>`"],
    ["`clone`", "everything above; `String`, `Rc<T>`, `Box<T: clone>`, `Vec<T: clone>`, the hash tables; a type with its own `T::clone`; a struct or enum whose fields are all `clone` (D-0116)", "`clone(&x)`: an independent copy"],
    ["`plain`", "numbers, `bool`, raw pointers, `simd`, and arrays, structs or enums of those: bytes that mean the same anywhere (no resource, reference, handle, mutex, guard, function value or `str`)", "none of its own; what `Vec::from_raw` and `copy_to_raw` move across raw memory (§20)"],
])
b += note("""Built-in bounds describe compiler-defined capabilities. They are not user-extensible
traits: there is no way to declare a new bound. Your own struct or enum satisfies `clone` — by its
fields, or by a `fn T::clone(ref<T, shared> self) : T` you declare, recognised by its name as
`T::drop` is — and `eq` and `ordered` when it is a key type (D-0271): its `==` is field-by-field
equality and its `<` the order `Vec::sort` gives it, field by field in declaration order, an enum by
variant order and then payload. So `a < b` holds exactly when `Vec::sort` puts `a` before `b`, and
`a == b` exactly when a hash table treats them as one key. It never satisfies `number` or
`integer`, and a type with a float field satisfies nothing but `clone` and `plain`: to combine values
of your own types in generic code, or order a struct otherwise than by its fields, pass the operation
in as a function value, as `Vec::sort_by` takes `less`.""", kind="note")
b += code(CHECK_STD + """
fn largest<T: ordered>(slice<T, shared> xs) : T
{
    T best = xs[0];
    foreach (x in xs)
    {
        if (*x > best) { best = *x; }
    }
    best
}

fn total<T: number>(slice<T, shared> xs) : T
{
    T sum = 0;                        // a literal takes T's type, a float one too
    foreach (x in xs)
    {
        sum += *x;
    }
    sum
}

fn main()
{
    array<i32, 3> a = [4, -2, 9];
    array<f64, 2> f = [1.5, 2.25];
    assert(largest(&a) == 9);
    assert(total(&a) == 11);
    assert(total(&f) == 3.75);
}
""", title="Bounded type parameters", expect="ok", section="s12", slug="bounds")
b += p("""The body is checked once against the bound: `a + b` in a function whose `T` is only
`ordered` is `diag.unbounded-type-parameter`. Each call is checked for a type that satisfies it:
`largest` of a struct with a float field is `diag.type-mismatch`, and the message names the field.
Each use is also checked at its concrete type, so `-x` at `T = u32` is still rejected there. Structs
and enums take no bounds; put them on the functions that use the operations.""")
b += code(CHECK_STD + """
struct Point                           // a key type: two integers
{
    i32 x;
    i32 y;
}

fn largest<T: ordered>(slice<T, shared> xs) : T
{
    T best = xs[0];
    foreach (x in xs)
    {
        if (*x > best) { best = *x; }
    }
    best
}

fn main()
{
    Point p = Point { .x = 1, .y = 2 };
    Point q = Point { .x = 1, .y = 3 };
    assert(p < q && p == Point { .x = 1, .y = 2 });   // field by field: x, then y
    Vec<Point> v = Vec::new();
    Vec::push(&mut v, q);
    Vec::push(&mut v, p);
    assert(Vec::contains(&v, &p));                    // Vec::contains wants T: eq
    assert(largest(&v) == q);                   // the generic above, at T = Point
    Vec::sort(&mut v);                                // the same order as <
    assert(v[0] == p && v[0] < v[1]);
}
""", title="Your own types in bounds", expect="ok", section="s12", slug="key-type-bounds")
b += p("""`clone(&x)` copies a value of any `clone` type: a plain one by reading it, `String` and the
containers by their own `clone`, and a struct or enum of `clone` fields by a copy the compiler
derives, field by field. A `resource` type — one with a destructor — declares its own `T::clone` or
has none, because only it knows how to copy what it manages. Generic code says what it needs with
the bound:""")
b += code(CHECK_STD + """
struct Person
{
    String name;                     // Person is clone: every field is
    u32 age;
}

enum Shape
{
    Dot,
    Labelled(String),                // Shape is clone too
}

resource struct Ticket
{
    u32 id;
}

fn Ticket::drop(ref<Ticket, exclusive> self)
{
}

fn Ticket::clone(ref<Ticket, shared> self) : Ticket   // a resource says how it is copied
{
    Ticket { .id = self.id + 1000 }
}

fn pair_up<T: clone>(ref<T, shared> x) : Vec<T>     // needs T: clone to call clone(x)
{
    Vec<T> v = Vec::new();
    Vec::push(&mut v, clone(x));
    Vec::push(&mut v, clone(x));
    v
}

fn main()
{
    Person a = Person { .name = "Ada", .age = 36 };
    Person b = clone(&a);                              // derived: name copied, age copied
    String::push_ascii(&mut b.name, b'!');
    assert(a.name == "Ada" && b.name == "Ada!");
    Shape s = Labelled("x");
    Shape s2 = clone(&s);
    Vec<Person> people = pair_up(&a);
    Vec<String> names = Vec::from_fn(2, [](usize i) : String { sprintf("n%d", i) });
    Vec<String> copy = Vec::clone(&names);              // Vec::clone needs T: clone; String is
    Ticket t = Ticket { .id = 1 };
    Vec<Ticket> tickets = Vec::filled(2, clone(&t));    // Ticket::clone, three times
    assert(Vec::len(&people) == 2 && Vec::len(&copy) == 2 && tickets[1].id == 2001);
}
""", title="The clone bound", expect="ok", section="s12", slug="clone-bound")

b += p("""A derived `clone` copies a value of linked types at any depth: a list's
`Option<Box<Node>>`, a tree with `left` and `right`, an `Add { Box<Expr> a; Box<Expr> b; }`, and types
that hold one another through `Box`, `Vec`, `HashMap`, `HashSet` or `Option` (a `Node(Box<Pair>)`
whose `Pair` holds the next `Node`, a JSON value whose objects are maps of values), in one module or
several. While the thread's stack is shallow the copy is the calls the rule writes; once a megabyte
of it is used (or half, where the stack is smaller) the rest is copied in a loop over a stack of its
own, which makes the same `clone` calls in the same order, so ten million links copy as well as ten.
A `clone` a program writes itself is a function like any other: if it calls itself for each level,
a deep enough value ends the stack with `diag.stack-exhausted`.""")

b += p("""Destroying such a value takes no call for each level either, whatever its fields are: a
field with a `drop` of its own or a `Vec<String>` declared before the link is destroyed after the
whole rest of the list (fields go last declared first), as the rule says, and the list is still
destroyed in one loop. A million nodes that each hold a value with a destructor are destroyed as ten
are, in the same order. A chain linked through `Rc` or `Arc` is destroyed the same way: where a handle
is the last one to its value, and no `Weak` handle to it is left, the value and then its box are
destroyed in that loop, so a list of a million `Rc` nodes ends as a list of `Box` nodes does.""")

b += p("""A type nests at most 64 type constructors (`[Type-Depth]`): `i32` nests 1, `Box<Vec<i32>>`
nests 3, and a struct or enum nests 1 wherever its name is written, whatever its fields are. The
limit holds for a type the program writes and for the type of every expression (`Some(` written 64
times around a value is refused, `diag.type-too-deep`); a reference or a slice at the outside is not
counted, so a value of any allowed type can be borrowed. No program written by hand comes near it;
a type that deep is given a name.""")

b += p("""Inference is <em>local and downward</em>. A type parameter is found from, in order: an
explicit type argument (`identity<i64>(5)`), the type of an argument in the same call, or the
<em>expected type</em> where the call appears (a declared variable type, a parameter type, a field
type). An unsuffixed literal argument comes last: it takes the type the other arguments or the
expected type give its parameter, so with `i64 x`, `pick(true, 0, x)` makes `T` an `i64` and the `0`
with it; only when nothing else fixes `T` does a literal's own default (`i32`, `f64`) decide.
Nothing is ever inferred from how a value is used later, so a call that fixes nothing is
rejected:""")
b += code("""
import std;

fn main()
{
    auto v = Vec::new();              // ✗ diag.cannot-infer-type-parameter: nothing says what T is
    Vec::push(&mut v, 1);             //   (a later use does not count)
}
""", title="Nothing to infer from", expect="diag.cannot-infer-type-parameter", section="s12", slug="uninferable")
b += p("""The same holds when the call is an argument to another generic call. `Mutex::new<T>` is
one: with `auto` nothing reaches it, so nothing reaches the `Vec::new()` inside it either. Give the
outer binding its type and both are fixed.""")
b += code(CHECK_STD + """
fn main()
{
    mutex<Vec<u8>> m = Mutex::new(Vec::new());   // T of Mutex::new, then T of Vec::new, from the declaration
    mutex<i64> big = Mutex::new(5000000000);     // and the literal is an i64 for the same reason
    assert(Vec::len(&*lock(&m)) == 0);
}
""", title="Inference through Mutex::new", expect="ok", section="s12", slug="mutex-new-infer")
b += code("""
import std;

fn main()
{
    auto m = Mutex::new(Vec::new());  // ✗ diag.cannot-infer-type-parameter: nothing fixes Vec's T
}
""", title="Nothing to infer from", expect="diag.cannot-infer-type-parameter", section="s12", slug="mutex-new-uninferable")
b += code(CHECK_STD + """
struct Box<T>
{
    T value;
}

fn identity<T>(T x) : T
{
    x
}

fn pick<T>(bool first, T a, T b) : T
{
    if (first) { a } else { b }
}

fn main()
{
    Vec<i32> a = Vec::new();                  // T from the declaration
    Box<Vec<u8>> c = Box { .value = Vec::new() };   // both T's from the declared type
    Vec::push(&mut c.value, 200);             // the literal becomes u8 from the field type
    assert(Vec::len(&c.value) == 1);
    assert(Vec::len(&a) == 0);
    i64 w = identity<i64>(3);                 // explicit: name<Type>(...)
    assert(w == 3);
    i64 big = 5000000000;
    Vec<i64> both = Vec::new();
    Vec::push(&mut both, pick(true, 0, big)); // T from big; the 0 is an i64
    assert(both[0] == 0);
}
""", title="Where inferred types come from", expect="ok", section="s12", slug="inference")

b += h3("`auto` and the expected type")
b += p("""`auto x = e;` gives `x` the type of `e`. Since inference is downward only, `auto` works
whenever `e` has a type of its own: a literal (`i32`/`f64` by default), an arithmetic expression, a
call whose type parameters are already fixed, a struct literal with a concrete type. Where `e`
needs help (`Vec::new()`), write the type on the left instead: `auto m = Mutex::new(HashMap::new());`
cannot know the map's types, but `mutex<HashMap<String, i64>> m = Mutex::new(HashMap::new());` can.
The branches of an `if` or `match` share one type, and a branch that is only a literal takes it from
the others: in `auto n = if (big) { count } else { 0 };` with `count : i64`, the `0` is an `i64`.""")
b += code(CHECK_STD + """
fn main()
{
    i64 count = 5000000000;
    auto n = if (count > 10) { count } else { 0 };     // 0 : i64, from the other branch
    Option<i64> o = None;
    auto m = match (o) { None : -1, Some(v) : v };     // -1 : i64, from the Some arm
    assert(n + m == 4999999999);
    mutex<HashMap<String, i64>> totals = Mutex::new(HashMap::new());   // the declaration fixes K and V
    assert(HashMap::len(&*lock(&totals)) == 0);
}
""", title="Branch types and declared types", expect="ok", section="s12", slug="branch-types")

b += rules([
    "Write the type you mean; the language will not adjust it for you. Convert integers with `widen`/`narrow`, and take references explicitly.",
    "Use `auto` freely for values whose type is obvious from the right-hand side, and a written type for empty containers and generic constructors.",
    "Keep generic code to plumbing (containers, wrappers, moving values around). Anything that computes on `T` needs a concrete type.",
    "A `void` function returns `()`; you may write `: void` explicitly or leave the return type off.",
])
S12 = Section("s12", "§12", "The type system", "12-type-system.md",
              "Nominal types with two coercions (text and sequences fit the type declared for them; nothing else converts), monomorphic generics (one copy per use with concrete types) with five built-in bounds, and local inference that only flows downward.", b)

# ================================================================ §13

b = ""
b += p("""CobaltC has a small expression language with a fixed evaluation order and a clear line
between <em>places</em> (things you can assign to or borrow) and <em>values</em>. Almost everything
is an expression, including blocks, `if` and `match`, which is what lets you write
`i32 x = if (c) { 1 } else { 2 };`.""")

b += h3("Places and values")
b += p("""A <strong>place</strong> is a variable name, a field access `e.f`, an index `e[i]`, or a
dereference `*r`. A place can be read (yielding its value), written (`place = e`), borrowed
(`&place`, `&mut place`), or projected further. Everything else, such as a literal, an arithmetic
result, a call result or a struct literal, is a value or a temporary. Reading a place that holds a
resource is not allowed (that would copy the resource, §07); such a place may only be moved,
borrowed, or destructured.""")
b += code(CHECK_STD + """
struct Pair
{
    i32 a;
    array<i32, 3> items;
}

fn main()
{
    Pair p = Pair { .a = 1, .items = [10, 20, 30] };
    p.a = 99;                         // a field is a place
    p.items[1] = 200;                 // so is an element
    {
        auto r = &mut p.items[2];
        *r = 300;                     // and so is *r
    }
    assert(p.a == 99);
    assert(p.items[1] == 200);
    assert(p.items[2] == 300);
}
""", title="Places", expect="ok", section="s13", slug="places")

b += h3("Evaluation order")
b += p("""Every expression is evaluated strictly left to right: the left operand before the right,
the callee before its arguments, arguments in written order, struct-literal fields in written order.
Assignment evaluates the target place first, then the value. `&&` and `||` short-circuit: the right
operand runs only when needed.""")
b += p("""The order matters when an earlier operand refers into something a later one changes. In
`show(&w[0], grow(&mut w))` the reference to `w[0]` is made before `grow` runs; if `grow` certainly
moves or frees the element, every run would fault, so the call is refused
(`diag.aliasing-conflict`); if it only may, the run checks. A borrow of a whole binding given to a
reference parameter (`Vec::contains(&w, …)`) is bound only when the call is made, so it sees `w` as
the later operands left it. A `fn` value called in place through a field or element,
`(fs[0])(wipe(&mut fs))`, is held for the whole call (`[Call-Callee-Held]`): copy it to a local
first. A callee that is a place (`f`, `s.f`, `fs[0]`) is read when the call is made, after its
arguments (`[Call-Callee-Read]`): `f(take(f))` is refused, since `f` holds nothing by then, and
`(s.f)({ s.f = g; 1 })` calls `g`. An exclusive reference or slice read out of a place (`parts[0]`,
`s.r`, `*e`, or a whole `Option` or struct holding one) is a reborrow of the one kept there, as
`&mut *parts[0]` is: while the copy lives it holds that place exclusively, however it was made (a
`let`, an assignment, an argument, a literal's part, an `if` or `match` branch, a block's tail). A
second copy out of the same place while the first is still used would be two exclusive paths to one
place (`[Excl-Copy-Twice]`): refused where certain, and otherwise a fault of the run when the older
copy is used after the newer one is made (the newer copy retires it). A copy whose
binding is next assigned whole, without being read, is no longer used: `r = parts[i];` on each
round of a loop lets the old copy go before the new one is made (`[Ref-Reassign-Releases]`), and so
does a field of a context struct re-pointed (`c.out = &mut warnings;`) when no other field can refer
to the same type. Once a copy is last used, the place it came from is free again: `ref s =
sinks[cur]; s.items += 1;` then `Vec::len(&sinks)` is accepted, and so is `ref o = c.r; *o += 1;`
then `bump(&mut c)`, as is `*t += jobs[i].weight;` or `*t +=
widen<u64>(narrow<u32>(Vec::len(&jobs)));` as the copy's last use followed by `bump(&mut jobs)`: the
statement only reads or measures `jobs`. While a copy of a whole `Option` or struct lives, writing through it is
writing through the place's own loan (`W b = h[0]; *b.r = 1;`). A slice field used as a cursor
is re-pointed past what was read or written by storing a range of itself back: `r.rest = &r.rest[n ..
$];` for a shared one, `w.rest = &mut w.rest[1 .. $];` for an exclusive one; the field then holds
the narrowed slice, and a copy of the old one still used afterwards is refused.""")
b += p("""A struct that keeps views of its own text (`d.lines = StringView::lines(&d.text);`) may be
handed to functions that change it, as long as nobody reads an old view. A function that writes the
text assigns the views again before it reads one and before it returns: `show(&mut d)`, where `show`
appends to `d.text` and then reads `d.lines[0]`, is refused at the call
(`diag.aliasing-conflict`), because that view is of the text as it was; so is a function that
returns early, before assigning them, when a view is read after the call. One that only measures
(`Vec::len(&d.lines)`) reads no view and is accepted.""")
b += code(CHECK_STD + """
fn bump(ref<i32, exclusive> counter) : i32
{
    *counter += 1;
    *counter
}

fn main()
{
    i32 n = 0;
    i32 left = bump(&mut n);
    i32 right = bump(&mut n);
    assert(left == 1);                 // the first call ran first
    assert(right == 2);
    bool touched = false;
    if (true || bump(&mut n) == 0)    // the right side is never evaluated
    {
        touched = true;
    }
    assert(touched);
    assert(n == 2);
}
""", title="Left to right, and short-circuit", expect="ok", section="s13", slug="order")

b += h3("Expressions that produce values")
b += code(CHECK_STD + """
fn main()
{
    bool c = true;
    i32 x = if (c)                            // if is an expression; both arms must have one type
    {
        1
    }
    else
    {
        2
    };
    i32 y =                                   // a block's value is its trailing expression
    {
        i32 t = x * 3;
        t + 1
    };
    Option<i32> o = Some(x);
    i32 z = match (o)                         // so is match
    {
        Some(v) : v * 10,
        None    : 0,
    };
    assert(x == 1);
    assert(y == 4);
    assert(z == 10);
    i32 w = 0;
    w = 5;                                    // assignment is an expression of type void
    assert(w == 5);
}
""", title="if, match and blocks as values", expect="ok", section="s13", slug="value-exprs")
b += note("""A block, `if`, `while` or `match` used as a statement needs no semicolon after its
closing brace. When one of them is the right-hand side of a declaration or assignment, the
statement as a whole still ends with `;`, as in `i32 x = if (c) { 1 } else { 2 };`.""", kind="tip")

b += h3("Operator precedence")
b += p("""From tightest to loosest binding. Comparison is non-associative: `a < b < c` is a
syntax error, and `a < b == c` needs parentheses.""")
b += table(["Level", "Operators", "Notes"], [
    ["postfix", "`e.f`  `e[i]`  `e(args)`  `e?`", "field, index, call, propagate"],
    ["unary", "`-e`  `!e`  `~e`  `&e`  `&mut e`  `*e`", "negate, boolean not, bitwise not, borrow, dereference"],
    ["multiplicative", "`*`  `/`  `%`", "left-associative"],
    ["additive", "`+`  `-`", "left-associative; `p + n` on a `rawptr` is pointer offset (§20)"],
    ["shift", "`<<`  `>>`", "the right operand is a `u32`"],
    ["bitwise and", "`&`", ""],
    ["bitwise xor", "`^`", ""],
    ["bitwise or", "`|`", ""],
    ["comparison", "`==` `!=` `<` `<=` `>` `>=`", "non-associative"],
    ["logical and", "`&&`", "short-circuit"],
    ["logical or", "`||`", "short-circuit"],
    ["assignment", "`=`  `+=`  `-=`  `*=`  `/=`  `%=`  `&=`  `|=`  `^=`  `<<=`  `>>=`", "right-associative; the left side must be a place"],
])
b += p("""`x op= e` is `x = x op e` with `x` evaluated once: the same types, the same overflow
check (`x += 1` can overflow), the same write rules. Evaluating the place once matters only when it
contains a call, as in `*Vec::index_exclusive(&mut v, i) += 1`, which calls `index_exclusive` once.
There is no `++` or `--`; write `+= 1`.""")
b += note("""Shifts bind tighter than the bitwise operators, as in C and Rust: `hi << 8 | lo` is
`(hi << 8) | lo`. Unlike C, the bitwise operators bind <em>tighter</em> than comparisons, so
`x & 1 == 0` parses as `(x & 1) == 0`. When in doubt, add parentheses.""", kind="warn")

b += rules([
    "Use `if`, `match` and blocks as values instead of declaring a variable and assigning in each branch.",
    "Side effects in one operand are visible to the next: order is defined, so you may rely on it, but readers will thank you for not making them.",
    "Parenthesise mixed comparisons and bitwise expressions.",
])
S13 = Section("s13", "§13", "Expressions", "13-expression-semantics.md",
              "Places versus values, strict left-to-right evaluation, and the operators.", b)

# ================================================================ §14

b = ""
b += p("""Control flow is C's `if`, `while` and `for`, without `switch` and `goto`, plus
expression-valued `if` and `match` and a `foreach` over collections. What is new is how carefully the language ties <em>scope</em> to <em>destruction</em>, and
the precise line between what the compiler proves and what the run time checks.""")

b += h3("Blocks and scopes")
b += p("""A block `{ … }` opens a scope. Variables declared in it die when it ends, in reverse
order; resources are destroyed at that point (§07); references held by those variables end too. A
block is an expression: its value is its trailing expression, or `()` if there is none. Every
statement is a scope of its own for temporaries: a value created during a statement and not stored
anywhere is destroyed at the semicolon.""")

b += h3("`if` and `else`")
b += p("""`if (cond) { … } else { … }` with mandatory parentheses and mandatory braces. `else if`
chains as expected. An `if` without `else` has type `void`; an `if` used as a value needs both arms,
of the same type.""")
b += p("""The condition may also be a pattern test, `if (Some(x) = e) { … } else { … }`: it means
`match (e) { Some(x) : { … }, _ : { … } }`, so `x` exists in the first block only, `e` is consumed
exactly as that `match` would consume it, and the whole `if` can be a value. Any `match` pattern
works — nested (`Ok(Some(l))`), a literal (`if (0 = n)`), a qualified variant — as long as it can
fail: a bare name on the left of `=` is the assignment it always is, which is not a `bool` and is
rejected, so `if (x = e)` never silently tests anything. A `match` stays the form when both cases
do work, and the only form that checks every case is handled.""")
b += code(CHECK_STD + """
fn main()
{
    HashMap<String, i32> ages = HashMap::new();
    HashMap::insert(&mut ages, "Ada", 36);
    if (Some(a) = HashMap::get(&ages, "Ada"))
    {
        assert(*a == 36);             // a: ref<i32, shared>, in scope here only
    }
    Option<i32> o = Some(4);
    i32 doubled = if (Some(x) = o) { x * 2 } else { 0 };
    assert(doubled == 8);
    Result<Option<i32>, str> r = Ok(Some(7));
    if (Ok(Some(n)) = r) { assert(n == 7); } else { assert(false); }
    if (Err(_) = r) { assert(false); }
}
""", title="A pattern as a condition", expect="ok", section="s14", slug="if-pattern")

b += h3("`while`, `for`, `break`, `continue`")
b += p("""`while (cond) { … }` loops while `cond` holds; `for (init; cond; step) { … }` is C's
counted loop: `init` runs once (a declaration there belongs to the loop), `cond` is tested before
each iteration, and `step` runs after each one. Any of the three may be left out; a missing `cond`
is `true`, so `for (;;)` loops until a `break`. The body is a fresh scope each iteration, so
anything declared inside it is destroyed before the next test. `break` exits the innermost loop;
`continue` goes to its next iteration, running a `for`'s `step` first. Both are typed `never` and
must appear inside a loop. A body is always a block, so C's trap `for (…);` (an empty loop, then a
block that runs once) is a syntax error here, and the message says to remove the `;`.""")
b += p("""A `while` condition may be a pattern test too: `while (Some(x) = e) { … }` is
`while (true) { match (e) { Some(x) : { … }, _ : break } }` — `e` is evaluated again each time
round, the body runs with `x` bound while the pattern matches, and the first value that does not
match ends the loop. That last point matters for a `Result`: `while (Ok(Some(line)) = read_line())`
stops at the end of input and on a read error alike, which is the loop's written decision; a loop
that must tell them apart keeps the `match`.""")
b += code(CHECK_STD + """
fn main()
{
    Vec<String> stack = Vec::from_fn(3, [](usize i) : String { sprintf("job %d", i) });
    usize done = 0;
    while (Some(job) = Vec::pop(&mut stack))     // each job moved out, destroyed at the body's end
    {
        if (StringView::ends_with(&job, "1")) { continue; }
        done += 1;
    }
    assert(done == 2 && Vec::len(&stack) == 0);
    u32 n = 10;
    while (Some(m) = checked_sub(n, 3))          // stops when the subtraction would go below zero
    {
        n = m;
    }
    assert(n == 1);
}
""", title="A pattern loop", expect="ok", section="s14", slug="while-pattern")
b += code(CHECK_STD + """
fn main()
{
    i32 sum = 0;
    i32 i = 0;
    while (i < 10)
    {
        i += 1;
        if (i == 3)
        {
            continue;                 // skip 3
        }
        if (i == 7)
        {
            break;                    // stop before adding 7
        }
        sum += i;
    }
    assert(sum == 1 + 2 + 4 + 5 + 6);
    Vec<i32> v = Vec::new();
    Vec::push(&mut v, 4);
    Vec::push(&mut v, 9);
    i32 total = 0;
    for (usize k = 0; k < Vec::len(&v); k += 1)   // an index loop; foreach (below) is shorter
    {
        total += v[k];
    }
    assert(total == 13);
    u32 odd = 0;
    for (u32 j = 0; j < 10; j += 1)
    {
        if (j % 2 == 0)
        {
            continue;                 // still runs j += 1
        }
        odd += j;
    }
    assert(odd == 25);
}
""", title="Loops", expect="ok", section="s14", slug="loops")
b += code("""
fn main()
{
    break;                            // ✗ diag.break-outside-loop
}
""", title="break outside a loop", expect="diag.break-outside-loop", section="s14", slug="break-outside")
b += p("""<strong>Loops that only end by returning.</strong> A `while (true)` that no `break` leaves can
end only by `return`, a fault or `exit`, so nothing after it ever runs: its type is `never`, like
`return`'s (D-0175). A function may therefore end with such a loop and needs no value after it. A
`break` inside a nested loop leaves only that loop and does not count; a `break` that leaves the
`while (true)` itself makes it an ordinary loop again, after which the function must still give its
value. Only the literal `true` has this meaning: the compiler does not look into a condition that
merely happens to stay true. There is no separate `loop` keyword; `while (true)` is the way to say
"forever".""")
b += code(CHECK_STD + """
// The first line that starts with `#`, read until one does; no value is
// needed after the loop, because nothing after it can run.
fn first_comment(ref<Vec<String>, shared> lines) : usize
{
    usize i = 0;
    while (true)
    {
        if (StringView::starts_with(&lines[i], "#"))
        {
            return i;
        }
        i += 1;
    }
}

fn main()
{
    Vec<String> lines = Vec::new();
    Vec::push(&mut lines, "x = 1");
    Vec::push(&mut lines, "# note");
    printf("line %v\\n", first_comment(&lines));
}
""", title="A function that ends in its loop", expect="ok", output="line 1\n", section="s14", slug="while-forever")

b += h3("`foreach`")
b += p("""`foreach (x in c) { … }` visits every element of a `Vec`, an array, a slice, a `HashSet` or a
`HashMap`, in order: by index for a `Vec` or an array, in insertion order for a set or a map. How
the loop holds the collection is written at the loop, the same three ways a function takes a
value:""")
b += table(["Written", "Each element is", "Afterwards"], [
    ["`foreach (x in c)`", "the element itself, moved out of `c`", "`c` is gone: the loop consumed it"],
    ["`foreach (x in &c)`", "a shared reference, `ref<T, shared>`: read it", "`c` is unchanged and usable"],
    ["`foreach (x in &mut c)`", "an exclusive reference: `*x = …` changes the element", "`c` is usable, with its changes"],
])
b += p("""Use `&c` most of the time. A second name gives the position: `foreach (i, x in &v)` has
`i : usize`. A `HashMap` is always looped over with two names, the key and the value:
`foreach (k, v in &m)`, or three to have the position too, `foreach (i, k, v in &m)`. `printf` prints what a reference refers to, so `printf("%d", x)` works
with `x` a `ref<i32, shared>`; elsewhere write `*x` for the number.""")
b += code("""
import std;

fn shout(String s)                    // takes ownership
{
    printf("%s!\\n", &s);
}

fn main()
{
    Vec<String> names = Vec::new();
    Vec::push(&mut names, "ada");
    Vec::push(&mut names, "lin");
    foreach (i, name in &names)       // read: names is still usable afterwards
    {
        printf("%d: %s\\n", i, name);
    }

    Vec<i32> numbers = Vec::new();
    Vec::push(&mut numbers, 3);
    Vec::push(&mut numbers, 5);
    foreach (n in &mut numbers)       // change in place
    {
        *n *= 2;
    }
    foreach (n in &numbers)
    {
        printf("%d ", n);             // printf reads through the reference
    }
    printf("\\n");

    HashMap<str, u32> stock = HashMap::new();
    HashMap::insert(&mut stock, "pens", 12);
    HashMap::insert(&mut stock, "ink", 3);
    foreach (item, count in &stock)
    {
        printf("%-5s %2d\\n", item, count);
    }

    foreach (name in names)           // consume: each String moves into shout
    {
        shout(name);
    }
    // names is gone here; using it would be diag.stale-binding
}
""", title="The three forms", expect="ok",
     output="0: ada\n1: lin\n6 10 \npens  12\nink    3\nada!\nlin!\n", section="s14", slug="foreach")
b += p("""The loop's borrow of the collection lasts the whole loop, so a body that tries to change
the collection itself (push to it, clear it) is rejected before the program runs, the same
aliasing rule as anywhere else. There is no iterator invalidation to debug. A consuming loop
left early, by `break`, `return` or a fault, destroys the elements it had not reached, exactly
once.""")
b += code("""
import std;

fn main()
{
    Vec<i32> v = Vec::new();
    Vec::push(&mut v, 1);
    foreach (x in &v)
    {
        Vec::push(&mut v, *x);        // ✗ diag.aliasing-conflict (static): v is borrowed by the loop
    }
}
""", title="The collection cannot change under the loop", expect="diag.aliasing-conflict", section="s14", slug="foreach-change")
b += p("""An array of plain values, such as `array<i32, 5>`, is copied by the by-value form:
`foreach (i, e in arr)` walks a copy, so `arr` is neither borrowed nor used up, a write to
`arr[j]` in the body is allowed (and not seen by `e`), and `arr` is still there afterwards. To change
the elements themselves, loop over `&mut arr` and write through the reference: `*e = …`. While
that loop runs, `arr` is borrowed by it, so reach the elements through `e`, not through `arr[j]`.""")
b += code("""
import std;

fn main()
{
    array<i32, 5> arr = [0, 0, 0, 0, 0];

    foreach (i, e in &mut arr)
    {
        *e = narrow<i32>(i) * 10;       // write through the element's reference
    }
    arr[4] += 1;                        // direct indexing works too, outside the loop

    foreach (i, e in &arr)
    {
        printf("[%v] = %v\\n", i, *e);
    }
}
""", title="Changing an array in place", expect="ok",
     output="[0] = 0\n[1] = 10\n[2] = 20\n[3] = 30\n[4] = 41\n", section="s14", slug="foreach-mut-array")

b += h3("Counting with a range")
b += p("""`foreach (x in lo..hi)` counts from `lo` up to, <em>not including</em>, `hi`, the same way
`&a[lo..hi]` takes elements `lo` up to `hi`. So `0..n` runs exactly `n` times, and `1..10` stops at
9. A second name gives the position, counted from 0: `foreach (i, x in lo..hi)`. Both bounds are
evaluated once, `lo` first. If `hi` is not above `lo`, the body never runs.
`foreach (x in lo..=hi)` includes `hi`, and so reaches a type's largest value without an overflow:
`foreach (b in 0..=255: u8)` visits all 256 bytes, and when `hi` is below `lo` it runs no turn.""")
b += p("""`x` has the bounds' integer type. A plain number takes the other bound's type, so with
`u8 top`, `0..top` counts in `u8`. Two plain numbers are `usize`, so the counter can index an
array or a `Vec` directly; for a negative range, give one bound a type: `-3..0: i32`. Bounds of two different types are
rejected rather than converted. Neither form overflows at its type's largest value: `lo..hi` stops
before `hi`, and `lo..=hi` stops at it.""")
b += code("""import std;

fn main()
{
    foreach (v in 1..10)
    {
        printf("%v ", v);
    }
    printf("\\n");

    auto names = ["ada", "lin", "kay"];
    foreach (i in 0..3)                        // i : usize, so it can index
    {
        printf("%v: %v\\n", i, names[i]);
    }

    u8 top = 255;
    foreach (i, b in 253..top)                // b : u8; i is the position
    {
        printf("step %v is %v\\n", i, b);
    }
}
""", title="Ranges", expect="ok",
     output="1 2 3 4 5 6 7 8 9 \n0: ada\n1: lin\n2: kay\nstep 0 is 253\nstep 1 is 254\n", section="s14", slug="foreach-range")
b += h3("Counting up to and including the end")
b += p("""`lo..=hi` is the range that includes `hi`. It is the one to use when the last value is the
type's largest, which `lo..hi` cannot reach (`0..256` is not a `u8`), and it reads as what it does:
`1..=10` is one to ten (`spec/14` `[Foreach-Range-Inclusive]`).""")
b += code("""import std;

fn main()
{
    // 1 + 2 + ... + 10: the last number is counted.
    u32 sum = 0;
    foreach (k in 1..=10: u32)
    {
        sum += k;
    }
    printf("sum %v\\n", sum);
    // Every i8, the largest included; the counter never overflows.
    i32 n = 0;
    foreach (x in min_value<i8>()..=max_value<i8>())
    {
        n += 1;
    }
    printf("%v values of i8\\n", n);
    // A top below the bottom runs no turn.
    foreach (x in 3..=1: i32)
    {
        printf("never %v\\n", x);
    }
}
""", title="An inclusive range", expect="ok",
     output="sum 55\n256 values of i8\n", section="s14", slug="foreach-range-inclusive")
b += p("""A range to count over is written only in a `foreach` (a slice's `lo..hi`, §16, is the same
notation for elements). It is not a value you can store, and it has no step; `lo..=hi`
is its inclusive form, which a slice does not have. To count down or in steps, use a `for` loop.""")

b += h3("Early exit and unwinding")
b += p("""`return`, `break`, `continue`, and a run-time fault all leave scopes the same way: every
statement scope and block between here and the target is exited in order, destroying what each one
owns. A `return e` first moves `e` out so it survives the unwinding. You never have to write
cleanup code on an early exit.""")

b += h3("What is checked when")
b += p("""Many rules in this guide say a program is "rejected" in one example and "faults at run
time" in another. The boundary is fixed by the language, not left to the compiler's cleverness, so
that every implementation accepts and rejects the same programs. A compiler may prove more than this
checker does and leave out the run-time checks it has proved unnecessary (that is what `cobc` does; see
the performance chapter), but it may not accept a program the language rejects or reject one it accepts:
the checks made before the run are the language's, and `cobc --check` makes exactly those. Within one
function body, the
checker tracks two facts about each variable, whether it has been moved from and whether it has been
initialised, and it follows references by the <em>loans</em> they make: each borrow lends a place, and
whatever holds the reference (a variable, a field, a closure, a thread's handle) holds that loan until its
last use. An access conflicts when a loan of the same place, in a mode that does not permit it, is held
by something still to be used. At each checked operation the outcome is one of three:""")
b += table(["Outcome", "When", "Effect"], [
    ["proven", "the condition holds whatever the values: no loan meets the access, the variable holds a value", "no run-time check"],
    ["refuted", "it fails every time the operation is reached", "the program is rejected (a <em>static</em> diagnostic)"],
    ["unknown", "only the run knows (a value computed at run time, a reference borrowed on one path of two, a reference sent through a channel)", "the run-time check runs, and faults if it fails (a <em>dynamic</em> diagnostic)"],
])
b += p("""For values, the analysis looks only at literals. So `2147483647 + 1` is refuted statically
and `add(2147483647, 1)` is checked when `add` runs. For references a function holds in its own
variables and parameters, the checker also knows what every function does through each reference
parameter: which fields it may read and which it may write. So a call that hands a function `&mut x`
and `&x`, where the function writes through the first, is refuted at the call, and so is a call that
writes what a live reference of the caller still borrows. The diagnostic names the borrow that is in
the way, what holds it, and where it is used again. Two references chosen by computed indexes into one array are told apart
only by their values, so the call checks them when it is made, from what the function may do with them,
whichever way its body then goes; a reference that only may be to the place is checked when used.
Three exceptions are stricter: definite assignment (§11), a use of a variable that may have been moved
(§7), and reference escape (§10) reject on "unknown" rather than deferring.""")

b += rules([
    "Let scopes do your cleanup. Open a block to bound a borrow or a lock; close it to release.",
    "A `while` body is re-entered fresh each iteration; declare per-iteration variables inside it.",
    "Prefer trailing expressions to `return` at the end of a function; use `return` for early exits.",
    "If a diagnostic says <em>static</em>, the checker saw the problem in the text; if <em>dynamic</em>, it saw it when the values arrived. Both are the same rule.",
])
S14 = Section("s14", "§14", "Control flow and scopes", "14-control-flow.md",
              "Blocks, if, while, for, foreach, break and continue; scope exit as the moment of destruction; and the fixed line between compile-time and run-time checks.", b)

# ================================================================ §15

b = ""
b += p("""Functions in CobaltC carry their whole contract in the signature. A parameter's type says
whether the function takes ownership, may only look, or may modify; a reference result says where
it may come from, the one reference parameter or those a `from` clause names (§10). Closures are ordinary structs
that capture what they use, and the capture list is checked, not trusted.""")

b += h3("Declaring and calling")
b += code(CHECK_STD + """
// Parameters are type-first; the return type follows a colon.
fn area(i32 w, i32 h) : i32
{
    w * h                             // the trailing expression is the result
}

// No return type means void; `return;` leaves early.
fn clamp_in_place(ref<i32, exclusive> x, i32 hi)
{
    if (*x <= hi)
    {
        return;
    }
    *x = hi;
}

// An associated function: a plain function whose name is qualified by a type.
struct Rect
{
    i32 w;
    i32 h;
}

fn Rect::square(i32 side) : Rect
{
    Rect { .w = side, .h = side }
}

fn Rect::area(ref<Rect, shared> r) : i32
{
    area(r.w, r.h)
}

fn fact(i32 n) : i32
{
    if (n <= 1)                       // recursion needs nothing special
    {
        1
    }
    else
    {
        n * fact(n - 1)
    }
}

fn main()
{
    i32 v = 50;
    clamp_in_place(&mut v, 10);
    assert(v == 10);
    auto sq = Rect::square(4);
    assert(Rect::area(&sq) == 16);     // called by qualified name; there is no method syntax
    assert(fact(5) == 120);
}
""", title="Functions", expect="ok", section="s15", slug="functions")
b += p("""Recursion needs nothing special, and its depth is limited only by the stack. Every
implementation allows at least 10 000 nested calls, and `cobc` allows far more: it runs a
program and each of its threads on a large stack. A call beyond the limit is not a crash but a
fault at the call, `diag.stack-exhausted`, so a recursion that runs away ends with a diagnostic
like any other failure; so does a call whose own locals (a large array) are more than the stack
has left.""")
b += p("""A parameter list and an argument list may end with a comma, as array and struct literals
may: handy when a long call is split one argument per line. A comma is never the whole list:
`f(,)` is a syntax error.""")
b += code(CHECK_STD + """
fn span(
    i32 from,
    i32 to,
) : i32
{
    to - from
}

fn main()
{
    assert(span(
        3,
        10,
    ) == 7);
}
""", title="Trailing commas", expect="ok", section="s15", slug="trailing-commas")

b += h3("What a parameter type promises")
b += table(["Parameter type", "The caller writes", "The callee may", "After the call"], [
    ["plain `T` (numbers, plain structs)", "`f(x)`", "use its own copy", "the caller's `x` is unchanged"],
    ["resource `T` (`Vec<i32>`, `handle<T>`, …)", "`f(v)`", "own it: mutate, move on, or let it be destroyed at its scope end", "the caller's `v` is stale"],
    ["`ref<T, shared>`", "`f(&x)`", "read through it", "the borrow is released; `x` is unchanged"],
    ["`ref<T, exclusive>`", "`f(&mut x)`", "read and write through it, but not destroy or move `x`", "the borrow is released; `x` may have changed"],
])

b += h3("Function values")
b += p("""A function type is written `fn(T1, T2) : R` (or `fn(T1)` for a `void` result). A
parameter of that type accepts a function with that signature, or a closure with the same
parameters and result. Function values cannot be compared.""")
b += p("""A closure's type is `fn(parameters) : result`, the result being what its body gives. Where
a `fn` type is expected, as when a closure is declared `fn(u32) : u32 f = …` or passed to such a
parameter, the body is checked against that result, and its literals take that type. A closure
declared with `auto` takes its body's own type: `[](u32 x) { 1 }` gives an `i32`, as `auto y = 1`
does. A closure can be stored like any value: in a variable, a field, a `Vec<fn(…) : …>` or a
`Box`, and called from there. A closure without `move` stored in a container declared outside the
block of a variable it captures (`Vec::push(&mut fs, [i]() : usize { i * 10 })` in a loop over `i`)
is refused, `diag.destroy-while-aliased`: the container would keep a borrow of `i` past its block;
write `move [i]`. So is such a closure given a name first (`auto c = [i]() …; Vec::push(&mut fs,
c);`), or assigned to an element or a field of the container (`fs[0] = [i]() …`).""")
b += p("""A function value owns the closure it holds and destroys it when it ends. Copying the value
(`g = f`, passing it by value) copies the closure with its captures, so each copy keeps its own
state. The one exception is a closure that owns a resource, such as a `move` closure that captured a
`String`: copying it would duplicate the resource, so it <em>moves</em> instead, and the value it
came from is left empty. Calling an empty function value is `diag.stale-binding`; the function type
does not say what its closure owns, so this is found when the program runs. Calling through a
reference, a field or an element (`(*f)(x)`, `(t.run)()`, `(fs[i])()`) calls the value where it is
and moves nothing.""")

b += h3("Closures")
b += p("""Functions do not nest: a `fn` declared inside another function is a syntax error, unless it
is a function of a type declared in the same block (`fn T::name`, §16). A function needed only
inside another is written there as a closure, which can also use the variables around it.""")
b += p("""A closure is written `[captures](params) { body }`, in the style of a C++ lambda. The
bracket must list <em>exactly</em> the outer variables the body uses, no more and no fewer; it is
documentation that the compiler checks (`diag.capture-list-mismatch`). How each variable is captured
is decided by the body, not the list: a variable the body only reads is captured by shared
reference; one the body writes, borrows exclusively, or moves is captured by exclusive reference.
Prefix `move` to capture by value instead, moving resources into the closure. The result type is
taken from the body, or from the `fn(…) : R` the closure is passed as; write it after the
parameters, as for a function, when neither says enough: `[](i64 a) : i64 { 0 }`.""")
b += code(CHECK_STD + """
fn main()
{
    auto zero = [](i64 a) : i64 { 0 };        // without `: i64` the 0 would be an i32
    auto small = [](u8 a) : bool { a < 10 };
    assert(zero(5000000000) == 0 && small(3));
}
""", title="A closure's result type, written", expect="ok", section="s15", slug="closure-result-type")
b += code(CHECK_STD + """
fn apply(fn(i32) : i32 f, i32 x) : i32
{
    f(x)
}

fn main()
{
    i32 k = 10;
    auto add_k = [k](i32 x)           // k is read only: captured as ref<i32, shared>
    {
        x + k
    };
    assert(add_k(5) == 15);
    assert(apply(add_k, 4) == 14);     // a closure where a fn(i32) : i32 is expected

    Vec<i32> v = Vec::new();
    Vec::push(&mut v, 7);
    auto reader = move [v]()          // v moves into the closure; the closure owns it now
    {
        v[0]
    };
    assert(reader() == 7);
    assert(reader() == 7);            // calling twice is fine: nothing is consumed
}                                     // reader is destroyed here, and its Vec with it
""", title="Capturing", expect="ok", section="s15", slug="closures")
b += code("""
fn main()
{
    i32 x = 1;
    i32 unused = 2;
    auto f = [x, unused]()            // ✗ diag.capture-list-mismatch: unused is not used by the body
    {
        x
    };
    f();
}
""", title="The capture list must match", expect="diag.capture-list-mismatch", section="s15", slug="capture-mismatch")
b += p("""A closure that captures by reference holds those borrows for as long as the closure
object lives, so the captured variables are subject to the usual aliasing rules until it goes out
of scope: a closure that writes `total` blocks every other use of `total` while it exists. Put such
closures in a block, or use `move`. Calling a closure borrows it shared for the call: its writes go
through the captures, which are checked as any reference is, so a closure that writes a capture
cannot be called through a shared reference to it. A shared reference is read-only all the way down,
and that reaches a closure too: one that writes a variable it captured by reference may be called
only where its owner is held exclusively. Called through a `ref<Holder, shared>` to the struct that
holds it, such a closure stops the run with `diag.borrow-exceeds-source` (a `fn` type does not show
what the closure captured, so this is found when the call is made); pass the holder as
`ref<Holder, exclusive>`.""")
b += p("""A `move` closure that changes a value it captured changes the closure itself, so a call
borrows it exclusively. Such a counter is called from its own binding; called while a shared
reference to it lives, the call is `diag.aliasing-conflict` (reported before the program runs
when that reference is certainly still in use), and called through a shared reference it is
`diag.borrow-exceeds-source`.""")
b += code(CHECK_STD + """
fn main()
{
    i32 n = 0;
    auto next = move [n]() : i32      // n is the closure's own copy
    {
        n = n + 1;
        n
    };
    assert(next() == 1);
    assert(next() == 2);              // the copy keeps its value between calls
    assert(n == 0);                   // the original was copied, not borrowed
}
""", title="A counter: a move closure that changes its capture", expect="ok", section="s15", slug="move-counter")
b += code("""
fn main()
{
    i32 total = 0;
    {
        auto add = [total](i32 x)     // the body writes total: captured as ref<i32, exclusive>
        {
            total += x;
        };
        add(5);
        add(7);
    }                                 // add ends here and releases its borrow of total
    i32 seen = total;                 // ✓ 12: no borrow remains
}
""", title="An exclusive capture, bounded by a block")

b += h3("Generic functions")
b += p("""`fn name<T>(...)` declares type parameters; see §12 for what a body may do with `T` and
how `T` is inferred at each call.""")

b += h3("`main`")
b += p("""A program is a set of declarations with exactly one `main` at the top level, taking no
parameters: `fn main()`, or `fn main() : u8`. Execution is the evaluation of `main()`; the program's
observable behaviour is its termination outcome (success or a named fault) plus the sequence of
`extern` calls it makes.""")
b += p("""A `main` that returns a `u8` sets the program's <strong>exit status</strong>; `fn main()`
exits with 0. Returning from `main` runs every destructor still pending and waits for every
thread, as leaving any block does, so the status is reported only after all of that. A fault
still ends the program with its diagnostic instead. The arguments the program was started with
come from `arg_count()` and `arg(i)` (§21); argument 0 is the first one after the program, not the
program's name.""")
b += code("""
import std;

fn main() : u8
{
    if (arg_count() != 1)
    {
        printf("usage: greet NAME\\n");
        return 2;                     // exit status 2
    }
    match (arg(0))
    {
        Ok(name) :
        {
            printf("hello, %v\\n", &name);
            0
        },
        Err(_)   :
        {
            printf("the name is not UTF-8\\n");
            1
        },
    }
}
""", title="An exit status and an argument: `cobc --run greet.cb Ada`", expect="ok", output="hello, Ada\n",
     section="s15", slug="main-exit-status", args=["Ada"])
b += p("""Run with no argument, the same program prints its usage line and exits with status 2.
A `main` with parameters, or returning anything other than `u8`, is rejected with
`diag.no-main`.""")

b += rules([
    "Choose the parameter kind that says the least: a shared reference if the function only reads, an exclusive reference if it modifies, by value only if it needs to keep the thing.",
    "Return values rather than out-parameters; a struct or an enum is cheap to return.",
    "List every captured variable in the closure brackets and let the compiler tell you if you got it wrong.",
    "Use `move` closures for anything that outlives the current block or runs on another thread.",
])
S15 = Section("s15", "§15", "Functions and closures", "15-function-semantics.md",
              "Signatures that state the whole contract, associated functions, function values, and closures with checked capture lists.", b)

# ================================================================ §16

b = ""
b += p("""CobaltC has four aggregate kinds: structs (named fields), bitstructs (named runs of bits
packed into one unsigned integer), arrays (a fixed number of elements) and enums (one of several
variants, each with an optional payload). They compose freely, and all but bitstructs generically. `match` is how you take an enum apart, and it must handle every variant.""")

b += h3("Structs")
b += code(CHECK_STD + """
struct Point
{
    i32 x;
    i32 y;
}

struct Segment
{
    Point from;                       // structs nest by value
    Point to;
}

fn main()
{
    auto a = Point { .x = 1, .y = 2 };           // every field, once, in any order
    Point b = Point { .y = 2, .x = 1 };
    assert(a == b);                                // plain structs compare field by field
    auto s = Segment { .from = a, .to = Point { .x = 4, .y = 6 } };
    s.to.y = 7;                                   // nested fields are places
    assert(s.to.y == 7);
    Point c = a;                                  // plain structs copy
    c.x = 100;
    assert(a.x == 1);
}
""", title="Struct declaration, literal, access", expect="ok", section="s16", slug="structs")
b += p("""Field initialisers use C99's designated form `.name = value`. Fields are private to the
module that declares the struct unless marked `export` (§17). A struct with no fields is allowed.
Mark a struct `resource` if it manages something beyond its fields (§07).""")

b += h3("`bitstruct`: named bits of one integer")
b += p("""A `bitstruct` is a struct whose fields are runs of bits of one unsigned integer, its backing
type: `bitstruct Instr : u32 { op : 6; rd : 5; rs : 5; imm : 16; }`. The fields are laid out from
the low bit up in declaration order and must fill the backing type exactly (name the unused bits,
`pad : 3;`). Each field has the smallest unsigned type that holds its width — `u8` up to 8 bits,
`u16` up to 16, and so on — and is read and written like any field, `i.op`, `i.imm = 500`. A write
that does not fit its field faults with `diag.narrowing-overflow`, or is rejected outright when the
value is a literal; nothing is ever truncated. `Instr::bits(i)` is the whole integer and
`Instr::from_bits(w)` the fields of one, both total. A bitstruct is a plain value: copied by a read,
`clone`, equal by its bits, a `HashMap` key, and its bytes in raw memory are the integer's. A field
has no address of its own, so it cannot be borrowed — borrow the whole value — and a bitstruct is
not taken apart by destructuring. Byte order is not its concern: `Vec::push_le` and `push_be` write
it out (D-0119), and an `unsafe extern fn` takes `Instr::bits(i)`.""")
b += code(CHECK_STD + """
bitstruct Double : u64
{
    mantissa : 52;                    // bits 0 .. 52
    exponent : 11;                    // bits 52 .. 63
    sign     : 1;                     // bit 63
}

bitstruct Instr : u32
{
    op  : 6;
    rd  : 5;
    rs  : 5;
    imm : 16;
}

fn main()
{
    Double d = Double::from_bits(reinterpret<u64>(-2.5));
    assert(d.sign == 1 && d.exponent == 1024);           // exponent: u16, sign: u8
    d.exponent = 1023;                                   // fits in 11 bits: checked
    assert(reinterpret<f64>(Double::bits(d)) == -1.25);

    Instr i = Instr { .op = 3, .rd = 1, .rs = 2, .imm = 500 };
    u32 word = Instr::bits(i);
    assert(word == 3 | 1 << 6 | 2 << 11 | 500 << 16);
    Instr j = Instr::from_bits(word);
    assert(j == i && sizeof<Instr>() == 4);
    j.imm = 65535;                                        // the largest 16-bit value
    assert(j.imm == 65535 && j.op == 3);
}
""", title="A bitstruct", expect="ok", section="s16", slug="bitstruct")
b += code("""
import std;

bitstruct Flags : u8 { carry : 1; zero : 1; pad : 6; }

fn main()
{
    Flags f = Flags { .carry = 2, .zero = 0, .pad = 0 };  // ✗ 2 does not fit 1 bit: diag.narrowing-overflow
}
""", title="A value too wide for its field", expect="diag.narrowing-overflow", section="s16", slug="bitstruct-overflow")

b += h3("Arrays")
b += p("""`array<T, N>` holds exactly `N` elements; `N` is a constant expression — a literal, a `const` name (`m::N` too), or `+ - * / % & | ^ << >> ~ ( )` over them, or `min_value`, `max_value`, `widen`, `narrow` of an integer type, or `sizeof` and `alignof` of any type the program lays out (`const usize S = sizeof<u32>();` then `array<u8, S>`; `array<u8, sizeof<Vec<u8>>()>`), computed before the program runs (D-0126), one value for the whole program (`[Array-Length-Constant]`). So a length cannot use `sizeof` of a type parameter (`[Array-Length-Type-Param]`: the array's type would change with each use of the function; a `Vec::filled(sizeof<T>(), 0)` or a type parameter over the whole array says it instead), nor the size of a type that holds the array (`[Array-Length-Self-Size]`: no length satisfies it); both are refused. Outside parentheses `>` ends it, so `Vec<array<u8, N * 2>>` reads as expected. The literal form is `[a, b,
c]`. Indexing takes a `usize` and is bounds-checked: a literal index out of range is rejected
statically, a computed one faults at run time with `diag.index-out-of-bounds`. Arrays of plain
elements are plain (copied on assignment); an array of resources is a resource.""")
b += code(CHECK_STD + """
fn sum(ref<array<i32, 4>, shared> a) : i32
{
    i32 t = 0;
    foreach (i in 0..4)
    {
        t += a[i];                    // indexing looks through the reference
    }
    t
}

fn main()
{
    array<i32, 4> a = [10, 20, 30, 40];
    a[2] = 33;
    assert(sum(&a) == 103);
    auto grid = [[1, 2], [3, 4]];     // array<array<i32, 2>, 2>
    assert(grid[1][0] == 3);
    array<u32, 256> counts = [0; 256];    // one value in every element
    counts[65] += 1;
    auto flags = [false; 8];          // array<bool, 8>
    array<str, 3> names = [
        "ann",
        "bo",
        "cy",                         // a trailing comma is allowed
    ];
    assert(counts[65] == 1 && !flags[7] && names[2] == "cy");
}
""", title="Fixed-size arrays", expect="ok", section="s16", slug="arrays")
b += p("""`[v; N]` makes an array of `N` copies of `v`, which is evaluated once. `N` is written as in
the type `array<T, N>`, a constant expression: a number, a constant (`const usize W = 24;` then
`array<u8, W>` and `[0; W]`, in this module or, qualified, a visible one of another,
`array<u8, screen::W>`), or arithmetic on them (`[0; W * 2]`). Because the value is copied, its type must be plain: a
`String` or other resource, a reference, or a function value cannot be repeated
(`diag.read-of-resource` or `diag.type-mismatch`); build such arrays element by element, or
use a `Vec`.""")
b += code("""
fn get(array<i32, 3> a, usize i) : i32
{
    a[i]                              // checked against 3 when the index arrives
}

fn main()
{
    array<i32, 3> a = [1, 2, 3];
    get(a, 3);                        // ✗ diag.index-out-of-bounds (dynamic)
}
""", title="Out of bounds", expect="diag.index-out-of-bounds", section="s16", slug="oob")
b += h4("Arrays of arrays")
b += p("""CobaltC has no separate multidimensional array type. An array's element can itself be an
array, so a grid, a cube, or anything with more dimensions is the one constructor used again:
`array<array<i64, 3>, 2>` is an array of 2 elements, each an `array<i64, 3>`. The same holds for the
literal forms, `[[1, 2, 3], [4, 5, 6]]` and `[[0; 3]; 2]`, and for `auto`, which infers the nesting
from the literal.""")
b += p("""Two directions are worth keeping straight:""")
b += ul([
    """<strong>The type reads from the inside out.</strong> In `array<array<array<i64, 3>, 2>, 4>`
    the innermost `array<i64, 3>` is a row of 3 numbers, the next `array<…, 2>` holds 2 such rows (a
    block), and the outermost `array<…, 4>` holds 4 blocks. The length written last is the outermost
    one.""",
    """<strong>Indexing and loops go from the outside in.</strong> `cube[i][j][k]` picks block `i`
    (below 4), then row `j` of it (below 2), then element `k` of that row (below 3). Nested loops
    follow the same order: the outer loop walks the blocks, the innermost the elements of one row,
    so the elements are visited in the order they lie in memory.""",
])
b += p("""Each index is checked against its own length. Because every level is an ordinary array,
`cube[1]` is a whole block and `cube[1][0]` a whole row, values you can copy, pass and loop over.
Writing those inner types out gets long; where the type is clear from the right-hand side, `auto`
reads better. To print every value, nest one `foreach` per level: `foreach (i, block in &cube)`
borrows each block, and the loop inside it over `block` borrows each row of that block, so nothing
is copied.""")
b += code(CHECK_STD + """
fn main()
{
    // Read the type from the inside out: rows of 3 i64s, 2 rows to a
    // block, 4 blocks.
    array<array<array<i64, 3>, 2>, 4> cube = [[[0; 3]; 2]; 4];
    // Index from the outside in: cube[block][row][column].
    foreach (i in 0..4)
    {
        foreach (j in 0..2)
        {
            foreach (k in 0..3)
            {
                cube[i][j][k] = narrow<i64>(100 * i + 10 * j + k);
            }
        }
    }
    printf("cube[3][1][2] = %v\\n", cube[3][1][2]);
    // Print every value: each loop borrows one level of the one outside it.
    foreach (i, block in &cube)
    {
        foreach (j, row in block)
        {
            printf("cube[%v][%v]:", i, j);
            foreach (x in row)
            {
                printf(" %v", x);
            }
            printf("\\n");
        }
    }
    // `auto` spares spelling the inner types; each is a copy (the elements are plain).
    auto block = cube[1];             // array<array<i64, 3>, 2>
    auto row = block[0];              // array<i64, 3>
    auto grid = [[1, 2, 3], [4, 5, 6]];    // array<array<i32, 3>, 2>
    printf("row %v %v %v, grid[1][2] = %v\\n", row[0], row[1], row[2], grid[1][2]);
}
""", title="A three-dimensional array", expect="ok",
     output="cube[3][1][2] = 312\ncube[0][0]: 0 1 2\ncube[0][1]: 10 11 12\ncube[1][0]: 100 101 102\ncube[1][1]: 110 111 112\ncube[2][0]: 200 201 202\ncube[2][1]: 210 211 212\ncube[3][0]: 300 301 302\ncube[3][1]: 310 311 312\nrow 100 101 102, grid[1][2] = 6\n", section="s16", slug="nested-arrays")
b += p("""For a growable sequence use `Vec<T>` (§21). A `Vec` is indexed the same way, `v[i]`: it
reads through `Vec::index_shared`, and writes (an assignment, `&mut v[i]`) through
`Vec::index_exclusive`, so every rule about borrowing the `Vec` applies.""")

b += h3("Slices")
b += p("""A slice is a borrowed run of consecutive elements of an array, a `Vec`, or another slice:
`&a[i..j]` is elements `i` up to (not including) `j`, and `&mut a[i..j]` the same for writing. Inside
the brackets, `$` stands for the length of what is being indexed, so `&a[0..$]` is all of it and
`&a[$ - 3 .. $]` the last three, and `v[$ - 1]` is a `Vec`'s last element. `$` is a `usize` like any
index, so `v[$ - 1]` of an empty `v` is an overflow fault, never a wrapped-around index.""")
b += p("""The type is `slice<T, shared>` or `slice<T, exclusive>`. One parameter of that type takes any
array, any `Vec`, or part of either, so a function need not be written once per container or per
array length. `slice_len(s)` is its length; `s[i]` is bounds-checked; `foreach` works over it. A
slice is a borrow like a reference: while it lives, the elements it views cannot be changed except
through it, its source cannot be pushed to or popped from, and a slice of a local cannot be returned.""")
b += code(CHECK_STD + """
// Sorts any run of i32 in place: an array, a Vec, or part of one.
fn sort(slice<i32, exclusive> s)
{
    for (usize i = 1; i < slice_len(s); i += 1)
    {
        usize j = i;
        while (j > 0 && s[j - 1] > s[j])
        {
            i32 t = s[j - 1];
            s[j - 1] = s[j];
            s[j] = t;
            j -= 1;
        }
    }
}

fn sum(slice<i32, shared> s) : i32
{
    i32 total = 0;
    foreach (x in s)
    {
        total += *x;
    }
    total
}

fn main()
{
    auto a = [5, 3, 9, 1, 7, 2];
    sort(&mut a[0..3]);                     // only the first three: [3, 5, 9, 1, 7, 2]
    assert(a[0] == 3 && a[3] == 1);
    assert(sum(&a[$ - 3 .. $]) == 10);       // the last three

    Vec<i32> v = Vec::new();
    foreach (x in [40, 10, 30, 20])
    {
        Vec::push(&mut v, x);
    }
    sort(&mut v);                     // the same function, on a Vec
    assert(v[0] == 10 && v[$ - 1] == 40);
    v[0] += 1;                              // indexing a Vec, written
    assert(sum(&v) == 101);
}
""", title="One function for arrays, Vecs and parts of them", expect="ok", section="s16", slug="slices")
b += code("""
import std;

fn main()
{
    Vec<i32> v = Vec::new();
    Vec::push(&mut v, 1);
    auto s = &v[0..1];
    Vec::push(&mut v, 2);             // ✗ diag.aliasing-conflict: s still borrows v
    i32 first = s[0];                 // (because s is used here)
}
""", title="A slice keeps its source borrowed", expect="diag.aliasing-conflict", section="s16", slug="slice-borrow")
b += p("""A slice borrows only its own elements. Two slices of one array or `Vec` conflict only if their
ranges share an element, so a buffer can be split into parts that are each written through their
own exclusive slice, at the same time: the halves of a divide-and-conquer algorithm, or one part per
thread. What reaches the whole source (`&mut v`, `Vec::push`) still conflicts with every live slice
of it. So does an exclusive slice handed on whole (to a function, into another variable, to
`foreach` or `slice_parts`, into a `move` closure or a closure that writes through it or a range of
it, or inside a struct a `move` closure takes) while a range taken from it is still used:
`head = &buf[0 .. 2]; fill(buf); head[0]` is refused. Reading it whole (`slice_len(buf)`) is not a
conflict. An exclusive reference kept in a struct or an array is the same: a closure that writes
through it conflicts with a reference taken through it (`p = &*k.r`) that is still used. A write to part of a `Vec`'s element (`rows[k][0] = 1`, an element of an array the
element is or holds) is a write to that element: it conflicts with a reference into the same
element, and when the indices are values the run decides.""")
b += code(CHECK_STD + """
fn sum_into(slice<u64, exclusive> s, u64 start) : u64
{
    u64 total = 0;
    foreach (i in 0..slice_len(s))
    {
        s[i] = start + widen<u64>(i);
        total += s[i];
    }
    total
}

fn main()
{
    Vec<u64> v = Vec::new();
    for (usize i = 0; i < 100; i += 1)
    {
        Vec::push(&mut v, 0);
    }
    usize mid = slice_len(&v) / 2;
    {
        slice<u64, exclusive> left = &mut v[0 .. mid];     // elements 0 .. 50
        slice<u64, exclusive> right = &mut v[mid .. $];    // elements 50 .. 100: disjoint
        auto a = spawn(sum_into, left, 0: u64);            // each half filled by its own thread
        auto b = spawn(sum_into, right, 1000: u64);
        assert(join(a) + join(b) == 1225 + 51225);
    }
    assert(v[49] == 49 && v[50] == 1000);
}
""", title="Splitting a Vec between two threads", expect="ok", section="s16", slug="slice-split")

b += h3("Vectors: `simd<τ, N>`")
b += p("""A `simd<τ, N>` is `N` numbers that one processor instruction works on together: four `f32`s in
a 16-byte register, thirty-two `u8`s in a 32-byte one. Arithmetic on two vectors applies to every
lane at once, so a loop that steps eight elements at a time does eight elements' work per step. The
type is portable: `cobc` compiles it to the target's vector instructions (SSE, AVX or NEON, chosen by
`-march`), or to pairs of narrower ones where the target has no register that wide, with the same
results either way.""")
b += table(["", "Allowed"], [
    ["Lanes", "an integer type (not `i128`/`u128`), `f32` or `f64`"],
    ["Shapes", "`N` a power of two from 2, and `N × size` 8, 16, 32 or 64 bytes: `simd<f32, 4>`, `simd<f32, 8>`, `simd<u8, 16>`, `simd<i64, 2>`, `simd<f64, 8>` …"],
    ["Making one", "an array literal or `[x; N]` where a `simd` is expected; `simd_load<V>(s, i)` from a slice"],
    ["Lanes", "`v[i]` read and assigned (checked); never borrowed"],
    ["Operators", "`+ - *` (and `/` for floats), `& | ^ ~` and shifts for integers, `==` `!=` on the whole; both operands one `simd` type"],
    ["Lane-wise", "`simd_lt` and kin give masks; `simd_select`, `simd_any`, `simd_all`; `simd_min`, `simd_max`"],
    ["Reductions", "`simd_sum`, `simd_reduce_min`, `simd_reduce_max`, from lane 0 to the last"],
])
b += p("""Integer lanes are checked as integers are everywhere: if any lane of `a + b` overflows, the
program faults. Where wrapping is the intent, as in hashing or a sum that cannot overflow,
`wrapping_add`, `wrapping_mul` and `saturating_add` take vectors too, and they are the fast path. Float
lanes follow IEEE 754 with no fused multiply-add, and `simd_sum` adds left to right, so a result is fixed
bit for bit by the specification; it can differ from a scalar loop's, which adds in another order.""")
b += code(CHECK_STD + """
// Eight lanes at a time, then the few left over one at a time.
fn dot(slice<f32, shared> a, slice<f32, shared> b) : f32
{
    simd<f32, 8> acc = [0.0; 8];
    usize i = 0;
    while (i + 8 <= slice_len(a))
    {
        acc = acc + simd_load<simd<f32, 8>>(a, i) * simd_load<simd<f32, 8>>(b, i);
        i += 8;
    }
    f32 s = simd_sum(acc);
    while (i < slice_len(a))
    {
        s += a[i] * b[i];
        i += 1;
    }
    s
}

fn main()
{
    Vec<f32> a = Vec::filled(19, 0.5: f32);
    Vec<f32> b = Vec::filled(19, 2.0: f32);
    printf("%v\\n", dot(&a, &b));
}
""", title="A dot product", expect="ok", output="19.0\n", section="s16", slug="simd-dot")
b += p("""A comparison of two vectors is a <em>mask</em>: lanes of the same width holding -1 where the
comparison holds and 0 where it does not. `simd_select(m, a, b)` takes each lane from `a` or `b` by the
mask, which replaces a branch inside the loop.""")
b += code(CHECK_STD + """
fn main()
{
    simd<i32, 8> v = [3, -1, 4, -1, -5, 9, -2, 6];
    simd<i32, 8> m = simd_lt(v, [0; 8]);          // -1 where v[i] < 0
    simd<i32, 8> abs = simd_select(m, -v, v);
    printf("%v %v\\n", simd_sum(abs), simd_any(simd_gt(v, [8; 8])));
    simd<u8, 16> bytes = [250; 16];
    simd<u8, 16> w = wrapping_add(bytes, [10; 16]);    // 4 in every lane
    simd<u8, 16> s = saturating_add(bytes, [10; 16]);  // 255 in every lane
    printf("%v %v\\n", w[0], s[15]);
}
""", title="Masks, selection and wrapping lanes", expect="ok", output="31 true\n4 255\n", section="s16", slug="simd-mask")
b += p("""How much a vector gains depends on the machine and the C compiler. On a processor with only
128-bit SSE registers an 8-lane `f32` vector is handled as two registers; with AVX2 (`cobc -march=native`
on such a machine) the 8 lanes fit one register. Data far larger than the cache is limited by memory
bandwidth whichever form you write.""")

b += h3("Types declared inside a function")
b += p("""A `struct`, `enum` or `bitstruct` used by one function can be declared inside it, as a
statement, and so can its functions, `fn T::name(…)` (a destructor too). It is an ordinary type whose <em>name</em> is
scoped like a local: usable from its declaration to the end of its block. Two functions can each
have their own `Entry`. A local type and its functions see module items and the local types and
constants around them, but not the function's variables or type parameters; a plain local function
is written as a closure (§15).""")
b += code(CHECK_STD + """
fn shortest(ref<Vec<String>, shared> words) : usize
{
    struct Entry                      // visible only in this function
    {
        usize len;
        usize at;
    }

    fn Entry::better(ref<Entry, shared> a, ref<Entry, shared> b) : bool
    {
        a.len < b.len || (a.len == b.len && a.at < b.at)
    }

    Entry best = Entry { .len = max_value<usize>(), .at = 0 };
    foreach (i, w in words)
    {
        Entry e = Entry { .len = StringView::len(w), .at = i };
        if (Entry::better(&e, &best))
        {
            best = e;
        }
    }
    best.at
}

fn main()
{
    Vec<String> w = Vec::new();
    Vec::push(&mut w, "banana");
    Vec::push(&mut w, "fig");
    Vec::push(&mut w, "pea");
    assert(shortest(&w) == 1);        // "fig": as short as "pea", and first
}
""", title="A local helper type", expect="ok", section="s16", slug="local-type")
b += p("""A `bitstruct` declared in a function is the same as one at module level: it gets its
`Name::bits` and `Name::from_bits`, and its fields read and write in the same way. A packed header
that one decoder reads can live inside that decoder.""")
b += code(CHECK_STD + """
fn payload_len(u16 raw) : u16
{
    bitstruct Header : u16            // bits 0..4, 4..14, 14..16
    {
        kind  : 4;
        len   : 10;
        flags : 2;
    }

    Header h = Header::from_bits(raw);
    h.len
}

fn main()
{
    assert(payload_len(0x0123) == 18);        // 0x0123 >> 4 is 0x12
    assert(payload_len(0xFFFF) == 1023);
}
""", title="A local bitstruct", expect="ok", section="s16", slug="local-bitstruct")

b += h3("Enums and `match`")
b += p("""An enum lists its variants; each may carry one payload type, or named fields (below).
Variant names are used bare (`Cold(3)`, `Fine`) or qualified (`Verdict::Fine`) when two visible
enums share a name. A variant with no payload behaves as if it carried `()`.""")
b += p("""`match (e) { … }` compares the discriminant and runs the arm for that variant. Each arm is
`Variant(binder) : expression,` for a payload, `Variant : expression,` for none, or
`_ : expression,` as a catch-all; a comma follows each arm, and the one after the last may be left out
(`match (k) { A : 1, B : 2 }` on one line). There is at least one arm, and the
arms must cover every variant or include `_`. Arms are expressions, so a `match` produces a value; use a block as the arm body
for statements. Arms are tried in order and the first that fits is taken. An arm never runs on into the
next, so it needs no `break`; a `break` in an arm leaves the enclosing loop, and `--check` warns
(`diag.match-arm-break`) when an arm for a literal value does its work and then ends with `break;`, as a case of a C `switch` does.""")
b += code(CHECK_STD + """
enum Shape
{
    Circle(i32),                      // radius
    Square(i32),                      // side
    Dot
}

fn area(Shape s) : i32
{
    match (s)
    {
        Circle(r) : 3 * r * r,        // the payload is bound to r for this arm
        Square(w) : w * w,
        Dot       : 0,
    }
}

fn is_round(Shape s) : bool
{
    match (s)
    {
        Circle(_) : true,             // _ as a binder ignores the payload
        _         : false,            // a wildcard arm covers the rest
    }
}

fn main()
{
    assert(area(Circle(2)) == 12);
    assert(area(Shape::Dot) == 0);
    assert(is_round(Square(1)) == false);
    array<Shape, 2> shapes = [Circle(1), Square(3)];
    assert(area(shapes[1]) == 9);
}
""", title="Enums", expect="ok", section="s16", slug="enums")
b += code("""
enum Sign
{
    Pos,
    Neg,
    Zero
}

fn describe(Sign s) : i32
{
    match (s)
    {
        Pos : 1,
        Neg : -1,                     // ✗ diag.non-exhaustive-match: Zero is not covered
    }
}

fn main()
{
    describe(Zero);
}
""", title="A missing arm", expect="diag.non-exhaustive-match", section="s16", slug="non-exhaustive")
b += h4("Nested patterns")
b += p("""Inside the parentheses, a pattern can say what the payload itself must be, as deep as
needed: `Ok(Some(line))` matches an `Ok` whose payload is a `Some`, and binds the `Some`'s
payload. A name there is a binder, unless it is a variant's name (`Some(None)`), and `_` ignores
that level. Since a variant has one payload (one struct, for a variant with fields), an arm binds one name, the innermost payload it
reaches, unless that payload is a struct taken apart by a struct pattern (below). Every value must reach some arm (the error names one that does not, such as
`Ok(None)`), and every arm must be reachable: an arm whose values all go to earlier arms is
rejected, since it could never run.""")
b += code(CHECK_STD + """
fn classify(Result<Option<i32>, ParseError> r) : i32
{
    match (r)
    {
        Ok(Some(n))      : n,         // two levels tested, the inner payload bound
        Ok(None)         : 0,
        Err(Invalid(at)) : -100 - narrow<i32>(at),
        Err(_)           : -1,
    }
}

fn main()
{
    assert(classify(Ok(Some(7))) == 7);
    assert(classify(Ok(None)) == 0);
    assert(classify(Err(Invalid(3))) == -103);
    assert(classify(Err(Empty)) == -1);
}
""", title="Nested patterns", expect="ok", section="s16", slug="nested-patterns")
b += code(CHECK_STD + """
fn main()
{
    Option<Option<i32>> o = Some(None);
    i32 v = match (o)
    {
        Some(Some(x)) : x,
        Some(None)    : 1,
        Some(_)       : 2,            // ✗ diag.unreachable-arm: every Some went to the arms above
        None          : 0,
    };
}
""", title="An arm that can never run", expect="diag.unreachable-arm", section="s16", slug="unreachable-arm")
b += h4("Struct patterns")
b += p("""Where a binder could stand, a struct pattern can take the payload apart at once:
`Some(Question { name, end })` binds `name` and `end`, as `Question { name, end } = q;` would after
binding `q`. The rules are destructuring's (§11): every field is named once, or `..` stands for the
rest; `end : e` binds a field to another name; and the fields are taken by value, so a `String`
field moved out consumes the value matched, as any binder of a resource payload does. A struct
pattern always fits, so it counts as a binder for exhaustiveness. It works in `match` arms and in
`if` and `while` patterns. Through a reference (`match (&o)`) each name is a reference to its
field, shared or exclusive as the reference is, as every binder through a reference is (D-0324);
nothing is moved out.""")
b += code(CHECK_STD + """
struct Question
{
    String name;
    u32 end;
}

fn ask(u32 k) : Option<Question>
{
    if (k == 0)
    {
        return None;
    }
    Some(Question { .name = "who", .end = k })
}

fn main()
{
    if (Some(Question { name, end }) = ask(4))
    {
        assert(name == "who" && end == 4);
    }
    u32 n = match (ask(7))
    {
        Some(Question { end : e, .. }) : e,       // renamed; `name` left and ended
        None                           : 0,
    };
    assert(n == 7);
}
""", title="Struct patterns", expect="ok", section="s16", slug="struct-patterns")
b += h4("Variants with fields")
b += p("""A variant that carries several values names them, as a struct names its fields (D-0324):
`Bin { u8 op; Box<Expr> a; Box<Expr> b; }`. It is made by naming them, `Expr::Bin { .op = b'+', .a =
…, .b = … }`, and matched by naming them, `Expr::Bin { op, a, b }`, with `..` and renaming as in a
struct pattern, always with the enum's name, so that it does not read as a struct of its own. Its
payload is one struct the implementation adds beside the enum, which messages call `Expr::Bin`; a
binder for the whole payload (`Expr::Bin(x)`) is refused, since its type could not be written.""")
b += code(CHECK_STD + """
enum Account
{
    Open { String owner; i64 balance; },
    Closed,
}

fn deposit(ref<Account, exclusive> a, i64 amount)
{
    match (a)
    {
        Account::Open { balance, .. } : { *balance += amount; },   // a reference to the field
        Account::Closed               : {},
    }
}

fn main()
{
    Account a = Account::Open { .owner = "kim", .balance = 10 };
    deposit(&mut a, 5);
    if (Account::Open { owner, balance } = a)
    {
        assert(owner == "kim" && balance == 15);
    }
}
""", title="Variants with fields", expect="ok", section="s16", slug="variant-fields")
b += h4("Literal patterns")
b += p("""A pattern can also be a literal: an integer (`3`, `-1`, `0x10`), a byte (`b'x'`), `true` or
`false`. It can stand alone, when the value being matched is an integer or a `bool`, or at the end
of a nested pattern: `Ok(0)`, `Some(b'\\n')`. This is CobaltC's multi-way branch in place of `switch`,
and it is checked: a literal must be of the type it is compared with, a repeated case is an arm that
can never run, and an integer `match` needs a `_` arm, since literals never list every value
(`true` and `false` do cover a `bool`). Text is matched the same way: a `match` on a `str`, a
`String` or a `StringView` takes text literals (`"get" : …`), compared byte for byte where the text
is, so a `String` you match on is still yours afterwards; `Some("quit")` works inside a payload too,
and `if ("quit" = cmd)` as a condition. Floats are not patterns. With that, patterns are `_`, a
literal, a variant, and a variant with a pattern for its payload; there is nothing else to learn.""")
b += code(CHECK_STD + """
fn step(u8 op, i64 acc) : i64
{
    match (op)
    {
        0x01 : acc + 1,               // a byte from an instruction stream
        0x02 : acc * 2,
        0x10 : 0,
        _    : acc,                   // any other opcode: no effect
    }
}

fn is_end(Result<usize, FileError> r) : bool
{
    match (r)
    {
        Ok(0)  : true,                // a read of 0 bytes: the end of the file
        Ok(_)  : false,
        Err(_) : true,
    }
}

fn main()
{
    array<u8, 5> program = [0x01, 0x02, 0x02, 0x7f, 0x01];
    i64 acc = 0;
    foreach (op in program)
    {
        acc = step(op, acc);
    }
    assert(acc == 5);
    assert(is_end(Ok(0)) && !is_end(Ok(16)));
}
""", title="Literal patterns", expect="ok", section="s16", slug="literal-patterns")
b += code(CHECK_STD + """
fn opcode(StringView word) : i32
{
    match (word)
    {
        "load"  : 1,
        "store" : 2,
        "jump"  : 3,
        _       : -1,                 // any other word: not an instruction
    }
}

fn is_quit(ref<String, shared> line) : bool
{
    match (*line)                     // a String is read where it is, not moved
    {
        "quit" : true,
        "exit" : true,
        _      : false,
    }
}

fn main()
{
    assert(opcode("jump") == 3 && opcode("halt") == -1);
    String cmd = "exit";
    assert(is_quit(&cmd) && StringView::len(&cmd) == 4);
    Option<String> first = Some("load");
    i32 k = match (first) { Some("load") : 1, Some(_) : 2, None : 0, };
    assert(k == 1);
}
""", title="Text patterns", expect="ok", section="s16", slug="text-patterns")
b += h4("Ranges and several values")
b += p("""An arm names one pattern: there are no range patterns (`10..15 : …`) and no lists of
alternatives (`1, 4, 6 : …` or `1 | 4 | 6 : …`); each is a syntax error. Two forms cover these cases.
To test a range, match on the test itself: the condition is a `bool`, and `true` and `false` cover
it, so no `_` arm is needed. Write the bounds as a range would mean them, the upper one left out
(`v < 15` for `10..15`).""")
b += code(CHECK_STD + """
fn check(i32 v)
{
    match (v >= 10 && v < 15)         // 10 to 14, as 10..15 would mean
    {
        true  : printf("%v\\n", v),
        false : printf("%v is not in the correct range\\n", v),
    }
}

fn main()
{
    check(12);
    check(15);
    check(9);
}
""", title="A range test", expect="ok", output="12\n15 is not in the correct range\n9 is not in the correct range\n",
     section="s16", slug="range-test")
b += p("""For several values that share an action, give each value its own arm, and put an action
longer than a line in a function the arms call: the `match` still checks every literal's type and
reports a repeated one. When the values are the whole question, match on the test instead, as for a
range. For a longer list, keep the values in an array and ask `contains`, or in a `HashSet` when the
list is built at run time. Text works the same way: one arm per word.""")
b += code(CHECK_STD + """
fn weekend(ref<array<str, 7>, shared> names, u32 day)
{
    printf("%v is a weekend day\\n", names[widen<usize>(day)]);
}

fn describe(u32 day)
{
    array<str, 7> names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    match (day)
    {
        0 : weekend(&names, day),     // one arm per value; the shared action in a function
        6 : weekend(&names, day),
        _ : printf("%v is a weekday\\n", names[widen<usize>(day)]),
    }
}

fn is_square(u32 v) : bool
{
    match (v == 1 || v == 4 || v == 9)   // several values as one test: true and false cover it
    {
        true  : true,
        false : false,
    }
}

fn main()
{
    describe(0);
    describe(3);
    assert(is_square(4) && !is_square(5));
    array<u32, 6> small = [2, 3, 5, 7, 11, 13];                             // a longer list
    Vec<u32> primes = Vec::from_slice(&small);
    assert(Vec::contains(&primes, 7) && !Vec::contains(&primes, 9));       // a number is its own probe
    str cmd = "exit";
    bool quit = match (cmd)
    {
        "quit" : true,
        "exit" : true,
        _      : false,
    };
    assert(quit);
}
""", title="Several values in one decision", expect="ok", output="Sun is a weekend day\nWed is a weekday\n",
     section="s16", slug="several-values")
b += code(CHECK_STD + """
fn main()
{
    u8 op = 2;
    i32 cycles = match (op)
    {
        1 : 3,
        2 : 5,
        1 : 4,                        // ✗ diag.unreachable-arm: 1 is taken by the first arm
        _ : 1,
    };
}
""", title="A repeated case", expect="diag.unreachable-arm", section="s16", slug="repeated-case")
b += h4("Binders and named constants")
b += p("""A name on its own is a pattern too. If it names a constant of integer or `bool` type, it is
that constant's value, a literal by name (`PUSH : …`); if it names a variant, it is that variant;
otherwise it is a new binding for the whole value, which matches anything, like `_`, and is
usually the last arm (`other : …`). A binding of a resource moves it, as a payload binding does.
Mistaking a constant for a binding cannot go unnoticed: a `match` on an integer then lacks `_`.""")
b += code(CHECK_STD + """
const u8 PUSH = 0x01;
const u8 POP = 0x02;

fn describe(u8 op) : i32
{
    match (op)
    {
        PUSH  : 1,
        POP   : 2,
        other : 100 + widen<i32>(other),      // every other opcode, bound to `other`
    }
}

fn main()
{
    assert(describe(1) == 1);
    assert(describe(2) == 2);
    assert(describe(9) == 109);
}
""", title="Constants and a binder in a match", expect="ok", section="s16", slug="binder-const")
b += h4("Matching through a reference")
b += p("""`match (e)` binds each payload by value: a plain one is copied, and a resource one (a
`String`, a `Vec`, a `Box`) is moved out, which consumes the enum. To look at an enum without
taking it apart, match a reference to it: `match (&e)` binds each payload as a shared reference,
`match (&mut e)` as an exclusive one, through which the payload can be changed. A scrutinee that
already is a reference, such as a function's `ref<Expr, shared>` parameter, binds in its own mode.
The enum is not consumed, and the usual borrow rules apply to what is bound: nothing can replace
the enum while a payload reference is still in use. This is how a tree built from `Box`es (§21)
is walked. A payload that is a `Box` is bound through it by `*x`: `Neg(*x)` binds `x` to the
expression inside the box, a reference in the scrutinee's mode, as `Box::get(b)` (or `Box::get_mut`)
of the box's binder `b` gives it; matched by value, `x` is the value itself, the box consumed as
`Box::into_inner(b)` consumes it (D-0301). `*x` stands only inside a variant's parentheses, and
only where the payload is a `Box`.""")
b += code(CHECK_STD + """
enum Expr
{
    Num(i64),
    Neg(Box<Expr>),
}

fn eval(ref<Expr, shared> e) : i64
{
    match (e)                         // e is a reference: n and x are references too
    {
        Num(n)  : *n,
        Neg(*x) : -eval(x),           // x : ref<Expr, shared>, through the Box
    }
}

fn main()
{
    Expr e = Neg(Box::new(Neg(Box::new(Num(7)))));
    assert(eval(&e) == 7);

    Option<String> name = Some("ada");
    match (&mut name)                 // change the payload in place
    {
        Some(s) : String::push_ascii(s, b'!'),
        None    : {},
    }
    usize len = match (&name)         // look without consuming
    {
        Some(s) : StringView::len(s),
        None    : 0,
    };
    assert(len == 4);
    String kept = Option::unwrap_or(name, String::new());   // name still owns its String
    assert(StringView::len(&kept) == 4);
}
""", title="Looking inside without taking apart", expect="ok", section="s16", slug="match-by-ref")
b += p("""A nested pattern looks through a reference payload in the same way. `HashMap::get` gives
an `Option<ref<V, shared>>`; when `V` is an enum, `Some(Num(v))` matches its variant through the
reference and binds `v` as a reference of that mode, so a lookup is taken apart in one `match`. A
literal compares through a reference too: `Some(0)` against an `Option<ref<u32, shared>>`. The
binder borrows what the reference borrows, so the map cannot change while `v` is in use.""")
b += code(CHECK_STD + """
enum Cell
{
    Num(i64),
    Text(String),
    Empty,
}

fn width(Option<ref<Cell, shared>> c) : i64
{
    match (c)
    {
        Some(Num(v))  : *v,                                  // v : ref<i64, shared>
        Some(Text(t)) : narrow<i64>(widen<u64>(StringView::len(t))),
        Some(Empty)   : 0,
        None          : -1,
    }
}

fn main()
{
    HashMap<u32, Cell> sheet = HashMap::new();
    HashMap::insert(&mut sheet, 1, Num(12));
    HashMap::insert(&mut sheet, 2, Text("total"));
    assert(width(HashMap::get(&sheet, 1)) == 12 && width(HashMap::get(&sheet, 2)) == 5);
    assert(width(HashMap::get(&sheet, 9)) == -1);
    match (HashMap::get_mut(&mut sheet, 1))
    {
        Some(Num(v)) : { *v += 1; },                         // v : ref<i64, exclusive>
        _            : {},
    }
    assert(width(HashMap::get(&sheet, 1)) == 13);
}
""", title="A pattern through a lookup's reference", expect="ok", section="s16", slug="match-through-ref")

b += h4("An arm that takes the payload consumes the enum")
b += p("""If the enum carries a resource payload, an arm that binds that payload by value
<em>moves</em> it into the binder and consumes the enum: if that arm ran, the scrutinee is stale
afterwards. This is what makes `match (Vec::pop(&mut v)) { Some(x) : …, None : … }` hand you the
popped element. An arm that takes nothing out — `_`, a payload-less variant, or `Some(_)` — leaves
the scrutinee alone, so `match (o) { None : …, _ : use(o) }` is fine. To look inside and keep the
enum whatever the arm, match on a reference to it (above).""")
b += code(CHECK_STD + """
enum Slot
{
    Full(Vec<i32>),
    Empty
}

fn main()
{
    Vec<i32> payload = Vec::new();
    Vec::push(&mut payload, 4);
    auto s = Slot::Full(payload);     // payload moves into the enum
    usize n = match (s)               // the Full arm consumes s
    {
        Full(v) : Vec::len(&v),       // v owns the Vec for the arm, and destroys it at the arm's end
        Empty   : 0,
    };
    assert(n == 1);

    Option<String> o = Some("kept");
    match (o)
    {
        None : {},
        _    :                        // takes nothing out: o is still here
        {
            String t = Option::unwrap_or(o, String::new());
            assert(StringView::len(&t) == 4);
        },
    }
}
""", title="A resource payload moves out", expect="ok", section="s16", slug="resource-payload")

b += h4("Numeric codes")
b += p("""An enum without payloads can carry a number per variant, for a file format, a protocol or
a C interface: `enum Op : u8 { Add = 1, Sub, Mul = 10 }`. The type after the colon is the code
type, any integer type. A variant without `= n` takes the previous code plus one (the first, 0).
Two variants may not share a code. The enum then has two associated functions:
`Op::code(e)` gives a variant's code, and `Op::from_code(n)` gives `Some(variant)` for a code
in use and `None` for any other.""")
b += code(CHECK_STD + """
enum Op : u8
{
    Add = 1,
    Sub,                              // 2
    Mul = 10,
}

fn main()
{
    assert(Op::code(Sub) == 2 && Op::code(Mul) == 10);
    match (Op::from_code(10))
    {
        Some(Mul) : {},
        _         : { assert(false); },
    }
    assert(Op::from_code(3) == None);
}
""", title="Enum codes", expect="ok", section="s16", slug="enum-codes")

b += h3("Generic aggregates")
b += p("""`struct Box<T> { T value; }` and `enum Maybe<T> { Just(T), Nothing }` declare families of
types. `std`'s `Option<T>` and `Result<T, E>` are ordinary enums of exactly this kind (§21).
Type arguments may be left off a literal when the declared type of the variable, parameter or field
fixes them (§12).""")

b += h3("Layout")
b += p("""A struct is laid out as C lays out the same members in the same order (D-0250): each
field at the first offset its alignment allows after the previous one, and the end padded to the
largest alignment. So C code given a `rawptr<S>` finds every field where its own `offsetof` says
(§20). Arrays are contiguous with no padding; an enum is a discriminant of documented width followed
by the largest payload, aligned, with one exception (D-0298): an enum of two variants, one with no
payload and one holding a `Box`, is the `Box` alone, and the other variant is the null pointer. So
`Option<Box<T>>` is one pointer, as a nullable `T *` is in C, and a linked node costs what it costs
in C. `sizeof<T>()` and `alignof<T>()` report the result (examples in §06, "Sizes and limits of
types").""")
b += p("""`align(N)` after a struct's name raises its alignment to `N`, a power of two up to 4096
(D-0251), and pads its size to a multiple of it, so every element of an array or `Vec` of it starts
on an `N` boundary. It is C's `alignas` on a type. The usual reason is to give data that threads
change a cache line of its own: two counters on one 64-byte line make the cores take the line from
each other on every write, though they never touch the same counter. `align` raises and never
lowers; a field gets an alignment by being of an aligned struct type.""")
b += code(CHECK_STD + """
struct Rec
{
    u8 a;                           // offset 0
    u64 b;                          // offset 8: the first multiple of 8 after 1
    u16 c;                          // offset 16; the size rounds 18 up to 24
}

struct Slot align(64)               // one cache line each
{
    Atomic<u64> count;
}

fn main()
{
    static_assert(sizeof<Rec>() == 24 && alignof<Rec>() == 8);
    static_assert(sizeof<Slot>() == 64 && sizeof<array<Slot, 4>>() == 256);
    array<Slot, 2> per_thread = [Slot { .count = Atomic::new(0: u64) }, Slot { .count = Atomic::new(0: u64) }];
    _ = Atomic::fetch_add(&per_thread[1].count, 1);
    assert(Atomic::load(&per_thread[1].count) == 1);
}
""", title="C's layout, and a struct on its own cache line", expect="ok", section="s16", slug="layout-align")

b += rules([
    "Reach for an enum whenever a value is one of several cases; `match` forces you to handle each one.",
    "Use `_` sparingly: a wildcard arm silently absorbs variants you add later.",
    "Give match arms a block body when they need statements, and remember the comma after each arm.",
    "Build aggregates whole with a literal, then mutate fields as places.",
])
S16 = Section("s16", "§16", "Structs, arrays, enums and match", "16-aggregates.md",
              "The four aggregate kinds, how they nest, and exhaustive matching over enums with payloads.", b)

SECTIONS = [S12, S13, S14, S15, S16]
