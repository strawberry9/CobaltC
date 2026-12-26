# Constant-time harness

Method: valgrind's memcheck with the secret bytes marked undefined. memcheck follows undefined bits through
every computation and reports the two things a constant-time routine must never do with them: decide a
conditional jump, or form a memory address. No timing is measured, so the result does not depend on the
machine's load. It checks the code the C compiler actually produced, per compiler.

- `ct_driver.c`: the C side, linked with `extern "./ct_driver.c";`. `ct_secret`/`ct_public` are memcheck client
  requests (`VALGRIND_MAKE_MEM_UNDEFINED`/`DEFINED`); `ct_random_secret(1)` makes every byte the runtime's
  secure source gives (`cb_os_random`, wrapped with valgrind's function wrapping) secret, which is how an
  operation that draws its own randomness (encapsulation) is tested through the public API. Needs
  `valgrind/memcheck.h` (package valgrind). Outside valgrind every call does nothing.
- `ct_targets.cb`: one target per operation of the new code (toys, comparisons, ML-KEM); marks, runs, marks
  the results public, prints.
- `ct_std_targets.cb`: the same for the primitives std already had (X25519, Ed25519 signing, P-256/P-384
  ECDH and ECDSA signing, AES-GCM, ChaCha20-Poly1305, HMAC, HKDF, PBKDF2, RSA signing). Each target prints
  `ct-phase 1` before the one operation under test and `ct-phase 2` after it; only reports between the two
  count (building a key object from marked bytes is the target's own business).
- `ct_check.py`: sorts memcheck's reports into leak / guard / public / known (see its head). `--src DIR`
  (repeatable) names where the sources are, for the markers below; `--strict` also fails on a guard or a
  known; `--sites` lists the reported source lines with counts (for finding what to change).
- `run.sh`: builds under gcc and clang with `-g`, runs every target under valgrind, one line each.

## Markers in the source

A report is decided by a comment in the source it points at, so the exception is recorded where the code is
and goes away with it:

- `// ct-public: reason` on the reported line or in the comment lines directly above it: the value decided on
  is published anyway (an AEAD tag check's outcome; the all-zero check `x25519` returns as `None`; ECDSA's
  r = 0 retry; rejection of a candidate nonce, which only tells that a discarded draw was out of range).
- `// ct-public-fn: reason` in the comment above a function: every report inside it (ML-KEM's `sample_ntt`:
  rho is part of the encapsulation key).
- `// ct-known: reason` / `// ct-known-fn: reason`: a real dependence on a secret that is recorded, not
  excused. A target with one cannot be `strict`.

## What a report can be

- **leak**: a finding. The three toys (`leak-branch`: early-exit comparison; `leak-index`: table read at a
  secret index; `leak-random`: the same comparison on bytes from the secure source) must each give one, or
  the run fails: this proves, in every run, that the method detects.
- **guard**: the conditional jump into a fault of a language check (`+` overflow, index bound) whose
  operands derive from a secret. It is never taken in a run that completes, so the executed path is the same
  for every secret; it is listed, not failed. ct_check.py recognises it in the disassembly (one side of the
  jump leads straight to a `cb_fault*` call). Code written with `wrapping_*` and masks has none (ML-KEM: 0).
- **public**: a report at a line (or in a function) the source marks `ct-public`.
- **known**: a report at a line the source marks `ct-known`.

## Result (2026-12-11, Update 222, valgrind 3.18.1, gcc and clang)

`run.sh`'s expectations (the table at its head) are exactly this list.

| target | before Z2 (gcc) | now | class |
|---|---|---|---|
| `SecretBytes::eq`, `digest_eq` | 0 | 0 | clean |
| ML-KEM-768/-1024 keygen, encaps, decaps | — | 0 leak, 0 guard (3 public: `sample_ntt`) | clean |
| ML-DSA-44/-65/-87 signing (hedged, deterministic) | — (Update 221: 0 leak, 82-93 guard) | 0 leak, 0 guard; public: the listed functions (gcc 5, clang 11, 15, 19 for -44, -65, -87: `sample_in_ball`, `sign_mu`, `pack_hints`) | strict |
| ML-DSA-44/-65/-87 key generation | — (Update 221: 0 leak, 17-25 guard) | 0 leak, 0 guard, 1 public, 2 known (`rej_bounded_poly`) | marked (KNOWN, by FIPS 204) |
| X25519 | 131 leak, 418 guard | 0 leak, 0 guard (gcc: 1 public, the all-zero check) | **strict, must pass** |
| Ed25519 signing | 160 leak, 662 guard | 0 / 0 | strict |
| ChaCha20-Poly1305 seal / open | 57 / 266, 58 / 266 | 0 / 0 (open: 1 public, the tag check) | strict |
| AES-128/256-GCM seal, open | 0 / 0; open 1 leak (tag check) | 0 / 0 (open: 1 public) | strict |
| HMAC-SHA-256/-384, HKDF, PBKDF2 | 0 / 0 | 0 / 0 | strict |
| P-256/P-384 ECDH | 12 leak, 89 guard | 0 leak, 0 guard, 5 public (Update 221: 2 known) | strict |
| P-256/P-384 ECDSA signing | 18 leak, 82 guard | 0 leak, 0 guard, 15 public (Update 221: 1 known) | strict |
| RSA PKCS #1 v1.5 and PSS signing | 597 leak, 199 guard (Update 221: gcc 652 / 202, clang 986 / 248) | 0 leak, 0 guard, 2 public | strict |

Causes and what was done (Update 221, D-0348; Update 222, D-0349):

- X25519, Ed25519: checked `u128` `*` and `+` in the field arithmetic (guards), and gcc's 128-bit
  multiply-with-overflow-check branching on whether an operand's high half is zero (leaks). Now
  64x64->128 widening products and wrapping sums: no check stands on a secret.
- ChaCha20-Poly1305: Poly1305's limb arithmetic, the same two causes. Now wrapping.
- P-256/P-384: the early-exit comparison `f_less` on scalars (now by borrow), checked `+` on carries
  (wrapping), the point doubling's infinity return (removed: the formula gives infinity by itself), and the
  point addition's special cases. Update 221 left one branch, marked `ct-known`, taken when the ladder's two
  operands were the same or opposite finite points. Update 222: the secret-scalar ladder (`ec_mul`) works in
  homogeneous projective coordinates with the complete formulas of Renes, Costello and Batina for a = -3
  (`proj_double`, Algorithm 6; `proj_add_affine`, Algorithm 5), one straight-line program for every pair of
  points, so the branch is gone with `jac_add_secret`. The public lines are the range checks of scalars and
  nonce candidates, the infinity check of the ECDH result and the r = 0, s = 0 retries. Verification
  (`jac_twin`, public scalars) is unchanged.
- RSA: Update 221's private operation reduced the input by the secret primes with `BigUint`'s variable-time
  division, converted to limbs by lengths that followed the values, and built Montgomery contexts from p and
  q at every call. Update 222: `RsaPrivateKey::new` makes, once, the Montgomery contexts of n, p and q and
  d, dp, dq, q and q^-1 as limbs of fixed length (p's and q's contexts have half n's limbs, whatever the
  primes' own lengths; a key whose primes do not fit in half takes the plain m^d mod n). The private
  operation takes the encoded message as bytes and gives the signature as bytes: reduction modulo n, p and
  q by Montgomery multiplication (no division), the exponent's 4-bit windows chosen by masks through a
  volatile `ct_barrier` (without it clang turns the masked choice into a jump), wrapping limb arithmetic,
  Garner's recombination on fixed limbs, and the check with e. The two public lines are the key's shape
  (CRT or not) and the outcome of the check. Building the key (`RsaPrivateKey::new`) is still `BigUint`
  arithmetic and not constant-time; it is outside the targets' measured phase. No blinding.
- Cost of the Update 222 changes (instructions, gcc / clang): RSA-2048 signing -7% / -19%, building the
  key +7% / +6%; P-256 ECDH and signing +13% to +17%, P-384 signing +12% / +13% (the complete formulas);
  ML-DSA-65 signing -18% / -21% (no overflow checks).
- ML-DSA (Update 222): the polynomial arithmetic (Montgomery and Barrett-style reductions, the NTT and its
  inverse, `decompose`, `make_hint`, `power2round`, packing) is written with `wrapping_*` and masks where
  the checked operators left guards on secret coefficients; each function's comment states the ranges that
  keep it from wrapping, and the vectors give the same answers. `decompose`'s mask for the top band goes
  through a volatile `mldsa_barrier`: clang turned `high & ~wrap` into a jump on the secret.

## Limits

- memcheck sees one execution per target: a leak on a path the inputs do not take is not seen. The targets use
  a valid and an invalid ciphertext for decapsulation; more inputs are cheap to add.
- It does not see variable-time instructions (division; none on secrets in ML-KEM, checked in disassembly in
  P2) or microarchitectural effects.
- valgrind 3.18.1 runs CobaltC programs, including the runtime's own stack (`cbrt_own_stack_entry`), without
  options; clang's programs are built with DWARF 4, since it cannot read clang's DWARF 5. A valgrind that does not finish a target is a FAIL, never a PASS. Without valgrind run.sh prints
  SKIP and exits 77; the gate treats that as a failure unless `COBALTC_CT_SKIP_OK=1` is set (run.sh's SKIP
  line says which applies).
- Statistical fallback (timing classes, Welch's t): NOT implemented, since valgrind is installed and works;
  on a shared 4-core machine it would also be the weaker evidence.

## In the tree

cobc writes no `#line` directives for std's own code, so a report inside std names a line of the generated C,
not of a `.cb` file. run.sh keeps every C file as it was compiled (`c_gcc`, `c_clang` in WORK, by a wrapper around the
C compiler; the compiled std's files are beside `cobc`, in `std/`), and ct_check.py finds the C function
whose definition holds the reported line; a line of a file it does not have is a leak (an optimising C compiler inlines std's small functions, and valgrind
then names the function inlined into, with the line of the one inlined). The function decides:

- a `// ct-public:` or `// ct-known:` line anywhere in the std function, or a `-fn` marker above it, marks every
  report in that function (coarser than the per-line rule that the targets' own `.cb` lines keep: a second,
  unmarked dependence in an already marked function is not seen);
- `ct_std_markers.txt` lists further std functions as `public` or `known`, each with its reason: the ML-DSA
  ones (the public matrix, the challenge, the signing loop's one decision, the hints of the kept attempt:
  public; the rejection sampling of the secret vectors in key generation: known).

Because the rule is per function, a report inside a std function with a marker counts as that marker says
(`rsa_private_op` has two `ct-public` lines, so anything the C compiler inlines into it is counted public).
The Update 222 changes were also checked per line, with the patched std built as a user module (whose
`#line` directives name the `.cb` lines): RSA signing showed exactly its two marked lines, ML-DSA signing
only lines in the functions ct_std_markers.txt lists, P-256/P-384 only `ct-public` lines.

ML-DSA signing is `strict`; key generation is `marked`, its one known report being FIPS 204's own rejection
sampling of s1 and s2.

It needs valgrind and its headers. A SKIP (status 77) is a failure for the gate unless `COBALTC_CT_SKIP_OK=1`.
The harness is Linux-only.
