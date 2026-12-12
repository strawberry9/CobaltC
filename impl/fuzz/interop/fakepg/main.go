// A fake PostgreSQL server for the TLS passthrough test of std::database::postgres (plan item
// H1), loopback only. It speaks just enough of protocol 3.0: SSLRequest (answered S, or N with
// -tls refuse), the TLS handshake (Go's crypto/tls, so every group Go has), StartupMessage,
// SCRAM-SHA-256 for one user and password, the parameters and ReadyForQuery, and then any
// query, simple or extended, is answered with one row of one text column that describes the
// connection: "tls group=... suite=... hrr=..." or "plain".
//
//	fakepg -cert FULL.pem -key LEAF.key [-addr 127.0.0.1:0] [-count N] [-groups G,G]
//	       [-user app] [-password secret] [-tls accept|refuse|only] [-timeout SECONDS]
//
// prints "port N", then one line per connection: "conn tls group=... user=app auth=ok
// queries=2", or the failure. -tls only refuses a client that starts without SSLRequest.
// No real database is involved, and none is ever contacted.
package main

import (
	"bufio"
	"bytes"
	"crypto/hmac"
	"crypto/pbkdf2"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"encoding/base64"
	"encoding/binary"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"strings"
	"time"
)

var groupNames = map[string]tls.CurveID{
	"X25519":             tls.X25519,
	"P-256":              tls.CurveP256,
	"P-384":              tls.CurveP384,
	"X25519MLKEM768":     tls.X25519MLKEM768,
	"SecP256r1MLKEM768":  tls.SecP256r1MLKEM768,
	"SecP384r1MLKEM1024": tls.SecP384r1MLKEM1024,
	"MLKEM1024":          tls.MLKEM1024,
}

func groupName(id tls.CurveID) string {
	for n, g := range groupNames {
		if g == id {
			return n
		}
	}
	return fmt.Sprintf("0x%04x", uint16(id))
}

func fatal(format string, args ...any) {
	fmt.Printf("FATAL "+format+"\n", args...)
	os.Exit(2)
}

// msg frames a backend message: the type, the length (itself included), the payload.
func msg(kind byte, payload []byte) []byte {
	out := []byte{kind, 0, 0, 0, 0}
	binary.BigEndian.PutUint32(out[1:], uint32(len(payload)+4))
	return append(out, payload...)
}

func cstr(s string) []byte {
	return append([]byte(s), 0)
}

// readMsg reads a frontend message; the startup packets have no type byte.
func readMsg(r *bufio.Reader, typed bool) (byte, []byte, error) {
	var kind byte
	if typed {
		k, err := r.ReadByte()
		if err != nil {
			return 0, nil, err
		}
		kind = k
	}
	var lenb [4]byte
	if _, err := io.ReadFull(r, lenb[:]); err != nil {
		return 0, nil, err
	}
	n := binary.BigEndian.Uint32(lenb[:])
	if n < 4 || n > 1<<20 {
		return 0, nil, fmt.Errorf("message length %d", n)
	}
	body := make([]byte, n-4)
	if _, err := io.ReadFull(r, body); err != nil {
		return 0, nil, err
	}
	return kind, body, nil
}

func hmacSum(key, data []byte) []byte {
	m := hmac.New(sha256.New, key)
	m.Write(data)
	return m.Sum(nil)
}

// scram runs the server side of SCRAM-SHA-256 (RFC 5802, RFC 7677) without channel binding.
func scram(rw *bufio.ReadWriter, password string) error {
	auth := func(code uint32, data []byte) {
		b := make([]byte, 4)
		binary.BigEndian.PutUint32(b, code)
		rw.Write(msg('R', append(b, data...)))
		rw.Flush()
	}
	auth(10, append(cstr("SCRAM-SHA-256"), 0))
	kind, body, err := readMsg(rw.Reader, true)
	if err != nil || kind != 'p' {
		return fmt.Errorf("no SASLInitialResponse: %v", err)
	}
	z := bytes.IndexByte(body, 0)
	if z < 0 || string(body[:z]) != "SCRAM-SHA-256" || len(body) < z+5 {
		return errors.New("SASLInitialResponse is not SCRAM-SHA-256")
	}
	clientFirst := string(body[z+5:])
	// "n,," (no channel binding, what std sends) or "y,," (libpq: it could, the server did not offer).
	if !strings.HasPrefix(clientFirst, "n,,") && !strings.HasPrefix(clientFirst, "y,,") {
		return fmt.Errorf("client-first-message asks for channel binding: %q", clientFirst[:3])
	}
	clientFirstBare := clientFirst[3:]
	var clientNonce string
	for _, f := range strings.Split(clientFirstBare, ",") {
		if strings.HasPrefix(f, "r=") {
			clientNonce = f[2:]
		}
	}
	if clientNonce == "" {
		return errors.New("no client nonce")
	}
	salt := make([]byte, 16)
	rand.Read(salt)
	extra := make([]byte, 18)
	rand.Read(extra)
	nonce := clientNonce + base64.StdEncoding.EncodeToString(extra)
	const iterations = 4096
	serverFirst := fmt.Sprintf("r=%s,s=%s,i=%d", nonce, base64.StdEncoding.EncodeToString(salt), iterations)
	auth(11, []byte(serverFirst))
	kind, body, err = readMsg(rw.Reader, true)
	if err != nil || kind != 'p' {
		return fmt.Errorf("no SASLResponse: %v", err)
	}
	clientFinal := string(body)
	p := strings.LastIndex(clientFinal, ",p=")
	if p < 0 {
		return errors.New("client-final-message has no proof")
	}
	withoutProof := clientFinal[:p]
	proof, err := base64.StdEncoding.DecodeString(clientFinal[p+3:])
	if err != nil || len(proof) != 32 {
		return errors.New("malformed proof")
	}
	if !strings.Contains(withoutProof, "r="+nonce) {
		return errors.New("the nonce was not echoed")
	}
	salted, err := pbkdf2.Key(sha256.New, password, salt, iterations, 32)
	if err != nil {
		return err
	}
	clientKey := hmacSum(salted, []byte("Client Key"))
	storedKey := sha256.Sum256(clientKey)
	authMessage := []byte(clientFirstBare + "," + serverFirst + "," + withoutProof)
	signature := hmacSum(storedKey[:], authMessage)
	recovered := make([]byte, 32)
	for i := range recovered {
		recovered[i] = proof[i] ^ signature[i]
	}
	check := sha256.Sum256(recovered)
	if !hmac.Equal(check[:], storedKey[:]) {
		rw.Write(msg('E', append(append(append(cstr("SFATAL"), cstr("C28P01")...), cstr("Mpassword authentication failed")...), 0)))
		rw.Flush()
		return errors.New("wrong password")
	}
	serverKey := hmacSum(salted, []byte("Server Key"))
	final := "v=" + base64.StdEncoding.EncodeToString(hmacSum(serverKey, authMessage))
	auth(12, []byte(final))
	auth(0, nil)
	return nil
}

// rowDescription names one text column.
func rowDescription(name string) []byte {
	b := []byte{0, 1}
	b = append(b, cstr(name)...)
	b = append(b, 0, 0, 0, 0, 0, 0)       // table oid, column number
	b = append(b, 0, 0, 0, 25)            // type oid: text
	b = append(b, 0xff, 0xff)             // type size: variable
	b = append(b, 0xff, 0xff, 0xff, 0xff) // type modifier
	b = append(b, 0, 0)                   // text format
	return msg('T', b)
}

func dataRow(value string) []byte {
	b := []byte{0, 1, 0, 0, 0, 0}
	binary.BigEndian.PutUint32(b[2:], uint32(len(value)))
	return msg('D', append(b, value...))
}

func serve(c net.Conn, cfg *tls.Config, user, password, mode string, limit time.Duration) string {
	defer c.Close()
	c.SetDeadline(time.Now().Add(limit))
	state := "plain"
	var conn net.Conn = c
	first := make([]byte, 8)
	if _, err := io.ReadFull(c, first); err != nil {
		return "no startup packet: " + err.Error()
	}
	var startup []byte
	if binary.BigEndian.Uint32(first) == 8 && binary.BigEndian.Uint32(first[4:]) == 80877103 {
		if mode == "refuse" {
			c.Write([]byte("N"))
		} else {
			c.Write([]byte("S"))
			t := tls.Server(c, cfg)
			if err := t.Handshake(); err != nil {
				return "tls handshake failed: " + err.Error()
			}
			st := t.ConnectionState()
			state = fmt.Sprintf("tls group=%s suite=%s hrr=%v", groupName(st.CurveID), tls.CipherSuiteName(st.CipherSuite), st.HelloRetryRequest)
			conn = t
		}
	} else if mode == "only" {
		return "the client did not send SSLRequest; refused"
	} else {
		startup = first
	}
	rw := bufio.NewReadWriter(bufio.NewReader(conn), bufio.NewWriter(conn))
	var body []byte
	if startup != nil {
		n := binary.BigEndian.Uint32(startup)
		if n < 8 || n > 1<<16 {
			return "bad startup length"
		}
		rest := make([]byte, n-8)
		if _, err := io.ReadFull(rw, rest); err != nil {
			return "short startup packet"
		}
		body = append(startup[4:], rest...)
	} else {
		_, b, err := readMsg(rw.Reader, false)
		if err != nil {
			return "no StartupMessage: " + err.Error()
		}
		body = b
	}
	if len(body) < 4 || binary.BigEndian.Uint32(body) != 196608 {
		return "not protocol 3.0"
	}
	fields := strings.Split(string(body[4:]), "\x00")
	got := ""
	for i := 0; i+1 < len(fields); i += 2 {
		if fields[i] == "user" {
			got = fields[i+1]
		}
	}
	if got != user {
		rw.Write(msg('E', append(append(append(cstr("SFATAL"), cstr("C28000")...), cstr("Mno such user")...), 0)))
		rw.Flush()
		return fmt.Sprintf("conn %s user=%q refused", state, got)
	}
	if err := scram(rw, password); err != nil {
		return fmt.Sprintf("conn %s user=%s auth failed: %v", state, got, err)
	}
	for _, kv := range [][2]string{{"server_version", "16.0 (fakepg)"}, {"server_encoding", "UTF8"}, {"client_encoding", "UTF8"},
		{"standard_conforming_strings", "on"}, {"integer_datetimes", "on"}, {"DateStyle", "ISO, MDY"}} {
		rw.Write(msg('S', append(cstr(kv[0]), cstr(kv[1])...)))
	}
	rw.Write(msg('K', []byte{0, 0, 0, 1, 0, 0, 0, 2}))
	rw.Write(msg('Z', []byte{'I'}))
	rw.Flush()
	queries := 0
	for {
		kind, _, err := readMsg(rw.Reader, true)
		if err != nil {
			break
		}
		switch kind {
		case 'Q':
			queries++
			rw.Write(rowDescription("connection"))
			rw.Write(dataRow(state))
			rw.Write(msg('C', cstr("SELECT 1")))
			rw.Write(msg('Z', []byte{'I'}))
		case 'P':
			rw.Write(msg('1', nil))
		case 'B':
			rw.Write(msg('2', nil))
		case 'D':
			rw.Write(rowDescription("connection"))
		case 'E':
			queries++
			rw.Write(dataRow(state))
			rw.Write(msg('C', cstr("SELECT 1")))
		case 'C':
			rw.Write(msg('3', nil))
		case 'S':
			rw.Write(msg('Z', []byte{'I'}))
		case 'H':
		case 'X':
			rw.Flush()
			return fmt.Sprintf("conn %s user=%s auth=ok queries=%d", state, got, queries)
		default:
			rw.Flush()
			return fmt.Sprintf("conn %s user=%s auth=ok: unexpected message %q", state, got, kind)
		}
		rw.Flush()
	}
	return fmt.Sprintf("conn %s user=%s auth=ok queries=%d (closed without Terminate)", state, got, queries)
}

func main() {
	addr := flag.String("addr", "127.0.0.1:0", "address to listen on (loopback only)")
	certFile := flag.String("cert", "", "certificate chain, leaf first (PEM)")
	keyFile := flag.String("key", "", "private key (PEM, PKCS#8)")
	groups := flag.String("groups", "", "comma-separated key-exchange groups (default: Go's)")
	user := flag.String("user", "app", "the one user")
	password := flag.String("password", "secret", "its password")
	mode := flag.String("tls", "accept", "accept (SSLRequest answered S), refuse (answered N) or only (plain startup refused)")
	count := flag.Int("count", 1, "connections to serve before exiting")
	timeout := flag.Int("timeout", 20, "seconds before a connection gives up")
	flag.Parse()
	host, _, err := net.SplitHostPort(*addr)
	if err != nil || (host != "127.0.0.1" && host != "::1" && host != "localhost") {
		fatal("-addr must be a loopback address, got %q", *addr)
	}
	if *mode != "accept" && *mode != "refuse" && *mode != "only" {
		fatal("-tls is accept, refuse or only")
	}
	cfg := &tls.Config{MinVersion: tls.VersionTLS13}
	if *mode != "refuse" {
		cert, err := tls.LoadX509KeyPair(*certFile, *keyFile)
		if err != nil {
			fatal("loading %s and %s: %v", *certFile, *keyFile, err)
		}
		cfg.Certificates = []tls.Certificate{cert}
	}
	if *groups != "" {
		for _, g := range strings.Split(*groups, ",") {
			id, ok := groupNames[g]
			if !ok {
				fatal("group %q is not one Go has", g)
			}
			cfg.CurvePreferences = append(cfg.CurvePreferences, id)
		}
	}
	l, err := net.Listen("tcp", *addr)
	if err != nil {
		fatal("listen: %v", err)
	}
	fmt.Printf("port %d\n", l.Addr().(*net.TCPAddr).Port)
	limit := time.Duration(*timeout) * time.Second
	for i := 0; i < *count; i++ {
		l.(*net.TCPListener).SetDeadline(time.Now().Add(limit))
		c, err := l.Accept()
		if err != nil {
			fmt.Printf("accept failed: %v\n", err)
			os.Exit(1)
		}
		fmt.Println(serve(c, cfg, *user, *password, *mode, limit))
	}
}
