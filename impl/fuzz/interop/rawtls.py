#!/usr/bin/env python3
"""Raw-record tests for a TLS 1.3 endpoint on the loopback: framing, size bounds, useless
records, key-share validation, and the alert each must end in.

It ports and extends the audit's raw.py for the bounds of the handshake reader (plan item T1)
and the key-share negatives (T3). It needs only the Python standard library: X25519,
ChaCha20-Poly1305 and HKDF-SHA256 are written out below so that it can complete a handshake
(TLS_CHACHA20_POLY1305_SHA256 with X25519) and look at what comes back under encryption.
It never verifies a certificate: it is a test driver, not a TLS implementation to use.

  rawtls.py client PORT [--expect std|observe] [--only NAME,...] [--pid PID]
            [--mlkem768 PUB.der] [--mlkem1024 PUB.der] [--echo]
      Runs each case against the server on 127.0.0.1:PORT (one connection per case; the server
      must accept that many). --expect std checks the outcomes std::tls must give (the plan's
      limits and alerts); observe (the default) only prints them. --pid adds the 16 MiB
      memory case, reading the server's resident size from /proc. --mlkem768/--mlkem1024 give
      valid ML-KEM encapsulation keys (the last 1184/1568 bytes of the file are used), which
      the hybrid-share negatives need; without them those cases are skipped. --echo says the
      server answers a line with "echo <line>" (the interop tls_server); otherwise it is
      expected to answer an HTTP/1.0 GET (openssl s_server -www).

      With --chain FILE.pem --key RSAKEY [--openssl PROGRAM] it runs one case instead, against
      a server that asks for a client certificate: the chain, and a CertificateVerify that
      verifies but names rsa_pkcs1_sha256, a scheme no TLS 1.3 handshake may be signed with
      (signed by the openssl program); std: alert 47.

  rawtls.py server CASE [--port PORT] [--expect std|observe] [--cert FILE.pem]
                        [--chain FILE.pem --key RSAKEY [--openssl PROGRAM]]
      Listens on 127.0.0.1 (prints "port N"), serves ONE connection as CASE says, and reports
      what the client under test did. `rawtls.py server list` names the cases. The client must
      send an X25519 share and offer TLS_CHACHA20_POLY1305_SHA256 for the cases that go past
      the ServerHello (std's `standard` profile, default OpenSSL and Go with -groups X25519).

  rawtls.py selftest
      Checks the built-in X25519, ChaCha20-Poly1305 and HKDF against the RFC vectors.

Exit status: 0 when every checked case held (always 0 for observe), 1 otherwise.
"""
import hashlib, hmac, os, socket, struct, sys, time

# ---------------------------------------------------------------- primitives

P25519 = 2 ** 255 - 19


def x25519(k, u):
    k = bytearray(k)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    k = int.from_bytes(k, "little")
    x1 = int.from_bytes(u, "little") & ((1 << 255) - 1)
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in range(254, -1, -1):
        kt = (k >> t) & 1
        if swap ^ kt:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = kt
        a, b = (x2 + z2) % P25519, (x2 - z2) % P25519
        aa, bb = a * a % P25519, b * b % P25519
        e = (aa - bb) % P25519
        c, d = (x3 + z3) % P25519, (x3 - z3) % P25519
        da, cb = d * a % P25519, c * b % P25519
        x3 = (da + cb) ** 2 % P25519
        z3 = x1 * (da - cb) ** 2 % P25519
        x2 = aa * bb % P25519
        z2 = e * (aa + 121665 * e) % P25519
    if swap:
        x2, x3, z2, z3 = x3, x2, z3, z2
    return (x2 * pow(z2, P25519 - 2, P25519) % P25519).to_bytes(32, "little")


def x25519_base(k):
    return x25519(k, (9).to_bytes(32, "little"))


def _rotl(v, n):
    return ((v << n) & 0xFFFFFFFF) | (v >> (32 - n))


def _chacha_block(key, counter, nonce):
    s = list(struct.unpack("<16I", b"expand 32-byte k" + key + struct.pack("<I", counter) + nonce))
    w = s[:]

    def qr(a, b, c, d):
        w[a] = (w[a] + w[b]) & 0xFFFFFFFF; w[d] = _rotl(w[d] ^ w[a], 16)
        w[c] = (w[c] + w[d]) & 0xFFFFFFFF; w[b] = _rotl(w[b] ^ w[c], 12)
        w[a] = (w[a] + w[b]) & 0xFFFFFFFF; w[d] = _rotl(w[d] ^ w[a], 8)
        w[c] = (w[c] + w[d]) & 0xFFFFFFFF; w[b] = _rotl(w[b] ^ w[c], 7)

    for _ in range(10):
        qr(0, 4, 8, 12); qr(1, 5, 9, 13); qr(2, 6, 10, 14); qr(3, 7, 11, 15)
        qr(0, 5, 10, 15); qr(1, 6, 11, 12); qr(2, 7, 8, 13); qr(3, 4, 9, 14)
    return struct.pack("<16I", *[(w[i] + s[i]) & 0xFFFFFFFF for i in range(16)])


def _chacha_xor(key, counter, nonce, data):
    out = bytearray()
    for i in range(0, len(data), 64):
        block = _chacha_block(key, counter + i // 64, nonce)
        out += bytes(a ^ b for a, b in zip(data[i:i + 64], block))
    return bytes(out)


def _poly1305(key, msg):
    r = int.from_bytes(key[:16], "little") & 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF
    s = int.from_bytes(key[16:], "little")
    acc, p = 0, (1 << 130) - 5
    for i in range(0, len(msg), 16):
        acc = (acc + int.from_bytes(msg[i:i + 16] + b"\x01", "little")) * r % p
    return ((acc + s) & ((1 << 128) - 1)).to_bytes(16, "little")


def _pad16(b):
    return b + b"\x00" * (-len(b) % 16)


def aead_seal(key, nonce, aad, plain):
    otk = _chacha_block(key, 0, nonce)[:32]
    ct = _chacha_xor(key, 1, nonce, plain)
    tag = _poly1305(otk, _pad16(aad) + _pad16(ct) + struct.pack("<QQ", len(aad), len(ct)))
    return ct + tag


def aead_open(key, nonce, aad, sealed):
    if len(sealed) < 16:
        return None
    ct, tag = sealed[:-16], sealed[-16:]
    otk = _chacha_block(key, 0, nonce)[:32]
    want = _poly1305(otk, _pad16(aad) + _pad16(ct) + struct.pack("<QQ", len(aad), len(ct)))
    if not hmac.compare_digest(tag, want):
        return None
    return _chacha_xor(key, 1, nonce, ct)


def hkdf_extract(salt, ikm):
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def hkdf_expand_label(secret, label, context, length):
    info = struct.pack(">H", length) + bytes([6 + len(label)]) + b"tls13 " + label + bytes([len(context)]) + context
    out, t, i = b"", b"", 1
    while len(out) < length:
        t = hmac.new(secret, t + info + bytes([i]), hashlib.sha256).digest()
        out += t
        i += 1
    return out[:length]


def sha256(b):
    return hashlib.sha256(b).digest()


def selftest():
    k = bytes.fromhex("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4")
    u = bytes.fromhex("e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c")
    assert x25519(k, u).hex() == "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552", "x25519"
    key = bytes(range(0x80, 0xA0))
    nonce = bytes.fromhex("070000004041424344454647")
    aad = bytes.fromhex("50515253c0c1c2c3c4c5c6c7")
    pt = b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, sunscreen would be it."
    sealed = aead_seal(key, nonce, aad, pt)
    assert sealed[-16:].hex() == "1ae10b594f09e26a7e902ecbd0600691", "chacha20-poly1305 tag"
    assert sealed[:16].hex() == "d31a8d34648e60db7b86afbc53ef7ec2", "chacha20-poly1305 ciphertext"
    assert aead_open(key, nonce, aad, sealed) == pt, "chacha20-poly1305 open"
    # RFC 8448 §3: the early secret and the first "derived".
    early = hkdf_extract(b"\x00" * 32, b"\x00" * 32)
    assert early.hex() == "33ad0a1c607ec03b09e6cd9893680ce210adf300aa1f2660e1b22e10f170f92a", "hkdf extract"
    d = hkdf_expand_label(early, b"derived", sha256(b""), 32)
    assert d.hex() == "6f2615a108c702c5678f54fc9dbab69716c076189c48250cebeac3576c3611ba", "hkdf expand label"
    print("selftest: ok")


# ---------------------------------------------------------------- TLS pieces

HRR_RANDOM = bytes.fromhex("cf21ad74e59a6111be1d8c021e65b891c2a211167abb8c5e079e09e2c8a8339c")
SUITE = 0x1303
ALERT_NAMES = {0: "close_notify", 10: "unexpected_message", 20: "bad_record_mac", 22: "record_overflow",
               40: "handshake_failure", 42: "bad_certificate", 43: "unsupported_certificate", 45: "certificate_expired",
               46: "certificate_unknown", 47: "illegal_parameter", 48: "unknown_ca", 50: "decode_error",
               51: "decrypt_error", 70: "protocol_version", 80: "internal_error", 109: "missing_extension",
               116: "certificate_required"}


def ext(kind, data):
    return struct.pack(">HH", kind, len(data)) + data


def hs_msg(kind, body):
    return bytes([kind]) + struct.pack(">I", len(body))[1:] + body


def record(kind, data, version=0x0303):
    return bytes([kind]) + struct.pack(">HH", version, len(data)) + data


def records(msg, frag=16384, kind=22):
    return b"".join(record(kind, msg[i:i + frag]) for i in range(0, len(msg), frag))


class Keys:
    def __init__(self, secret):
        self.secret = secret
        self.key = hkdf_expand_label(secret, b"key", b"", 32)
        self.iv = hkdf_expand_label(secret, b"iv", b"", 12)
        self.seq = 0

    def nonce(self):
        n = bytearray(self.iv)
        for i in range(8):
            n[4 + i] ^= (self.seq >> (56 - 8 * i)) & 0xFF
        return bytes(n)

    def seal(self, kind, content):
        inner = content + bytes([kind])
        header = b"\x17\x03\x03" + struct.pack(">H", len(inner) + 16)
        out = header + aead_seal(self.key, self.nonce(), header, inner)
        self.seq += 1
        return out

    def open(self, header, body):
        plain = aead_open(self.key, self.nonce(), header, body)
        if plain is None:
            return None
        self.seq += 1
        plain = plain.rstrip(b"\x00")
        return plain[-1], plain[:-1]


class Schedule:
    """The TLS 1.3 key schedule over SHA-256."""

    def __init__(self, shared):
        early = hkdf_extract(b"\x00" * 32, b"\x00" * 32)
        derived = hkdf_expand_label(early, b"derived", sha256(b""), 32)
        self.hs = hkdf_extract(derived, shared)

    def handshake(self, transcript):
        th = sha256(transcript)
        self.c_hs = hkdf_expand_label(self.hs, b"c hs traffic", th, 32)
        self.s_hs = hkdf_expand_label(self.hs, b"s hs traffic", th, 32)

    def application(self, transcript):
        th = sha256(transcript)
        derived = hkdf_expand_label(self.hs, b"derived", sha256(b""), 32)
        master = hkdf_extract(derived, b"\x00" * 32)
        return hkdf_expand_label(master, b"c ap traffic", th, 32), hkdf_expand_label(master, b"s ap traffic", th, 32)

    @staticmethod
    def finished(secret, transcript):
        key = hkdf_expand_label(secret, b"finished", b"", 32)
        return hmac.new(key, sha256(transcript), hashlib.sha256).digest()


def recv_exact(s, n):
    out = b""
    while len(out) < n:
        part = s.recv(n - len(out))
        if not part:
            return out
        out += part
    return out


def read_record(s):
    """(kind, header, body), or None when the peer closed."""
    h = recv_exact(s, 5)
    if len(h) < 5:
        return None
    n = struct.unpack(">H", h[3:])[0]
    b = recv_exact(s, n)
    if len(b) < n:
        return None
    return h[0], h, b


def describe_alert(body):
    if len(body) != 2:
        return "alert (malformed)"
    return "alert %d %s" % (body[1], ALERT_NAMES.get(body[1], "?"))


def outcome(s, keys=None, wait=8.0):
    """What the peer does next: 'ServerHello', 'alert N name', 'closed', 'no reply', ...
    With `keys`, records of type 23 are opened with them (several may be tried in turn)."""
    s.settimeout(wait)
    try:
        while True:
            r = read_record(s)
            if r is None:
                return "closed"
            kind, header, body = r
            if kind == 20:
                continue
            if kind == 21:
                return describe_alert(body)
            if kind == 22:
                if body[:1] == b"\x02":
                    return "HelloRetryRequest" if body[6:38] == HRR_RANDOM else "ServerHello"
                return "handshake message %d" % body[0] if body else "empty handshake record"
            if kind == 23:
                for k in (keys or []):
                    got = k.open(header, body)
                    if got is not None:
                        ikind, content = got
                        if ikind == 21:
                            return describe_alert(content) + " (encrypted)"
                        if ikind == 23:
                            return "data %r" % content[:40]
                        if ikind == 22:
                            # A post-handshake message (a ticket): keep reading.
                            break
                else:
                    return "encrypted record (%d bytes)" % len(body)
                continue
            return "record type %d" % kind
    except socket.timeout:
        return "no reply in %g s" % wait
    except ConnectionError as e:
        return "closed (%s)" % type(e).__name__


SIGALGS = [0x0403, 0x0503, 0x0804, 0x0805, 0x0806, 0x0807, 0x0904, 0x0905, 0x0906]


def client_hello(shares, groups=None, pad=0, exact=None, suites=(SUITE, 0x1301, 0x1302)):
    """A ClientHello offering `shares` [(group, bytes)]; `pad` bytes of padding extension, or
    padded so that the whole message body is `exact` bytes."""
    groups = groups or [g for g, _ in shares]

    def build(padding):
        exts = ext(0x002b, b"\x02\x03\x04")
        exts += ext(0x000a, struct.pack(">H", 2 * len(groups)) + b"".join(struct.pack(">H", g) for g in groups))
        exts += ext(0x000d, struct.pack(">H", 2 * len(SIGALGS)) + b"".join(struct.pack(">H", a) for a in SIGALGS))
        ks = b"".join(struct.pack(">HH", g, len(k)) + k for g, k in shares)
        exts += ext(0x0033, struct.pack(">H", len(ks)) + ks)
        exts += ext(0x0000, struct.pack(">HBH", 12, 0, 9) + b"localhost")
        if padding is not None:
            exts += ext(0x0015, b"\x00" * padding)
        body = b"\x03\x03" + os.urandom(32) + b"\x20" + os.urandom(32)
        body += struct.pack(">H", 2 * len(suites)) + b"".join(struct.pack(">H", c) for c in suites) + b"\x01\x00"
        return body + struct.pack(">H", len(exts)) + exts

    if exact is not None:
        base = len(build(0))
        body = build(exact - base)
        assert len(body) == exact
    else:
        body = build(pad if pad else None)
    return hs_msg(1, body)


class Handshaker:
    """Reads handshake messages out of plaintext or encrypted records."""

    def __init__(self, sock):
        self.s = sock
        self.buf = b""
        self.transcript = b""
        self.alert = None

    def next(self, keys=None):
        while len(self.buf) < 4 or len(self.buf) < 4 + int.from_bytes(self.buf[1:4], "big"):
            r = read_record(self.s)
            if r is None:
                return None
            kind, header, body = r
            if kind == 20:
                continue
            if kind == 21:
                self.alert = describe_alert(body)
                return None
            if kind == 23 and keys is not None:
                got = keys.open(header, body)
                if got is None:
                    self.alert = "record did not open"
                    return None
                kind, body = got
                if kind == 21:
                    self.alert = describe_alert(body) + " (encrypted)"
                    return None
            if kind != 22:
                self.alert = "unexpected record type %d" % kind
                return None
            self.buf += body
        n = 4 + int.from_bytes(self.buf[1:4], "big")
        msg, self.buf = self.buf[:n], self.buf[n:]
        self.transcript += msg
        return msg


def pem_certificates(path):
    """The DER certificates of a PEM file, in its order."""
    import base64
    out = []
    for part in open(path).read().split("-----BEGIN CERTIFICATE-----")[1:]:
        out.append(base64.b64decode("".join(part.split("-----END CERTIFICATE-----")[0].split())))
    return out


def certificate_msg(context, chain):
    entries = b"".join(struct.pack(">I", len(c))[1:] + c + b"\x00\x00" for c in chain)
    return hs_msg(11, bytes([len(context)]) + context + struct.pack(">I", len(entries))[1:] + entries)


def pkcs1_verify_msg(openssl, key, who, transcript):
    """A CertificateVerify that names rsa_pkcs1_sha256 (0x0401), which TLS 1.3 does not allow for a
    handshake signature, over the right content and with a signature that verifies: the scheme is
    the only thing wrong with it. Signed by the openssl program with the RSA key in `key`."""
    import subprocess
    content = b" " * 64 + b"TLS 1.3, " + who + b" CertificateVerify\x00" + sha256(transcript)
    code, more = 0x0401, []
    if os.environ.get("RAWTLS_CONTROL") == "pss":
        # The control: the same message under rsa_pss_rsae_sha256, which must be accepted.
        code, more = 0x0804, ["-pkeyopt", "rsa_padding_mode:pss", "-pkeyopt", "rsa_pss_saltlen:digest"]
    sig = subprocess.run([openssl, "pkeyutl", "-sign", "-inkey", key, "-rawin", "-digest", "sha256"] + more,
                         input=content, stdout=subprocess.PIPE, check=True).stdout
    return hs_msg(15, struct.pack(">HH", code, len(sig)) + sig)


class Client:
    """A minimal TLS 1.3 client: X25519, TLS_CHACHA20_POLY1305_SHA256, no certificate check."""

    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.s.settimeout(10)
        self.error = None

    def handshake(self, stop_before_finished=False, ccs=1, identity=None):
        """`identity`: (openssl, key file, chain) to answer a CertificateRequest with that chain
        and a CertificateVerify under rsa_pkcs1_sha256."""
        priv = os.urandom(32)
        ch = client_hello([(0x001d, x25519_base(priv))], suites=(SUITE,))
        self.s.sendall(records(ch))
        h = Handshaker(self.s)
        h.transcript = ch
        sh = h.next()
        if sh is None:
            self.error = h.alert or "closed before ServerHello"
            return False
        if sh[6:38] == HRR_RANDOM:
            self.error = "HelloRetryRequest (the server will not take an X25519 share)"
            return False
        at = 39 + sh[38]
        suite = struct.unpack(">H", sh[at:at + 2])[0]
        at += 3
        end = at + 2 + struct.unpack(">H", sh[at:at + 2])[0]
        at += 2
        share = None
        while at + 4 <= end:
            kind, n = struct.unpack(">HH", sh[at:at + 4])
            if kind == 0x0033:
                share = sh[at + 8:at + 4 + n]
            at += 4 + n
        if suite != SUITE or share is None or len(share) != 32:
            self.error = "the server chose suite 0x%04x (this driver has only 0x1303)" % suite
            return False
        sched = Schedule(x25519(priv, share))
        sched.handshake(h.transcript)
        self.server_hs, self.client_hs = Keys(sched.s_hs), Keys(sched.c_hs)
        self.messages = []
        request_context = None
        while True:
            before = h.transcript
            m = h.next(self.server_hs)
            if m is None:
                self.error = h.alert or "closed during the server's flight"
                return False
            self.messages.append(m[0])
            if m[0] == 13:
                request_context = m[5:5 + m[4]]
            if m[0] == 20:
                if m[4:] != Schedule.finished(sched.s_hs, before):
                    self.error = "the server's Finished does not verify"
                    return False
                break
        c_ap, s_ap = sched.application(h.transcript)
        # After its Finished a server writes under its application keys, alerts included.
        self.server_ap = Keys(s_ap)
        if stop_before_finished:
            return True
        mine = b""
        if request_context is not None and identity is not None:
            cert = certificate_msg(request_context, identity[2])
            h.transcript += cert
            for at in range(0, len(cert), 16000):
                mine += self.client_hs.seal(22, cert[at:at + 16000])
            verify = pkcs1_verify_msg(identity[0], identity[1], b"client", h.transcript)
            h.transcript += verify
            mine += self.client_hs.seal(22, verify)
        elif request_context is not None:
            cert = hs_msg(11, bytes([len(request_context)]) + request_context + b"\x00\x00\x00")
            h.transcript += cert
            mine += self.client_hs.seal(22, cert)
        fin = hs_msg(20, Schedule.finished(sched.c_hs, h.transcript))
        mine += self.client_hs.seal(22, fin)
        self.send, self.recv = Keys(c_ap), Keys(s_ap)
        self.s.sendall(b"\x14\x03\x03\x00\x01\x01" * ccs + mine)
        return True

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


# ---------------------------------------------------------------- client-side cases

def rss(pid):
    for line in open("/proc/%s/status" % pid):
        if line.startswith("VmRSS"):
            return int(line.split()[1])
    return 0


def run_client(port, expect, only, pid, mlkem768, mlkem1024, echo, identity=None):
    results = []
    if identity is not None:
        # One case, for a server that asks for a client certificate (run it with client_roots=
        # and the RSA family): the chain is good, the signature verifies, the scheme is PKCS#1.
        c = Client(port)
        if c.handshake(identity=identity):
            got = 13 in c.messages and outcome(c.s, [c.recv, c.server_hs]) or "the server sent no CertificateRequest"
        else:
            got = "handshake: " + c.error
        c.close()
        ok = got.startswith("alert 47")
        print("  %-4s %-34s %s" % ("ok" if ok or expect != "std" else "FAIL", "client-verify-scheme-pkcs1", got), flush=True)
        return 0 if ok or expect != "std" else 1

    def conn():
        s = socket.create_connection(("127.0.0.1", port), timeout=10)
        return s

    def case(name, want, got, note=""):
        """`want`: a list of acceptable outcome prefixes for std, or None when only observed."""
        if only and name not in only:
            return
        verdict = "seen"
        if expect == "std" and want is not None:
            verdict = "ok" if any(got.startswith(w) for w in want) else "FAIL"
        results.append(verdict)
        print("  %-4s %-34s %s%s" % (verdict, name, got, ("   [want: %s]" % " or ".join(want)) if verdict == "FAIL" else ""), flush=True)

    def wanted(name):
        return not only or name in only

    priv = os.urandom(32)
    good = [(0x001d, x25519_base(priv))]

    def simple(name, want, data, wait=8.0):
        if not wanted(name):
            return
        s = conn()
        try:
            s.sendall(data)
            got = outcome(s, wait=wait)
        except ConnectionError as e:
            got = "closed while sending (%s)" % type(e).__name__
        s.close()
        case(name, want, got)

    # Framing that must still work.
    simple("hello-plain", ["ServerHello"], records(client_hello(good)))
    simple("hello-1-byte-records", ["ServerHello"], records(client_hello(good), 1))
    simple("hello-2k-7-byte-records", ["ServerHello"], records(client_hello(good, pad=2000), 7))
    simple("hello-16k-1-record", ["ServerHello"], records(client_hello(good, pad=16000)))
    simple("hello-17k-2-records", ["ServerHello"], records(client_hello(good, pad=17000)))
    simple("hello-65000", ["ServerHello"], records(client_hello(good, exact=65000)))
    simple("hello-65536-exact", ["ServerHello"], records(client_hello(good, exact=65536)))
    # The handshake-message limit: refused on the 4-byte header, nothing more is sent.
    simple("message-declares-65537", ["alert 50"], record(22, b"\x01\x01\x00\x01"))
    simple("message-declares-16MiB", ["alert 50"], record(22, b"\x01\xff\xff\xff"))
    # Record limits.
    simple("plaintext-record-16385", ["alert 22"], record(22, client_hello(good, exact=16385 - 4)[:16385]))
    simple("record-16641", ["alert 22"], record(22, b"\x00" * 16641))
    # Useless records.
    simple("empty-handshake-record", ["alert 10"], record(22, b"") + records(client_hello(good)))
    simple("17-empty-handshake-records", ["alert 10"], record(22, b"") * 17)
    # A ChangeCipherSpec is allowed only after the first ClientHello (RFC 8446 §5).
    simple("ccs-before-hello", ["alert 10"], record(20, b"\x01") + records(client_hello(good)))
    simple("application-record-first", ["alert 10"], record(23, b"\x00" * 32))

    # Key shares (T3): each must end in illegal_parameter.
    def share_case(name, shares, groups=None, want=("alert 47",)):
        simple(name, list(want), records(client_hello(shares, groups=groups)))

    share_case("x25519-share-31-bytes", [(0x001d, os.urandom(31))])
    share_case("x25519-share-33-bytes", [(0x001d, os.urandom(33))])
    share_case("x25519-share-all-zero", [(0x001d, b"\x00" * 32)])
    share_case("p256-share-off-curve", [(0x0017, b"\x04" + b"\x01" * 64)])
    share_case("p384-share-off-curve", [(0x0018, b"\x04" + b"\x01" * 96)])
    share_case("p256-share-64-bytes", [(0x0017, b"\x04" + b"\x01" * 63)])
    share_case("mlkem768-share-1183-bytes", [(0x0201, os.urandom(1183))])
    share_case("mlkem768-share-1185-bytes", [(0x0201, os.urandom(1185))])
    share_case("mlkem768-coefficient-not-reduced", [(0x0201, b"\xff" * 1152 + os.urandom(32))])
    share_case("mlkem1024-share-1567-bytes", [(0x0202, os.urandom(1567))])
    share_case("mlkem1024-coefficient-not-reduced", [(0x0202, b"\xff" * 1536 + os.urandom(32))])
    share_case("x25519mlkem768-share-1215-bytes", [(0x11ec, os.urandom(1215))])
    share_case("x25519mlkem768-mlkem-not-reduced", [(0x11ec, b"\xff" * 1152 + os.urandom(32) + x25519_base(priv))])
    share_case("p256mlkem768-point-off-curve", [(0x11eb, b"\x04" + b"\x01" * 64 + (mlkem768 or os.urandom(1184)))])
    share_case("p384mlkem1024-share-1664-bytes", [(0x11ed, os.urandom(1664))])
    if mlkem768:
        share_case("x25519mlkem768-x25519-all-zero", [(0x11ec, mlkem768 + b"\x00" * 32)])
        share_case("p256mlkem768-mlkem-valid-point-off", [(0x11eb, b"\x04" + b"\x02" * 64 + mlkem768)])
    else:
        print("  skip x25519mlkem768-x25519-all-zero, p256mlkem768-mlkem-valid-point-off (no --mlkem768)")
    if mlkem1024:
        share_case("p384mlkem1024-point-off-curve", [(0x11ed, b"\x04" + b"\x01" * 96 + mlkem1024)])
    else:
        print("  skip p384mlkem1024-point-off-curve (no --mlkem1024)")
    # Two shares for one group, and a share for a group not in supported_groups (RFC 8446 §4.2.8).
    share_case("two-shares-one-group", [(0x001d, x25519_base(priv)), (0x001d, x25519_base(os.urandom(32)))], want=("alert 47",))
    share_case("share-not-in-supported-groups", [(0x001d, x25519_base(priv))], groups=[0x0017], want=("alert 47",))

    # Cases that need a handshake.
    request = b"hello raw\n" if echo else b"GET / HTTP/1.0\r\n\r\n"
    reply = "data b'echo" if echo else "data b'HTTP/1.0 200"
    if wanted("full-handshake"):
        c = Client(port)
        if c.handshake():
            c.s.sendall(c.send.seal(23, request))
            got = outcome(c.s, [c.recv])
        else:
            got = "handshake: " + c.error
        c.close()
        case("full-handshake", [reply], got)
    if wanted("16-empty-records-then-data"):
        c = Client(port)
        if c.handshake():
            c.s.sendall(b"".join(c.send.seal(23, b"") for _ in range(16)) + c.send.seal(23, request))
            got = outcome(c.s, [c.recv])
        else:
            got = "handshake: " + c.error
        c.close()
        case("16-empty-records-then-data", [reply], got)
    if wanted("17-empty-records-then-data"):
        c = Client(port)
        if c.handshake():
            try:
                c.s.sendall(b"".join(c.send.seal(23, b"") for _ in range(17)) + c.send.seal(23, request))
                got = outcome(c.s, [c.recv])
            except ConnectionError as e:
                got = "closed while sending (%s)" % type(e).__name__
        else:
            got = "handshake: " + c.error
        c.close()
        case("17-empty-records-then-data", ["alert 10"], got)
    for n, want in ((16, [reply]), (17, ["alert 10"])):
        name = "%d-ccs-before-finished" % n
        if wanted(name):
            c = Client(port)
            try:
                if c.handshake(ccs=n):
                    try:
                        c.s.sendall(c.send.seal(23, request))
                    except ConnectionError:
                        pass    # refused already: the alert is still there to read
                    got = outcome(c.s, [c.recv, c.server_hs])
                else:
                    got = "handshake: " + c.error
            except ConnectionError as e:
                got = "closed while sending (%s)" % type(e).__name__
            c.close()
            case(name, want, got)
    if wanted("encrypted-record-16641"):
        c = Client(port)
        if c.handshake(stop_before_finished=True):
            try:
                c.s.sendall(b"\x14\x03\x03\x00\x01\x01" + record(23, b"\x00" * 16641))
                got = outcome(c.s, [c.server_ap, c.server_hs])
            except ConnectionError as e:
                got = "closed while sending (%s)" % type(e).__name__
        else:
            got = "handshake: " + c.error
        c.close()
        case("encrypted-record-16641", ["alert 22"], got)
    if wanted("encrypted-record-16640-garbage"):
        # Within the limit, so it is read and fails to authenticate: bad_record_mac.
        c = Client(port)
        if c.handshake(stop_before_finished=True):
            try:
                c.s.sendall(b"\x14\x03\x03\x00\x01\x01" + record(23, b"\x00" * 16640))
                got = outcome(c.s, [c.server_ap, c.server_hs])
            except ConnectionError as e:
                got = "closed while sending (%s)" % type(e).__name__
        else:
            got = "handshake: " + c.error
        c.close()
        case("encrypted-record-16640-garbage", ["alert 20"], got)
    if wanted("finished-wrong"):
        c = Client(port)
        if c.handshake(stop_before_finished=True):
            c.s.sendall(b"\x14\x03\x03\x00\x01\x01" + c.client_hs.seal(22, hs_msg(20, b"\x00" * 32)))
            got = outcome(c.s, [c.server_ap, c.server_hs])
        else:
            got = "handshake: " + c.error
        c.close()
        case("finished-wrong", ["alert 51"], got)

    # The audit's memory test: a message that declares 16 MiB and is fed for 14 MiB.
    if pid and wanted("memory-16MiB"):
        base = rss(pid)
        s = conn()
        s.sendall(record(22, b"\x01\xff\xff\xff"))
        chunk = record(22, b"\x00" * 16384) * 64
        sent, dropped = 0, ""
        try:
            while sent < 14 * 1024 * 1024:
                s.sendall(chunk)
                sent += 64 * 16384
        except ConnectionError as e:
            dropped = " (the server dropped the connection: %s)" % type(e).__name__
        time.sleep(0.5)
        grown = rss(pid) - base
        s.close()
        got = "resident growth %d kB after %d bytes%s" % (grown, sent, dropped)
        verdict = "seen"
        if expect == "std":
            verdict = "ok" if grown <= 200 else "FAIL"
        results.append(verdict)
        print("  %-4s %-34s %s" % (verdict, "memory-16MiB", got), flush=True)

    bad = results.count("FAIL")
    print("rawtls client: %d cases, %d ok, %d FAIL, %d observed" % (len(results), results.count("ok"), bad, results.count("seen")))
    return 1 if bad else 0


# ---------------------------------------------------------------- server-side cases

SERVER_CASES = {
    "hello-declares-65537": ("a ServerHello header that declares 65,537 bytes", ["alert 50"]),
    "plaintext-record-16385": ("a plaintext handshake record of 16,385 bytes", ["alert 22"]),
    "empty-handshake-record": ("a zero-length handshake record instead of the ServerHello", ["alert 10"]),
    "17-ccs": ("17 ChangeCipherSpec records instead of the ServerHello", ["alert 10"]),
    "certificate-declares-262145": ("ServerHello, EncryptedExtensions, then a Certificate header declaring 262,145 bytes", ["alert 50"]),
    "extensions-declare-65537": ("ServerHello, then an EncryptedExtensions header declaring 65,537 bytes", ["alert 50"]),
    "encrypted-record-16641": ("ServerHello, then a protected record of 16,641 bytes", ["alert 22"]),
    "unknown-group": ("a ServerHello whose key share names a group the client did not offer (0x0019)", ["alert 47"]),
    "unoffered-suite": ("a ServerHello that selects suite 0x1304, which the client did not offer", ["alert 47"]),
    "share-all-zero": ("a ServerHello with an all-zero X25519 share", ["alert 47"]),
    "empty-certificate": ("ServerHello, EncryptedExtensions, then a Certificate with no entries", ["alert 50"]),
    "garbage-certificate": ("ServerHello, EncryptedExtensions, then a Certificate whose one entry is not DER", ["alert 42", "alert 50"]),
    "unsolicited-status": ("a Certificate (--cert) with a stapled status, for a client that did not ask (run the client without status_request)", ["alert 110"]),
    "verify-scheme-pkcs1": ("a good RSA chain (--chain, --key) and a CertificateVerify that verifies but names rsa_pkcs1_sha256", ["alert 47"]),
    "status-length-wrong": ("a Certificate (--cert) whose stapled status declares one byte more than it has, for a client that asked", ["alert 50"]),
}


def run_server(case, port, expect, cert, identity=None):
    if case == "list":
        for name, (what, want) in SERVER_CASES.items():
            print("%-30s %s; std: %s" % (name, what, " or ".join(want)))
        return 0
    if case not in SERVER_CASES:
        print("rawtls server: unknown case %s (try `server list`)" % case)
        return 2
    what, want = SERVER_CASES[case]
    l = socket.socket()
    l.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    l.bind(("127.0.0.1", port))
    l.listen(1)
    print("port %d" % l.getsockname()[1], flush=True)
    l.settimeout(30)
    try:
        s, _ = l.accept()
    except socket.timeout:
        print("rawtls server: no client in 30 s")
        return 1
    s.settimeout(10)
    h = Handshaker(s)
    ch = h.next()
    if ch is None or ch[0] != 1:
        print("rawtls server: no ClientHello (%s)" % (h.alert or "closed"))
        return 1
    # The session id, the suites and the X25519 share of the ClientHello.
    at = 38
    sid = ch[at + 1:at + 1 + ch[at]]
    at += 1 + ch[at]
    n = struct.unpack(">H", ch[at:at + 2])[0]
    suites = [struct.unpack(">H", ch[at + 2 + i:at + 4 + i])[0] for i in range(0, n, 2)]
    at += 2 + n
    at += 1 + ch[at]
    end = at + 2 + struct.unpack(">H", ch[at:at + 2])[0]
    at += 2
    share = None
    while at + 4 <= end:
        kind, n = struct.unpack(">HH", ch[at:at + 4])
        if kind == 0x0033:
            p = at + 6
            while p + 4 <= at + 4 + n:
                g, k = struct.unpack(">HH", ch[p:p + 4])
                if g == 0x001d:
                    share = ch[p + 4:p + 4 + k]
                p += 4 + k
        at += 4 + n

    def server_hello(group=0x001d, key=None, suite=SUITE):
        exts = ext(0x002b, b"\x03\x04") + ext(0x0033, struct.pack(">HH", group, len(key)) + key)
        body = b"\x03\x03" + os.urandom(32) + bytes([len(sid)]) + sid + struct.pack(">H", suite) + b"\x00"
        return hs_msg(2, body + struct.pack(">H", len(exts)) + exts)

    keys = []
    priv = os.urandom(32)
    needs_keys = case in ("certificate-declares-262145", "extensions-declare-65537", "encrypted-record-16641",
                          "empty-certificate", "garbage-certificate", "unsolicited-status", "status-length-wrong",
                          "verify-scheme-pkcs1")
    if case == "verify-scheme-pkcs1" and identity is None:
        print("rawtls server: this case needs --chain FILE.pem and --key FILE (an RSA key)")
        return 2
    if case in ("unsolicited-status", "status-length-wrong") and cert is None:
        print("rawtls server: this case needs --cert FILE.pem")
        return 2
    if needs_keys and (share is None or len(share) != 32 or SUITE not in suites):
        print("rawtls server: the client sent no X25519 share or does not offer 0x1303; this case cannot run")
        return 2
    if case == "hello-declares-65537":
        s.sendall(record(22, b"\x02\x01\x00\x01"))
    elif case == "plaintext-record-16385":
        s.sendall(record(22, b"\x02\x00\x40\x00" + b"\x00" * 16381))
    elif case == "empty-handshake-record":
        s.sendall(record(22, b""))
    elif case == "17-ccs":
        s.sendall(record(20, b"\x01") * 17)
    elif case == "unknown-group":
        s.sendall(records(server_hello(group=0x0019, key=os.urandom(133))))
    elif case == "unoffered-suite":
        s.sendall(records(server_hello(key=x25519_base(priv), suite=0x1304)))
    elif case == "share-all-zero":
        s.sendall(records(server_hello(key=b"\x00" * 32)))
    else:
        sh = server_hello(key=x25519_base(priv))
        h.transcript += sh
        sched = Schedule(x25519(priv, share))
        sched.handshake(h.transcript)
        server_hs, client_hs = Keys(sched.s_hs), Keys(sched.c_hs)
        keys = [client_hs]
        out = records(sh) + b"\x14\x03\x03\x00\x01\x01"
        ee = hs_msg(8, b"\x00\x00")
        if case == "extensions-declare-65537":
            out += server_hs.seal(22, b"\x08\x01\x00\x01")
        elif case == "encrypted-record-16641":
            out += record(23, b"\x00" * 16641)
        elif case == "certificate-declares-262145":
            out += server_hs.seal(22, ee) + server_hs.seal(22, b"\x0b\x04\x00\x01")
        elif case == "empty-certificate":
            out += server_hs.seal(22, ee) + server_hs.seal(22, hs_msg(11, b"\x00\x00\x00\x00"))
        elif case == "garbage-certificate":
            entry = b"\x00\x00\x10" + b"\x55" * 16 + b"\x00\x00"
            out += server_hs.seal(22, ee) + server_hs.seal(22, hs_msg(11, b"\x00" + struct.pack(">I", len(entry))[1:] + entry))
        elif case == "verify-scheme-pkcs1":
            msg = certificate_msg(b"", identity[2])
            out += server_hs.seal(22, ee)
            for at in range(0, len(msg), 16000):
                out += server_hs.seal(22, msg[at:at + 16000])
            h.transcript += ee + msg
            verify = pkcs1_verify_msg(identity[0], identity[1], b"server", h.transcript)
            h.transcript += verify
            out += server_hs.seal(22, verify)
            out += server_hs.seal(22, hs_msg(20, Schedule.finished(sched.s_hs, h.transcript)))
        elif case in ("unsolicited-status", "status-length-wrong"):
            response = b"\x30\x03\x0a\x01\x00"
            declared = len(response) + (1 if case == "status-length-wrong" else 0)
            status = b"\x01" + struct.pack(">I", declared)[1:] + response
            exts = struct.pack(">HH", 5, len(status)) + status
            entry = struct.pack(">I", len(cert))[1:] + cert + struct.pack(">H", len(exts)) + exts
            msg = hs_msg(11, b"\x00" + struct.pack(">I", len(entry))[1:] + entry)
            out += server_hs.seal(22, ee)
            for at in range(0, len(msg), 16000):
                out += server_hs.seal(22, msg[at:at + 16000])
        s.sendall(out)
    got = outcome(s, keys)
    s.close()
    verdict = "seen"
    if expect == "std":
        verdict = "ok" if any(got.startswith(w) for w in want) else "FAIL"
    print("  %-4s %-30s the client: %s%s" % (verdict, case, got, ("   [want: %s]" % " or ".join(want)) if verdict == "FAIL" else ""))
    return 1 if verdict == "FAIL" else 0


def tail_of(path, n):
    b = open(path, "rb").read()
    if len(b) < n:
        sys.exit("rawtls: %s has fewer than %d bytes" % (path, n))
    return b[-n:]


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2
    opts = {"--expect": "observe", "--only": "", "--pid": "", "--mlkem768": "", "--mlkem1024": "", "--port": "0", "--cert": "",
            "--chain": "", "--key": "", "--openssl": "openssl"}
    flags = set()
    rest = []
    i = 2
    while i < len(argv):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
            i += 2
        elif argv[i] == "--echo":
            flags.add("echo")
            i += 1
        else:
            rest.append(argv[i])
            i += 1
    if opts["--expect"] not in ("std", "observe"):
        sys.exit("rawtls: --expect is std or observe")
    if argv[1] == "selftest":
        selftest()
        return 0
    identity = None
    if opts["--chain"] and opts["--key"]:
        identity = (opts["--openssl"], opts["--key"], pem_certificates(opts["--chain"]))
    if argv[1] == "client" and len(rest) == 1:
        only = set(x for x in opts["--only"].split(",") if x)
        k768 = tail_of(opts["--mlkem768"], 1184) if opts["--mlkem768"] else None
        k1024 = tail_of(opts["--mlkem1024"], 1568) if opts["--mlkem1024"] else None
        return run_client(int(rest[0]), opts["--expect"], only, opts["--pid"], k768, k1024, "echo" in flags, identity)
    if argv[1] == "server" and len(rest) == 1:
        cert = None
        if opts["--cert"]:
            import base64
            text = open(opts["--cert"]).read()
            body = text.split("-----BEGIN CERTIFICATE-----")[1].split("-----END CERTIFICATE-----")[0]
            cert = base64.b64decode("".join(body.split()))
        return run_server(rest[0], int(opts["--port"]), opts["--expect"], cert, identity)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
