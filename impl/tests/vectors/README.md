# Vector harness

`run.sh` builds each driver and runs each vector set under gcc and clang, one job at a time, and prints one
PASS/FAIL line per set and compiler, then `vectors: PASS` or `vectors: FAIL (n)`.

| set | driver | file | what |
|---|---|---|---|
| sha3 | sha3_vectors.cb | data/sha3.txt | NIST CAVP SHA-3 and SHAKE, trimmed (all Monte chains kept) |
| ml-kem | ml_kem_vectors.cb | data/ml_kem.txt | NIST ACVP and Wycheproof, in the forms the public API reaches |
| lms | lms_vectors.cb | data/lms.txt | RFC 8554, the more-parm-sets draft, ACVP sigVer |
| lms-self-signed | lms_vectors.cb | data/lms_self.txt | made by lms_selfsign.py; NOT independent |
| x25519 | x25519_vectors.cb | data/x25519.txt | Wycheproof, every case |
| ml-dsa-acvp | ml_dsa_vectors.cb | data/ml_dsa_acvp.txt | NIST ACVP keyGen, sigGen, sigVer: the external interface, trimmed |
| ml-dsa-wycheproof | ml_dsa_vectors.cb | data/ml_dsa_wycheproof.txt | Wycheproof sign (seed and expanded keys) and verify, trimmed |

- `trim.py ORIGINALS OUT_DIR` makes the data files from the publishers' files (layout and hashes in
  MANIFEST); deterministic. `trim.py --full` keeps every vector; `run.sh --full ORIGINALS` runs that.
- The drivers use only the public API. ML-KEM vectors that fix the encapsulation randomness or give an expanded
  decapsulation key cannot be run that way; a few of each are embedded in kem.cb's own `unittest` blocks
  (generated from the ACVP files), and the functions they need stay private. From the published sets the
  harness takes: key generation from the seed (the encapsulation key compared by SHA3-256), decapsulation by a
  key given as its seed (Wycheproof), refused encapsulation keys and wrong lengths, and accepted encapsulation
  keys.
- ML-DSA: only the external interface (ML-DSA.Sign and ML-DSA.Verify with a context) is reachable through the
  public API, so the pre-hash groups (HashML-DSA is not in `std`) and the internal-interface and external-mu
  groups are left out. A deterministic signing vector must give the published signature byte for byte; a hedged
  one fixes randomness the public API does not take, so its published signature is verified and a fresh hedged
  signature is made and verified. mldsa.cb's own `unittest` blocks cover the arithmetic.
- `COBC` names the compiler (default `impl/target/release/cobc`). A run of the vendored sets takes several
  minutes, most of it the self-signed LMS set (chains of up to 8 levels with every truncation).
- Windows: run.sh is a bash script; the drivers themselves are portable (they read a file and print).
