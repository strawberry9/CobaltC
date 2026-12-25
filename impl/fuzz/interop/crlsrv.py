#!/usr/bin/env python3
"""A loopback HTTP server for the bounded CRL fetch of std::http's client (plan item H1).

  crlsrv.py [SECONDS [CRL-FILE]]   listens on 127.0.0.1, prints "port N", serves for SECONDS
                                   (default 120)

  /crl.der     200, 1000 bytes (0x30 first, 0x7f last)
  /redirect    302 to /crl.der
  /big         200, Content-Length 5,000,000 and that many bytes
  /endless     200, chunked, 64 KiB chunks until the client goes away (at most 64 MiB)
  /slow        200, Content-Length 1000, one byte every 0.2 s
  /stall       accepts the request and never answers
  /missing     404
  /real.der    200, the bytes of CRL-FILE (a real CRL, for fetch_crls); 404 without one

One line per request: "REQ PATH authorization=VALUE|- sent=N" (N: body bytes written before the
client went away or the body ended). Only /real.der is a real CRL.
"""
import socket, sys, threading, time

BODY = b"\x30" + b"\x00" * 998 + b"\x7f"
REAL = open(sys.argv[2], "rb").read() if len(sys.argv) > 2 else b""


def serve(conn):
    conn.settimeout(30)
    sent = 0
    path, auth = "?", "-"
    try:
        head = b""
        while b"\r\n\r\n" not in head:
            part = conn.recv(4096)
            if not part:
                return
            head += part
        lines = head.split(b"\r\n")
        path = lines[0].split(b" ")[1].decode()
        for l in lines[1:]:
            if l.lower().startswith(b"authorization:"):
                auth = l.split(b":", 1)[1].strip().decode()
        if path == "/crl.der":
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/pkix-crl\r\nContent-Length: 1000\r\nConnection: close\r\n\r\n" + BODY)
            sent = 1000
        elif path == "/redirect":
            conn.sendall(b"HTTP/1.1 302 Found\r\nLocation: /crl.der\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        elif path == "/big":
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5000000\r\nConnection: close\r\n\r\n")
            while sent < 5000000:
                conn.sendall(b"\x00" * 50000)
                sent += 50000
        elif path == "/endless":
            conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
            while sent < 64 * 1024 * 1024:
                conn.sendall(b"10000\r\n" + b"\x00" * 65536 + b"\r\n")
                sent += 65536
        elif path == "/slow":
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\nConnection: close\r\n\r\n")
            while sent < 1000:
                conn.sendall(BODY[sent:sent + 1])
                sent += 1
                time.sleep(0.2)
        elif path == "/real.der" and REAL:
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/pkix-crl\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(REAL) + REAL)
            sent = len(REAL)
        elif path == "/stall":
            time.sleep(25)
        else:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
    except OSError:
        pass
    finally:
        print("REQ %s authorization=%s sent=%d" % (path, auth, sent), flush=True)
        try:
            conn.close()
        except OSError:
            pass


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 120.0
    l = socket.socket()
    l.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    l.bind(("127.0.0.1", 0))
    l.listen(8)
    print("port %d" % l.getsockname()[1], flush=True)
    end = time.time() + seconds
    while time.time() < end:
        l.settimeout(max(0.1, end - time.time()))
        try:
            conn, _ = l.accept()
        except socket.timeout:
            break
        threading.Thread(target=serve, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    main()
