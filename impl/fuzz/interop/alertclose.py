# A client that sends its ClientHello and a fatal alert at once, then closes: the server's
# later writes fail, and the alert is what it should report.
import os, socket, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rawtls
port, code = int(sys.argv[1]), int(sys.argv[2])
s = socket.create_connection(("127.0.0.1", port), timeout=10)
ch = rawtls.client_hello([(0x001d, rawtls.x25519_base(os.urandom(32)))], suites=(rawtls.SUITE,))
s.sendall(rawtls.records(ch) + bytes([21, 3, 3, 0, 2, 2, code]))
if len(sys.argv) > 3:
    time.sleep(float(sys.argv[3]))
s.close()
