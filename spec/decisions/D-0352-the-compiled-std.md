# D-0352 — The compiled std: `std`'s larger functions compiled once and linked

Status: decided by the implementer on the owner's word of 2026-12-12 (the proposal "Compile the standard library
once", its decisions left to the implementer: "take complete charge of this"), stages D and E (§8, §9) on the
owner's word of 2026-12-13 ("do stages D and E in this push"). Implemented by `CHG-0498`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0277, D-0309, D-0326, D-0338, D-0339
Revisits: D-0338 and D-0339's rule that every build is an honest compile with no cache of earlier builds, for
`std`'s compiled objects; D-0309's placement of the stack check, for a function with no caller and for a
function whose own need is large
Affects: no rule of the language, and nothing a program is accepted or refused for; `cobc`'s build of a program,
`impl/build.sh`, the gate

## Problem

A program that reaches much of `std` spent most of its build in the C compiler compiling `std` again:
`showcase/tier11/token_gate.cb`, 358 lines, took 51 s, its C 136,000 lines, of which 92% was `std`.
The text of a `std` function's C is the same from one program to the next: the lowering names literals by their
content's hash, types by their mangled names and functions by theirs. Where two programs' C for one function
differed, it was almost always one line, whether the function begins with `cb_stack_check();`, which the lowering
decided from the whole program's calls.

D-0277 removed an earlier cache of compiled `std` functions: it was keyed by the compiler's executable, held a
file per function (1.2 million files, 7.7 GB, never pruned), and wrote special inline-only copies that had a
fault of their own. D-0338 and D-0339 then ruled that every build compiles everything. The owner lifted that rule
for `std` on 2026-12-12.

## Decision

1. **The library.** `cobc --build-std` (run by `impl/build.sh` after the compiler is built) lowers `std` alone,
   every non-generic `std` function a root, once for a program that starts threads and once for one that does
   not, and writes for each of the four forms a program's C takes (the `CB_PATHLESS`, `CB_DECIDED`,
   `CB_QUIET_CELLS`, `CB_SPAWNS` definitions it begins with) one C file per `std` source file and a manifest:
   for each library function its file, the hash of its text, its stack need and whether it checks the stack;
   for each type the hash of its definition; the hash of the runtime's interface. A library function is a
   non-generic `std` function of more than 40 lines; in its file it has external linkage, hidden visibility
   (`CB_STDLIB_FN`), and the file holds what it reaches and nothing else of `std`.
2. **A program's build.** Nothing about what is accepted, refused or decided changes. A library function the
   build lowers (§8 says which it does not) is left out of the program's C and linked from the library's object
   when the text the build has just written for it is the manifest's, byte for byte, its stack checks aside
   (§6). It is kept in the program's C, as before, when it is called once from a function
   that stays (the C compiler inlines such a function), when it has at most 120 lines and every `std`
   function that calls it stays, or when it has at most 240 lines and the program's own code reaches it
   through functions that stay (the program's functions, generic ones, those of 40 lines or fewer). The last
   is what the C compiler's inlining needs at the edge between a program and the library: `read_line` checks
   each line's bytes with a function of 190 lines, which Clang puts inside the program's loop, and
   `String::join` is called once from the code that built the pieces. Such a function is the program's own
   (`static`); the library's copy still serves the library's callers. It is not left unchecked or unlowered by
   §8 and §9 either: the `units` file names the short functions, the static pass checks one where a body that
   is not the library's asks for it, and the lowering lowers what was so checked. Every type the program and the library both define must have the same text,
   and the runtime's interface must be the library's, or the library is not used for that program.
3. **Objects.** A library file is compiled when a build first needs it, with that build's C compiler, level,
   `-g` and `-march`, the files a build needs side by side on the machine's cores, and kept beside the runtime
   (`impl/target/release/std/obj`, or under `COBALTC_STD_DIR`) as `<hash of the C file>-<hash of the key>.o`,
   the key being the C compiler's identity and every flag it is given. An object is placed by writing it under
   another name and renaming it. `cobc --build-std --objects` compiles every file ahead of time.
4. **The rule that replaces "every build compiles everything":** every build still derives everything; the C
   compiler is not run again on C it has already compiled with the same flags. The reuse is by content, of text
   the build has just written, so there is no file date, no stale copy and nothing for a user to clear.
5. **Not used** for a program that keeps paths, with `--lto`, `--lib`, `--target` for another platform, with
   `--no-std-objects` or `COBALTC_STD_OBJECTS=0`, or when no library was made; `-v` says which, and otherwise
   how many functions were linked, why the rest stayed, and the names of those whose text is not the library's.
6. **A library function checks the stack itself.** The library's copy of each of its functions begins with the
   stack check, whether or not `std`'s own call graph asked for one: a program's callers are of any depth, and
   a program that never lowers the function (§8) cannot place the check for it. The manifest's hash of a
   function leaves the stack checks out, so the library's copy serves a program whose own lowering would have
   placed the check elsewhere or nowhere. A function whose own need is over half the budget checks the stack
   in any lowering, and a `std` function is never taken for an entry (one with no caller is one whose calls the
   lowering folded away; the runtime calls no `std` function by name).
7. **The bootstrap is unchanged** (D-0326): the seed is one C file built by any C compiler, without the library.

8. **Stage D: a unit the library holds whole is not lowered.** `cobc --build-std` also writes, once for the
   store, a `units` file. A unit is one request of the lowering (a function, with the variant asked for); it
   is *whole* when the function is a non-generic `std` function, every C function its lowering writes is a
   library function, and neither it nor any unit it reaches keeps anything for the run (a body the static pass
   left to the run, a call checked when made), makes a closure (whose type the lowering numbers in order of
   meeting), or names a type whose code does not read back. For each whole unit the file records what its
   lowering and that of everything it reaches left the program: the prototypes of its functions, the types
   given a descriptor with the id each took, the roots of a linked `clone`, the targets of `fn` values, the
   `__arrive` twins, whether a thread is started, and what it says about objects over raw cells (the facts
   `CB_QUIET_CELLS` and the versioned entry are decided from). A program lowered decided does not lower a
   whole unit it reaches: it does from the record what the lowering would have done (each type must take the
   id the library's code has for it), declares the functions, and links them. The typing-only walk that gives
   the verdict skips the same units.
9. **Stage E: the bodies of those functions are not checked again.** The static pass checked every body of
   `std` when the library was made. In a program's build it does not check the body of a function whose plain
   unit is whole; the declarations are still read, so every call of it is checked as before. Left out of this
   are the functions whose check found facts for their callers (`SelfViews`): those are checked in every
   program.
10. **When the units cannot be used, the build is made again without them.** Stages D and E stand only for a
   program that is lowered decided, once, with every whole unit it reaches left out. A program that keeps
   paths, one whose decided lowering does not stand, one that reaches a whole unit's function in a form the
   library does not hold, a type that takes another id than the library's, a manifest that is not the `units`
   file's, a C compiler or linker that refuses the reduced program: in each case nothing of the attempt is
   kept and the whole build is made again from the source with every body checked and every function lowered
   (§2 then applies as before). The program built is the same either way; only the time differs, and `-v`
   says why. A refusal of the program itself comes from the first attempt: the bodies left unchecked are
   `std`'s, which do not depend on the program.
11. **Not tried** (the build is the one of §2 from the start) with `--report-tracking`, `--report-guards`,
   `--certificate`, `--all-checks`, a bootstrap level, `--emit-c`, `COBALTC_CHECK_ALL=1`, `COBALTC_PATHLESS=0`,
   `COBALTC_STD_UNITS=0`, and wherever §5 says the library is not used. `COBALTC_STD_UNITS=strict` (the tests)
   makes a build fail where §10 would rebuild for a reason other than the program's own form.

## Measured

On the 4-core VM, GCC 12, the compiler built by `impl/build.sh` (seconds, the objects already compiled; "whole"
is `--no-std-objects`, "objects" is `COBALTC_STD_UNITS=0`, the last column the default):

| Program | Whole | Objects alone (stages A to C) | With the units (stages D and E) |
|---|---|---|---|
| `token_gate` | 54.8 | 16.8 | 8.3 |
| `dns_over_http` | 53.3 | 14.9 | 6.5 |
| `static_site` | 53.0 | 14.3 | 5.4 |
| `release_signing` | 18.0 | 7.2 | 3.6 |
| `jwt` | 15.2 | 8.4 | 6.1 |
| `certcheck` | 13.5 | 4.9 | 2.5 |
| `password_store` | 5.1 | 3.5 | 3.0 |

In `token_gate` with the units, 81 functions are linked from 20 of the library's files, 26 of them never
lowered (each stands for all it reaches); 23 stay because the program's own code reaches them, 12 by their
callers and one called once; the lowering takes 0.7 s where it took 4.6. The library holds 1363 functions in
four forms and 647 units a program leaves whole, 552 of them short enough to stay where a program's own code
reaches them. Before that last rule of §2 the same builds took 5.1, 4.7, 3.2, 2.1, 3.7, 1.5 and 2.1 s, and
four of the perf guide's rows ran 7 to 14% more instructions (`e04` joining strings under both C compilers,
`e09` reading lines under Clang); with it those rows are at their counts without the library, and the
builds pay two or three seconds for it.
`cobc --build-std` takes 34 s; the library's C is 45 MB a form, an object set for one C compiler and set of
flags 20 MB for the four forms.

The first build with a new library compiles the objects it needs (`token_gate`, the first program of its form built after `impl/build.sh`: 53 s, the 20 files it reaches compiled on four cores; the objects for every form and file, `--build-std --objects`, under four minutes). Built both ways, each of
these programs gave the same output; the perf guide and the bench are the gate's `lowering` unit, which builds them the default way and refuses an instruction count more than 3% above the last green run (it is what found the four rows above).

## Why the two stages are sound

A non-generic `std` function's body, its check and its lowering do not depend on the program: the lowering
names types by their mangled names, literals by their content, and takes from the program only the form (the
four definitions the C begins with), which selects the library's directory. What a lowering leaves *outside*
the function's own C is finite and recorded (§8), and each item is either replayed and compared (a type's id)
or makes the attempt fail (§10). The analyses the lowering makes at a call site read the callee's declaration,
not the checker's facts about its body, so a caller is lowered alike whether or not the callee's body was
checked. The gate builds every showcase both ways against its recorded output, and the conformance suite runs
with the units on, under `COBALTC_STD_UNITS=strict`.
