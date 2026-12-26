// Mints CRLs with Go's crypto/x509 for the X3 tests: gocrl ROOT.pem ROOT.key REVOKED.pem OUTDIR
//
//	go.der          a current CRL listing REVOKED's serial
//	go_empty.der    a current CRL listing nothing
//	entry_crit.der  an entry with an unknown critical extension
//	entry_issuer.der an entry with a certificateIssuer extension (an indirect CRL's)
//	list_crit.der   the list with an unknown critical extension
//	list_noncrit.der the list with an unknown extension that is not critical (usable)
package main

import (
	"crypto"
	"crypto/rand"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/asn1"
	"encoding/pem"
	"fmt"
	"math/big"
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

func block(path string) []byte {
	text, err := os.ReadFile(path)
	must(err)
	b, _ := pem.Decode(text)
	if b == nil {
		must(fmt.Errorf("no PEM block in %s", path))
	}
	return b.Bytes
}

func main() {
	if len(os.Args) != 5 {
		os.Exit(2)
	}
	root, err := x509.ParseCertificate(block(os.Args[1]))
	must(err)
	k, err := x509.ParsePKCS8PrivateKey(block(os.Args[2]))
	must(err)
	key := k.(crypto.Signer)
	revoked, err := x509.ParseCertificate(block(os.Args[3]))
	must(err)
	out := os.Args[4]
	must(os.MkdirAll(out, 0o755))
	unknown := asn1.ObjectIdentifier{1, 3, 6, 1, 4, 1, 55555, 1}
	certIssuer := asn1.ObjectIdentifier{2, 5, 29, 29}
	// GeneralNames { directoryName: an empty Name }
	issuerValue := []byte{0x30, 0x04, 0xa4, 0x02, 0x30, 0x00}
	mint := func(name string, entries []x509.RevocationListEntry, extra []pkix.Extension) {
		tmpl := &x509.RevocationList{
			Number:                    big.NewInt(3000),
			ThisUpdate:                time.Now().Add(-time.Minute),
			NextUpdate:                time.Now().Add(30 * 24 * time.Hour),
			RevokedCertificateEntries: entries,
			ExtraExtensions:           extra,
		}
		der, err := x509.CreateRevocationList(rand.Reader, tmpl, root, key)
		must(err)
		must(os.WriteFile(filepath.Join(out, name), der, 0o644))
	}
	when := time.Now().Add(-time.Hour)
	plain := []x509.RevocationListEntry{{SerialNumber: revoked.SerialNumber, RevocationTime: when, ReasonCode: 1}}
	mint("go.der", plain, nil)
	mint("go_empty.der", nil, nil)
	mint("entry_crit.der", []x509.RevocationListEntry{{SerialNumber: big.NewInt(424242), RevocationTime: when,
		ExtraExtensions: []pkix.Extension{{Id: unknown, Critical: true, Value: []byte{0x05, 0x00}}}}}, nil)
	mint("entry_issuer.der", []x509.RevocationListEntry{{SerialNumber: big.NewInt(424242), RevocationTime: when,
		ExtraExtensions: []pkix.Extension{{Id: certIssuer, Critical: true, Value: issuerValue}}}}, nil)
	mint("list_crit.der", plain, []pkix.Extension{{Id: unknown, Critical: true, Value: []byte{0x05, 0x00}}})
	mint("list_noncrit.der", plain, []pkix.Extension{{Id: unknown, Critical: false, Value: []byte{0x05, 0x00}}})
}
