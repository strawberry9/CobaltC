#!/usr/bin/env python3
"""Captures one ClientHello on the loopback and prints what it offers, for wire checks of a
profile (the cnsa2 check: suites 0x1302 only, groups 0x0202 only, schemes 0x0906 only).

  chcap.py [--port PORT] [--expect-suites 1302] [--expect-groups 0202] [--expect-schemes 0906]
           [--expect-shares 0202] [--expect-schemes-cert 0906|none]

Prints "port N", waits 30 s for one client, reads its ClientHello (over as many records as it
takes), answers with alert 40 so the client ends, and prints one line per list:

  suites 1302
  groups 0202
  schemes 0906
  schemes_cert none
  shares 0202:1568
  status_request yes|no
  versions 0304
  hex <the whole ClientHello message, for od -v style comparison>

Each --expect list (comma-separated hex code points, in order) is compared exactly; exit
status 1 when one differs.
"""
import socket, struct, sys


def main(argv):
    opts = {"--port": "0"}
    i = 1
    while i < len(argv):
        if argv[i] in ("-h", "--help"):
            print(__doc__)
            return 2
        opts[argv[i]] = argv[i + 1]
        i += 2
    l = socket.socket()
    l.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    l.bind(("127.0.0.1", int(opts["--port"])))
    l.listen(1)
    print("port %d" % l.getsockname()[1], flush=True)
    l.settimeout(30)
    try:
        s, _ = l.accept()
    except socket.timeout:
        print("chcap: no client in 30 s")
        return 1
    s.settimeout(10)
    buf = b""

    def need(n):
        nonlocal buf
        while len(buf) < n:
            h = b""
            while len(h) < 5:
                part = s.recv(5 - len(h))
                if not part:
                    raise EOFError
                h += part
            n_rec = struct.unpack(">H", h[3:])[0]
            body = b""
            while len(body) < n_rec:
                part = s.recv(n_rec - len(body))
                if not part:
                    raise EOFError
                body += part
            if h[0] != 22:
                raise ValueError("record type %d before the ClientHello" % h[0])
            buf += body

    try:
        need(4)
        need(4 + int.from_bytes(buf[1:4], "big"))
    except (EOFError, ValueError, socket.timeout) as e:
        print("chcap: no ClientHello: %r" % e)
        return 1
    s.sendall(b"\x15\x03\x03\x00\x02\x02\x28")
    s.close()
    m = buf[:4 + int.from_bytes(buf[1:4], "big")]
    if m[0] != 1:
        print("chcap: the first message has type %d" % m[0])
        return 1
    at = 4 + 2 + 32
    at += 1 + m[at]
    n = struct.unpack(">H", m[at:at + 2])[0]
    suites = ["%04x" % struct.unpack(">H", m[at + 2 + j:at + 4 + j])[0] for j in range(0, n, 2)]
    at += 2 + n
    at += 1 + m[at]
    end = at + 2 + struct.unpack(">H", m[at:at + 2])[0]
    at += 2
    found = {"groups": [], "schemes": [], "schemes_cert": None, "shares": [], "status_request": "no", "versions": []}

    def u16s(b):
        return ["%04x" % struct.unpack(">H", b[j:j + 2])[0] for j in range(0, len(b), 2)]

    while at + 4 <= end:
        kind, n = struct.unpack(">HH", m[at:at + 4])
        d = m[at + 4:at + 4 + n]
        if kind == 0x000a:
            found["groups"] = u16s(d[2:])
        elif kind == 0x000d:
            found["schemes"] = u16s(d[2:])
        elif kind == 0x0032:
            found["schemes_cert"] = u16s(d[2:])
        elif kind == 0x002b:
            found["versions"] = u16s(d[1:])
        elif kind == 0x0005:
            found["status_request"] = "yes"
        elif kind == 0x0033:
            p = 2
            while p + 4 <= len(d):
                g, k = struct.unpack(">HH", d[p:p + 4])
                found["shares"].append("%04x:%d" % (g, k))
                p += 4 + k
        at += 4 + n
    # GREASE values (0x?a?a) are not offers.
    grease = lambda v: len(v) >= 4 and v[1] == "a" and v[3] == "a" and v[0] == v[2]
    lines = {
        "suites": [v for v in suites if not grease(v) and v != "00ff"],
        "groups": [v for v in found["groups"] if not grease(v)],
        "schemes": found["schemes"],
        "schemes_cert": found["schemes_cert"],
        "shares": [v for v in found["shares"] if not grease(v)],
    }
    rc = 0
    for name in ("suites", "groups", "schemes", "schemes_cert", "shares"):
        v = lines[name]
        text = "none" if v is None else ",".join(v)
        want = opts.get("--expect-" + name.replace("_", "-"))
        mark = ""
        if want is not None:
            got = text if name != "shares" else ",".join(x.split(":")[0] for x in v)
            if got != want:
                mark = "   MISMATCH: want " + want
                rc = 1
        print("%s %s%s" % (name, text, mark))
    print("status_request %s" % found["status_request"])
    print("versions %s" % ",".join(found["versions"]))
    print("hex %s" % m.hex())
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
