# CHG-0505 — The trial of Injunoo as the only judge (D-0356)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.122001); Update 231
Implements: D-0356 (decisions 46 to 48)
Affects: the checker (`impl/front`); `impl/STATUS.md`. No rule of the language changes, and no program
is checked or built differently unless `COBALTC_INJUNOO` has the part `sole`.

## What changed

The numbers in brackets are D-0356's decisions.

### Injunoo (`impl/front/injunoo.cb`, `injunoo_lower.cb`)

1. **A loan a binding holds of its own part** [47]: `access_check` no longer skips a loan held by the
   binding that is accessed when the access is a write, a move or an exclusive borrow of a part of it and
   the loan's place goes through no reference. The finding is a doubt, never a certain fault.
2. **A holder of exclusive references ends at its block's close** [47]: a named generic value whose type
   arguments hold an exclusive reference or slice uses what it holds at its end (`ty_keeps_excl`,
   `new_local`). An array does not: it moves whole into a closure, and its end holds nothing.
3. **Past an element, two places are not apart** [47]: `relation` answers "perhaps" where two places
   agree up to an element of a `Vec` and differ after it, in a field or in a further index.
4. **A second reading with every holder living to its end** [48]: for a body in which the first judge kept
   a refusal back, the flow is run again with every binding used at its end; a doubt there is a doubt of
   the body.

### The first judge (`impl/front/typecheck.cb`, `check.cb`, `items.cb`)

5. **The switch part `sole`** [48]. `check_parsed_with` reads a program again when the first reading
   refuses it with `diag.aliasing-conflict`, `diag.move-while-aliased` or `diag.destroy-while-aliased` and
   the part is set. In the second reading:
   - `flow_clash`'s refusals (`refute_clash`) are not given: each is counted in the facts, and its place
     and the first of them are staged in the body's report and moved to `Items` at the body's end
     (`facts_sure`, `facts_kept_at`, `facts_sure_n`);
   - a body that spawns a thread, takes or lends views of a referent's own fields at a call, or has a
     parameter or binding whose type holds a reference inside a value or holds a `fn` value, is marked as
     the first judge's (`facts_judge`);
   - Injunoo is given every body, the decided ones too.

   The program is accepted where every error of the first reading is a kept refusal, every kept refusal
   was counted in a body that came to its end, and Injunoo decides each such body in both of its readings,
   none of them marked. Otherwise the first reading's rejection is returned unchanged. An accepted program
   keeps its record wherever either judge left a body to the run, as without the switch.
6. **`sole,why`** prints `Injunoo: the refusal stands: <reason>` on standard error when the second reading
   does not lift the refusal.
7. **Where a fault found now would be reported**: `check_expr`, `check_store_operand` and `check_stmt`
   keep the place their error would carry (`Body::at_line`, `at_col`), so that a kept refusal has the
   place the first reading gave it.

### What programs see

8. Without the part `sole`: nothing, except through items 1 to 3. A body the first judge decides and
   Injunoo now doubts for one of them keeps its record; none was found in the programs measured
   (Evidence).
9. With it: a program refused for a conflict of references may be accepted. This is for measuring the
   two judges against each other and is not a way to build programs (D-0356, decision 48).

### Tests

10. `impl/tests/cases/cobc/injunoo_sole.case`: F4 of the fuzzer's findings is refused without the part and
    runs with it, the same in the default build and with every check kept; a program that takes an
    exclusive reference out of an `Option` twice, and one whose closure writes through a captured slice
    while a view of it is kept, stay refused with it, and `sole,why` gives its line.

## Found by

The trial itself (D-0356, decision 46): the conformance cases under the first form of the switch, then
every program of the earlier report sets, the probes and the fuzzer's corpus, each built in the default
form and with `--all-checks` by `sole_diff.py` (kept with the fuzzer, outside the repository).

## Evidence

With the final build of this change:

- `cobc --report-tracking impl/cobc/main.cb` says "no run-time tracking" with the variable unset and with
  `sole`, and `--prelude-summary impl/std` is `impl/front/prelude.cb`.
- `cbtest conformance` with `COBALTC_INJUNOO=sole` passes with no failure (1,856 cases, GCC): every case
  that expects a refusal is refused in the same words, and no case moves.
- 885 programs the first judge refuses or that moved in an earlier form of the trial (the report sets of
  Updates 207 to 228, the probes, the fuzzer's corpus and findings): with `sole`, 884 are refused as before
  and one is accepted, F4, which prints the same in both builds.
- The other six of the fuzzer's seven false refusals stay refused. F1 and F3 are refused by rules that
  are not `flow_clash`'s. F2 is decided only when a view's holder is taken to end at its last use.
  Handing the other rules to Injunoo as well made six conformance cases wrong (three accepted, three
  found only at run time), so they stay with the first judge.
- 1,677 programs the first judge accepts (probes, corpus, report sets) are accepted with `sole` too.
  Four of them print differently in the default build and with every check kept; they do so with Update
  230 as well (thread timing, and reports filed for such a difference).

## Not done

Injunoo as the only judge. What stands before it is in D-0356: decisions 43, 44 and 46, and the list
under "The two steps of authority".
