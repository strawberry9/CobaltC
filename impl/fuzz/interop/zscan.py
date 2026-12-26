#!/usr/bin/env python3
"""The Z2 residue test of std::tls: runs zrun (which does a loopback handshake, exchanges data,
closes and drops everything, and then waits), and searches the whole of the process's writable
memory (heap, every stack, the data segments: /proc/PID/mem by /proc/PID/maps) for each secret
the handshake made: for the whole of it, and for all but its first 16 bytes (what a freed block
still holds of it after the allocator has written its list words there). The secrets are known from the witness file the test build of tls writes
(patch_zw.py): masked there, unmasked only here, in this process.

  zscan.py PROGRAM EXPECT ARGS...     EXPECT: none | found | live
     none    no secret anywhere                      (the real build, after close); a record
             IV alone is reported as a NOTE (a known finding outside std::tls) and passes
     found   traffic secrets and ephemeral keys are found (the build with the clearing disabled)
     live    the application record keys are found, the handshake's secrets and ephemeral
             keys are not                            (the real build, the stream still open)
Prints one line per kind of secret and `PASS`/`FAIL`; status 0 on PASS."""
import os, subprocess, sys, tempfile

prog, expect = sys.argv[1], sys.argv[2]
wit = tempfile.NamedTemporaryFile(prefix="zw", suffix=".txt", delete=False)
wit.close()
env = dict(os.environ, TLS_ZW=wit.name)
p = subprocess.Popen([prog] + sys.argv[3:], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
try:
    while True:
        line = p.stdout.readline().decode()
        if not line:
            print("FAIL the program ended before `ready`")
            sys.exit(1)
        if line.strip() == "ready":
            break
        print("  " + line.strip())
    secrets = []
    for l in open(wit.name):
        f = l.split()
        b = bytes(int(x, 16) ^ 0xa5 for x in f[1:])
        if len(b) >= 12 and (f[0], b) not in secrets:
            secrets.append((f[0], b))
    regions = []
    for l in open("/proc/%d/maps" % p.pid):
        f = l.split()
        if "w" not in f[1] or (len(f) > 5 and f[5] in ("[vvar]", "[vsyscall]", "[vdso]")):
            continue
        a, b = (int(x, 16) for x in f[0].split("-"))
        regions.append((a, b, f[5] if len(f) > 5 else "anon"))
    hits = {}
    total = 0
    with open("/proc/%d/mem" % p.pid, "rb", 0) as mem:
        for a, b, name in regions:
            try:
                mem.seek(a)
                data = mem.read(b - a)
            except OSError:
                continue
            total += len(data)
            for label, whole in secrets:
                # The allocator writes its own words over the first 16 bytes of a freed block, so
                # a secret left in freed memory is found by its tail.
                s = whole
                n = data.count(s)
                if n == 0 and len(whole) >= 32:
                    s = whole[16:]
                    n = data.count(s)
                if n:
                    hits.setdefault(label, []).append("%d%s in %s" % (n, "" if s is whole else " (all but its first 16 bytes)", name))
                    if os.environ.get("ZSCAN_DEBUG"):
                        at = data.find(s)
                        after = data[at + len(s):at + len(s) + 36]
                        print("    %s at %x (%s): before %s after %s" % (label, a + at, name, data[max(0, at - 16):at].hex(), after.hex()))
                        # Is it the whole HKDF output block of the "iv" label (the IV is its first 12 bytes)?
                        import hashlib, hmac
                        for l2, t in secrets:
                            if l2.startswith("traffic") and len(t) in (32, 48):
                                h = hashlib.sha384 if len(t) == 48 else hashlib.sha256
                                info = bytes([0, 12, 8]) + b"tls13 iv" + bytes([0, 1])
                                block = hmac.new(t, info, h).digest()
                                if block[:12] == s and block[12:] == after[:len(block) - 12]:
                                    print("      = the %d-byte HMAC output of HKDF-Expand-Label(%s, \"iv\"), whole" % (len(block), l2))
finally:
    try:
        p.stdin.write(b"\n")
        p.stdin.flush()
    except OSError:
        pass
    p.wait(timeout=30)
    os.unlink(wit.name)
labels = sorted(set(l for l, _ in secrets))
count = {l: sum(1 for x, _ in secrets if x == l) for l in labels}
print("  %d witnessed secrets, %d writable regions, %d bytes read" % (len(secrets), len(regions), total))
for l in labels:
    print("  %-24s %d witnessed: %s" % (l, count[l], "found (" + ", ".join(hits[l]) + ")" if l in hits else "not found"))
found = set(hits)
eph = {l for l in labels if l.startswith("ephemeral")}
traffic = {l for l in labels if l.startswith("traffic")}
ok = bool(secrets) and bool(eph) and len(traffic) == 4
note = ""
if expect == "none":
    # The bar: no traffic secret, key-schedule secret, record key or ephemeral private key.
    # A record IV left behind is reported and does not pass silently: it is the finding
    # "the last HMAC output stays in the digest functions' dead stack frames" (std::crypto).
    ok = ok and not (found - {"record-iv"})
    if "record-iv" in found:
        note = "; NOTE: a record IV was found (see STATUS.md, finding Z-1)"
elif expect == "found":
    ok = ok and bool(found & eph) and bool(found & traffic)
elif expect == "live":
    ok = ok and "record-key" in found and "traffic-c_ap" in found and not (found & eph) and not (found - {"record-key", "record-iv", "traffic-c_ap", "traffic-s_ap"})
print("PASS (%s)%s" % (expect, note) if ok else "FAIL (want %s)" % expect)
sys.exit(0 if ok else 1)
