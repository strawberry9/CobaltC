# Hello, CobaltC

This chapter gets the tools onto your machine, runs a first program, and
shows what the tools say when a program is wrong. By the end you will know
the whole cycle: write, run, read the message, fix.

## Getting the tools

CobaltC's tools are built from the repository with a C compiler alone, GCC
or Clang, which the compiler then uses for every program:

```
git clone https://github.com/strawberry9/CobaltC
cd CobaltC
gcc impl/bootstrap/boot.c -o boot
./boot
```

This takes a while, and puts `cobc`, the compiler, and
`cobfmt`, the formatter, in `impl/target/release/`. Put that directory on your path, or call them by
their full path. The repository's `README.md` has the details, including how
to build on Windows and how to compile for it.

## The first program

Save this as `hello.cb`:

```
import std;

fn main()
{
    printf("hello, world\n");
}
```

Compile it and run it at once:

```
$ cobc --run hello.cb
hello, world
```

`--run` compiles the program to a temporary directory, runs it and deletes
what it built. To keep the executable, compile it and run that:

```
$ cobc -o hello hello.cb
$ ./hello
hello, world
```

Words after the file name go to the program as its arguments:
`cobc --run prog.cb a b` runs `prog.cb` with `a` and `b`. Options for `cobc`
itself go before the file name.

A program can also be a script: a first line `#!/usr/bin/env -S cobc --run`
is read as a comment, so after `chmod +x prog.cb` the file runs as
`./prog.cb a b`. Only the first line may start with `#!`.

Three lines of this program deserve a word each.

`import std;` brings the standard library into scope. `printf` lives there,
as do `Vec`, `String` and almost everything else a program uses. The language
itself is small, and a program that does not import `std` cannot even print.
You will write this line at the top of every program.

`fn main()` declares the function the program starts in. A function is
declared with `fn`, its name, its parameters in parentheses, and its body in
braces. This one takes no parameters and returns nothing.

`printf("hello, world\n");` writes text to standard output. The function is
C's, and its format string works the same way, with one improvement that you
will meet shortly. The `\n` ends the line; there is no separate function that
adds a newline for you.

## Values in the output

Here is a program with some values in it:

```
import std;

fn main()
{
    str name = "Ada";
    i32 year = 1815;
    i32 age = 2026 - year;
    printf("%v was born in %v, %v years ago.\n", name, year, age);
}
```

```
Ada was born in 1815, 211 years ago.
```

Declarations put the type first, as C does: `i32 year` declares `year` as a
32-bit signed integer, and `str name` declares `name` as text. There are no
implicit conversions between types (chapter 10 has the two coercions, for text
and sequences), so types are worth getting right from the start; chapter 4
lists them.

`%v` in a format string prints a value in the way CobaltC writes that kind
of value: a number, text, a truth value, or an enum's variant name (`Some`,
`NotFound`; its payload is printed with `match`, chapter 5). A struct or a
`Vec` is printed a field or an element at a time. You will use `%v` more than
any of C's specifiers. The format string is checked
when the program is compiled: a `%d` given text, or a `%v` with no value to
print, is an error before the program runs, so a `printf` can never crash or
print garbage.

## When a program is wrong

Most of what you learn about CobaltC, you will learn from its messages, so it
is worth reading one carefully now. This program has a spelling mistake:

```
import std;

fn main()
{
    i32 year = 1815;
    printf("%v\n", yaer);             // ✗ a name that was never declared
}
```

`cobc` refuses it with this message:

```
error[diag.unbound-name]: nothing named `yaer` is declared here; did you mean `year`?
 --> mistake.cb:6:20
  |
6 |     printf("%v\n", yaer);             // ✗ a name that was never declared
  |                    ^^^^
```

The first line says what is wrong, and here which name was probably meant.
The word `error` means the program was rejected before anything ran. In the brackets is the diagnostic's name,
`diag.unbound-name`. Every diagnostic has a name like this, the same in every
version of the tools, and the specification keeps a registry that describes
each one. The arrow line gives the file, the line and the column, in the form
editors turn into a link; the source line follows with carets under the
offending token; and the `repair` line is the registry's standard advice.

Not everything can be caught before a program runs. Here is a program whose
mistake depends on a value:

```
import std;

fn twice(i32 x) : i32
{
    x + x
}

fn main()
{
    printf("%v\n", twice(21));
    printf("%v\n", twice(2000000000));    // ✗ 4000000000 does not fit an i32
}
```

```
42
fault[diag.arith-overflow]: 2000000000 + 2000000000 is outside `i32` (-2147483648 to 2147483647)
 --> overflow.cb:5:7
  |
5 |     x + x
  |       ^
  = repair: widen, or use `wrapping_`/`saturating_`/`checked_`
```

The first call works and prints 42. The second asks for a sum that does not
fit in a 32-bit integer. In C the result would wrap around to a negative
number and the program would carry on. In CobaltC the program stops at that
line with a *fault*. The word `fault` instead of `error` tells you the
program was accepted and ran until a check failed while it was running. The
rest of the message has the same shape as before.

These two kinds of message, an error before the run and a fault during it,
are the only two ways a CobaltC program can be wrong at the language level.
The book will often say that a mistake is caught "statically", meaning before
the run, or "dynamically", meaning during it. The rule is always the same;
only the moment it is checked differs, and that moment is fixed by the
language, not by how clever the tool is.

Two options help when you are puzzled. `cobc --explain --check mistake.cb`
prints the registry's whole entry for the diagnostic, with the rule of the
language that rejected the program and examples of it; `cobc --explain --run
prog.cb` does the same for a fault during the run. A warning, which does not stop
the program, is shown as an error is, with the line it is about and a caret under
the place, and `--explain` adds its entry too. And `cobc --check prog.cb`
runs the checks that happen before a run and nothing else: it builds nothing
and runs nothing, so you can check a program that would otherwise read input
or write files.

## Keeping it tidy

`cobfmt hello.cb` rewrites a file in the style this book uses: four-space
indentation, the braces of a function, a block of statements spread over
lines and a `match` on lines of their own, spaces where they belong. It
keeps a short form you wrote on one line as it is, such as `struct Point {
i32 x; i32 y; }`, `if (x > 0) { … } else { … }` or a one-line `foreach`
body; with `--width N` it breaks a longer line at its argument lists and
its `match` arms. It changes layout and nothing else, and it refuses to
write a file whose tokens would change. The language itself ignores whitespace between tokens,
so any layout is correct; a formatter just saves arguments.

## What you have

You can now write a program, run it, and read what the tools say
about it. The next chapter writes a program that does some real work.
