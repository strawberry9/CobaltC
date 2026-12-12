#!/usr/bin/env python3
# Rebuilds a certificate's DER with its two signature AlgorithmIdentifiers changed, for the "parameters
# present" tests: reencode.py IN.pem OUT.pem same|null
#   same: the certificate re-encoded unchanged (a control: it must still parse and verify)
#   null: a NULL appended to the inner and the outer signature algorithm (RFC 9881 forbids parameters)
import base64
import sys


def read(b, at):
    tag = b[at]
    n = b[at + 1]
    at += 2
    if n & 0x80:
        k = n & 0x7f
        n = int.from_bytes(b[at:at + k], 'big')
        at += k
    return tag, at, at + n


def tlv(tag, content):
    n = len(content)
    if n < 0x80:
        head = bytes([tag, n])
    else:
        k = (n.bit_length() + 7) // 8
        head = bytes([tag, 0x80 | k]) + n.to_bytes(k, 'big')
    return head + content


def children(b, start, end):
    out = []
    at = start
    while at < end:
        tag, s, e = read(b, at)
        out.append((tag, b[s:e]))
        at = e
    return out


text = open(sys.argv[1]).read()
body = ''.join(l for l in text.splitlines() if l and not l.startswith('-----'))
der = base64.b64decode(body)
tag, s, e = read(der, 0)
tbs, alg, sig = children(der, s, e)
fields = children(tbs[1], 0, len(tbs[1]))
index = 2 if fields[0][0] == 0xa0 else 1
assert fields[index][1] == alg[1]
new_alg = alg[1] + (b'\x05\x00' if sys.argv[3] == 'null' else b'')
fields[index] = (0x30, new_alg)
new_tbs = tlv(0x30, b''.join(tlv(t, c) for t, c in fields))
out = tlv(0x30, new_tbs + tlv(0x30, new_alg) + tlv(sig[0], sig[1]))
if sys.argv[3] == 'same':
    assert out == der
b64 = base64.b64encode(out).decode()
with open(sys.argv[2], 'w') as f:
    f.write('-----BEGIN CERTIFICATE-----\n')
    for i in range(0, len(b64), 64):
        f.write(b64[i:i + 64] + '\n')
    f.write('-----END CERTIFICATE-----\n')
