#!/usr/bin/env python3
"""Writes LMS/HSS test lines (the form of lms_vectors.py) made by a signer
written here from RFC 8554 with Python's hashlib. NOT independent evidence of
correctness (same reader of the RFC as lms.cb): it exercises what the
published vectors do not reach, namely every LM-OTS type, HSS chains of 3 to
8 levels, the refusal of 9 levels and of levels with different hashes.
Deterministic. Usage: lms_selfsign.py OUT_FILE"""
import hashlib
import struct
import sys

D_PBLC, D_MESG, D_LEAF, D_INTR = b"\x80\x80", b"\x81\x81", b"\x82\x82", b"\x83\x83"


def H(shake, n, data):
    if shake:
        return hashlib.shake_256(data).digest(n)
    return hashlib.sha256(data).digest()[:n]


def ots(t):
    fam, w = (t - 1) // 4, 1 << ((t - 1) % 4)
    n = 24 if fam in (1, 3) else 32
    p, ls = {(32, 1): (265, 7), (32, 2): (133, 6), (32, 4): (67, 4), (32, 8): (34, 0),
             (24, 1): (200, 8), (24, 2): (101, 6), (24, 4): (51, 4), (24, 8): (26, 0)}[(n, w)]
    return fam >= 2, n, w, p, ls


def lms(t):
    fam = (t - 5) // 5
    return fam >= 2, (24 if fam in (1, 3) else 32), 5 + 5 * ((t - 5) % 5)


def coef(s, i, w):
    return (s[i * w // 8] >> (8 - (w * (i % (8 // w)) + w))) & ((1 << w) - 1)


def cksm(q, n, w, ls):
    return (sum((1 << w) - 1 - coef(q, i, w) for i in range(n * 8 // w)) << ls) & 0xFFFF


class Tree:
    def __init__(self, lms_type, ots_type, seed, ident):
        self.lt, self.ot, self.seed, self.I = lms_type, ots_type, seed, ident
        self.shake, self.n, self.w, self.p, self.ls = ots(ots_type)
        _, self.m, self.h = lms(lms_type)
        self.T = {}
        for q in range(1 << self.h):
            k = hashlib.sha256()
            zs = []
            for i in range(self.p):
                x = self.x(q, i)
                for j in range((1 << self.w) - 1):
                    x = H(self.shake, self.n, self.I + struct.pack(">IHB", q, i, j) + x)
                zs.append(x)
            K = H(self.shake, self.n, self.I + struct.pack(">I", q) + D_PBLC + b"".join(zs))
            r = (1 << self.h) + q
            self.T[r] = H(self.shake, self.m, self.I + struct.pack(">I", r) + D_LEAF + K)
        for r in range((1 << self.h) - 1, 0, -1):
            self.T[r] = H(self.shake, self.m, self.I + struct.pack(">I", r) + D_INTR + self.T[2 * r] + self.T[2 * r + 1])

    def x(self, q, i):
        return H(self.shake, self.n, self.I + struct.pack(">IHB", q, i, 0xFF) + self.seed)

    def public(self):
        return struct.pack(">II", self.lt, self.ot) + self.I + self.T[1]

    def sign(self, q, msg):
        C = H(self.shake, self.n, b"C" + self.seed + struct.pack(">I", q))
        Q = H(self.shake, self.n, self.I + struct.pack(">I", q) + D_MESG + C + msg)
        qc = Q + struct.pack(">H", cksm(Q, self.n, self.w, self.ls))
        ys = []
        for i in range(self.p):
            x = self.x(q, i)
            for j in range(coef(qc, i, self.w)):
                x = H(self.shake, self.n, self.I + struct.pack(">IHB", q, i, j) + x)
            ys.append(x)
        sig = struct.pack(">II", q, self.ot) + C + b"".join(ys) + struct.pack(">I", self.lt)
        r = (1 << self.h) + q
        while r > 1:
            sig += self.T[r ^ 1]
            r //= 2
        return sig


def hss(trees, qs, msg, levels=None):
    """The HSS public key and signature of msg under a chain of trees, leaf qs[i] used at level i."""
    pub = struct.pack(">I", levels if levels is not None else len(trees)) + trees[0].public()
    sig = struct.pack(">I", len(trees) - 1)
    for i in range(len(trees) - 1):
        sig += trees[i].sign(qs[i], trees[i + 1].public()) + trees[i + 1].public()
    sig += trees[-1].sign(qs[-1], msg)
    return pub, sig


def tree(lt, ot, tag):
    seed = hashlib.sha256(b"seed" + tag).digest()
    ident = hashlib.sha256(b"I" + tag).digest()[:16]
    return Tree(lt, ot, seed, ident)


def main():
    lines = []

    def emit(pub, msg, sig, want, label):
        lines.append("lms %s %s %s %d self-%s" % (pub.hex(), msg.hex() or "-", sig.hex(), want, label))

    h5 = {0: 5, 1: 10, 2: 15, 3: 20}
    small = {}
    for ot in range(1, 17):
        fam = (ot - 1) // 4
        t = tree(h5[fam], ot, b"single%d" % ot)
        small[ot] = t
        pub, sig = hss([t], [(7 * ot) % 32], b"message for LM-OTS type %d" % ot)
        emit(pub, b"message for LM-OTS type %d" % ot, sig, 1, "ots%d-h5" % ot)
    # Taller trees with the cheap widths.
    t = tree(6, 1, b"h10w1")
    pub, sig = hss([t], [1023], b"")
    emit(pub, b"", sig, 1, "sha256-n32-w1-h10-last-leaf-empty-message")
    t = tree(0x15, 14, b"h10w2shake")
    pub, sig = hss([t], [0], b"x" * 1000)
    emit(pub, b"x" * 1000, sig, 1, "shake-n24-w2-h10-first-leaf")
    # Chains: 3, 5 and 8 levels in one family, widths mixed.
    for fam, name in ((0, "sha256-n32"), (1, "sha256-n24"), (2, "shake-n32"), (3, "shake-n24")):
        ots_types = [4 * fam + 4, 4 * fam + 3, 4 * fam + 4, 4 * fam + 2, 4 * fam + 4, 4 * fam + 1, 4 * fam + 4, 4 * fam + 3]
        chain = [small[o] for o in ots_types]
        for levels in (3, 5, 8):
            if levels != 8 and fam in (1, 2):
                continue
            c = chain[:levels]
            msg = b"chain of %d" % levels
            pub, sig = hss(c, [(3 * i + levels) % 32 for i in range(levels)], msg)
            emit(pub, msg, sig, 1, "%s-levels%d" % (name, levels))
    # Nine levels are refused, though each signature in the chain is good.
    chain9 = [small[4]] * 9
    pub, sig = hss(chain9, list(range(9)), b"nine")
    emit(pub, b"nine", sig, 0, "levels9-refused")
    # Levels of different hashes or lengths are refused (SP 800-208).
    for a, b in ((4, 8), (4, 12), (8, 16), (12, 16)):
        pub, sig = hss([small[a], small[b]], [1, 2], b"mixed")
        emit(pub, b"mixed", sig, 0, "mixed-levels-ots%d-ots%d-refused" % (a, b))
    # A tree whose one-time type is of another hash than its tree type is refused.
    odd = tree(5, 8, b"oddpair")
    pub, sig = hss([odd], [3], b"odd")
    emit(pub, b"odd", sig, 0, "ots-n24-under-lms-m32-refused")
    # The level count must match on both sides.
    pub, sig = hss([small[4], small[3]], [1, 2], b"count", levels=3)
    emit(pub, b"count", sig, 0, "levels3-key-with-nspk1-refused")
    pub, sig = hss([small[4]], [1], b"count", levels=2)
    emit(pub, b"count", sig, 0, "levels2-key-with-nspk0-refused")
    # A leaf number beyond the tree.
    pub, sig = hss([small[4]], [5], b"leaf")
    sig = sig[:4] + struct.pack(">I", 32) + sig[8:]
    emit(pub, b"leaf", sig, 0, "leaf-number-32-of-h5-refused")
    open(sys.argv[1], "w").write("\n".join(lines) + "\n")


main()
