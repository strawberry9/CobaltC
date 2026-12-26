# D-0353 — A program that keeps its record pays only where the static pass left something

Status: decided by the implementer on the owner's word of 2026-12-13 (the report "One undecided `spawn` argument
makes every element access in the program slow", all of it to be answered in one push with nothing left
outstanding). Implemented by `CHG-0499`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0213, D-0282, D-0284, D-0291, D-0292
Revisits: D-0292 rule 7 (what stays recorded in every frame of a program that keeps paths)
Affects: no rule of the language. `spec/conformance.md` 3.340.0. What the static pass decides at a `spawn`;
how a function with nothing left to the run is lowered in a program that keeps its record; `cobc`'s notes

## Problem

A program written against Update 224 lent slices of a vector to threads as temporaries
(`spawn(f, Vec::remove(&mut parts, 0))`) or as ranges written in place (`spawn(f, &mut v[0 .. 1000])`). Bound
to a local first, the same slices were decided before the run; written these two ways they were not, and the
program kept its record of references. Three things followed.

1. Two programs that mean the same were treated differently, and constant, disjoint ranges were not decided.
2. The cost was not confined to the function at fault. D-0292 made ordinary references light in a function
   the static pass decided whole, but its rule 7 left element references and slices recorded in every frame,
   so an element write cost 160 to 350 ns where it cost 1 to 5 in the decided program, in functions that had
   nothing to do with the thread. For a program of array loops that is nearly the whole program.
3. Nothing was said unless `-v` was given.

## Decision

1. **A reference a call returns, given to `spawn` as a temporary, is lent as a bound one is.** The static pass
   takes the temporary for what the call's declaration says it is derived from, whole, for as long as the
   thread's handle lives (`[Thread-Lend]`, D-0213). No new rule: the temporary was left without the facts a
   `let` gives.
2. **Ranges with literal bounds are told apart.** Two ranges of one vector or array that their literal bounds
   put apart (`[0 .. 1000]` and `[1000 .. $]`, whatever the length), or a range and a literal index outside
   it, share no element and do not conflict, lent to threads or held as slices; two that share an element
   conflict, and are refused before the run. Bounds that are not literals are, as before, something only the
   values decide (two ranges that meet at the same name were already told apart).
3. **In a function the static pass decided whole, the element and slice forms are the decided program's**
   (D-0292 rule 7, revisited). Such a function's frame is light: no conflict in its body was left to the run,
   so no access in it can be the later half of a conflict that began in it. There:
   - an element reference bound by `let` and used only to read or write the element is the element's
     address, with no recorded path, as it already was for a local vector; the vector may now be a parameter
     or a referent;
   - a slice of a vector or array bound by `let` and used only where a decided program's slice is used is
     indexed directly; the slice itself is still recorded in its slot, once, when it is formed;
   - `m[i][j] = e` and `m[i][j] op= e` on a `Vec` of `Vec`s reach the inner element at once: the step `m[i]`
     is made without a recorded borrow where no live object lies over that element, and is checked on the
     spot where one does (`cb_elem_step`);
   - `v[i] = v[i] op e`, `v[i].f op= v[i].g` and their like read and write the element in one access.
   - an element reached through a recorded reference that arrived in the function (a parameter the function
     at fault passed down) is checked against the record at the body's first access through that reference
     in a mode, and not again in that body (`cb_seen`: the last two references the body checked shared, and
     the last two exclusive, a check exclusive standing for a shared one). The first check is the whole check:
     it finds a referent that is gone (a reference passed stale is refused where it is first used, as before)
     and a holder that overlaps. After it the induction is D-0292 rule 3's: a holder that overlaps the
     reference met it at its own formation or at the reference's, in the frame that recorded it; a holder the
     function itself makes, or a callee makes from what it is given, is in the body the static pass decided,
     and so is everything that could end the referent while the body runs. The owner's own binding still asks
     its holders, as before.
   A holder made in a frame that does record (the function at fault, a library, a thread's lend) is met
   where it is formed, or where the reference handed down was formed, both in frames that record. `COBALTC_RECORD=full` records as before and `COBALTC_RECORD=check` aborts where a light form
   meets a recording frame's entry unrecorded (D-0292 rule 8); the phase-3 gate compares the three.
4. **A kept record is said aloud.** `cobc FILE` and `cobc -o` print one line when the program keeps its
   record for a reason that is the program's own: the function, the line, the reason, and
   `cobc --report-tracking FILE`, which lists what the run checks. Nothing is printed for a library, where
   every check was asked for, or for `--run`.
5. **A `Vec` inside an element of another has the outer element's place.** Found while testing (3): the
   static pass had no place for the vector of `m[i].xs[j]` or `m[i][j]`, so a write to such an element
   reached nothing, and `m[0].xs[2] = 9` was accepted while a shared reference to `m[0]` was live and read
   afterwards; only a build with every check asked for refused it, at the run. The access is one to the
   element `m[i]`: refused before the run where a live reference certainly reads it, left to the run where
   only the index values decide, as a write to `m[i].n` already was.

## Why not the block objects of phase 3

The owner asked whether the larger redesign (one object for a vector's buffer, element references as
positions in it) should be the cure. It would make every element reference light in every frame, the function
at fault included. It is not needed for what the report measured: with (3), a function pays only for what the
static pass left in *it*, and the remaining recorded forms (an element reference that escapes its statement,
a slice formed in a loop) cost what the record costs once per formation, not per access. The redesign stays
available; nothing here stands in its way.

## Measured

On the 4-core VM, GCC 12, `-O 2`; nanoseconds per element, one run each.

The report's four programs (`1_no_threads`, `2_named_local`, `3_temporary`, `4_range_in_place`) are all
lowered decided now, and all four measure alike here: a `Vec` write 1.2 to 1.3, a scattered write through a
slice 16 in each (the report, on its machine, had 336 and 347, and 163, for programs 3 and 4 against 0.8 and
4.5 for the other two).

A program that does keep its record (its `main` writes an element of a vector while a thread holds a part of
it, which only values decide), with eight functions the static pass decided whole, each given a vector `main`
owns:

| The function's loop | in the program that keeps its record | the same functions in a decided program |
|---|---|---|
| `ref<u32, exclusive> r = &mut v[i]; *r = *r + 3;` | 2.5 | 1.3 |
| one slice of the whole vector, then `s[i] += 3` | 2.5 | 1.3 |
| a slice of 16 elements formed on every turn, then `s[i] += 3` | 37 | 0.9 |
| `foreach (x in &mut *v) { *x += 3; }` | 1.3 | 1.3 |
| `ps[i].x += ps[i].v * 0.5` | 3.3 | 3.6 |
| `m[i][j] += 3` on a `Vec<Vec<u32>>` | 9.1 | 1.6 |
| `t = v[i]; v[i] = v[n-1-i]; v[n-1-i] = t;` | 11 | 2.7 |
| a function given `&v[at .. at + 16]` on every turn | 6.8 | 1.0 |

In such functions the report measured 160 to 350 ns for an element write. What is left is the third row: a
slice formed in a loop is recorded each time it is formed, about 0.6 µs; the guide says to form it once.
