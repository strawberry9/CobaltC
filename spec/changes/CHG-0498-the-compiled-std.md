# CHG-0498 — The compiled std (D-0352)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.121401); Update 225
Implements: D-0352
Affects: `impl/cobc/stdobj.cb` (new), `impl/cobc/driver.cb`, `impl/cobc/frontend.cb`, `impl/back/gen.cb`,
`impl/back/state.cb`, `impl/back/layout.cb`, `impl/back/deepclone.cb`, `impl/back/bodies.cb`,
`impl/back/program.cb`, `impl/back/stack_checks.cb`, `impl/cir/pprog.cb`, `impl/cir/pprog_stack.cb`,
`impl/cir/pdump.cb`, `impl/cir/reach.cb`, `impl/front/ast.cb`, `impl/front/items.cb`, `impl/front/check.cb`,
`impl/front/typecheck.cb`, `impl/build.sh`, `impl/tools/gate.py`, `impl/tests/checks/std_objects.py` (new),
`impl/tests/checks/store_env.py`;
`impl/STATUS.md`, the guide's "How long a build takes", the book's chapter 16, `CARD.md`

## What changed

1. **`cobc --build-std [--objects] [--cc COMPILER] [-O LEVEL]`** lowers `std` alone (`Gen.std_alone`: every
   non-generic, non-derived `std` function requested as a root; the static pass checks all of `std` first, as
   `COBALTC_CHECK_ALL=1` does, so that no body reaches the late check of D-0349, which has no literal rewrite
   round) twice, threads or not, and writes the four forms' C files and manifests into `std/` beside the runtime
   or into `COBALTC_STD_DIR` (`stdobj::write_library`). A file is the runtime's interface, every declaration,
   its library functions, and the closure of what they name (static functions, tables, literals, thunks); a
   copy of a function the lowering writes with external linkage (`cb_eq_…`) is made `static`. Files and the
   manifest are written under another name and renamed; C files of an older build are removed.
2. **A program's build** (`stdobj::plan_program`, after the C is written whole): the checks and choices of
   D-0352 §2; the reduced C is written beside the whole one as `NAME-program.c`, and the objects
   (`stdobj::ensure_objects`, compiled as needed, as many at a time as the machine has cores) are given to the
   link. `-v` notes the counts and the names of the functions whose text is not the library's.
3. **`--no-std-objects`** and `COBALTC_STD_OBJECTS=0` build as before; `--lto`, `--lib`, `--target` for another
   platform and a program that keeps paths never use the library.
4. **The stack check**: the library's copy of a library function begins with `cb_stack_check();`
   (`write_library` adds it where `std`'s own lowering left it out), and the manifest's hash of a function
   leaves the stack checks out (`def_text`), so no function stays in a program for its stack check alone. In
   any lowering (`stack_checks::prune_decide`) a function whose need is over `BUDGET / 2` is checked and a
   `std` function is never an entry.
5. **`impl/build.sh`** runs `cobc --build-std` after building the compiler, so the tools it builds next use the
   library.
6. **The gate**: a `std-objects` unit (gate profile) runs `impl/tests/checks/std_objects.py` (a program built
   with and without the library runs alike; a build at `-O 1`, `-O 3`, with `-g`, with `-march=x86-64-v2` and
   with Clang each compiles objects of its own, the key covering the flag) and builds every showcase with
   `COBALTC_STD_OBJECTS=0` against its recorded output; the `showcase` unit builds them the default way.

7. **A thunk of the library serves every program's `fn` values.** `std` lowered alone made the thunk of a
   `fn` type with one target a direct call of that target (`single_target_thunks`), so the library's copy of
   `Once::call` called the one closure `std` itself makes of type `fn()`, whatever it was given. `std` alone
   and a library keep the general thunk. `std_objects.py` gives a function of the program's to `Once::call` (which, with item 13, stays in a
   program whose own code calls it; the library's copy serves `std`'s own callers).
8. **The library's copies are the program's.** The manifest records the hash of every item a library file
   copies (a small function, a generic instance, a table, a literal; call thunks aside), and a program whose
   own text of one differs does not use the library (`-v` names the item). A library file that would hold an
   object that is not a constant is refused when the library is made.
9. **Stage D** (D-0352 §8). With `std` lowered alone the lowering records, for each unit, the requests it
   makes, the types it asks a descriptor for with their ids (`layout::type_id`), the roots of a linked
   `clone` (`deepclone::walkable`), the targets of `fn` values, the `__arrive` twins and the prototypes it
   writes (`state::UnitRec`); `stdobj::unit_summaries` closes these over what each whole unit reaches, adds
   whether a thread is started and the maker facts (`pprog::unit_maker_facts`), and `write_units` writes the
   store's `units` file. A program's build reads it before the check (`stdobj::read_units`,
   `Items::opaque_units`); `gen::skip_unit` stands in for a whole unit's lowering in the decided lowering and
   in the typing-only walk (`reach::walk_program`), reading a type back from its code (`ast::type_of_code`);
   `parts` gives the recorded facts to `program_spawns`, `no_makers_with` and `version_live_entry_nodes`;
   `plan_program` declares the unlowered functions external and links their files.
10. **Stage E** (D-0352 §9). `typecheck::ck_run` leaves unchecked a function named in the `units` file's `E`
   lines (`Items::opaque_fns`): a non-generic `std` function whose plain unit is whole and whose check found
   no `SelfViews`.
11. **The build made again** (D-0352 §10). `generate_program` returns `Lowered::redo` unless the program is
   lowered decided, once, with no `Gen::opaque_fail`; the driver then runs the whole build again with the
   units off (`driver::build_whole`), as it does where `plan_program`, the C compiler or the linker does not
   take the reduced program. The first attempt's warnings are shown once, by whichever attempt stands.
   `COBALTC_STD_UNITS=0` never tries; `=strict` fails instead of rebuilding where the reason is not the
   program's own form (it keeps paths, the library has no form for it, a copied item differs).
12. **The fold's type answers do not depend on which body asked first** (`impl/cir/pfold.cb`, `pfoldo.cb`):
    a type asked about before its definition was written was remembered as unknown for the rest of the
    program, so a copy of a `std` generic could keep one temporary more in a large program than in the
    library (`Vec::from_slice<TlsGroup>` in `static_site`), and the build was made again whole. An answer that
    rests on a missing definition is no longer kept.

13. **A short library function the program's own code reaches stays in the program** (D-0352 §2). The gate's
    perf guide showed four rows 7 to 14% slower with the library (`e04` joining strings, `e09` reading lines
    under Clang): the function at the edge was no longer inlined into the program's loop. `--build-std`
    writes an `S` line in the `units` file for each unchecked function whose every form has at most 240 lines
    (`GUEST_LINES`; the file's format is now 2); `typecheck::ck_run` checks such a function where the body
    that asked for it is not the library's (`WorkItem::from_lib`); `gen::skip_unit` does not leave to the
    library what was so checked; and `plan_program` keeps in the program each library function of at most 240
    lines reached from the program's own functions through functions that stay, the same rule read from the
    C, so that a build with `COBALTC_STD_UNITS=0` keeps the same ones. A function kept so and also reached by
    a unit left to the library is defined twice, `static` in the program and hidden in the library.

## What is left

Nothing of the proposal. A program that keeps paths, and one built for `--unittest`, are checked and lowered
whole as before.

## Verification

`std_objects.py` (the same run with and without the library, with the units on, off and strict; a program
that keeps paths built again whole, its note shown once; a `fn` value of the program's given to the library;
each flag with objects of its own); the conformance suite and every showcase under GCC and Clang with
`COBALTC_STD_UNITS=strict`, and every showcase again with `COBALTC_STD_OBJECTS=0`; the compiler built by itself
with the units on; Update 225's gate profile, its run named in the commit message.
