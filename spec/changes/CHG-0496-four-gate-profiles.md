# CHG-0496 — The gate's four profiles; a build only when a tool's source changed (D-0351)

Kind: Change record (`spec/02-schema.md` §2)
Status: implemented (edition 2026.121301); Update 224
Implements: D-0351
Affects: `impl/tools/gate.py`, `impl/gate.sh`, `impl/tools/manifest.py`; `spec/README.md` (the evidence tiers),
`impl/STATUS.md`, `README.md`

## What changed

1. **Profiles.** `impl/gate.sh rapid | gate | extended | release` (`standard` and `full` name the second and
   the last); a unit's `profile` is the smallest that runs it. Moved: `fragment` from the gate profile to
   `extended`; `all-checks`, `slow-cases` and `verify` from `release` to `extended`. New: `corpus-gcc`, the
   corpus's three runs under GCC alone, run by the rapid profile only.
2. **Narrow inputs** for `premises`, `bootstrap` and `lowering` (`CORE` in `gate.py`): below the extended
   profile each is kept by a verdict on the compiler and runtime sources alone. `impl/gate.sh --list PROFILE`
   shows what that profile would run.
3. **`build` and `bootstrap` no longer take the whole tree as input** (`BUILD`): the tools' sources and
   `spec/registry`. The snapshot keeps the hash of the inputs its programs were built from
   (`impl/target/gate-build.hash`), and a run whose other units need the programs builds them again only when
   that hash is not the tree's. A commit of records or documentation alone runs `records` and what reads the
   changed files, in minutes.
4. **The manifest** asks for a gate-profile unit's verdict as that profile does, and does not list
   `corpus-gcc` (`corpus` holds it).

## What is left

D-0351 "Not decided here": the reuse of compiled programs in the test runners (the owner's decision), and a
case's time in `cbtest`'s output, from which the slowest cases of the suite can be named.

## Verification

Update 224 was gated with these profiles (its gate profile); the run is named in its commit message.
