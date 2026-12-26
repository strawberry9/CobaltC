# CHG-0497 — A temporary indexed is evaluated once; an exclusive slice passed where a shared one is wanted compiles

Status: implemented (edition 2026.121301); Update 224
Affects: `spec/conformance.md` 3.339.0; `impl/back/gen.cb`, `impl/back/literals.cb`; two new cases. No rule
changes: both were faults of the lowering against rules already stated (`spec/16` `rule.agg.index-vec` and its
projections from a temporary, `spec/15` `rule.fn.bind-param`).

## Why

Two reports from programs written against Update 223:

1. `take(s, 1)?[0]` read two bytes from a socket: `f()?[k]` called `f` twice. The lowering of `e[k]` on a `Vec`
   (`lower_vec_index_pre`) lowered the base to find its path and, for a temporary without one, gave up and left
   the call to the ordinary path, which lowered the base again. Nothing was reported.
2. A `slice<T, exclusive>` parameter passed to a function that takes `slice<T, shared>` was accepted by the
   checker, as `rule.fn.bind-param` says (D-0049: reborrowed shared), and then refused by the C compiler: the
   direct path for a pure direct slice parameter passed the exclusive slice's C type, where the shared one has
   another.

Looking for faults of the same kind found five more:

| Program | Was | Now |
|---|---|---|
| `f()[k]`, `f()[0][1]`, `f()[k].b` where every check is kept (`--all-checks`, or a program not decided) | `f` called twice | once |
| `f()?[k].b` | the call made four times | twice (`f` and the call inside it) |
| `(if (c) { a } else { b })[k]`, `({ … })[k]`, `(match (x) { … })[k]` | the compiler stopped ("borrow of a temporary") | the value indexed, as any temporary (`spec/16`: a projection from a temporary) |
| `Vec::sort_by(&mut f(), …)` where every check is kept | `f` called twice | once |
| an exclusive slice passed to a closure or a `fn` value that takes it shared | refused by the C compiler | reborrowed shared, as for a function |

## What changes

- `lower_vec_index_pre`: a base that is not a place is a temporary of the statement with a root path (as
  D-0103's temporary parts are), so the base is lowered once and never left to the ordinary path.
- `lower_borrow`: the borrow `e[k]` forms of an `if`, `match` or block value is a temporary's. The program
  still cannot write that `&` itself (`diag.borrow-of-non-place`).
- `lower_sort_by_literal`: a temporary vector is left to the ordinary call before anything is lowered, as
  `Vec::len`'s shortcut already did.
- The pure direct slice argument converts an exclusive slice to the shared slice's C type (its path and bounds
  unchanged; a pure direct parameter makes no check through it), and the arguments of a closure or `fn` value
  are reborrowed shared where the parameter is shared (`weaken_arg`, as for a function's).

Rows: `conf.index-of-temporary-once`, `conf.slice-param-passed-on-shared`.

## Migration

None: programs that compiled behave as before, except that a temporary indexed is no longer evaluated twice.
The workarounds in the reports (binding the unwrapped value first; re-slicing at the call) remain correct.

## Verification

Both cases fail on Update 223 (a failed assertion; C that does not compile) and pass, with and without
`--all-checks`, under GCC and Clang. The suite and the gate: Update 224's commit message.
