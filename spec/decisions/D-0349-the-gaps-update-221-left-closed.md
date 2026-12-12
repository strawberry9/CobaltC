# D-0349 — The gaps Update 221 left, closed: constant-time signing, a server handshake deadline, revocation in one call, three compiler faults, spec/21's listings generated

Status: decided by the implementer under the owner's approval of 2026-12-11 (the plan of one push, Update 222,
that leaves no practical work open; the owner's answers: revocation by one call that fetches lists, no OCSP
fetching; the pgtest suite not run; the language may change where a fix needs it). Implemented by `CHG-0494`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0153, D-0165, D-0169, D-0186, D-0348
Revisits: D-0348's "What is not in" (RSA signing in constant time, complete EC point addition, a server-side
handshake deadline, the ML-DSA targets `clean` not `strict`, `spec/21`'s listings) and its §9 (three compiler
faults reported, not fixed)
Affects: `spec/12`, `spec/21`, `spec/conformance.md`

## Problem

Update 221 (D-0348) shipped with gaps it recorded instead of closing:

- RSA signing was not constant-time: the private operation reduced the input by the secret primes with
  `BigUint`'s variable-time division and its limb counts followed the values, and it was not blinded. A program
  that signs with an RSA key where an attacker can time many signatures (a TLS server with an RSA certificate)
  leaked through its timing.
- The P-256/P-384 secret-scalar ladder kept one branch on equal or opposite operands.
- ML-DSA signing kept language checks (overflow) on secret values: never taken, but a branch on a secret.
- `TlsStream::server` had no bound over the whole handshake; a client sending its ClientHello a byte at a time
  held it for as long as each read's timeout allowed, again and again.
- A program that needs revocation status without a stapled OCSP response had to connect, take the peer's chain,
  fetch the lists, and connect again by hand.
- Three compiler faults (D-0348 §9): a `clone` or `drop` of `std` that only the lowering asks for was checked
  after the program was built, so its refusal surfaced as C that does not compile; a derived clone called by its
  name over a resource with a drop and no clone stopped the compiler with an internal message; in `std` bodies a
  generic call's type arguments were not inferred from a slice argument.
- `spec/21` presents `std`'s source as the definition ("every build computes exactly the listing below"), but
  nothing compared the listings with the sources: 263 of about 1,100 had drifted, 7 for functions no longer in
  `std`.

## Decision

### 1. Constant-time signing

- **RSA.** `RsaPrivateKey` holds, made once by `RsaPrivateKey::new`, Montgomery contexts for n, p and q and
  fixed-length limbs of d, dp, dq, q and q⁻¹·R mod p (a private layout; `RsaPrivateKey::clone` follows it). The
  private operation is bytes in, bytes out: reduction by Montgomery multiplication (no division), the
  exponent's 4-bit windows chosen from the table by masks through a volatile barrier (without it clang turned the
  mask into a jump), wrapping limb arithmetic, Garner's recombination, and the check against the public key
  before the signature leaves. A key whose primes do not fit half the modulus' limbs uses m^d mod n on the same
  machinery. Its steps depend on the modulus' length only (`[Constant-Time]`). Not changed and documented so:
  building an `RsaPrivateKey` from its numbers (`BigUint`, once per key), RSA key generation, and no blinding.
- **P-256/P-384.** The secret-scalar ladder works in homogeneous projective coordinates with the complete
  formulas of Renes, Costello and Batina for a = −3 (doubling: their Algorithm 6; addition of the affine
  point: Algorithm 5): one straight-line program for every pair of points. `jac_add_secret` and its recorded
  branch are gone. Verification (public scalars) is unchanged.
- **ML-DSA.** Arithmetic on secret coefficients wraps, choices are masks (a volatile barrier in `decompose`,
  where clang made the mask a jump); the ranges each function relies on are stated in its comment. Key
  generation's rejection sampling of s1 and s2 stays as FIPS 204 defines it (recorded as known).

Proof: the constant-time harness (`impl/tests/ct`, valgrind memcheck over secret-marked inputs), GCC and
Clang: RSA PKCS #1 v1.5 and PSS signing, P-256/P-384 ECDH and ECDSA signing, ML-DSA-44/65/87 signing are
`strict` (no leak, no guard, no known; public only where marked with a reason); ML-DSA key generation is
`marked` (its two known reports). Correctness: the old and the new code compared both ways over Wycheproof and
generated vectors (RSA 109 signing and 626 verification lines, 14 unusual key shapes among them; EC 1,145 ECDH and
988 ECDSA verification lines), ACVP and Wycheproof ML-DSA sets, `std`'s own tests.

### 2. The server's handshake deadline

`TlsStream::server_until(tcp, key, chain, config, deadline_ns, timeout_ms)` bounds the whole server handshake
by a `monotonic_ns` deadline, as `client_until` does the client's (`[Tls-Server-Until]`); a deadline of 0 has
passed; on success the stream's timeouts are `timeout_ms`. `HttpServer.handshake_timeout_ms` (30 s from `bind`
and `bind_tls`; 0 for the per-read bound alone) puts every https connection's handshake under it (`[Https-Bind]`,
`[Http-Accept]`). Behaviour change: an https handshake that takes more than 30 s in all now fails with
`HttpTlsFailure(TlsNetFailure(TimedOut))`.

### 3. Revocation in one call (the owner's option B)

`HttpClient::connect_with_crls(c, addr, server_name)` (`[Http-Connect-With-Crls]`) connects; when status is not
established by a staple or by the lists the configuration holds, it fetches the lists the server's chain names
into `c.tls.crls` (kept for later connections), closes, and connects again verifying with them; when no list is
found the policy decides (`StatusUnknown` if it requires status, the first stream otherwise). Two connections,
not a second verification of the first: the stream keeps neither the stapled response nor a way to re-establish
status, and in either design the client's Finished reaches the server before status is known. OCSP is not
fetched (the responder would learn every site the program visits; it is what browsers have moved away from).

### 4. Three compiler faults

- The types each checked body holds are looked through (fields, payloads, type arguments); the `drop` of every
  `std` type reached, and the own `clone` of every non-generic one, are checked in the rewrite rounds like any
  other function, so a refusal is the ordinary diagnostic at its line. The same change removes the third fault:
  those bodies were never rewritten by `[Coerce-Slice]`, which is why a slice argument gave no type arguments;
  `SecretBytes::clone` and `drop` are back in their plain forms.
- A derived `N::clone` called by its name or named as a value at a type that is not `clone` is refused as
  `clone(&x)` is (`spec/12` `[Clone-Unsatisfied]`, `diag.type-mismatch`). Such a type never had a derived
  `clone`; this is a clarification, not a new rule.
- A refusal found while lowering prints the checker's diagnostic and exits 1 instead of asserting.

The compiler stays decided (`--report-tracking` on `impl/cobc/main.cb`: no run-time tracking); the showcase's
decided programs are the same files before and after; compile cost +1.3% in instructions on TLS programs, none
measurable on small ones.

### 5. `spec/21`'s listings are generated

`impl/tools/spec_listings.py --write` makes each listing equal the current `impl/std` text (the item and the `//`
comments directly above it; `///` and `// trusted:` lines only where a listing shows them); `--check` is a
pre-gate check, so a `std` change that touches a listed function fails until the listing is regenerated. 290
listings were brought up to date; those of `certificate_verify_ok`, `send_plain_alert`, `server_scheme`,
`scheme_of` show their successors; those of `is_credential`, `JsonReader::word`, `toml_date_text` and
`jac_select` were removed with their functions (`jac_select`'s place shows the projective ladder's functions).
Summary lines (the §0 tables, lines annotated with ` -- `) stay written by hand.

### 6. The compile time of an http program (measured, not changed)

Update 221 made an http program's C about 40% larger (7.1 MB against 5.1 MB for a minimal client): OCSP and CRL
parsing, ML-KEM, ML-DSA verification, the policies and the larger handshake, all reachable from the client's
handshake. One cheap candidate was measured: each constant table (CRC-32's 2,048 entries) was written out at
every use, 0.93 MB of the C; written once, GCC's instructions fell by 0.5%. Not worth a compiler change; no other
cut short of restructuring the handshake exists, so none is made.

## What is not in

As D-0348 ruled: pre-hash ML-DSA, ML-KEM-512, LMS and XMSS signing, SLH-DSA, hybrid signatures, TLS 1.2,
resumption, early data; OCSP fetching; FIPS 140-3 self-tests and an external audit (the owner's). ML-DSA key
generation's dependence on the seed is FIPS 204's method. RSA signing is not blinded and building an RSA key is
not constant-time (stated in `[Constant-Time]` and the guide).

## What was measured

| What | Result |
|---|---|
| Constant-time harness (`impl/tests/ct/run.sh`), GCC and Clang | `ct: PASS`; RSA, P-256/P-384, ML-DSA signing `strict`; ML-DSA key generation `marked` (2 known) |
| Cost, instructions (GCC / Clang) | RSA-2048 sign −7% / −19%; RSA key build +7% / +6%; P-256 ECDH and sign +13% to +17%; P-384 sign +12% / +13%; ML-DSA-65 sign −18% / −21%; X25519 unchanged |
| Vectors (`impl/tests/vectors`) | PASS (ML-DSA ACVP 33, Wycheproof 92; ML-KEM, X25519, SHA-3, LMS) |
| New cases, GCC and Clang | `tls_server_deadline_ok`, `http_connect_with_crls_ok`, `clone_derived_named_call_rejected`, `clone_derived_as_value_rejected`, `secret_bytes_held_clone_drop_ok`: pass |
| The Postgres client against real servers, Update 222's compiler, GCC and Clang | PostgreSQL 14 (OpenSSL 3.0.2): P-256, TLS_AES_256_GCM_SHA384, not post-quantum; PostgreSQL 19.0 built against OpenSSL 4.1.1: X25519MLKEM768, the same suite, post-quantum; each server's `pg_stat_ssl` row: TLSv1.3, the same suite (as under Update 221; the pgtest suite not run, the owner's word) |
| The http program's C | 7.1 MB (Update 220: 5.1 MB); tables written once: −0.5% of GCC's instructions |

The gate's run for this Update is named in the commit.
