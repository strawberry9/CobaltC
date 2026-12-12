// A Go crypto/tls peer for the std::tls interop suite: one program, server and client modes,
// loopback only. It needs Go 1.27 or later (ML-DSA in crypto/tls). Go has no pure MLKEM768
// group; asking for it is an error, so that a script cannot believe it was tested.
//
// Server:
//
//	gopeer -mode server -cert FULL.pem -key LEAF.key [-addr 127.0.0.1:0] [-count N]
//	       [-groups G,G] [-sigalgs S,S] [-clientauth none|request|require] [-ca CLIENTROOTS.pem]
//	       [-staple OCSP.der] [-timeout SECONDS]
//
// prints "port N", then for each of COUNT connections reads one line and answers
// "echo <line>", printing "conn group=... suite=... hrr=... client=<CN or none> line=<line>"
// or "handshake failed: <error>".
//
// Client:
//
//	gopeer -mode client -addr 127.0.0.1:PORT -ca ROOTS.pem [-name localhost] [-groups G,G]
//	       [-cert CLIENT_FULL.pem -key CLIENT.key] [-send TEXT | -http] [-timeout SECONDS]
//
// sends one line, reads one, and prints
// "OK group=... suite=... hrr=... leaf=<key type> staple=<bytes>:<sha256 prefix> reply=<line>"
// or "ERR <error>" (exit status 1).
//
// Groups: X25519 P-256 P-384 X25519MLKEM768 SecP256r1MLKEM768 SecP384r1MLKEM1024 MLKEM1024.
// Go ignores the order of -groups: it chooses by its own preference. TLS 1.3 cipher suites
// cannot be configured in Go. -sigalgs (ecdsa_secp256r1_sha256, ecdsa_secp384r1_sha384,
// rsa_pss_rsae_sha256/384/512, ed25519, mldsa44/65/87) restricts what this side signs with.
package main

import (
	"bufio"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/mldsa"
	"crypto/rsa"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"flag"
	"fmt"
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

var schemeNames = map[string]tls.SignatureScheme{
	"ecdsa_secp256r1_sha256": tls.ECDSAWithP256AndSHA256,
	"ecdsa_secp384r1_sha384": tls.ECDSAWithP384AndSHA384,
	"rsa_pss_rsae_sha256":    tls.PSSWithSHA256,
	"rsa_pss_rsae_sha384":    tls.PSSWithSHA384,
	"rsa_pss_rsae_sha512":    tls.PSSWithSHA512,
	"ed25519":                tls.Ed25519,
	"mldsa44":                tls.MLDSA44,
	"mldsa65":                tls.MLDSA65,
	"mldsa87":                tls.MLDSA87,
}

func fatal(format string, args ...any) {
	fmt.Printf("FATAL "+format+"\n", args...)
	os.Exit(2)
}

func groupName(id tls.CurveID) string {
	for n, g := range groupNames {
		if g == id {
			return n
		}
	}
	return fmt.Sprintf("0x%04x", uint16(id))
}

func keyType(c *x509.Certificate) string {
	switch k := c.PublicKey.(type) {
	case *ecdsa.PublicKey:
		return "ecdsa-" + k.Curve.Params().Name
	case *rsa.PublicKey:
		return fmt.Sprintf("rsa-%d", k.N.BitLen())
	case ed25519.PublicKey:
		return "ed25519"
	case *mldsa.PublicKey:
		return strings.ToLower(strings.ReplaceAll(k.Parameters().String(), "-", ""))
	}
	return "unknown"
}

func pool(path string) *x509.CertPool {
	pem, err := os.ReadFile(path)
	if err != nil {
		fatal("reading %s: %v", path, err)
	}
	p := x509.NewCertPool()
	if !p.AppendCertsFromPEM(pem) {
		fatal("no certificate in %s", path)
	}
	return p
}

func describe(st tls.ConnectionState) string {
	return fmt.Sprintf("group=%s suite=%s hrr=%v", groupName(st.CurveID), tls.CipherSuiteName(st.CipherSuite), st.HelloRetryRequest)
}

func main() {
	mode := flag.String("mode", "", "server or client")
	addr := flag.String("addr", "127.0.0.1:0", "address to listen on or connect to (loopback only)")
	certFile := flag.String("cert", "", "certificate chain, leaf first (PEM)")
	keyFile := flag.String("key", "", "private key (PEM, PKCS#8)")
	caFile := flag.String("ca", "", "client: roots for the server; server: roots for client certificates")
	name := flag.String("name", "localhost", "client: the server name to ask for and verify")
	groups := flag.String("groups", "", "comma-separated key-exchange groups (default: Go's)")
	sigalgs := flag.String("sigalgs", "", "comma-separated schemes this side may sign with (default: all the key allows)")
	clientAuth := flag.String("clientauth", "none", "server: none, request or require")
	staple := flag.String("staple", "", "an OCSP response (DER) to staple to this side's certificate")
	count := flag.Int("count", 1, "server: connections to serve before exiting")
	send := flag.String("send", "hello from go", "client: the line to send")
	httpGet := flag.Bool("http", false, "client: send an HTTP/1.0 GET (what `openssl s_server -www` answers) instead of -send")
	timeout := flag.Int("timeout", 20, "seconds before any read or write gives up")
	flag.Parse()

	host, _, err := net.SplitHostPort(*addr)
	if err != nil || (host != "127.0.0.1" && host != "::1" && host != "localhost") {
		fatal("-addr must be a loopback address, got %q", *addr)
	}
	cfg := &tls.Config{MinVersion: tls.VersionTLS13, MaxVersion: tls.VersionTLS13}
	if *groups != "" {
		for _, g := range strings.Split(*groups, ",") {
			id, ok := groupNames[g]
			if !ok {
				fatal("group %q is not one Go has (pure MLKEM768 is not in crypto/tls)", g)
			}
			cfg.CurvePreferences = append(cfg.CurvePreferences, id)
		}
	}
	if *certFile != "" {
		cert, err := tls.LoadX509KeyPair(*certFile, *keyFile)
		if err != nil {
			fatal("loading %s and %s: %v", *certFile, *keyFile, err)
		}
		if *sigalgs != "" {
			for _, s := range strings.Split(*sigalgs, ",") {
				id, ok := schemeNames[s]
				if !ok {
					fatal("unknown signature scheme %q", s)
				}
				cert.SupportedSignatureAlgorithms = append(cert.SupportedSignatureAlgorithms, id)
			}
		}
		if *staple != "" {
			cert.OCSPStaple, err = os.ReadFile(*staple)
			if err != nil {
				fatal("reading %s: %v", *staple, err)
			}
		}
		cfg.Certificates = []tls.Certificate{cert}
	}
	limit := time.Duration(*timeout) * time.Second

	switch *mode {
	case "server":
		if *certFile == "" {
			fatal("a server needs -cert and -key")
		}
		switch *clientAuth {
		case "none":
		case "request":
			cfg.ClientAuth = tls.VerifyClientCertIfGiven
		case "require":
			cfg.ClientAuth = tls.RequireAndVerifyClientCert
		default:
			fatal("-clientauth is none, request or require")
		}
		if *clientAuth != "none" {
			if *caFile == "" {
				fatal("-clientauth needs -ca")
			}
			cfg.ClientCAs = pool(*caFile)
		}
		l, err := net.Listen("tcp", *addr)
		if err != nil {
			fatal("listen: %v", err)
		}
		fmt.Printf("port %d\n", l.Addr().(*net.TCPAddr).Port)
		for i := 0; i < *count; i++ {
			l.(*net.TCPListener).SetDeadline(time.Now().Add(limit))
			tcp, err := l.Accept()
			if err != nil {
				fmt.Printf("accept failed: %v\n", err)
				os.Exit(1)
			}
			tcp.SetDeadline(time.Now().Add(limit))
			c := tls.Server(tcp, cfg)
			if err := c.Handshake(); err != nil {
				fmt.Printf("handshake failed: %v\n", err)
				tcp.Close()
				continue
			}
			st := c.ConnectionState()
			client := "none"
			if len(st.PeerCertificates) > 0 {
				client = fmt.Sprintf("%q/%s", st.PeerCertificates[0].Subject.CommonName, keyType(st.PeerCertificates[0]))
			}
			line, err := bufio.NewReader(c).ReadString('\n')
			if err != nil && line == "" {
				fmt.Printf("conn %s client=%s read failed: %v\n", describe(st), client, err)
				c.Close()
				continue
			}
			line = strings.TrimRight(line, "\r\n")
			fmt.Fprintf(c, "echo %s\n", line)
			fmt.Printf("conn %s client=%s line=%s\n", describe(st), client, line)
			c.Close()
		}
	case "client":
		if *caFile == "" {
			fatal("a client needs -ca")
		}
		cfg.RootCAs = pool(*caFile)
		cfg.ServerName = *name
		tcp, err := net.DialTimeout("tcp", *addr, limit)
		if err != nil {
			fmt.Printf("ERR connect: %v\n", err)
			os.Exit(1)
		}
		tcp.SetDeadline(time.Now().Add(limit))
		c := tls.Client(tcp, cfg)
		if err := c.Handshake(); err != nil {
			fmt.Printf("ERR %v\n", err)
			os.Exit(1)
		}
		st := c.ConnectionState()
		if *httpGet {
			fmt.Fprint(c, "GET / HTTP/1.0\r\n\r\n")
		} else {
			fmt.Fprintf(c, "%s\n", *send)
		}
		line, err := bufio.NewReader(c).ReadString('\n')
		if err != nil && line == "" {
			fmt.Printf("ERR after the handshake (%s): %v\n", describe(st), err)
			os.Exit(1)
		}
		sum := sha256.Sum256(st.OCSPResponse)
		stapled := "0"
		if len(st.OCSPResponse) > 0 {
			stapled = fmt.Sprintf("%d:%x", len(st.OCSPResponse), sum[:6])
		}
		fmt.Printf("OK %s leaf=%s staple=%s reply=%s\n", describe(st), keyType(st.PeerCertificates[0]), stapled, strings.TrimRight(line, "\r\n"))
		c.Close()
	default:
		fatal("-mode is server or client")
	}
}
