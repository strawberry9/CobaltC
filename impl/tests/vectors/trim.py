#!/usr/bin/env python3
"""Makes the vendored vector files of this directory (data/*.txt) from the
publishers' files, in the line forms the drivers read.

  trim.py ORIGINALS OUT_DIR          the trimmed sets that are vendored
  trim.py --full ORIGINALS OUT_DIR   every vector, nothing left out

ORIGINALS holds the downloads as MANIFEST names them:
  cavp/sha3/*.rsp, cavp/shake/*.rsp          NIST CAVP SHA-3 and SHAKE, byte-oriented
  acvp/ML-KEM-keyGen-FIPS203.internalProjection.json, acvp/ML-KEM-encapDecap-FIPS203.internalProjection.json,
  acvp/LMS-sigVer-1.0.internalProjection.json,
  acvp/ML-DSA-{keyGen,sigGen,sigVer}-FIPS204.internalProjection.json    NIST ACVP-Server
  wycheproof/mlkem_{768,1024}_{test,encaps_test,keygen_seed_test}.json,
  wycheproof/mldsa_{44,65,87}_{sign_seed,sign_noseed,verify}_test.json, wycheproof/x25519_test.json
  lms/rfc8554.txt, lms/draft-fluhrer-lms-more-parm-sets-15.txt

Only what the public API of std reaches is taken for ML-KEM: keys from seeds,
decapsulation by a seed's key, and the acceptance or refusal of encapsulation
keys. Vectors that need the randomness of an encapsulation or an expanded
decapsulation key (ACVP's encapsulation and decapsulation groups, Wycheproof's
valid encapsulations and semi-expanded keys) are covered by the unittest
blocks inside kem.cb, which reach the private functions.

What trimming leaves out (the full run takes all of it): SHA-3 long messages
after the first three of each file and all but each 25th variable-output
line; of each kind of Wycheproof ML-KEM case all but the first few; of ML-DSA
all but the first two key generations and signings of each parameter set and
kind, one ACVP verification of each stated reason, and one Wycheproof case of
each set of flags (an ML-DSA line carries whole keys and signatures, 5 to 20
kB). For ML-DSA only the external interface is taken: the pre-hash groups
(HashML-DSA is not in std) and the internal-interface and external-mu groups
are not reachable through the public API. An
encapsulation key that a line only compares is written as its SHA3-256
digest (computed here with hashlib), to keep the lines short. Deterministic:
the same input gives the same files."""
import hashlib
import json
import os
import re
import sys

SETS = {"ML-KEM-768": "768", "ML-KEM-1024": "1024"}


def h(x):
    return x.lower() if x else "-"


def digest(hexkey):
    return hashlib.sha3_256(bytes.fromhex(hexkey)).hexdigest()


# ---- SHA-3 and SHAKE (CAVP response files) ----

def rsp_records(path):
    """The (Msg, MD or Output) records of a CAVP response file, with Len where given."""
    rec = {}
    out = []
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("["):
            if "Msg" in rec and ("MD" in rec or "Output" in rec):
                out.append(rec)
            rec = {}
            continue
        m = re.match(r"(\w+) = (\w+)$", line)
        if m:
            rec[m.group(1)] = m.group(2)
    if "Msg" in rec and ("MD" in rec or "Output" in rec):
        out.append(rec)
    return out


def rsp_monte(path):
    seed, lo, hi, outs = None, None, None, []
    for line in open(path):
        m = re.match(r"\[?([\w ()-]+?) = (\w+)\]?$", line.strip())
        if not m:
            continue
        k, v = m.group(1), m.group(2)
        if k in ("Seed", "Msg"):
            seed = v
        elif k in ("MD", "Output"):
            outs.append(v)
        elif k.startswith("Minimum Output Length"):
            lo = int(v) // 8
        elif k.startswith("Maximum Output Length"):
            hi = int(v) // 8
    return seed, lo, hi, outs


def sha3_lines(orig, full):
    lines = []

    def msg_of(r):
        return r["Msg"].lower() if int(r.get("Len", "1")) else "-"

    for bits in (224, 256, 384, 512):
        for kind in ("ShortMsg", "LongMsg"):
            recs = rsp_records(os.path.join(orig, "cavp", "sha3", "SHA3_%d%s.rsp" % (bits, kind)))
            if kind == "LongMsg" and not full:
                recs = recs[:3]
            for r in recs:
                lines.append("sha3_%d %s %s" % (bits, msg_of(r), r["MD"].lower()))
        seed, _, _, outs = rsp_monte(os.path.join(orig, "cavp", "sha3", "SHA3_%dMonte.rsp" % bits))
        lines.append("monte_sha3_%d %s %s" % (bits, seed, " ".join(outs)))
    for bits in (128, 256):
        for kind in ("ShortMsg", "LongMsg", "VariableOut"):
            recs = rsp_records(os.path.join(orig, "cavp", "shake", "SHAKE%d%s.rsp" % (bits, kind)))
            if not full:
                if kind == "LongMsg":
                    recs = recs[:3]
                elif kind == "VariableOut":
                    recs = recs[::25]
            for r in recs:
                msg = r["Msg"].lower() if kind == "VariableOut" else msg_of(r)
                lines.append("shake%d %s %s" % (bits, msg, r["Output"].lower()))
        seed, lo, hi, outs = rsp_monte(os.path.join(orig, "cavp", "shake", "SHAKE%dMonte.rsp" % bits))
        lines.append("monte_shake%d %s %d %d %s" % (bits, seed, lo, hi, " ".join(outs)))
    return lines


# ---- ML-KEM (ACVP, Wycheproof) ----

def kem_lines(orig, full):
    lines = []
    d = json.load(open(os.path.join(orig, "acvp", "ML-KEM-keyGen-FIPS203.internalProjection.json")))
    for g in d["testGroups"]:
        p = SETS.get(g["parameterSet"])
        if p:
            for t in g["tests"]:
                lines.append("keygen %s %s %s acvp-keygen-tc%s" % (p, h(t["d"] + t["z"]), digest(t["ek"]), t["tcId"]))
    d = json.load(open(os.path.join(orig, "acvp", "ML-KEM-encapDecap-FIPS203.internalProjection.json")))
    for g in d["testGroups"]:
        p = SETS.get(g["parameterSet"])
        if p and g["function"] == "encapsulationKeyCheck":
            for t in g["tests"]:
                lines.append("%s %s %s acvp-ekcheck-tc%s" % ("encap_ok" if t["testPassed"] else "encap_bad", p, h(t["ek"]), t["tcId"]))
    for p in ("768", "1024"):
        def load(name):
            dd = json.load(open(os.path.join(orig, "wycheproof", "mlkem_%s_%s.json" % (p, name))))
            for g in dd["testGroups"]:
                for t in g["tests"]:
                    yield t

        seen = {}

        def keep(kind, t, limit):
            """Whether to take this case: the first `limit` of its kind and comment."""
            key = (kind, re.sub(r"\d+", "N", t.get("comment", "")), tuple(t.get("flags", [])))
            seen[key] = seen.get(key, 0) + 1
            return full or seen[key] <= limit

        for t in load("keygen_seed_test"):
            lines.append("keygen %s %s %s wycheproof-keygen-tc%s" % (p, h(t["seed"]), digest(t["ek"]), t["tcId"]))
        for t in load("test"):
            if t["result"] == "valid":
                if keep("decap", t, 4):
                    lines.append("decap %s %s %s %s wycheproof-tc%s" % (p, h(t["seed"]), h(t["c"]), h(t["K"]), t["tcId"]))
            elif keep("decap_bad", t, 3):
                lines.append("decap_bad %s %s %s wycheproof-tc%s" % (p, h(t["seed"]), h(t["c"]), t["tcId"]))
        for t in load("encaps_test"):
            if t["result"] == "valid":
                if keep("encap_ok", t, 4):
                    lines.append("encap_ok %s %s wycheproof-encaps-tc%s" % (p, h(t["ek"]), t["tcId"]))
            elif keep("encap_bad", t, 16 if "ModulusOverflow" in t.get("flags", []) else 6):
                lines.append("encap_bad %s %s wycheproof-encaps-tc%s" % (p, h(t["ek"]), t["tcId"]))
    return lines


# ---- LMS (RFC 8554, the parameter sets' draft, ACVP) ----

PAGE = re.compile(r"^(McGrew, et al\.|RFC 8554|Fluhrer & Dang|Internet-Draft)")
HEAD = re.compile(r"^\s+Test Case (\d+) (Public Key|Message|Signature)\b")


def text_cases(path, label):
    cases = {}
    part = None
    for line in open(path):
        line = line.rstrip("\n")
        if PAGE.match(line):
            continue
        m = HEAD.match(line)
        if m:
            part = cases.setdefault(int(m.group(1)), {}).setdefault(m.group(2), [])
            continue
        if re.match(r"^\s+Test Case \d+ Private Key", line) or re.match(r"^\S", line):
            part = None
            continue
        if part is None:
            continue
        line = line.split("#")[0].split("|")[0]
        words = line.split()
        if words and re.fullmatch(r"(?:[0-9a-f]{2})+", words[-1]) and (len(words) > 1 or line.startswith("      ")):
            part.append(words[-1])
    return ["lms %s %s %s 1 %s-case-%d" % ("".join(c["Public Key"]), "".join(c["Message"]), "".join(c["Signature"]), label, n)
            for n, c in sorted(cases.items())]


def lms_lines(orig):
    lines = text_cases(os.path.join(orig, "lms", "rfc8554.txt"), "rfc8554")
    lines += text_cases(os.path.join(orig, "lms", "draft-fluhrer-lms-more-parm-sets-15.txt"), "draft15")
    d = json.load(open(os.path.join(orig, "acvp", "LMS-sigVer-1.0.internalProjection.json")))
    for g in d["testGroups"]:
        # ACVP gives a bare LMS key and signature: wrapped as a one-level HSS key and signature.
        pub = "00000001" + g["publicKey"].lower()
        for t in g["tests"]:
            reason = re.sub(r"\W+", "-", t.get("reason", ""))
            lines.append("lms %s %s %s %d acvp-tg%s-tc%s-%s" % (pub, h(t["message"]), "00000000" + t["signature"].lower(), 1 if t["testPassed"] else 0, g["tgId"], t["tcId"], reason))
    return lines


# ---- X25519 (Wycheproof) ----

def x25519_lines(orig):
    d = json.load(open(os.path.join(orig, "wycheproof", "x25519_test.json")))
    lines = []
    for g in d["testGroups"]:
        for t in g["tests"]:
            lines.append("%s %s %s %s" % (t["tcId"], t["public"], t["private"], t["shared"]))
    assert len(lines) == d["numberOfTests"]
    return lines


# ---- ML-DSA (ACVP, Wycheproof) ----

DSA_SETS = {"ML-DSA-44": "44", "ML-DSA-65": "65", "ML-DSA-87": "87"}
ZERO32 = "00" * 32


def ml_dsa_lines(orig, full):
    """(ACVP lines, Wycheproof lines). The external interface only: the pre-hash groups (HashML-DSA is not in
    std) and the internal-interface and external-mu groups (not reachable through the public API) are left out."""
    seen = {}

    def keep(key, limit):
        seen[key] = seen.get(key, 0) + 1
        return full or seen[key] <= limit

    def rnd_of(r):
        return "det" if r.lower() == ZERO32 else r.lower()

    acvp = []
    d = json.load(open(os.path.join(orig, "acvp", "ML-DSA-keyGen-FIPS204.internalProjection.json")))
    for g in d["testGroups"]:
        p = DSA_SETS[g["parameterSet"]]
        for t in g["tests"]:
            if keep(("kg", p), 2):
                acvp.append("kg %s %s %s %s acvp-keygen-tc%s" % (p, h(t["seed"]), h(t["pk"]), h(t["sk"]), t["tcId"]))
    d = json.load(open(os.path.join(orig, "acvp", "ML-DSA-sigGen-FIPS204.internalProjection.json")))
    for g in d["testGroups"]:
        if g["preHash"] == "preHash" or g["signatureInterface"] != "external":
            continue
        p = DSA_SETS[g["parameterSet"]]
        for t in g["tests"]:
            rnd = "det" if g["deterministic"] else rnd_of(t["rnd"])
            if keep(("sg", p, g["deterministic"]), 2):
                acvp.append("sg %s exp %s %s %s %s %s ok acvp-siggen-tc%s" % (p, h(t["sk"]), h(t["message"]), h(t["context"]), rnd, h(t["signature"]), t["tcId"]))
    d = json.load(open(os.path.join(orig, "acvp", "ML-DSA-sigVer-FIPS204.internalProjection.json")))
    for g in d["testGroups"]:
        if g["preHash"] == "preHash" or g["signatureInterface"] != "external":
            continue
        p = DSA_SETS[g["parameterSet"]]
        for t in g["tests"]:
            if keep(("sv", p, t.get("reason", "")), 1):
                reason = re.sub(r"\W+", "-", t.get("reason", ""))
                acvp.append("sv %s %s %s %s %s %d acvp-sigver-tc%s-%s" % (p, h(t["pk"]), h(t["message"]), h(t["context"]), h(t["signature"]), 1 if t["testPassed"] else 0, t["tcId"], reason))
    wyche = []
    for p in ("44", "65", "87"):
        for kind in ("sign_seed", "sign_noseed"):
            d = json.load(open(os.path.join(orig, "wycheproof", "mldsa_%s_%s_test.json" % (p, kind))))
            for g in d["testGroups"]:
                keykind = "seed" if kind == "sign_seed" else "exp"
                key = g["privateSeed"] if kind == "sign_seed" else g["privateKey"]
                for t in g["tests"]:
                    flags = t["flags"]
                    if "Internal" in flags:
                        continue
                    if t["result"] == "valid":
                        outcome = "ok"
                    elif "InvalidContext" in flags:
                        outcome = "noctx"
                    elif "IncorrectPrivateKeyLength" in flags or "InvalidPrivateKey" in flags:
                        outcome = "nokey"
                    else:
                        raise SystemExit("unhandled ML-DSA sign case %s %s %s" % (p, kind, t["tcId"]))
                    if keep(("wsg", p, kind, outcome, tuple(flags)), 1):
                        wyche.append("sg %s %s %s %s %s %s %s %s wycheproof-%s-tc%s" % (p, keykind, h(key), h(t["msg"]), h(t.get("ctx", "")), rnd_of(t.get("rnd", ZERO32)), h(t["sig"]), outcome, kind, t["tcId"]))
        d = json.load(open(os.path.join(orig, "wycheproof", "mldsa_%s_verify_test.json" % p)))
        for g in d["testGroups"]:
            for t in g["tests"]:
                if t["result"] not in ("valid", "invalid"):
                    raise SystemExit("unhandled ML-DSA verify result %s" % t["result"])
                if keep(("wsv", p, t["result"], tuple(t["flags"])), 1):
                    wyche.append("sv %s %s %s %s %s %d wycheproof-verify-tc%s" % (p, h(g["publicKey"]), h(t["msg"]), h(t.get("ctx", "")), h(t["sig"]), 1 if t["result"] == "valid" else 0, t["tcId"]))
    return acvp, wyche


def main():
    args = sys.argv[1:]
    full = args[:1] == ["--full"]
    if full:
        args = args[1:]
    if len(args) != 2:
        raise SystemExit(__doc__)
    orig, out = args
    os.makedirs(out, exist_ok=True)
    dsa_acvp, dsa_wyche = ml_dsa_lines(orig, full)
    sets = (("sha3.txt", sha3_lines(orig, full)), ("ml_kem.txt", kem_lines(orig, full)), ("lms.txt", lms_lines(orig)),
            ("x25519.txt", x25519_lines(orig)), ("ml_dsa_acvp.txt", dsa_acvp), ("ml_dsa_wycheproof.txt", dsa_wyche))
    for name, lines in sets:
        with open(os.path.join(out, name), "w") as f:
            f.write("\n".join(lines) + "\n")
        print("%s: %d lines" % (name, len(lines)))


main()
