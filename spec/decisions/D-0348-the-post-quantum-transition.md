# D-0348 — The post-quantum transition: ML-KEM, ML-DSA, LMS verification, SHA-3, secrets cleared, TLS profiles and revocation

Status: decided by the implementer under the owner's delegation of 2026-12-10 (the post-quantum transition in one
Update, fully autonomous; the seven decisions of the one-push plan taken as `stress/pqc/DECISIONS.md` records) and
the instruction of 2026-11-29 (runtime and library work authorised with correctness and safety first; a push leaves
nothing outstanding). The agents' rulings are in `stress/pqc/DECISIONS.md` and the integrator's in
`stress/pqc/i/DECISIONS.md`. Implemented by `CHG-0493`
Kind: Decision (`spec/02-schema.md`)
Depends on: D-0142, D-0151, D-0158, D-0160, D-0161, D-0165, D-0169, D-0171, D-0172, D-0173, D-0180, D-0181,
D-0186, D-0187, D-0206, D-0211, D-0223, D-0232, D-0336, D-0341
Revisits: D-0169's RSA key sizes (generation from 2048 bits, no signature made over SHA-1), D-0172's fixed lists
of what a TLS client offers (now a configuration), D-0186's `TlsStream::server` and `HttpServer::bind_tls` (a
configuration argument), D-0181's `TlsStream::peer_certificate` (`None` on a server's stream), D-0232's
cross-origin rule (the credentials alone were dropped), D-0160's `verify_chain` (a policy argument)
Affects: `spec/21`, `spec/registry/diagnostics.md`, `spec/conformance.md`

## Problem

`std`'s cryptography, X.509 and TLS were classical only. A TLS key exchange recorded today can be decrypted by
whoever later has a large enough quantum computer ("harvest now, decrypt later"), and the signatures of
certificates can then be forged; CNSA 2.0 and the Australian ISM name ML-KEM and ML-DSA for that reason. The
review that preceded this Update (the revised plan's findings F1 to F14) found more beside: no way to choose or
restrict what a TLS endpoint offers; no revocation checking, CRL or OCSP; no client certificates; private keys and
traffic secrets left in freed memory; RSA keys of 1024 bits made on request and signatures made over SHA-1; an
https request redirected to http followed silently, and its headers sent on to another origin; a TLS handshake
that a slow peer could hold for as long as it liked; refusals that sent no alert.

## Decision

Everything the plan listed ships in this Update, each item in its final form (no interim classical-only shapes,
no profile with a check cleared). The four behaviour changes the plan named ship and are recorded here (§8).

### 1. The primitives

- **SHA-3 and SHAKE** (FIPS 202), in `std::crypto::digest`: `sha3_224`, `sha3_256`, `sha3_384`, `sha3_512` (the
  224-bit one kept, as the others), `Shake` (`new128`, `new256`, `absorb`, `squeeze`), `shake128`, `shake256`
  (`[Sha3]`, `[Shake]`). Input after the first squeeze faults (`diag.assert-failed`). A private
  `Shake::squeeze_into` serves the sampling loops without allocating.
- **ML-KEM-768 and ML-KEM-1024** (FIPS 203), in a new submodule `std::crypto::kem` (`rule.stdlib.mlkem`): keys from
  a 64-byte seed, encapsulation with FIPS 203's modulus check, decapsulation with implicit rejection. ML-KEM-512 is
  not offered; the ML-KEM object identifiers are not in `std` (nothing consumes them).
- **ML-DSA-44, -65 and -87** (FIPS 204), the pure form with a context, in `std::crypto::mldsa`
  (`rule.stdlib.mldsa`): hedged and deterministic signing, keys from a 32-byte seed or from the expanded encoding
  (whose `K` no implementation can check; a changed `K` gives a different but valid signer of the same public key).
- **LMS and HSS verification** (RFC 8554, SP 800-208), in `std::crypto::lms` (`rule.stdlib.lms`): SHA-256/256,
  SHA-256/192, SHAKE256/256 and SHAKE256/192, every height and Winternitz width, up to eight levels, one hash and
  length across the levels (SP 800-208 §4). No signing.

The three submodules are new subjects of `std::crypto` (the frozen map, D-0223, allows a module for a subject `std`
did not cover); each is re-exported by `std::crypto` and so by `std`.

### 2. Secrets in memory

- `std::memory` gains `zeroize<T: plain>(slice<T, exclusive>)` and `SecretBytes`, a resource that holds bytes,
  compares them in a time that depends on the lengths alone, and clears them when it ends (`[Zeroize]`,
  `[Secret-Bytes]`, §2m′). Both stand on one std-private function, `secure_zero`, whose volatile stores the C
  compiler may not remove (`[Rawptr-Write-Volatile]`; one row of `spec/21` §0's trusted table). `zeroize_value`
  (a plain value cleared in place) is private to `std`, beside `secure_zero`.
- The key generators return `SecretBytes`: `x25519_private_key`, `p256_private_key`, `ed25519_private_key`,
  `ec_private_key`. The functions that take a private key take `slice<u8, shared>` as before.
- `EcPrivateKey.scalar` and the payload of `Ed25519Private` are `SecretBytes`; a `PrivateKey` is moved, not copied
  (`PrivateKey::clone` copies it); `RsaPrivateKey` is a resource whose destructor overwrites its private exponent,
  primes and CRT values, with an exported `RsaPrivateKey::clone` (the derived `PrivateKey::clone` needs it).
  `MlKemKey` and `MlDsaKey` clear their secret parts.
- `std::tls` clears its traffic and key-schedule secrets, record keys and IVs, Finished keys and ephemeral keys on
  every path (`[Tls-Secrets]`). `Hasher::finish` writes the digest only into the `Vec` it returns and clears the
  state words it reads it from; `Hmac::finish` clears the inner digest (finding Z-1: the last output of a hash was
  left in dead stack frames).
- The extent is stated as it is: the bytes a `SecretBytes`, a key or a stream held are zero when it ends; a copy
  the program made is the program's; copies the C compiler keeps in registers or spilled stack slots are outside
  what a library can promise. `Sha256::finish` and its siblings still return arrays by value (their callers'
  copies are the callers'). `PgUrl.password` stays a `String`. The cost of clearing short inputs is accepted (no
  measurable cost on 400,000 hashes and HMACs, below).

### 3. Floors

- `rsa_generate_key` refuses fewer than 2048 bits (`diag.crypto-length`); keys of any size made elsewhere still
  load, sign and verify.
- `rsa_sign_pkcs1v15` and `rsa_sign_pss` refuse `Sha1` before computing anything: the new diagnostic
  `diag.crypto-disallowed` (`[Crypto-Disallowed]`, NIST SP 800-131A). `sign` reaches it through an RSA scheme
  over `Sha1`, which only a scheme built by hand names. Verification over SHA-1 is unchanged.

### 4. Certificates and revocation

- `CertPolicy` lists the signature schemes accepted on certificates, CRLs and OCSP responses, the least RSA
  modulus, the curves and whether revocation status is required; four profiles: `standard`, `cnsa1`, `cnsa2`
  (ML-DSA-87 alone, status required), `ism` (`[Cert-Policy]`). No profile lists a SHA-1 scheme. `cnsa2`'s
  `min_rsa_bits` is 3072 though it lists no RSA scheme: it matters only to a program that adds one.
- `verify_chain` takes the policy; `verify_chain_with` adds the usage (server or client authentication), a
  `CrlStore` and a stapled OCSP response, and reports whether status was established (`[Verify-Chain-With]`).
- ML-DSA keys and signatures in certificates and PKCS #8 (RFC 9881): the seed, expanded and both forms read; the
  seed form written, and the expanded form for a key read from it alone (it has no seed).
- CRLs (RFC 5280 §5) and OCSP responses (RFC 6960) are parsed and judged (`[Crl-Parse]`, `[Crl-Status]`,
  `[Ocsp-Parse]`, `[Ocsp-Status]`); nothing is fetched by `std::x509`.
- Rulings (B's open points, all as B wrote them): stale revocation data establishes nothing, even when it says
  "revoked" (a stale staple is ignored, so a stale list is too); an entry or list without `nextUpdate` is not
  used; status is required of every certificate below the anchor (a staple covers the leaf, so `cnsa2` with an
  intermediate needs CRLs for it); a delegated OCSP responder's own revocation is not checked and it must be
  issued directly by the certificate's issuer; a root whose key does not verify gives `BadSignature` (was the
  previous reason, usually `UnknownAuthority`); a CRL scope's URIs are compared with the certificate's
  distribution points as text, exactly; the OCSP CertID may be hashed with SHA-1 (identification, not a
  signature), the response's signature follows the policy; `WrongUsage`'s text is "certificate not usable for
  this purpose"; CRL and OCSP signature checks count toward the 100 a chain may make, and at most four delegated
  responders are tried for one response.

### 5. TLS

- A `TlsConfig` says what an endpoint offers and accepts: groups, key shares, suites, schemes, the
  `CertPolicy`, CRLs, whether to ask for status, a staple, a client identity, client roots and whether a client
  certificate is required (`[Tls-Config]`). `TlsStream::client`, `connect` and `server` take one; so do
  `HttpServer::bind_tls` and `PgConnection::connect_with`. Every field and all four profiles are defined at once:
  - `standard()`: X25519MLKEM768, SecP384r1MLKEM1024, ML-KEM-1024, SecP256r1MLKEM768, ML-KEM-768, X25519, P-384,
    P-256 with shares for X25519MLKEM768 and X25519; AES-256-GCM first; ML-DSA, ECDSA, Ed25519, RSA-PSS, and RSA
    PKCS #1 v1.5 last, advertised for certificates only (no handshake is signed with it), with no
    `signature_algorithms_cert` extension; status asked for and reported, not required. Not a compliance profile.
  - `cnsa1()`: P-384, AES-256-GCM, ECDSA P-384 or RSA-PSS SHA-384 (RSA of 3072 bits or more).
  - `cnsa2()`: ML-KEM-1024, AES-256-GCM, ML-DSA-87, status required, `require_client_certificate` (a client asked
    for a certificate with no identity fails with `PolicyRefused` rather than send an empty one).
  - `ism()`: ML-KEM-1024 first, then the hybrids, P-384, P-256; AES-GCM; ML-DSA-87 or -65, ECDSA, RSA-PSS.
- Hybrid and pure ML-KEM groups (`[Tls-Hybrid-Groups]`); the server keeps its own order and spends a
  HelloRetryRequest only to connect at all or to gain post-quantum key exchange, never between two post-quantum
  groups. ML-DSA signatures in the handshake (`[Tls-MlDsa]`). OCSP stapling (`[Tls-Status-Request]`; no
  `status_request` in a CertificateRequest). Client certificates both ways (`[Tls-Client-Certificate]`); a
  server's `peer_certificate` gives the client's certificate when one was asked for and sent, and `peer_chain`
  gives the whole chain (`[Tls-Peer-Chain]`). `TlsStream::info` reports what was negotiated (`[Tls-Info]`).
- `TlsStream::client_until` bounds the whole handshake by a deadline (`[Tls-Client-Until]`).
- Every refusal sends its alert first (`[Tls-Alerts]`); alert 40's text names its three causes; the peer's
  alert is read after a write fails because the peer has gone, in the handshake and in `write`. The handshake's
  limits are Go's: 65,536 bytes a message, 262,144 for Certificate, a record that carries nothing refused, 16
  ChangeCipherSpec records in a row (`[Tls-Limits]`; only records that deliver nothing count; alert 50 for an
  oversized message). New `TlsError::PolicyRefused`.

### 6. HTTP and PostgreSQL

- `HttpClient` gains `tls` (a `TlsConfig`), `https_only` and `allow_insecure_redirect`; an https-to-http redirect
  is `InsecureRedirect` unless allowed, an http URL under `https_only` `InsecureUrl` (`[Http-Insecure-Redirect]`,
  `[Http-Https-Only]`). From the first redirect that leaves the origin the request carries none of the program's
  headers (only those `HttpClient::new` set and the program left unchanged), and a 307 or 308 to another origin
  is followed only for a GET or HEAD without a body (`[Http-Redirect-Cross-Origin]`).
- `Response.url` and `Response.tls`; `HttpConnection::tls_info` and `peer_certificates` (copies)
  (`[Http-Tls-Config]`, `[Http-Peer-Certificates]`).
- `HttpClient::fetch_crl` (bounded in bytes and total time, the program's headers not sent, `https_only` not
  applied) and `fetch_crls` (passes over failures and returns the count added; verifies nothing)
  (`[Http-Fetch-Crl]`).
- `PgConnection::connect_with` takes a configuration; `PgConnection::tls_info`. PostgreSQL over TLS is tested
  against a fake server on loopback (the suite, every push); connections to a real PostgreSQL 14 and to a real
  PostgreSQL 19 that offers X25519MLKEM768, both on loopback, were made by hand for this Update (*What was
  measured*).

### 7. Evidence

- `impl/tests/vectors`: the vendored ACVP, Wycheproof and RFC 8554 sets, trimmed by the script beside them
  (`run.sh --full` runs the originals). ACVP vectors that need private functions are in-module unit tests; ML-DSA
  is driven through the public API only, and its internal-interface and external-mu groups stand on the scratch
  run of B's driver.
- `impl/tests/ct`: valgrind's memcheck over secret-tainted inputs; the generated C is kept and a report inside
  `std` is decided by the C function that holds the line (clang inlines, gcc renames clones); `ct_std_markers.txt`
  lists the ML-DSA functions where FIPS 204 itself decides by a secret-derived value. A skipped run fails unless
  `COBALTC_CT_SKIP_OK=1`.
- `impl/fuzz/interop/suite.sh` (x509, tls, http, zcheck) with `prepare.sh`, against OpenSSL 4.1.1 and Go 1.27.5;
  `impl/fuzz/interop/run.sh` stays the earlier suite under its name. `impl/fuzz/pq.sh` runs `pqfuzz.cb` (ML-KEM,
  ML-DSA, LMS, CRL, OCSP and key rounds) and `tlsfuzz.cb` (shares, Certificate, CertificateRequest, staple), apart
  from `fuzz.cb` because their seeds are minted. The zcheck scan has no "clearing off" control (`secure_zero`
  cannot be replaced from a program); a run with the stream still open shows the scan sees live secrets.
- Cases: 21 new in chapter 21 (four of them `slow:`); two existing cases re-recorded for changed texts
  (`std_error_variants_text_ok`, `x509_name_constraints_paths_ok`); the existing cases that call a changed
  function rewritten, their outputs unchanged (`CHG-0493`).

### 8. The four behaviour changes

`TlsConfig::standard()` offers post-quantum key exchange first (a larger ClientHello); `cnsa2` requires
revocation status; `ism` admits the hybrids after pure ML-KEM; the private-key generators return `SecretBytes`.

### 9. Found while integrating (the compiler unchanged)

`std`'s private names share one namespace (`mldsa_mont_mul`, `mldsa_ntt`, `MlDsaParts`, `TLS_MAX_MESSAGE`); a
private function is visible in its module and those below it, so `zeroize_value` lives in `std.cb`; every
`zeroize` call in `std` names its type argument, and `clone`/`drop` bodies form their slices themselves
(`&self.bytes[0..$]`). Reported for the compiler's list, not changed here: a `clone` or `drop` of `std` that only
the lowering asks for is checked silently after the program is built, so a refusal there surfaces as C that does
not compile or as "a function is lowered but does not check"; a derived clone over a resource with a drop and no
clone stops the compiler with "clone of a type with no clone" instead of a diagnostic; in `std` bodies the type
arguments of a generic call are not inferred from a slice argument.

## Migration from Update 220

Every source-breaking change for an existing program, and its new spelling:

| Old | New |
|---|---|
| `verify_chain(&leaf, &mids, &roots, host, &now)` | `verify_chain(&leaf, &mids, &roots, host, &now, &CertPolicy::standard())` |
| `TlsStream::connect(addr, name, &roots)` | `TlsStream::connect(addr, name, &roots, &TlsConfig::standard())` |
| `TlsStream::client(tcp, name, &roots)` | `TlsStream::client(tcp, name, &roots, &TlsConfig::standard())` |
| `TlsStream::server(tcp, &key, &chain)` | `TlsStream::server(tcp, &key, &chain, &TlsConfig::standard())` |
| `HttpServer::bind_tls(addr, key, chain)` | `HttpServer::bind_tls(addr, key, chain, TlsConfig::standard())` |
| `PgConnection::connect_with(url, &roots, ms)` | `PgConnection::connect_with(url, &roots, ms, &TlsConfig::standard())` |
| `Response { .status, .reason, .headers, .body }` (a literal) | two more fields: `.url = String::new(), .tls = None` |
| `array<u8, 32> k = x25519_private_key();` (also `ed25519_private_key`, `p256_private_key`) | `SecretBytes k = x25519_private_key();` and `SecretBytes::as_slice(&k)` where the bytes are used |
| `Vec<u8> k = ec_private_key(curve);` | `SecretBytes k = ec_private_key(curve);`, `SecretBytes::len(&k)`, `SecretBytes::as_slice(&k)` |
| `EcPrivateKey { .curve, .scalar = vec }`, `&k.scalar` as bytes | `.scalar = SecretBytes::from_slice(&vec)`; `SecretBytes::as_slice(&k.scalar)` |
| `Ed25519Private(array)` | `Ed25519Private(SecretBytes)` (what `ed25519_private_key()` now returns) |
| a `PrivateKey` or an `RsaPrivateKey` copied by assignment or by passing it twice | moved; `PrivateKey::clone(&k)`, `RsaPrivateKey::clone(&k)` copy on purpose |
| a `match` on `PrivateKey` with three arms | a fourth, `MlDsaPrivate(k)`; on `CertKey`: `MlDsaPublic(k)`; on `SignatureScheme`: `MlDsa(p)` |
| a `match` on `TlsError`, `HttpError`, `CertError` naming every variant | new variants: `TlsError::PolicyRefused`; `HttpError::InsecureRedirect`, `InsecureUrl`; `CertError::WeakKey`, `Revoked`, `StatusUnknown` |
| `rsa_generate_key(bits)` with 1024 ≤ bits < 2048 | faults `diag.crypto-length`: 2048 to 8192 |
| `rsa_sign_pkcs1v15(&k, Sha1, d)`, `rsa_sign_pss(&k, Sha1, d)`, `sign(&key, &RsaPkcs1(Sha1), m)` | faults `diag.crypto-disallowed`: sign over `Sha2_256`, `Sha2_384` or `Sha2_512` |
| an `https` → `http` redirect followed by `HttpClient::send` / `http_get` | `Err(InsecureRedirect)` unless `client.allow_insecure_redirect = true` |
| a 307/308 to another origin followed for a request with a body | not followed: the 3xx response is the result |
| request headers sent on to another origin after a redirect | not sent (only `User-Agent`, `Accept-Encoding` as `HttpClient::new` made them) |
| `TlsStream::peer_certificate` on a server's stream: always `None` | the client's certificate when the configuration asked for one and the client sent it |
| TLS behaviour, no source change | the client offers X25519MLKEM768 first (a larger ClientHello); alert 40's text changed; `CertError::WrongUsage`'s text changed |

In the tree, five chapter-21 cases and `showcase/tier11/certcheck.cb` took the policy argument, `x509_keys_ok.cb`
and `certcheck.cb` the new match arms, and the key-generator cases `SecretBytes`; their recorded outputs are
unchanged. `stress/d0166/t_rsa.cb` calls `rsa_generate_key(1024)` and now faults (outside `impl`, left as a record
of its time).

## What is not in

- Pre-hash ML-DSA (HashML-DSA; the ACVP pre-hash groups are skipped), ML-KEM-512, LMS and XMSS signing, SLH-DSA
  (an SLH-DSA certificate is `UnsupportedAlgorithm`), hybrid signatures, TLS 1.2, resumption, early data, FIPS
  140-3 self-tests. An external audit and any FIPS 140-3 submission stay with the owner.
- **RSA signing in constant time, and complete EC point addition.** The constant-time harness records the RSA
  private operation (its reduction by the secret primes and its value-dependent limb counts; it is not blinded)
  and the P-256/P-384 addition's one branch on equal or opposite operands as KNOWN. The patches for both
  (`stress/pqc/a/work/z2_rsa.patch`, `z2_ec.patch`) were not proven and are not landed: left for a later Update on
  the owner's word. `spec/21`'s `[Constant-Time]` and the guide say so.
- **ML-DSA key generation's rejection sampling** of s1 and s2 from the secret seed depends on the seed by FIPS
  204's own method (KNOWN). Signing reports only the loop's decision, the challenge and the kept attempt's hints,
  all published. The ML-DSA targets are `clean`, not `strict`: checked arithmetic leaves fault checks on secret
  values that are never taken.
- **A server-side handshake deadline**: `TlsStream::server` has no `_until` form; its reads and writes wait for
  the stream's timeouts (`HttpServer` sets them).
- OCSP is stapled, not fetched; `fetch_crls` fetches lists but verifies nothing (`verify_chain_with` does).
- `spec/21`'s listings of the bodies are not brought up to date (they were already behind the sources).

## What was measured

The integrator's proofs on the release compiler built from the final sources, GCC and Clang
(`stress/pqc/i/prove2/`):

| Check | Result |
|---|---|
| `std`'s unit tests | 197 of 197 pass, each compiler |
| Vectors (`impl/tests/vectors/run.sh`) | SHA-3 1190, ML-KEM 466, LMS 14 and 35 (every truncation and many changed bytes refused, none wrongly accepted), X25519 518, ML-DSA ACVP 33, ML-DSA Wycheproof 92: all pass, each compiler |
| Constant time (`impl/tests/ct`) | 62 pass, 12 known (RSA PKCS #1 v1.5 and PSS signing, P-256 and P-384 ECDH and signing); no other report |
| Interop (`impl/fuzz/interop/suite.sh`) | x509, tls, http and zcheck pass, each compiler; the earlier `run.sh` 35 of 35 |
| Chapter 21's cases | 427 pass and the 9 `slow:` cases pass, none fails, each compiler |
| Tier 11 showcase | 9 ok |
| Fuzz (`pq.sh`, `run.py`) | the 12 post-quantum and TLS rounds and `der`, `pem`, `http-client`, `tls`: no fault under GCC, Clang and AddressSanitizer |
| The Postgres client against a real server | PostgreSQL 14 on loopback, `sslmode=verify-full`, `TlsConfig::standard()`, once per compiler: `PgConnection::tls_info` gives P-256, TLS_AES_256_GCM_SHA384, not post-quantum, status not checked; the server's `pg_stat_ssl` row for the connection says TLSv1.3 and the same suite |
| The Postgres client against a real server that offers a hybrid group | PostgreSQL 19.0 built from source against OpenSSL 4.1.1 (the distribution's packages link OpenSSL 3.0.2, which has no ML-KEM), `ssl_groups = 'X25519MLKEM768:X25519:prime256v1'`, on loopback, `sslmode=verify-full`, `TlsConfig::standard()`, once per compiler: `PgConnection::tls_info` gives X25519MLKEM768, TLS_AES_256_GCM_SHA384, post-quantum, status not checked (the server staples none); the query over the connection returns the server's `pg_stat_ssl` row (TLSv1.3, the same suite); OpenSSL's own client against the same server negotiates the same group |
| `cobc --report-tracking` | a TLS client and an https server: no run-time tracking |
| Compile time against build 47 | a small program 0.33 s against 0.32 s; `impl/cobc/main.cb` 809 s against 811 s |
| Compile time of a program that uses `std::http` | the guide's http example, a quiet machine: 53 s with GCC and 67 s with Clang, against 43 s and 53 s under Update 220 (8.1 MB of C against 6.2 MB): `std` is compiled with each program, and `std::tls` now brings ML-KEM and ML-DSA with it. The guide's checker allowed an example 60 s to compile and run; it allows 180 s |
| Z-1's cost | 400,000 SHA-256 and HMAC-SHA-384 of 64 bytes: 2.63 to 2.67 s user after, 2.73 to 2.96 s before (three runs each, a shared machine): none measurable |

The gate's runs (the gate profile): 20261211_064051, every unit, green but for two: `guide` (the http example
took longer than the checker's 60 s to compile with Clang: the row above) and `lowering` (a local stress
program still gave an Ed25519 private key as an array: migrated, and decided as before); 20261211_094424,
those two and build, records and bootstrap again: green; 20261211_103434, after the rebase onto Update 220 as
pushed: green. After the push the remote's Windows run failed one case, `http_fetch_crl_ok`, by waiting for ever:
the case named its loopback server `localhost`, which gives `::1` first there, and a refused connection takes
about two seconds to report on Windows, so the two fetches bounded at 400 ms ran out of time before the
listener's address was tried and the case's server waited for connections that never came. The library is as it
was (a bound on a fetch bounds all of it, the addresses tried included); the case now names `127.0.0.1` and its
server stops waiting after 20 s. Passed under GCC, Clang and, as a Windows program, under Wine; the gate's run
for it is named in the commit.
