#!/usr/bin/env python3
"""A loopback "TLS server" that never finishes a handshake, for the bound on the handshake as a
whole (std::http's bounded fetch over https).

  tlsstall.py MODE [SECONDS]    listens on 127.0.0.1, prints "port N", serves for SECONDS (120)

  MODE silent    reads the ClientHello and sends nothing
  MODE trickle   reads the ClientHello and then sends a handshake record one byte every 0.2 s
                 (a record header that promises 4,000 bytes): every read of the client gets
                 something within any per-read timeout, so only a bound on the whole stops it

One line per connection: "CONN sent=N held=T" (bytes sent, seconds until the client left)."""
import socket, sys, threading, time


def serve(conn, mode):
    conn.settimeout(0.2)
    start = time.time()
    sent = 0
    data = b"\x16\x03\x03\x0f\xa0" + b"\x02\x00\x0f\x9c\x03\x03" + bytes(range(256)) * 16
    try:
        got_hello = False
        while time.time() - start < 40:
            try:
                part = conn.recv(65536)
                if not part:
                    break
                got_hello = True
            except socket.timeout:
                pass
            if mode == "trickle" and got_hello and sent < len(data):
                conn.sendall(data[sent:sent + 1])
                sent += 1
    except OSError:
        pass
    finally:
        print("CONN sent=%d held=%.1f" % (sent, time.time() - start), flush=True)
        try:
            conn.close()
        except OSError:
            pass


def main():
    mode = sys.argv[1]
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 120.0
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
        threading.Thread(target=serve, args=(conn, mode), daemon=True).start()


if __name__ == "__main__":
    main()
