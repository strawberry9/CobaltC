# CHG-0493 — The post-quantum transition: ML-KEM, ML-DSA, LMS verification, SHA-3, secrets cleared, TLS profiles and revocation

Status: implemented (edition 2026.121102); Update 221
Affects: `spec/21` 4.97.0, `spec/registry/diagnostics.md` 1.81.0, `spec/conformance.md` 3.336.0; `impl/std`
(`std.cb`, `memory.cb`, `random.cb`, `crypto.cb`, `crypto/digest.cb`, `crypto/kdf.cb`, `crypto/aead.cb`,
`crypto/pk.cb`, `crypto/kem.cb` new, `crypto/mldsa.cb` new, `crypto/lms.cb` new, `x509.cb`, `tls.cb`, `http.cb`,
`http/client.cb`, `http/server.cb`, `database.cb`, `database/postgres.cb`), generated from them
(`impl/front/prelude.cb`, `impl/back/std_values.cb`, `impl/cbrt/src/diag_table.h`, `impl/cobc/build_info.cb`);
`impl/tests/vectors` (new), `impl/tests/ct` (new), `impl/fuzz` (`pq.sh`, `pqfuzz.cb`, `tlsfuzz.cb`,
`tls_probe.py` new; `fuzz.cb`), `impl/fuzz/interop` (`suite.sh`, `prepare.sh`, `check_tls.sh`, `check_http.sh`,
`zcheck.sh`, the peers and Go programs new; `run.sh`'s two programs given a configuration); chapter 21's cases;
`showcase/tier11/certcheck.cb`; the guide (`htmlguide/generator/content_c.py`, `content_intro.py`); D-0348.

## Why

D-0348: `std`'s cryptography, X.509 and TLS were classical only, with no revocation, no client certificates, no
choice of what an endpoint offers, secrets left in memory, RSA keys of 1024 bits and signatures over SHA-1 made on
request, and https redirected to http silently. This change makes the post-quantum transition in one Update.

## What changes

| Item | Was | Now |
|---|---|---|
| SHA-3 and SHAKE | — | `sha3_224`/`256`/`384`/`512`, `Shake`, `shake128`, `shake256` (`[Sha3]`, `[Shake]`) |
| key encapsulation | — | ML-KEM-768 and -1024 in `std::crypto::kem` (`rule.stdlib.mlkem`) |
| post-quantum signatures | — | ML-DSA-44/65/87 in `std::crypto::mldsa` (`rule.stdlib.mldsa`); LMS/HSS verification in `std::crypto::lms` (`rule.stdlib.lms`) |
| clearing secrets | nothing cleared; a key was an array or a `Vec` | `zeroize`, `SecretBytes` (`std::memory`, `[Zeroize]`, `[Secret-Bytes]`); the key generators return `SecretBytes`; `EcPrivateKey.scalar` and `Ed25519Private`'s payload are `SecretBytes`; `RsaPrivateKey`, `MlKemKey`, `MlDsaKey` clear themselves; TLS clears its secrets (`[Tls-Secrets]`) |
| `PrivateKey`, `RsaPrivateKey` | copied | moved; `PrivateKey::clone`, `RsaPrivateKey::clone` (new) copy |
| a hash's output after `finish` | left in `Hasher`'s and `Hmac`'s state | written only into the value returned (Z-1) |
| `rsa_generate_key(bits)` | 1024 to 8192 | 2048 to 8192 (`diag.crypto-length`) |
| `rsa_sign_pkcs1v15`, `rsa_sign_pss`, `sign` over `Sha1` | signed | `diag.crypto-disallowed` (new; `[Crypto-Disallowed]`) |
| `verify_chain` | five arguments; no policy | a `CertPolicy` (`[Cert-Policy]`: `standard`, `cnsa1`, `cnsa2`, `ism`); `WeakKey` for a short RSA key |
| certificate status | not checked | `verify_chain_with`: CRLs (`Crl`, `CrlStore`) and a stapled OCSP response (`OcspResponse`); `Revoked`, `StatusUnknown`; `ChainResult.status_checked` |
| ML-DSA in certificates and PKCS #8 | `UnsupportedAlgorithm` | read and written (RFC 9881); `CertKey::MlDsaPublic`, `SignatureScheme::MlDsa`, `PrivateKey::MlDsaPrivate` |
| a root whose key does not verify | the previous reason (usually `UnknownAuthority`) | `BadSignature` |
| `CertError::WrongUsage`'s text | the old wording | "certificate not usable for this purpose" |
| what a TLS client offers and a server accepts | fixed lists: three suites, X25519, P-256, P-384, classical signatures | a `TlsConfig` (`[Tls-Config]`); `standard()` puts X25519MLKEM768 first; `cnsa1`, `cnsa2`, `ism` |
| `TlsStream::client`, `connect`, `server` | no configuration | `&config` last; `Err(PolicyRefused)` (new) for one that permits nothing |
| key exchange | X25519, P-256, P-384 | and X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024, MLKEM768, MLKEM1024 (`[Tls-Hybrid-Groups]`) |
| handshake signatures | ECDSA, RSA-PSS, Ed25519 | and ML-DSA (`[Tls-MlDsa]`) |
| client certificates | a request answered with an empty Certificate; a server never asked | both ways (`[Tls-Client-Certificate]`); `ClientIdentity` |
| `TlsStream::peer_certificate` on a server's stream | always `None` | the client's certificate when asked for and sent; `peer_chain` (new) |
| OCSP stapling | — | `[Tls-Status-Request]` |
| what was negotiated | not reported | `TlsStream::info`, `TlsInfo` (`[Tls-Info]`) |
| a slow peer during the client's handshake | bounded per read and write only | `TlsStream::client_until` bounds the whole handshake |
| refusals | some without an alert; alert 40 a generic text | every one sends its alert (`[Tls-Alerts]`); alert 40's text names its three causes |
| handshake messages and records | a message as long as its length said | 65,536 bytes (262,144 for Certificate), empty records and 16 ChangeCipherSpec in a row refused (`[Tls-Limits]`) |
| `HttpServer::bind_tls` | three arguments | a `TlsConfig` fourth |
| an https-to-http redirect | followed | `Err(InsecureRedirect)` unless `allow_insecure_redirect`; `https_only` makes any http URL `InsecureUrl` |
| a redirect to another origin | `Authorization`, `Proxy-Authorization`, `Cookie` dropped; 307/308 followed with the body | none of the program's headers sent on; a 307/308 followed only for a body-less GET or HEAD (`[Http-Redirect-Cross-Origin]`) |
| `Response` | `status`, `reason`, `headers`, `body` | and `url`, `tls` |
| `HttpConnection` | — | `tls_info`, `peer_certificates` |
| fetching CRLs | — | `HttpClient::fetch_crl`, `fetch_crls` (`[Http-Fetch-Crl]`) |
| `PgConnection::connect_with` | three arguments | a `TlsConfig` fourth; `PgConnection::tls_info` (new) |

D-0348's table *Migration from Update 220* gives the new spelling of each breaking change.

## The specification

- `spec/21` §0: the module map (`crypto::{kem, mldsa, lms}`), the export lists, the signature tables, the
  security profiles (rows for the three new submodules; the RSA private operation and the EC addition's branch
  stated as known exceptions to constant time), the fuzzing and interop paragraph.
- `spec/21` §2m′ (new): `rule.stdlib.memory`, `[Zeroize]`, `[Secret-Bytes]`.
- `spec/21` §2m: `[Sha3]`, `[Shake]`, `[Crypto-Disallowed]`; `[Rsa-Generate]`, `[Crypto-Length]` from 2048 bits;
  `[Rsa-Private-Key]`, `[Rsa-Private-Op]`, `[Constant-Time]`, `[Hasher]`, `[Hmac]`, the generators' `SecretBytes`;
  `rule.stdlib.mlkem`, `rule.stdlib.mldsa`, `rule.stdlib.lms` (new entities).
- `spec/21` §2n: `[Cert-Parse]`, `[Cert-Policy]`, `[Verify-Chain-With]`, `[Verify-Chain]`, `[Crl-Parse]`,
  `[Crl-Status]`, `[Ocsp-Parse]`, `[Ocsp-Status]`, `[Key-Der]`, `[Sign]`.
- `spec/21` §2o: `[Tls-Client]`, `[Tls-Server]`, `[Tls-Error]`, `[Tls-Peer-Certificate]`; new `[Tls-Config]`,
  `[Tls-Hybrid-Groups]`, `[Tls-Info]`, `[Tls-MlDsa]`, `[Tls-Status-Request]`, `[Tls-Client-Certificate]`,
  `[Tls-Peer-Chain]`, `[Tls-Client-Until]`, `[Tls-Alerts]`, `[Tls-Limits]`, `[Tls-Secrets]`.
- `spec/21` §2p: `[Http-Send]`, `[Http-Redirect]`, `[Https-Bind]`; new `[Http-Tls-Config]`,
  `[Http-Peer-Certificates]`, `[Http-Https-Only]`, `[Http-Insecure-Redirect]`, `[Http-Redirect-Cross-Origin]`,
  `[Http-Fetch-Crl]`. §2q: `[Pg-Connect]`.
- `spec/registry/diagnostics.md`: `diag.crypto-disallowed`; `diag.crypto-length`'s RSA sizes.
- `spec/conformance.md`: 21 rows; six changed.

## The `std` API

New: the items of the table above. Private: `secure_zero`, `zeroize_value` (`std.cb`), `Shake::squeeze_into`,
`ml_kem_encapsulate_derand`, `MlKemKey::from_expanded`, `MlKemKey::expanded`, `secret_move` (`crypto.cb`).

## The runtime's entries

None. The runtime's diagnostic table gains `diag.crypto-disallowed` (generated).

## What is left

D-0348's *What is not in*: RSA signing in constant time and complete EC addition (known in the constant-time
harness, their patches not landed), ML-DSA key generation's rejection sampling (inherent), a server-side handshake
deadline, pre-hash ML-DSA, LMS signing, SLH-DSA.

## Verification

D-0348's *What was measured*; the gate: runs 20261211_064051, 20261211_094424 and 20261211_103434, and one after the remote's Windows run (D-0348 says what each gave).
