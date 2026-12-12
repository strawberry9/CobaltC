# CobaltC Diagnostic Registry

Status: normative artifact
Version: 1.81.0
Conforms to: `spec/02-schema.md` (Kind: Diagnostic, `diag.<name>`)
Governed by: `CobaltC_Master_Instructions.md` §19

## Purpose

Every `diag.*` id any rule produces, with the fields §19 requires.
Every entry has **Status:** ACCEPTED. Conventions: **Phase** is
*static* (a `disposition: rejected` rule, or a `checked` rule whose
guard `rule.control.flow-analysis` refuted), *dynamic* (a `checked`
rule's runtime guard), or *both*. **Summary** is the diagnostic's
message when its occurrence gives none of its own. **Location** is,
unless stated, the expression the triggering rule's premises were
evaluated against; it is a file, a line and a column, the column being
that of the location's first token, counted in characters from 1 (a
location that is a declaration or a statement is its first token).
**Related** cites `ex.*` (`spec/examples.md`). When a program has
several static errors, the one reported first is the first in the source (the
lowest line; among one line's errors, any), whatever order a checker
visits the program in (`CHG-0130`). D-0321: the others follow it, in source
order, a blank line between, then a line `N errors` (`N errors; the first 10
are shown` past ten): the checks run in phases (the text's syntax, then names,
then each declaration, then the bodies' types and the static pass, then the
static assertions), a later phase only when the earlier found nothing, and a
phase reports at most one error for each item (a function or a declaration),
its earliest; a syntax error ends its item, and the text is read again from
the next one, unless its brackets do not balance. D-0323: within the phase of
the bodies, a body reports the earliest error of each of its own block's
statements (and its tail) that stands on its own: a statement that mentions a
local a failed statement declared without a written type, or left unknown
(not valid and initialised before it, known from a literal, or holding a
reference), is not checked, and after a failed `return`, `break`, `continue`,
`exit` or `fault` the rest of the block is not; a local a failed statement
declares with a written type has that type. The blocks of a statement in
statement position (an `if`, a loop, a `match`, a block) are checked the same
way, except that a failed statement ends its block, as a `return` would, and
the statement that holds the block is then a failed statement itself. When a statement was not checked,
the report ends with the line `note: statements that depend on a failed
statement were not checked`. A conformance case requires the first diagnostic
only.

**How a diagnostic is shown** (D-0228). Both implementations print every
diagnostic in the same form, byte for byte. By default it is short: a first
line `error[diag.x]: message` for a static diagnostic or `fault[diag.x]:
message` for a dynamic one, where the message is the occurrence's own or
the entry's **Summary**; then `--> file:line:column`; then the source line,
read from the file when the diagnostic is shown, with carets under the
location's token; then `= repair:` and the entry's **Repair**. A file
that cannot be read is shown as its location alone. With `--explain`
(both tools), or with `COBALTC_EXPLAIN` set to anything but empty or `0`
(this is how a compiled program is asked), the entry's Rule, Invariant,
Required, Observed and Provenance follow, then its Related examples and
this registry. A conformance case requires the id and the phase
(`spec/conformance.md`), which a runner reads from the first line's
opening `error[diag.ID]` or `fault[diag.ID]` (`impl/conformance/run.py`);
the location is as this registry gives it; the rest of the form's
wording is not normative.
A dynamic diagnostic is located by its line (the two implementations check
some operations of one statement at different sub-expressions); its caret is
under the line's first token, or, where the fault names its operation and the
line has that operation once, under it: the operator of `diag.arith-overflow`,
the indexed name of `diag.index-out-of-bounds` (report 252).

## Syntax

- `diag.syntax-error` — Summary: the text is not a CobaltC program here. Phase: static. Rule: the grammar, `spec/22` (lexical §1, syntactic §2–§3, and each rule that makes a form a syntax error, such as `[Slice-Not-Borrowed]`). Invariant: none. Required: the text is a CobaltC program by the grammar. Observed: at the location, the first token (or character) where the grammar allows none of what the message says was expected; nothing of the program runs. Provenance: the source text. Repair: correct the text there; the message names what was expected and what was found. Location: that token.

## Names and scoping

- `diag.slice-of-whole` — Summary: a warning of `--check`: `&x[0..$]` (or `&mut x[0..$]`) at a position whose declared type is a slice or a `StringView`, where `[Coerce-Slice]` or `[Coerce-Text]` makes the plain borrow, the view, the slice or the reference the same thing. Phase: static (a warning; the program is accepted). Rule: `rule.type.coerce-slice`, `rule.type.coerce-text` (`spec/12`, D-0312 §3.2). Invariant: none. Required: nothing; `[lo..hi]` is for a part. Observed: a slice from `0` to `$` of a `Vec`, an array or a `String` place, of a view, a slice or a `str` value, or of what a reference refers to, where the position declares a slice or a `StringView`. Provenance: the slice. Repair: write `&x` (`&mut x`); a view, a slice, a `str` or a reference as it is. Location: the slice, with its column.
- `diag.text-copy-literal` — Summary: a warning of `--check`: `String::copy("…")` where a `String` is declared. Phase: static (a warning; the program is accepted). Rule: `rule.type.coerce-text` `[Coerce-Text]` (`spec/12`, D-0312 §4). Invariant: none. Required: nothing; the literal is already the `String` there. Observed: `String::copy` of a literal at a position whose expected type is `String`. Provenance: the call. Repair: write the literal. Location: the literal.
- `diag.text-copy-whole` — Summary: a warning of `--check`: `String::copy(&s)` of a whole `String`. Phase: static (a warning; the program is accepted). Rule: `rule.type.coerce-text` `[Coerce-Text]` (`spec/12`, D-0312 §4). Invariant: none. Required: nothing; the copy is right. Observed: `String::copy(&s)` with `s` a `String` place. Provenance: the call. Repair: write `String::clone(&s)`, which says a whole `String` is copied. Location: the argument.
- `diag.no-effect` — Summary: a warning of `--check`: an expression statement whose value is its only effect (a comparison, a name, a field or a literal). Phase: static (a warning; the program is accepted). Rule: `rule.expr.seq` (`spec/13` §3, D-0336). Invariant: none. Required: nothing; the statement does nothing. Observed: `count == count + 1;`, `x < 3;`, `x;`, `p.f;`, `3;` as a statement (a call may have effects and arithmetic may fault, so neither is one). Provenance: the statement. Repair: assign with `=`, or discard a value on purpose with `_ = …;`. Location: the statement.
- `diag.handle-discarded` — Summary: a warning of `--check`: `_ = spawn(…);` (or `_ =` of any `handle<T>`), or a `spawn(…);` statement (report 350), whose handle ends at once and so joins its thread on that line. Phase: static (a warning; the program is accepted). Rule: `rule.conc.join` `[Handle-Destructor]` (`spec/19` §1, report 302). Invariant: none. Required: nothing; the statement runs the thread to its end before the next. Observed: `_ = spawn(work, x);`, which reads as "start it and go on" (Rust's `let _ = thread::spawn(…)` detaches). Provenance: the statement. Repair: keep the handle (`handle<T> h = spawn(…);`, or push it onto a `Vec` of handles) and `join` it where the work must be done. Location: the statement.
- `diag.comparison-constant` — Summary: a warning of `--check`: a comparison of an unsigned value with `0` that cannot be false (`i >= 0`, `0 <= i`) or cannot be true (`i < 0`, `0 > i`). Phase: static (a warning; the program is accepted). Rule: `rule.arith.cmp` (`spec/06`, D-0336). Invariant: none. Required: nothing; the comparison has one result. Observed: `>=`/`<` against `0` of an operand of an unsigned type, not one whose type is a type parameter's in a generic body's instantiation. Provenance: the comparison. Repair: count down with `while (i > 0) { i -= 1; … }`, or count up and index from the end; for `a - b >= 0`, compare `a >= b` (the subtraction faults when `b > a`). Location: the comparison.
- `diag.match-arm-break` — Summary: a warning of `--check`: `break;` as the last statement of a `match` arm's block inside a loop, which leaves the loop (C's `switch` habit). Phase: static (a warning; the program is accepted). Rule: `rule.control.while` (`spec/14`, D-0337). Invariant: none. Required: nothing; the `break` leaves the enclosing loop, as written. Observed: an arm `p : { s; …; break; }` (a statement before the `break;`) of a `match` inside a `while`, `for` or `foreach`, whose pattern `p` is a literal (a variant's arm, `None : { …; break; }`, never warns). Provenance: the `break`. Repair: delete the `break` (an arm never runs on into the next); to leave the loop, write `break` as the block's value without `;` (`{ …; break }`) or as the arm's value (`p : break,`). Location: the `break`.
- `diag.unbound-name` — Summary: this name is not declared. Phase: static. Rule: `rule.value-object.binding-lookup` `[Binding-Lookup-Unbound]`, `rule.module.resolve` `[Resolve-Unbound]`, `spec/21` §0 `fault`'s name (D-0083). Invariant: none. Required: the name resolves to a binding or item. Observed: it does not. Provenance: use site vs. every declaration in scope. Repair: declare it, fix the spelling, or add an `import` (`import std;` for the standard library, `CHG-0033`). Related: `ex.unbound-name`.
- `diag.ambiguous-name` — Summary: this name could mean more than one item. Phase: static. Rule: `rule.module.resolve` `[Resolve-Ambiguous]`. Required: exactly one candidate. Observed: several (two `import`s, two imported modules exporting the name, two enums of the same module with the variant, or, where no module of the program's own has it, two imported enums with it). Provenance: the candidate declarations. Repair: qualify the name.
- `diag.name-not-visible` — Summary: this item is private to its module. Phase: static. Rule: `rule.module.resolve` `[Resolve-Not-Visible]`; `rule.module.visibility` `[Field-Not-Visible]` (a field named by `e.f`, a struct literal, or a destructuring). Required: `visible(M', name, M)`. Observed: private. Provenance: the declaration's `export` marker vs. the use site's module. Repair: mark `export` or move the reference.
- `diag.no-main` — Summary: the program has no `main` it can start from. Phase: static. Rule: `rule.fn.program` `[Program-No-Main]`. Invariant: none. Required: exactly one non-generic, non-`extern` `main` at the root module, with no parameters, returning `void` or `u8`. Observed: none there (a `main` inside a module is the ordinary item `m::main`), or one with parameters, another return type, type parameters, or `extern`. Provenance: the root module's items. Repair: declare `fn main()` or `fn main() : u8` at the root (arguments come from `arg`, `spec/21` §2c), or run the file that has one — a file-backed module's body is not a program (`spec/17` §5). Location: the root `main`, if there is one; otherwise the program as a whole.
- `diag.const-not-constant` — Summary: a constant's value must be known before the program runs. Phase: static. Rule: `rule.module.const` `[Const-Not-Constant]`, `[Const-Cycle]`, `[Const-Local-Not-Constant]` (`spec/17` §1a). Invariant: none. Required: a `const`'s type is not a resource, its initializer is a constant expression (literals, operators, other constants, struct, array and variant literals of constant expressions and their fields and elements, a function's name, the pure intrinsics listed there), and no constant depends on itself; a local constant's initializer names no local variable and no type parameter of its function. Observed: one of these fails. Provenance: the `const` declaration. Repair: use only constants in the initializer (a local variable is not one, even when set from a literal: declare it `const` too), compute the value in a function instead, or break the cycle. Location: the `const`.
- `diag.format-invalid` — Summary: this format string is not valid. Phase: static. Rule: `rule.stdlib.format` `[Format-Invalid]` (`spec/21` §2f). Invariant: none. Required: the format of `printf`, `sprintf`, `eprintf` or `String::appendf` is a string literal whose every `%` begins a specifier `%[flags][width][.precision]conversion` with a conversion of `d i u x X o b f F e E g G s v` (or is `%%`), and flags the conversion takes. Observed: a format that is not a literal, a `%` at the end, an unknown conversion, a flag the conversion does not take (`%#d`, `%0s`, `%+x`, `%05v`), a precision on `%v`, or a width or precision above 4096. Provenance: the call. Repair: fix the specifier; write `%%` for a `%`. Location: the call.
- `diag.module-file-not-found` — Summary: the module's file cannot be read. Phase: static. Rule: `rule.module.file` `[Module-File-Missing]`. Invariant: none. Required: the declaration's path, resolved against the declaring file's directory, names a readable file. Observed: it names none. Provenance: the declaration's path and the directory it was resolved against. Repair: fix the path or create the file. Location: the `module` declaration.
- `diag.module-cycle` — Summary: these module files contain each other. Phase: static. Rule: `rule.module.file` `[Module-File-Cycle]`. Invariant: none. Required: no file's body contains, directly or through further file-backed declarations, itself. Observed: a cycle `F → … → F`. Provenance: each declaration on the cycle. Repair: break the cycle — move the shared items into a third file both name. Location: the declaration that closes the cycle.
- `diag.module-file-duplicate` — Summary: this file is already declared as a module. Phase: static. Rule: `rule.module.file` `[Module-File-Duplicate]`. Invariant: none. Required: each file is named by at most one declaration in the program. Observed: two. Provenance: both declarations. Repair: declare the module once and reach it by qualified path or `import`. Location: the second declaration.
- `diag.duplicate-local` — Summary: this name is already declared in this block. Phase: static. Rule: `rule.value-object.binding-form` `[Binding-Form-Redeclared]` (D-0131). Invariant: none. Required: each name is declared at most once in a declaration region — a block's statements with the parameters, loop names or pattern binder governing it. Observed: a second declaration (a local variable, a destructured binder, a local constant, a parameter, or a loop's or pattern's name). Provenance: both declarations (the message says how far above the first one is). Repair: assign to the existing variable (`x = …`, after a `drop` for a live resource), or choose another name, as when the type changes; a nested block may shadow. Location: the second declaration.
- `diag.duplicate-item` — Summary: this name is already declared in this module. Phase: static. Rule: `rule.module.resolve` `[Item-Duplicate]`. Invariant: none. Required: each qualified name — `M::name` for a `fn`, `extern fn`, `struct`, `enum` or `module`, `M::T::name` for an associated function, `M::E::V` for an enum variant — is added by at most one declaration; an `extern fn` with a body (an entry point, whose name is its C symbol) takes no name another entry point, the runtime (`cb_…`, `cobalt_…`), C or its library (a keyword, a standard header's macro, a C library or `libm` function, a name beginning with `_`) has (`spec/20` `[Extern-Entry]`). Observed: two, or an entry point named as one of those; also two fields of one struct with one name (bug 194-110, D-0336). Provenance: both declarations. Repair: rename one, or move it into a module. Location: the second declaration (for two fields, the struct).
- `diag.foreign-associated-fn` — Summary: an associated function must be declared beside its type. Phase: static. Rule: `rule.module.resolve` `[Assoc-Fn-Foreign-Type]`. Invariant: none. Required: `fn T::name` is declared in the module that declares the struct or enum `T`. Observed: `T` is declared elsewhere (for example `std`'s `Vec`) or not at all. Provenance: the declaration and `T`'s module. Repair: declare an ordinary function, or move the declaration into `T`'s module. Location: the declaration.
- `diag.deprecated-use` — Summary: this item is deprecated. Phase: static. Rule: `rule.module.retired` `[Use-Deprecated]` (`spec/17` §1, D-0303). Invariant: none. Required: the name used is live. Observed: its declaration is marked `[[deprecated("m")]]`, or its module's or its type's is. Provenance: the use, and the declaration that carries the attribute. Repair: write what the message says instead; meanwhile `--allow-deprecated` accepts the program and reports each use as a warning. Related: `ex.deprecated-use`.
- `diag.removed-use` — Summary: this item was removed. Phase: static. Rule: `rule.module.retired` `[Use-Removed]` (`spec/17` §1, D-0303). Invariant: none. Required: the name used is live or deprecated. Observed: it is a tombstone, `[[removed("m")]]`, or its module or its type is. Provenance: the use, and the tombstone. Repair: write what the message says instead; no flag accepts a removed name. Related: `ex.removed-use`.
- `diag.unittest-name` — Summary: this test's name cannot be used. Phase: static. Rule: `rule.module.unittest` `[Unittest-Name]` (`spec/17` §6, D-0230). Invariant: none. Required: a `unittest`'s name, when it has one, is not empty, holds no control character, and is not the name of another test of the same module. Observed: an empty name, a control character, or a second test of the module with that name. Provenance: the test and, for a repeated name, the first test with it. Repair: name each test of a module differently, say what it checks, or leave the name out. Location: the name.
- `diag.type-annotation-needed` — Summary: the compiler cannot take a generic call's or variant's type arguments from what is written. Phase: static (reported by `cobc` while it lowers the program). Rule: `rule.type.expected` (reports 409, 410, 411, D-0339). Invariant: none. Required: each type argument is fixed by an argument, the expected type or an explicit annotation. Observed: an `auto` binding, array or argument whose `Ok`, `Err`, `Some`, `None` or generic call leaves one open where `cobc` lowers it. Provenance: the expression. Repair: write the type where the value is declared (`Result<u8, str> r = …;`) or give the call or variant its types (`Ok<u8, str>(…)`). Location: the function and line.
- `diag.type-mismatch` — Summary: the types do not match. Phase: static. Rule: `rule.type.typing` (any `[T-*]` premise failing), `[T-Convert]`, `[T-Alt]`, `[Limits-Not-Number]`, `[Print-Not-Printable]`, `[Append-Not-Printable]`, `[Parse-Not-Numeric]`, `[Format-Arg-Mismatch]`, `[Key-Not-Hashable]`, `[Foreach-Not-Iterable]`, `[Foreach-Range-Ill-Typed]`, `[Let-Destructure-Fields]`, `[Array-Repeat-Not-Plain]`. Required: the operand types the rule names. Observed: a different type. Provenance: each operand's declaration or synthesis site. Repair: convert explicitly (`rule.arith.convert`) or fix the types.
- `diag.unbounded-type-parameter` — Summary: the type parameter's bound does not allow this. Phase: static. Rule: `rule.type.kind`, `rule.type.bound` `[Bound-Missing]`. Required: only the permitted uses of `T`, and the operators its bound provides. Observed: an operator its bound (if any) does not provide, field access, or call on `T`. Provenance: the generic declaration. Repair: give `T` the bound the operator needs (`<T: eq>` for `==`, `<T: ordered>` for `<`, `<T: number>` for `+`, D-0090), or pass the operation in as a `fn` parameter.
- `diag.cannot-infer-type-parameter` — Summary: a type argument cannot be inferred here. Phase: static. Rule: `rule.fn.generic-call` `[Generic-Call-Uninferable]`, `rule.arith.limits` `[Limits-Uninferable]`. Required: every type parameter determined by an argument or the expected type. Observed: one is not. Provenance: the argument list and enclosing annotation, both lacking it. Repair: `name<τ>(…)` or annotate the declaration. Related: `ex.generic-box`.
- `diag.instantiation-unbounded` — Summary: a generic function's instantiations do not end. Phase: static. Rule: `rule.fn.generic-call` `[Generic-Instantiation-Unbounded]`. Required: a finite set of instantiations, each type argument nested at most 64 deep and made of at most 4,096 type constructors, at most 100,000 in all; no generic type whose fields lead back to it at a larger type argument (`spec/16` `[Type-Recursion-Expanding]`). Observed: an instantiation at a type argument nested deeper or larger (a function calling itself at a larger type: `f<T>` calling `f<Box<T>>`, or `f<Two<T>>` doubling it), more instantiations, or a type such as `Nest<T>` holding a `Nest<Option<T>>`. Provenance: the generic function's declaration. Repair: pass the larger value as a type the function already has (a `Vec`, a `Box` of one fixed type), or split the function.
- `diag.type-too-deep` — Summary: a type nests too deep. Phase: static. Rule: `rule.type.depth` `[Type-Depth]` (`spec/12` §2a, D-0345). Invariant: none (a limit of the language). Required: every type the program writes, and the type of every expression, nests at most 64 type constructors (`i32` nests 1, `Box<Vec<i32>>` 3), a reference or a slice at its outside not counted. Observed: a type nested deeper (65 `Option<`s around an `i32`; `Some(` written 64 times around a value). Provenance: the type as written, or the expression whose type it is. Repair: give the inner part a name of its own: a struct or an enum that holds it nests 1 wherever it is written.
- `diag.break-outside-loop`, `diag.return-outside-fn` — Summary: `break` or `continue` outside a loop, or `return` outside a function, has nothing to leave here. Phase: static. Rule: `rule.control.while` / `rule.fn.return`. Required: lexically inside a `while` / function body. Repair: move the statement into the loop it is meant to leave; a `match` arm needs no `break`.
- `diag.capture-list-mismatch` — Summary: the capture list does not match the names the closure uses. Phase: static. Rule: `rule.fn.closure` `[Closure-Capture-List-Rejected]`. Invariant: none (a well-formedness check on the closure literal, not a safety invariant). Required: the written capture list, as a set, equals the closure body's free variables. Observed: a name missing from the list, an extra name not used in the body, or both. Provenance: the closure literal's `[...]` vs. a syntactic scan of its body. Repair: add the missing name(s) or remove the unused one(s); the list documents an already-derived fact, it cannot select a different capture set. Related: `ex.closure-capture`.

## Validity of access paths

- `diag.stale-binding` — Summary: this value is no longer valid. Phase: both. Rule: `[Binding-Lookup-Stale]`, `[Read-Stale]`, `[Write-Stale]`, `[Borrow-Stale]`, `[Field-Access-Stale]`, `[Destroy-Stale]`, `[Fn-Value-Empty-Call]`. Invariant: `inv.temporal-validity`. Required: `temporally-valid(a)`. Observed: false. Provenance: the invalidating event (object end at frame exit, last holder ended, statement end, transfer, relocation, buffer release, a `fn` value's closure moved out) vs. this use. Repair: use the current holder after a move, or give the binding a new value first (`x = e`, `spec/11` `[Assign-Reestablish]`); do not keep a reference past its referent's or its holder's scope; re-index after a `Vec` reallocation. Related: `ex.use-after-move`, `ex.double-destroy`.
- `diag.use-of-uninitialized` — Summary: this is used before it has a value. Phase: static (`rule.init.definite-assignment`, rejects on unknown); dynamic guard `[Read-Uninitialized]`, `[Write-Partial-Init]`. Invariant: `inv.initialization-validity`. Required: `init = valid` (a whole-object write on every path; no field write into an uninitialized aggregate). Observed: a path without a write, or a projection write before the whole. Provenance: the CFG path from block entry. Repair: initialize on every path; initialize aggregates whole. Related: `ex.definite-assignment`.
- `diag.reference-escapes-scope` — Summary: this reference would outlive what it refers to. Phase: static. Rule: `rule.temporal.ref-escape`, `rule.temporal.elision`. Invariant: `inv.temporal-validity`. Required: no use of the reference outside its referent's block. Observed: stored into an enclosing block's binding or returned. Provenance: `referent-block` vs. the escaping store. Repair: return an owned value, or restructure. Related: `ex.reference-escape`.
- `diag.reference-identity` — Summary: a warning of `--check`: `==` or `!=` between two references to a type parameter bound `eq` (or `ordered`), which compares where they refer, not the values. Phase: static (a warning; the program is accepted). Rule: `spec/09` (reference equality is identity; report 346). Invariant: none. Required: nothing; the comparison is identity. Observed: `x == v` with `x`, `v` of type `ref<T, _>`, `T: eq`. Provenance: the comparison. Repair: `*x == *v` for the values; `rawptr_of(x) == rawptr_of(v)` for the place. Location: the comparison.
- `diag.lifetime-elision-ambiguous` — Summary: it is not clear which parameter the returned reference comes from. Phase: static. Rule: `rule.temporal.elision` `[Call-Multi-Ref-Return-Rejected]`. Required: a function returning a reference has exactly one reference parameter, and one returning a value that holds references at most one, or a `from` clause. Observed: a reference result with zero or several reference parameters, or a result that holds references (`Option<ref<T, shared>>`, `Vec<StringView>`, a struct with a reference field) with several (D-0319), and no clause. Provenance: the signature. Repair: with several reference parameters, name the ones the result may come from with `from p` or `from p, q` (D-0312, D-0318), or take the others by value; with none, return an owned value. Related: `ex.lifetime-elision`.
- `diag.result-source-invalid` — Summary: this `from` clause names no source the result could come from. Phase: static. Rule: `rule.temporal.elision` `[Result-Source-Form]` (D-0312, D-0318). Required: each name in the clause is a parameter of reference type, named once, and the result's type may hold a reference. Observed: a name that is no parameter, a parameter of another type, a name given twice, or a result that holds no reference. Provenance: the signature. Repair: name the reference parameters the result is taken from, each once, or drop the clause.
- `diag.precondition-failed` — Summary: a requirement of the called function does not hold. Phase: both. Rule: `rule.fn.requires` `[Requires-Fail]` (`spec/15`, D-0317); statically, the requirement row of `spec/14` §6. Invariant: none. Required: each requirement of the callee's `requires` block holds for the call's arguments. Observed: one does not (its message, formatted, is shown after the location; with none, which requirement of which function). Provenance: the call. Repair: establish the condition before the call, or test it and take another path. Location: the call.
- `diag.requires-misplaced` — Summary: this function cannot have a `requires` block. Phase: static. Rule: `rule.fn.requires` `[Requires-Place]` (`spec/15`, D-0317). Required: a `requires` block stands on a function a program calls. Observed: on `main`, on a type's `drop`, or on a function C calls (`extern fn` with a body). Provenance: the signature. Repair: check the condition in the body with `assert`, or in the caller.
- `diag.result-source-kept` — Summary: this keeps a reference parameter the `from` clause does not name. Phase: static. Rule: `rule.temporal.elision` `[Result-Source-Probe-Only]` (D-0312, D-0318). Invariant: `inv.temporal-validity`. Required: every reference parameter the clause does not name is only probed: read for a value that holds no reference of it. Observed: an occurrence bound, stored, returned, captured, or passed where it could be kept. Provenance: the occurrence and the clause. Repair: read only what is needed from it (its length, a comparison, a search's position), or name it in the clause instead.

## Aliasing

- `diag.aliasing-conflict` — Summary: this access conflicts with a live reference. Phase: both. Rule: `[Borrow-Denied]`, `[Call-Callee-Held]`, `[Excl-Copy-Twice]`, `[Read-Conflict]`, `[Write-Conflict]`, `[Match-Conflict]`, `[Thread-Affine]` (D-0213: an exclusive path of another running thread), `[Thread-Lend]` (a second lend of a live lent path). Invariant: `inv.alias-validity`, `inv.concurrency-validity`. Required: `¬clash(a, m)`. Observed: `witness(a, m, Σ)` — a live non-ancestor path with overlapping target and incompatible mode. Provenance: the witness's formation event (which borrow, in which thread) vs. this access. Repair: end the conflicting reference (let its holder go out of scope) before this access, or use `shared` on both sides. Related: `ex.borrow-conflict`, `ex.projection-conflict`.
- `diag.borrow-exceeds-source` — Summary: this reference would allow more than its source does. Phase: static; dynamic for `[Read-Fn-Through-Shared]`. Rule: `[Borrow-Exceeds-Source]`, `[T-Read-Through-Shared]` (an exclusive reference read through a shared one, where an exclusive one is expected), `[Read-Exclusive-Through-Shared]`, `[Match-Exclusive-Through-Shared]`, `[Read-Fn-Through-Shared]` (D-0218). Invariant: `inv.alias-validity`. Required: an exclusive borrow's source is exclusive; nothing reached through a shared reference is used as a writer. Observed: source mode `shared`; a copy holding an exclusive reference; a closure with an exclusive capture. Provenance: the source reference's declared mode. Repair: take `ref<τ, exclusive>` where mutation is needed. Related: `ex.shared-is-read-only`.
- `diag.write-through-shared` — Summary: this writes through a shared reference. Phase: static. Rule: `[Write-Not-Exclusive]` (a place reached through a shared path, including through an exclusive reference it holds: `[Read-Ref-Through-Shared]`, D-0218). Invariant: `inv.alias-validity`. Required: `mode(a) = exclusive`. Observed: `shared`. Provenance: the path's mode at formation. Repair: take the reference as `ref<T, exclusive>` (and pass `&mut x`) where it is written through, or write to a value of your own. Related: `ex.shared-is-read-only`.
- `diag.destroy-while-aliased` — Summary: this is destroyed while a reference to it is live. Phase: both. Rule: `[Destroy-Not-Solitary]`, `[Drop-Reads]` and `[Drop-Reads-Self]` (static: a binding whose end reads refers to one that ends first). Invariant: `inv.alias-validity`, `inv.temporal-validity`. Required: `solitary(a)`. Observed: another live path (a reference, a guard). Provenance: that path's formation. Repair: let the reference's holder end first; release the guard. Related: `ex.destroy-while-borrowed`.
- `diag.move-while-aliased` — Summary: this is moved while a reference to it is live. Phase: both. Rule: `[Authority-Transfer-Aliased]`, `[Relocate-In-Aliased]`, `[Rawptr-Move-In]`/`-Out]` premises. Invariant: `inv.alias-validity`. Required: no other live path on the moved object. Observed: one exists. Provenance: its formation. Repair: end the reference before moving. Related: `ex.move-while-borrowed`.
- `diag.move-out-of-field` — Summary: a part of a live value cannot be moved out on its own. Phase: static. Rule: `[Store-Binding-Place-Transfer-Sub]`, `[Destroy-Projection]`, `[Match-Move-Through-Ref]`, `[Let-Destructure-Destructor]`. Invariant: `inv.resource-authority`. Required: a moved resource is a whole object. Observed: a field/element/payload of a live object, or a payload reached through a reference. Provenance: the projection. Repair: move the whole container, or take a reference to the field.
- `diag.borrow-of-non-place`, `diag.borrow-of-temporary` — Summary: only a place can be borrowed. Phase: static. Rule: `[Ref-Form-Not-Place]`, `[Ref-Form-Temporary]`; `[Simd-Lane]` (`spec/16` §3b, D-0254). Required: the operand of `&` is a place rooted in a binding, reference, or reclaim. Observed: a value or a temporary; a bit field; a lane of a `simd`, or a range of them. Repair: bind it first; read or assign the lane, or borrow the whole vector.

## Resource authority

- `diag.no-destroy-authority` — Summary: this code no longer owns the value it destroys. Phase: both. Rule: `[Destroy-No-Authority]`. Invariant: `inv.resource-authority`. Required: unconsumed authority in this thread. Observed: absent (moved to another thread) or consumed. Provenance: the consuming/transferring event. Repair: destroy in the owning thread, once. (A second `drop(x)` through the same binding reports `diag.stale-binding` first.) Related: `ex.double-destroy`.
- `diag.transfer-without-authority` — Summary: this code no longer owns the value it hands on. Phase: both. Rule: `[Authority-Transfer-Unauthorized]`. Invariant: `inv.resource-authority`, `inv.temporal-validity`. Required: a valid source holding authority. Observed: stale or unauthorized. Provenance: the earlier move/destroy. Repair: move from the current holder. Related: `ex.use-after-move`.
- `diag.overwrite-of-live-resource` — Summary: this overwrites a resource that has not been ended. Phase: both. Rule: `[Write-Resource-Overwrite-Rejected]`. Invariant: `inv.resource-authority`. Required: the target holds no live resource, or its type is quiet (D-0194: then the write destroys it). Observed: an outstanding obligation at the target. Provenance: the establishing/moving event that put it there. Repair: `overwrite(&mut place, v)` to put `v` there and destroy the old value (D-0080), `replace(&mut place, v)` to keep the old value, or `drop` the old value first. Related: `ex.no-silent-resource-overwrite`.
- `diag.text-join` — Summary: `+` does not join text. Phase: static. Rule: `rule.type.typing` (`+` is arithmetic; D-0073, D-0337). Invariant: none. Required: number operands for `+`. Observed: an operand that is text (a `String`, a `str`, a `StringView`). Provenance: the operator. Repair: append to a `String` with `String::append(&mut s, t)` (text, a `str` or a number) or `String::appendf(&mut s, "%s", t)`, or build one with `sprintf("%s%s", a, b)`. Location: the operator's expression.
- `diag.read-of-resource` — Summary: a resource cannot be copied by reading it. Phase: static. Rule: `[Read-Resource-Rejected]`. Invariant: `inv.resource-authority`. Required: `¬is-resource(type(a))` in value position. Observed: resource. Provenance: the type declaration. Repair: move it, or take a reference. Related: `ex.no-copy-of-resource`.
- `diag.destructor-on-plain-type` — Summary: only a resource can have a destructor. Phase: static. Rule: `spec/07` §1 (D-0075). Invariant: `inv.resource-authority`. Required: a type with a destructor is a resource in every instantiation. Observed: `T::drop` declared for a type that is not one, or for an enum, which has no destructor (D-0336). Provenance: the destructor's declaration. Repair: declare the type `resource struct T`; an enum has no destructor, so wrap it in a `resource struct`.
- `diag.bad-destructor-signature`, `diag.direct-destructor-call` — Summary: a destructor must be `T::drop(ref<T, exclusive> self)`, called only by `drop`. Phase: static. Rule: `spec/07` §1. Required: `T::drop(ref<T, exclusive> self)`, invoked only by `[Destroy]`. Repair: fix the signature; use `drop(x)`.

## Arithmetic

- `diag.arith-overflow` — Summary: arithmetic overflow. Phase: both. Rule: `[Arith-Checked-Overflow]`, `[Neg-Overflow]`. Invariant: `inv.arith.range-validity`. Required: `r ∈ represented-domain(τ)`. Observed: outside. At run time the message names the values and the caret stands under the operator (report 252; `/`, `%`, the shifts and unary `-` too, report 398), and a result the repair below cannot fix gets one that fits (report 375): an unsigned difference below 0 is told to test first or use `checked_sub` / `saturating_sub`; `Atomic::fetch_sub` / `Atomic::fetch_add` (named, the caret under the call) to use `Atomic::fetch_update` with `checked_sub` / `checked_add`; `BigUint::sub` to test `BigUint::less(&a, &b)` first (report 451). Provenance: the operand values at this expression. Repair: widen, or use `wrapping_`/`saturating_`/`checked_`. Related: `ex.checked-arithmetic`, `ex.negation`.
- `diag.div-by-zero` — Summary: division by zero. Phase: both. Rule: `[Div-By-Zero]`. Required: `v2 ≠ 0`. Repair: test first, or `checked_div`. Related: `ex.checked-arithmetic`.
- `diag.div-overflow` — Summary: division overflow: the minimum divided by -1. Phase: both. Rule: `[Div-Overflow]`. Required: `¬(v1 = min(τ) ∧ v2 = -1)`. Repair: `checked_div` or widen. Related: `ex.checked-arithmetic`.
- `diag.shift-amount-out-of-range` — Summary: shift amount out of range for the type. Phase: both. Rule: `[Shift-Amount-Invalid]`. Required: `0 ≤ n < bitwidth(τ)`. Repair: mask the amount.
- `diag.narrowing-overflow` — Summary: the value does not fit the narrower type. Phase: both. Rule: `[Narrow-Overflow]`, `[Float-To-Int-Invalid]`, `[Bitfield-Overflow]` (`spec/16` §2a, D-0118). Required: `v ∈ represented-domain(τ')`. Repair: `narrow_wrapping` or a wider target for an integer; for a float (`to_int`), test its range first.
- `diag.literal-out-of-range` — Summary: this literal does not fit its type. Phase: static. Rule: `[Literal-Out-Of-Range]`. Required: `val(L) ∈ represented-domain(τ)`; for a float literal, that it does not round beyond `τ`'s largest finite magnitude. Provenance: the literal vs. its determined type. Repair: fix the literal or annotation.

## Aggregates

- `diag.recursive-type` — Summary: this type contains itself. Phase: static. Rule: `rule.agg.layout` `[Type-Recursive]` (`spec/16` §1). Invariant: none. Required: no struct or enum contains itself by value. Observed: a chain of fields, payloads, array elements or `mutex` values leading back to the type, with no pointer on the way. Provenance: the type's declaration. Repair: put the recursive part behind a `Box<T>` (one owner), an `Rc<T>` (shared) or a `Vec<T>` (many). Location: the declaration.
- `diag.static-assert-failed` — Summary: static assertion failed. Phase: static. Rule: `rule.module.static-assert` `[Static-Assert-Failed]` (`spec/17` §1). Invariant: none. Required: the condition of `static_assert` is `true`. Observed: `false`, for the program as written or for one instantiation of a generic function (the message given, if any, is shown, formatted with its arguments' values). Provenance: the assertion and the constants and types it names. Repair: fix what the assertion guards, or the assertion. Location: the assertion.
- `diag.static-assert-not-constant` — Summary: a static assertion's condition must be known before the program runs. Phase: static. Rule: `rule.module.static-assert` `[Static-Assert-Not-Constant]` (`spec/17` §1b). Invariant: none. Required: the condition of `static_assert` is a `bool` constant expression — literals, constants (module or local), operators, `sizeof`, `alignof`, the limits and the conversions — so that it can be computed before the program runs. Observed: the condition (or an argument of its message) names a local variable or parameter, calls a function or reads a container, or the condition is not a `bool`. Provenance: the condition. Repair: for a condition that is only known when the program runs, use `assert` (`spec/18` §1a); to check a value before the program runs, name it with `const` (a local `const` works: `const u8 D = B + 1;`). Location: the assertion.
- `diag.not-char-boundary` — Summary: this bound falls inside a character. Phase: dynamic. Rule: `rule.stdlib.stringview` `[View-Boundary]` (`spec/21` §2h). Invariant: `inv.string.utf8-validity`. Required: both bounds of a `StringView` fall at the start of a character or at the end of the text. Observed: a bound inside a character's UTF-8 encoding. Provenance: the view's bounds. Repair: move the bound to a character's start (a byte that is not `0b10xxxxxx`), for example by searching with `StringView::find`. Location: the view.
- `diag.invalid-datetime` — Summary: this date and time do not exist. Phase: dynamic. Rule: `rule.stdlib.time` `[Invalid-DateTime]` (`spec/21` §2j, D-0140). Invariant: none. Required: the `DateTime` names a moment of the proleptic Gregorian calendar (a month 1 to 12, a day within its month, an hour below 24, a minute and a second below 60) at most `i64` seconds from 1970. Observed: a field out of range, or a year too far from 1970. Provenance: the `DateTime`, written as a struct literal or with its fields changed. Repair: make it with `DateTime::new`, which returns `None` for such fields, or with `DateTime::from_unix`/`from_iso`. Location: the call of `DateTime::to_unix` (or `weekday`).
- `diag.entropy-unavailable` — Summary: the operating system gave no secure random bytes. Phase: dynamic. Rule: `spec/21` §0 `[Os-Random]` (D-0142). Invariant: none. Required: the operating system gives bytes from its cryptographically secure source. Observed: it has none, or refused (on Linux, no `getrandom` and no readable `/dev/urandom`, as in a bare container). Provenance: the call. Repair: run where the system provides secure randomness; never substitute a clock or a fixed seed for keys. Location: the call of `os_random_bytes`, `os_random_u64` or `Rng::from_os`.
- `diag.hkdf-length` — Summary: HKDF cannot produce more than 8160 bytes. Phase: dynamic. Rule: `spec/21` §2m `[Hkdf]` (D-0152). Invariant: none. Required: `hkdf_expand`'s `len` is at most 8160, 255 blocks of 32 bytes (RFC 5869's bound). Observed: a larger `len`. Provenance: the call. Repair: derive at most 8160 bytes from one pseudorandom key; derive more keys with different `info`. Location: the call of `hkdf_expand` or `hkdf_sha256`.
- `diag.crypto-length` — Summary: a key, nonce or digest of the wrong length. Phase: dynamic. Rule: `spec/21` §2m `[Crypto-Length]` (D-0153, D-0154, D-0165, D-0167, D-0168, D-0169, D-0170). Invariant: none. Required: a ChaCha20 or AEAD key of 32 bytes and a nonce of 12, an AES key of 16, 24 or 32 bytes and an AES-GCM nonce of 12 (D-0165), an X25519, P-256 or Ed25519 private key of 32 bytes and a P-384 private key of 48, a Poly1305 key of 32 bytes, a ChaCha20 message that fits in the 2^32 blocks after its starting counter, a BLAKE2b digest of 1 to 64 bytes under a key of at most 64, an RSA digest of its hash's length and a modulus long enough for the signature encoding, and an RSA key size of 2048 to 8192 bits in a multiple of 64. Observed: another length. Provenance: the call. Repair: pass keys and nonces of the algorithm's sizes (a key from `hkdf_expand` with `len` 32, a nonce of 12 bytes, a digest from `hash` of the `HashKind` named). Location: the call into `std::crypto`.
- `diag.crypto-disallowed` — Summary: an algorithm `std` no longer applies protection with. Phase: dynamic. Rule: `spec/21` §2m `[Crypto-Disallowed]` (D-0348). Invariant: none. Required: a signature is made over a hash approved for new signatures: `rsa_sign_pkcs1v15` and `rsa_sign_pss` take `Sha2_256`, `Sha2_384` or `Sha2_512` (SHA-1 is disallowed for signature generation, NIST SP 800-131A; signatures over it are still verified). Observed: `Sha1`. Provenance: the call. Repair: sign over `Sha2_256` or a longer hash; to check an old signature, `rsa_verify_pkcs1v15` and `rsa_verify_pss` still take `Sha1`. Location: the call into `std::crypto`.
- `diag.kdf-parameters` — Summary: the key-derivation parameters are out of range. Phase: dynamic. Rule: `spec/21` §2m `[Kdf-Parameters]` (D-0170). Invariant: none. Required: `pbkdf2` runs at least one iteration; `argon2id` (and a PHC string `verify_password` reads, which is false instead) has at least one pass, 1 to 255 lanes, at least 8 KiB of memory per lane, a salt of at least 8 bytes and a result of at least 4 bytes (RFC 9106 §3.1). Observed: a parameter outside those bounds. Provenance: the call. Repair: pass the parameters the standard allows; `hash_password` chooses them itself. Location: the call of `pbkdf2` or `argon2id`.
- `diag.not-ascii` — Summary: this byte is not ASCII. Phase: dynamic. Rule: `rule.stdlib.text` `[Push-Ascii-Not-Ascii]` (`spec/21` §2d). Invariant: `inv.string.utf8-validity`. Required: the byte given to `String::push_ascii` is below 128. Observed: a byte of 128 or more, which is not UTF-8 on its own. Provenance: the call. Repair: build bytes in a `Vec<u8>` and check them with `String::from_utf8`. Location: the call.
- `diag.index-out-of-bounds` — Summary: index out of bounds. Phase: both. Rule: `[Index-Out-Of-Bounds]`, `[Slice-Out-Of-Bounds]` (`spec/16` §3a), `spec/21` §1 `fault`, `[Str-Byte-Out-Of-Bounds]` (`spec/21` §2a), `arg`'s `fault` (`spec/21` §2c). Invariant: `inv.spatial-validity`. Required: `0 ≤ n < N` / `i < len` / `i < str_len(s)` / `i < arg_count()`. Observed: violated. Provenance: the index value vs. the fixed `N`, current `len`, the `str`'s byte count, or the number of arguments (`arg(i)` names `i` and `arg_count()`, with the caret under the call and the repair to test `arg_count()` first, report 447). Repair: check the index first (`i < Vec::len(&v)`, `i < slice_len(s)`), or take the last element out with `Vec::pop(&mut v)`, an `Option`. Related: `ex.bounds-check`, `ex.str-literal`.
- `diag.non-exhaustive-match` — Summary: this `match` does not cover every value. Phase: static. Rule: `[Match-Non-Exhaustive]`. Required: the arms together match every value (every variant, at every level a pattern descends to, or `_`). Observed: a pattern no arm matches, given as the message. Provenance: the enum declarations vs. the arms. Repair: add an arm for the pattern named, or a `_` arm. Related: `ex.exhaustive-match`.
- `diag.unreachable-arm` — Summary: this arm can never be reached. Phase: static. Rule: `[Match-Unreachable]`. Required: each arm matches some value no earlier arm matches (arms are tried in order). Observed: an arm every value of which an earlier arm takes. Provenance: the arm vs. the earlier arms. Repair: remove the arm, or move it before the arm that takes its values.

## Failure, concurrency, trust

- `diag.propagate-outside-fallible-context` — Summary: `?` cannot be used in this function. Phase: static. Rule: `[Propagate-Err-Mismatch]`, `[Propagate-Option-Mismatch]` (D-0130). Required: the function returns `Result<_, E>` with matching `E` (for a `Result` operand), or an `Option` (for an `Option` operand). Provenance: the declared return type vs. the `?` site. Repair: change the return type, `Result::map_err`, `Option::ok_or(o, e)?` (an `Option` in a `Result`-returning function), or `match`.
- `diag.spawn-borrow-closure` — Summary: a spawned thread needs a `move` closure. Phase: static. Rule: `rule.conc.spawn`. Required: a `fn` value, a `move` closure, or a closure capturing nothing (`[]`). Repair: add `move`.
- `diag.not-thread-safe` — Summary: this would take a value confined to one thread to another. Phase: both. Rule: `rule.conc.spawn` `[Thread-Confined]` (`spec/19` §1); at run time `rule.stdlib.rc` (`Rc::clone`, `Rc::get`, `Rc::downgrade`, `Rc::drop`, `Weak::upgrade`, `Weak::clone`, `Weak::drop`). Invariant: `inv.concurrency-validity`. Required: no argument of `spawn`, no capture of the closure it runs (nor of a closure binding that closure is) and not the thread's result is or reaches a thread-confined type: `Rc`, `Weak`, or a type holding or referring to one; and, at run time, an `Rc` or `Weak` is used only in the thread that made its box, whatever type of closure or field carried it elsewhere. Observed: the first such argument, capture or result, and the confined type it holds; at run time, the message `an Rc made in another thread`. Provenance: the `spawn`; at run time, the call of the `Rc` or `Weak` operation. Repair: share the value across threads as `Arc<T>` (atomic counts), or as `ref<mutex<T>, shared>` lent to the thread. Location: the `spawn`; at run time, the operation.
- `diag.mutex-reentrant-lock` — Summary: this thread already holds the lock. Phase: dynamic. Rule: `[Lock-Reentrant]`. Invariant: `inv.concurrency-validity`. Required: the thread does not already hold the lock. Provenance: the live guard. Repair: release the guard first.
- `diag.trusted-outside-unsafe` — Summary: this needs an `unsafe` block. Phase: static. Rule: `[Unsafe-Rejected]`. Invariant: `inv.trust-transition`. Required: every trusted construct inside `unsafe { }`. Provenance: the construct vs. the nearest enclosing `unsafe`. Repair: wrap in `unsafe` after verifying the asserted property. Related: `ex.unsafe-required`.
- `diag.extern-variadic-without-ellipsis` — Summary: a C library function that takes a variable argument list is declared without `...`. Phase: static. Rule: `[Extern-Variadic-Without-Ellipsis]` (`spec/20`, report 228, D-0339). Invariant: none. Required: a declaration of one of the C library's variadic functions the implementation lists (the `printf` and `scanf` families, `open`, `fcntl`, `ioctl`, `syscall`, `execl`, `strfmon`, `error`, …) ends in `...` after its fixed parameters, as C declares it. Observed: a declaration that lists a call's arguments in place of `...` (the form D-0336 allowed). Provenance: the declaration. Repair: declare the fixed parameters and then `...` (`unsafe extern fn snprintf(rawptr<u8> buf, usize n, rawptr<u8> fmt, ...) : i32;`). Location: the declaration.
- `diag.extern-non-ffi-type` — Summary: this type cannot cross into C. Phase: static. Rule: `[Extern-Non-Ffi-Type]`, `[Extern-Call-Variadic-Arg]`. Required: `FfiType` parameters and result: integers, `f32`, `f64`, `bool`, `void` (a result), `rawptr<τ>`, and plain structs of those (`ffi-struct`, D-0252); the same types, `void` apart, for each argument after a variadic C function's fixed parameters (`...`, report 228). Observed: the first type that is none of these, named through the field path that reaches it. Repair: pass `rawptr`/scalars, or a struct without resources, enums or bitstructs.
- `diag.null-pointer` — Summary: C's `NULL` where an address was required. Phase: dynamic. Rule: `rule.stdlib.ffi` `[From-C-Null]` (`spec/21` §3f, D-0252). Invariant: none. Required: the `rawptr` given to `String::from_c`, `Vec::from_c_bytes`, `Vec::from_raw` (with elements to copy) or `copy_to_raw` (with a slice that is not empty) is not null; the message names the function. Observed: address 0. Provenance: the C function that returned it. Repair: test with `is_null` first; C functions return `NULL` for "none". Location: the call.
- `diag.assert-failed` — Summary: assertion failed. Phase: dynamic. Rule: `rule.fail.assert` `[Assert-Fail]` (`spec/18` §1a). Invariant: none. Required: the condition of `assert` is `true`. Observed: `false` (the message the program gave, if any, formatted, is shown after the location). D-0322: when the condition compares two values of an integer type, `f32`, `f64` or `bool`, outside a generic function, the message also shows both: `assertion failed: 7 == 8`, or the program's message followed by `(7 == 8)`; a condition `p && q` is tested term by term. Provenance: the call. Repair: the program's own condition names what was assumed; find why it did not hold. Location: the call.
- `diag.channel-zero-capacity` — Summary: a channel needs a capacity of at least 1. Phase: dynamic. Rule: `rule.conc.channel` `[Channel-Zero-Capacity]` (`spec/19` §3). Invariant: none. Required: the capacity given to `Channel::new` is at least 1. Observed: 0. Provenance: the call. Repair: give the number of values the channel may hold; 1 for a hand-over. Location: the call.
- `diag.barrier-zero-parties` — Summary: a barrier needs at least one party. Phase: dynamic. Rule: `rule.stdlib.waiting` `[Barrier-Zero-Parties]` (`spec/21` §3c‴). Invariant: none. Required: the number of parties given to `Barrier::new` is at least 1. Observed: 0. Provenance: the call. Repair: give the number of threads that meet at the barrier. Location: the call.
- `diag.channel-deadlock` — Summary: the only running thread waits on a channel nothing else can change. Phase: dynamic. Rule: `rule.conc.channel` `[Channel-Deadlock]` (`spec/19` §3). Invariant: none. Required: while `Channel::send` or `Channel::recv` waits, another thread exists that could change the channel. Observed: the program's only running thread waits on a full or empty channel that is not closed. Provenance: the call. Repair: send or receive from another thread, or `close` the channel before receiving the last value. Location: the call.
- `diag.thread-cancelled` — Summary: this thread was cancelled. Phase: dynamic. Rule: `rule.conc.cancel` `[Cancel]` (`spec/19` §1, D-0204). Invariant: none. Required: the thread was not asked to stop while it waits. Observed: `cancel` was called on its handle; it was waiting (a join, a lock, a channel, sleeping, a socket) or began to. Provenance: the `cancel` call. Repair: none is needed when the stop was meant: the thread's failure is contained, and its joiner or handle sees it; to let a thread finish, do not cancel it. Location: the wait.
- `diag.mutex-poisoned` — Summary: a thread failed while holding this lock. Phase: dynamic. Rule: `rule.conc.lock` `[Lock-Poisoned]` (`spec/19` §2, D-0204). Invariant: `inv.concurrency-validity`. Required: the mutex was not held by a thread whose fault was contained. Observed: such a thread held it when it failed, so its interior may be half-changed. Provenance: the failed thread's fault. Repair: find that fault (`try_join` gives it); keep a lock's block short, so that little can fail inside it. Location: the `lock`.
- `diag.deadlock` — Summary: these threads would wait for each other forever. Phase: dynamic. Rule: `rule.conc.guarantee` `[Deadlock]` (`spec/19` §4, D-0204). Invariant: none. Required: the wait can end. Observed: waiting would close a cycle of threads waiting to join or lock each other's, or every thread waits on another, a mutex, a channel or an atomic (`Atomic::wait`, D-0253), and none on the clock or outside the program. When one thread alone waits on something other than a join or a lock (a semaphore, an atomic, a channel) and every other thread has ended or waits for it, the message says so: "`main` waits here forever: no other thread can end this wait" (report 321). A thread that waits in `Channel::recv` or `Channel::send` is said to wait on a channel, and its repair names `Channel::close`, which ends the receivers' loops (report 386). Provenance: the waits. Repair: take locks in one order; send before waiting to receive; store and notify before waiting on an atomic another thread waits to see change; join a thread only after giving it what it waits for. Location: the wait.
- `diag.static-assigned` — Summary: a `static` is assigned or destroyed. Phase: static. Rule: `rule.module.static` `[Static-Not-Assigned]` (`spec/17` §1a′, report 442, D-0339). Invariant: none. Required: a `static` lives as long as the program and is changed only through what it holds (an `Atomic`, a `mutex`). Observed: `S = e;` or `drop(S)` of a `static` `S`. Provenance: the statement. Repair: change it through its interior (`Atomic::store(&S, x)`, `*lock(&S) = x`). Location: the assignment or the `drop`.
- `diag.result-discarded` — Summary: a `Result` is discarded. Phase: both. Rule: `spec/13` §3 `[Stmt-Result-Discarded]` (D-0099); a thread's `Result` lost with its handle, `spec/19` §1 `[Handle-Result-Lost]` (D-0340). Invariant: none. Required: a statement's value that is a `Result` is used — propagated with `?`, matched, bound, passed or returned; a `handle<Result<…>>` is joined before it ends. Observed: an expression statement (or a block-like statement) whose value is a `Result`, discarded; a `handle<Result<…>>` binding that may reach its scope's end unjoined; at run time, a handle that ended unjoined after its thread gave `Err`. Provenance: the statement or the binding; at run time, the handle's end. Repair: handle the error (`?`, `match`), or discard the value on purpose with `_ = e;`.
- `diag.thread-affine-moved` — Summary: a guard would be taken to another thread. Phase: static. Rule: `rule.conc.spawn` `[Thread-Confined]` (`spec/19` §1, D-0340). Invariant: `inv.concurrency-validity`. Required: no argument of `spawn`, no capture of the closure it runs and not the thread's result is or holds a `guard<T>`: a guard stays on the thread that locked it. Observed: the first such argument or capture, and the guard type. Provenance: the `spawn`. Repair: pass `&m` (the mutex) and call `lock(m)` in the thread. Location: the `spawn`.
- `diag.never-returns` — Summary: a function declared `: never` can return. Phase: static. Rule: `spec/12` `[T-Never-Fn]` (D-0340). Invariant: none. Required: every path of a `: never` function's body ends in a `never` call (`exit`, another `: never` function) or a loop without `break`; it holds no `return`. Observed: a `return`, or a path that reaches the body's end. Provenance: the `return`, or the body's last expression. Repair: end the path with `exit(…)` or another `: never` call. Location: the `return` or the function.
- `diag.stack-exhausted` — Summary: calls nested too deeply for the stack. Phase: dynamic. Rule: `spec/15` §3 `[Call-Stack-Exhausted]` (D-0077). Invariant: none (an implementation limit). Required: the implementation can give the call a frame. Observed: calls nested deeper than the stack the implementation provides. Provenance: the call. Repair: recurse less deeply (a loop, an explicit stack in a `Vec`).
- `diag.unwrap-failed` — Summary: nothing to unwrap: `None` or `Err`. Phase: dynamic. Rule: `spec/21` §1 `Option::unwrap`, `Option::expect`, `Result::unwrap`, `Result::expect` (D-0082). Invariant: none. Required: the `Option` is `Some`, the `Result` is `Ok`. Observed: `None` or `Err` (`expect`'s message, or which call it was, is shown after the location). Provenance: the call. Repair: match on the value, or give a default with `unwrap_or`, where its absence is possible. Location: the call.
- `diag.alloc-failure` — Summary: memory could not be allocated. Phase: dynamic. Rule: `spec/21` §1/§3 `fault(alloc_failure)` after `allocate` returns `Err`. Required: allocation succeeded. Provenance: the `allocate` call. Repair: none at the language level; callers needing recovery call `allocate` themselves.

## Change Log

- 1.81.0 — `CHG-0493` (D-0348): new `diag.crypto-disallowed` (dynamic, `spec/21` `[Crypto-Disallowed]`: no RSA signature over SHA-1); `diag.crypto-length` names RSA key sizes of 2048 to 8192 bits.
- 1.80.0 — `CHG-0492` (D-0346): `diag.destroy-while-aliased` lists `[Drop-Reads]` and `[Drop-Reads-Self]`; `diag.aliasing-conflict` lists `[Call-Callee-Held]` and `[Excl-Copy-Twice]`.
- 1.79.0 — `CHG-0491` (D-0345): new `diag.type-too-deep` (static, `spec/12` `[Type-Depth]`).
- 1.78.0 — `CHG-0489` (D-0343): `diag.arith-overflow` names the values with the caret under the operator, and its repairs fit an unsigned result below 0, an atomic and `BigUint::sub` (375, 398, 451); `diag.index-out-of-bounds` for `arg(i)` (447); `diag.deadlock` on a channel names `Channel::close` (386).
- 1.77.0 — `CHG-0483` (D-0340): new `diag.thread-affine-moved` and `diag.never-returns`; `diag.result-discarded` also at run time (a thread's `Err` lost with its handle) and for a handle binding ending unjoined.
- 1.76.0 — `CHG-0482` (D-0339): new `diag.extern-variadic-without-ellipsis`, `diag.static-assigned` and `diag.type-annotation-needed`; `diag.handle-discarded` also for a `spawn(…)` statement, and `diag.result-discarded` for one whose thread gives a `Result` (228, 350, 380, 409–411, 442).
- 1.75.0 — `CHG-0481` (D-0338): `diag.extern-non-ffi-type` cites `[Extern-Call-Variadic-Arg]`; texts for the reports of CHG-0481.
- 1.74.0 — `CHG-0480` (D-0337): new `diag.handle-discarded`, `diag.match-arm-break`, `diag.reference-identity` (warnings) and `diag.text-join`; texts of `diag.comparison-constant`, `diag.index-out-of-bounds`, `diag.spawn-borrow-closure`, `diag.deadlock`, `diag.break-outside-loop`, `diag.return-outside-fn` (252, 254, 258, 260, 302, 320, 321, 346).
- 1.73.0 — `CHG-0479` (D-0336): new `diag.comparison-constant` and `diag.no-effect` (warnings); repair and summary texts of `diag.unbounded-type-parameter`, `diag.narrowing-overflow`, `diag.null-pointer`, `diag.type-mismatch` and others (CHG-0479).
- 1.72.0 — `CHG-0476` (D-0333): `diag.not-thread-safe` is phase both (the run-time check of `rule.stdlib.rc`); `diag.write-through-shared`'s repair text.
- 1.71.0 — `CHG-0475` (D-0332): `diag.not-thread-safe` (static): a value that holds or reaches an `Rc` or `Weak` given to `spawn` (`spec/19` `[Thread-Confined]`). `diag.instantiation-unbounded` also for a type argument of more than 4,096 type constructors and for a type that recurses at a larger argument; `diag.duplicate-item` also for an entry point named as C, its library or the runtime has a name.
- 1.70.0 — `CHG-0455` (D-0323 amended): the blocks of a statement in statement position report their errors too, a failed
  statement ending its block (Purpose). No code added.
- 1.69.0 — `CHG-0450` (D-0323): within a body, an error for each statement that stands on its own, and the
  note on statements not checked (Purpose). `CHG-0452`: the messages of `diag.no-main`, a `?` across error
  types, and the other forms of CHG-0452 name what to write; wording only. No code added.
- 1.68.0 — `CHG-0444` (D-0321): several static errors in one report (Purpose). `CHG-0448` (D-0322): what
  `diag.assert-failed` shows of a failed comparison. No code added.
- 1.67.0 — `CHG-0439` (D-0319): `diag.lifetime-elision-ambiguous` covers a result that holds references, from several reference parameters; its repair is said per case. No code added.
- 1.66.0 — `CHG-0437` (D-0318): `diag.lifetime-elision-ambiguous`, `diag.result-source-invalid` and `diag.result-source-kept` cover a clause naming several parameters. No code added.
- 1.65.0 — `CHG-0435` (D-0317): `diag.precondition-failed` and `diag.requires-misplaced`, of the `requires` block.
- 1.64.0 — `CHG-0416` (D-0312 §3.2): `diag.slice-of-whole`, the lint of `--check` for a whole sequence sliced where a slice or a view is declared.
- 1.63.0 — `CHG-0413` (D-0312): `diag.text-copy-literal` and `diag.text-copy-whole`, the text lints of `--check`; `diag.result-source-invalid` and `diag.result-source-kept`, of the `from` clause.
- 1.62.0 — `CHG-0401` (D-0303): `diag.deprecated-use` and `diag.removed-use`.
- 1.61.0 — `CHG-0357`: `diag.instantiation-unbounded`.
- 1.60.0 — `CHG-0323` (D-0260): `diag.barrier-zero-parties`.
- 1.59.0 — `CHG-0320` (D-0258): `diag.write-through-shared` also for `&mut` of a static; `diag.read-of-resource` for a static read or moved whole; `diag.type-mismatch` and `diag.literal-out-of-range` for an ill-formed static; `diag.borrow-of-non-place` for `&mut` of a constant.
- 1.58.0 — `CHG-0319` (D-0257): `diag.extern-non-ffi-type` also from `[Extern-Entry]` (an `extern fn` with a body); `diag.duplicate-item` also for a C name two entry points share or the runtime reserves; `diag.trusted-outside-unsafe` also from `Vec::from_raw` and `copy_to_raw`.
- 1.57.0 — `CHG-0312` (D-0254): `diag.borrow-of-non-place` names a `simd`'s lane.
- 1.56.0 — `CHG-0311` (D-0253): `diag.deadlock` covers a wait on an atomic.
- 1.55.0 — `CHG-0309`, `CHG-0310` (D-0252): `diag.extern-non-ffi-type` admits plain structs; `diag.null-pointer`.
- 1.54.0 — `CHG-0274` (D-0230): `diag.unittest-name`.
- 1.53.0 — `CHG-0271` (D-0228): every entry has a **Summary**; a location has a column; "How a diagnostic
  is shown" gives the short form and `--explain`.
- 1.52.0 — `CHG-0257` (D-0218): `diag.borrow-exceeds-source` and
  `diag.write-through-shared` name the read-through-shared rules.
- 1.51.0 — `CHG-0251` (D-0213): `diag.aliasing-conflict` names `[Thread-Affine]` and `[Thread-Lend]`.
- 1.50.0 — `CHG-0233` (D-0204): `diag.thread-cancelled`, `diag.mutex-poisoned`, `diag.deadlock`.

- 1.49.0 — `CHG-0222` (D-0194): `diag.overwrite-of-live-resource` does not apply
  to a quiet type, whose old value the write destroys.
- 1.48.0 — `CHG-0195`–`CHG-0198` (D-0167–D-0170): `diag.kdf-parameters`; `diag.crypto-length` covers Ed25519 and P-384 private keys, BLAKE2b's lengths and RSA's.
- 1.47.0 — `CHG-0193` (D-0165): `diag.crypto-length` covers AES keys and nonces and P-256 private keys.
- 1.46.0 — `CHG-0181` (D-0153): `diag.crypto-length`.
- 1.45.0 — `CHG-0180` (D-0152): `diag.hkdf-length`.
- 1.44.0 — `CHG-0168` (D-0140): `diag.invalid-datetime`. `CHG-0170` (D-0142): `diag.entropy-unavailable`.
- 1.43.1 — `CHG-0158` (D-0134): `Result::map_err` in a repair.
- 1.43.0 — `CHG-0154` (D-0131): new entry `diag.duplicate-local`.
- 1.42.0 — `CHG-0144` (D-0121): `diag.trusted-outside-unsafe` also from `read_volatile`/`write_volatile`;
  `CHG-0149` (D-0126): `diag.syntax-error` for a length that is not a constant expression.
- 1.41.0 — `CHG-0141` (D-0118): `diag.narrowing-overflow` also from `[Bitfield-Overflow]`;
  `diag.borrow-of-non-place` also from `[Bitfield-No-Place]`; `diag.syntax-error` for a
  `bitstruct` whose fields do not fill it.
- 1.40.0 — `CHG-0130`: of several static errors, the first in the
  source is reported.
- 1.39.0 — `CHG-0118` (D-0099): `diag.result-discarded`.
- 1.38.0 — `CHG-0112` (D-0097): `diag.type-mismatch` names
  `[Foreach-Range-Ill-Typed]`.
- 1.37.0 — `CHG-0105` (D-0090): `diag.unbounded-type-parameter` names
  bounds as the repair.
- 1.36.0 — `CHG-0104` (D-0089): `diag.stale-binding` also for a call of a
  `fn` value whose closure moved out (`[Fn-Value-Empty-Call]`).
- 1.35.0 — `CHG-0096` (D-0080): `diag.overwrite-of-live-resource`'s repair
  names `overwrite`. `CHG-0098` (D-0082): `diag.unwrap-failed`.
  `CHG-0099` (D-0083): `diag.unbound-name` covers a `fault` name that is
  not a run-time fault.
- 1.34.0 — `CHG-0091` (D-0077): `diag.stack-exhausted`.
- 1.33.0 — `CHG-0088` (D-0075): `diag.destructor-on-plain-type`.
- 1.32.0 — `CHG-0085` (D-0072): `diag.overwrite-of-live-resource`'s repair
  names `replace`; `diag.type-mismatch` covers `[Array-Repeat-Not-Plain]`.
- 1.31.0 — `CHG-0082`: `diag.syntax-error`.
- 1.30.0 — `CHG-0078` (D-0068): the two `static_assert` entries cover a
  message with arguments.
- 1.29.0 — `CHG-0077` (D-0067): `diag.static-assert-not-constant`;
  `diag.const-not-constant` covers local constants (D-0066).
- 1.28.0 — `CHG-0075` (D-0065): `diag.assert-failed`.
- 1.27.0 — `CHG-0073` (D-0063): `diag.channel-zero-capacity`,
  `diag.channel-deadlock`.
- 1.26.0 — `CHG-0064` (D-0056): `diag.unreachable-arm`; `diag.non-exhaustive-match`
  names a pattern not covered.
- 1.25.0 — `CHG-0061` (D-0053): `diag.not-char-boundary`.

- 1.24.0 — `CHG-0060` (D-0052): `diag.static-assert-failed`.

- 1.23.0 — `CHG-0059` (D-0051): `diag.type-mismatch` names
  `[Limits-Not-Number]` (was `[Limits-Not-Integer]`: a float type now
  has limits).

- 1.22.0 — `CHG-0055` (D-0047): `diag.index-out-of-bounds` names
  `[Slice-Out-Of-Bounds]`.

- 1.21.0 — `CHG-0053` (D-0045): new entry `diag.recursive-type`.

- 1.20.0 — `CHG-0052` (D-0044): new entry `diag.not-ascii`;
  `diag.type-mismatch` names `[Let-Destructure-Fields]`; `diag.move-out-of-field`
  names `[Let-Destructure-Destructor]`.

- 1.19.0 — `CHG-0050` (D-0042): `diag.type-mismatch` names
  `[Foreach-Not-Iterable]`.

- 1.18.0 — `CHG-0049` (D-0041): `diag.type-mismatch` names
  `[Key-Not-Hashable]`.

- 1.17.0 — `CHG-0048` (D-0040): `diag.format-invalid` covers `eprintf`.

- 1.16.0 — `CHG-0047` (D-0039): `diag.format-invalid` covers `sprintf`
  and `%v`.

- 1.15.0 — `CHG-0046` (D-0038): new entry `diag.format-invalid`;
  `diag.type-mismatch` names `[Format-Arg-Mismatch]`.

- 1.14.0 — `CHG-0044` (D-0036): new entry `diag.const-not-constant`.

- 1.13.0 — `CHG-0042` (D-0033): `diag.literal-out-of-range` covers a
  float literal that rounds beyond its type; `diag.stale-binding`'s
  repair mentions giving a moved-from binding a new value.

- 1.12.0 — `CHG-0041` (D-0032): `diag.type-mismatch` names
  `[Append-Not-Printable]` and `[Parse-Not-Numeric]`;
  `diag.ambiguous-name`'s observed cases follow `spec/17`'s clauses (4)
  and (4b).

- 1.11.0 — `CHG-0040` (D-0031): `diag.no-main` also covers a root
  `main` with parameters or a return type other than `void`/`u8`, and
  is located at that `main`;
  `diag.index-out-of-bounds` names `arg`'s fault.

- 1.10.0 — `CHG-0037`: `diag.type-mismatch` names `[Print-Not-Printable]`.

- 1.9.0 — `CHG-0035`: `diag.type-mismatch` and
  `diag.cannot-infer-type-parameter` name the `spec/06` rules that now
  report them.

- 1.8.0 — `CHG-0033`: new entry `diag.foreign-associated-fn`;
  `diag.duplicate-item` no longer mentions the prelude (the standard
  library is the module `std`); `diag.ambiguous-name` and
  `diag.unbound-name` mention module imports and `import std;`.
- 1.7.0 — `CHG-0032`: new entry `diag.duplicate-item` for
  `rule.module.resolve` `[Item-Duplicate]`. No existing entry changed.
- 1.6.0 — `CHG-0027`, `CHG-0028`: `diag.name-not-visible` also cites
  `rule.module.visibility` `[Field-Not-Visible]`; new entry
  `diag.no-main` for `rule.fn.program` `[Program-No-Main]`.
- 1.5.0 — `CHG-0026` (D-0021): new entries
  `diag.module-file-not-found`, `diag.module-cycle`, and
  `diag.module-file-duplicate`, all static, emitted by
  `rule.module.file` (`spec/17` §5). No existing entry changed.
- 1.4.1 — Non-normative (`CHG-0025`): `diag.index-out-of-bounds`'s
  entry names `[Str-Byte-Out-Of-Bounds]` as a further emitting rule.
  No new diagnostic; no entry's meaning changed.
- 1.4.0 — `CHG-0006`: `diag.unbound-name`, `diag.ambiguous-name`, and
  `diag.name-not-visible`'s repair/observed text re-spelled `import`/
  `export` for the renamed keywords (`spec/22` 2.5.0). No diagnostic's
  phase, rule, invariant, or actual repair changed.
- 1.3.0 — `CHG-0004`: `diag.cannot-infer-type-parameter`'s repair text
  re-spelled `name<τ>(…)` (turbofish removed, `spec/22` 2.3.0) and its
  stray reference to the retired `let` keyword fixed to "the
  declaration" (missed by `CHG-0001`'s sweep). No diagnostic's phase,
  rule, invariant, or actual repair changed.
- 1.2.0 — `CHG-0002`: new entry `diag.capture-list-mismatch` for the
  C++11-style closure capture list (`spec/22` 2.1.0, `spec/15` §6).
- 1.1.0 — Non-normative fix (`CHG-0001`): the illustrative destructor
  signature in `diag.bad-destructor-signature`/`diag.direct-destructor-call`
  re-spelled to `spec/22` 2.0.0's type-first parameter order
  (`T::drop(ref<T, exclusive> self)`). No diagnostic's phase, rule,
  invariant, or repair changed.
- 1.0.0 — Rewritten (`spec/AUDIT-2.md` B-14, B-19): every diagnostic
  produced by the 1.0.0 rules listed (41), with the rules that
  produce each and the `stale-binding`-before-`no-destroy-authority`
  ordering stated.
- 0.4.0 and earlier — superseded.
