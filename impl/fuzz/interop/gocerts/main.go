// Mints certificate chains with Go's crypto/x509 for the X2 tests: gocerts OUTDIR
//
//	go87/      ML-DSA-87 root -> ML-DSA-87 leaf
//	go65x/     ML-DSA-65 root -> ML-DSA-65 intermediate -> ML-DSA-44 leaf
//	gomixed/   ML-DSA-87 root -> ECDSA P-384 intermediate -> ECDSA P-256 leaf
//	goec/      ECDSA P-384 root -> ML-DSA-65 leaf
//
// Each directory holds root.pem, full.pem (the leaf, then the intermediates) and leaf.key (PKCS #8).
package main

import (
	"crypto"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/mldsa"
	"crypto/rand"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/pem"
	"fmt"
	"math/big"
	"net"
	"os"
	"path/filepath"
	"time"
)

func must(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func newKey(kind string) crypto.Signer {
	switch kind {
	case "mldsa44":
		k, err := mldsa.GenerateKey(mldsa.MLDSA44())
		must(err)
		return k
	case "mldsa65":
		k, err := mldsa.GenerateKey(mldsa.MLDSA65())
		must(err)
		return k
	case "mldsa87":
		k, err := mldsa.GenerateKey(mldsa.MLDSA87())
		must(err)
		return k
	case "p256":
		k, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
		must(err)
		return k
	case "p384":
		k, err := ecdsa.GenerateKey(elliptic.P384(), rand.Reader)
		must(err)
		return k
	}
	must(fmt.Errorf("unknown key kind %s", kind))
	return nil
}

var serial int64 = 7000

type node struct {
	key  crypto.Signer
	cert *x509.Certificate
	der  []byte
}

func issue(name string, kind string, ca bool, parent *node) *node {
	serial++
	key := newKey(kind)
	tmpl := &x509.Certificate{
		SerialNumber:          big.NewInt(serial),
		Subject:               pkix.Name{Organization: []string{"CobaltC interop"}, CommonName: name},
		NotBefore:             time.Now().Add(-time.Hour),
		NotAfter:              time.Now().Add(365 * 24 * time.Hour),
		BasicConstraintsValid: true,
		IsCA:                  ca,
	}
	if ca {
		tmpl.KeyUsage = x509.KeyUsageCertSign | x509.KeyUsageCRLSign | x509.KeyUsageDigitalSignature
	} else {
		tmpl.KeyUsage = x509.KeyUsageDigitalSignature
		tmpl.ExtKeyUsage = []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}
		tmpl.DNSNames = []string{"localhost"}
		tmpl.IPAddresses = []net.IP{net.ParseIP("127.0.0.1")}
	}
	signer := key
	issuer := tmpl
	if parent != nil {
		signer = parent.key
		issuer = parent.cert
	}
	der, err := x509.CreateCertificate(rand.Reader, tmpl, issuer, key.Public(), signer)
	must(err)
	cert, err := x509.ParseCertificate(der)
	must(err)
	return &node{key: key, cert: cert, der: der}
}

func pemOf(kind string, der []byte) []byte {
	return pem.EncodeToMemory(&pem.Block{Type: kind, Bytes: der})
}

func write(dir string, root *node, chain ...*node) {
	must(os.MkdirAll(dir, 0o755))
	must(os.WriteFile(filepath.Join(dir, "root.pem"), pemOf("CERTIFICATE", root.der), 0o644))
	var full []byte
	for _, n := range chain {
		full = append(full, pemOf("CERTIFICATE", n.der)...)
	}
	must(os.WriteFile(filepath.Join(dir, "full.pem"), full, 0o644))
	pk, err := x509.MarshalPKCS8PrivateKey(chain[0].key)
	must(err)
	must(os.WriteFile(filepath.Join(dir, "leaf.key"), pemOf("PRIVATE KEY", pk), 0o600))
}

func main() {
	if len(os.Args) != 2 {
		os.Exit(2)
	}
	out := os.Args[1]
	r := issue("go87 root", "mldsa87", true, nil)
	write(filepath.Join(out, "go87"), r, issue("go87 leaf", "mldsa87", false, r))
	r = issue("go65x root", "mldsa65", true, nil)
	i := issue("go65x intermediate", "mldsa65", true, r)
	write(filepath.Join(out, "go65x"), r, issue("go65x leaf", "mldsa44", false, i), i)
	r = issue("gomixed root", "mldsa87", true, nil)
	i = issue("gomixed intermediate", "p384", true, r)
	write(filepath.Join(out, "gomixed"), r, issue("gomixed leaf", "p256", false, i), i)
	r = issue("goec root", "p384", true, nil)
	write(filepath.Join(out, "goec"), r, issue("goec leaf", "mldsa65", false, r))
}
