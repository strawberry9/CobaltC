#!/bin/bash
# Makes what the interop checks, the x509 checks and the fuzz rounds read, in a new directory:
#   certs/      every key, certificate, CRL and OCSP response (mkcerts.sh; OpenSSL with ML-DSA)
#   extra/      the further x509 material (mint_b.sh; needs gocerts and gocrl, built here)
#   gopeer fakepg redir   the Go peers (go build)
#   k768.pub k1024.pub    ML-KEM public keys (DER) for the raw cases
#   usage: OPENSSL=/home/opt/openssl/bin/openssl prepare.sh DIR      (DIR must not exist)
# The OCSP responses are valid for seven days: prepare again after that.
set -u
here=$(cd "$(dirname "$0")" && pwd)
export OPENSSL="${OPENSSL:-/home/opt/openssl/bin/openssl}"
[ $# -eq 1 ] || { echo "usage: prepare.sh DIR"; exit 2; }
[ -e "$1" ] && { echo "prepare: $1 exists"; exit 2; }
mkdir -p "$1" || exit 2
S=$(cd "$1" && pwd)
command -v go > /dev/null || { echo "prepare: go not found"; exit 2; }
for p in gopeer fakepg redir gocerts gocrl
do
    (cd "$here/$p" && GOFLAGS=-mod=mod timeout 600 go build -o "$S/$p" . < /dev/null) || { echo "prepare: go build $p failed"; exit 1; }
done
timeout 900 "$here/mkcerts.sh" "$S/certs" < /dev/null > "$S/mkcerts.log" 2>&1 || { echo "prepare: mkcerts failed"; tail -5 "$S/mkcerts.log"; exit 1; }
GOCERTS="$S/gocerts" GOCRL="$S/gocrl" timeout 900 "$here/mint_b.sh" "$S/certs" "$S/extra" < /dev/null > "$S/mint_b.log" 2>&1 || { echo "prepare: mint_b failed"; tail -5 "$S/mint_b.log"; exit 1; }
for n in 768 1024
do
    timeout 60 "$OPENSSL" genpkey -algorithm "ML-KEM-$n" -out "$S/k$n.key" < /dev/null 2> /dev/null &&
        timeout 60 "$OPENSSL" pkey -in "$S/k$n.key" -pubout -outform DER -out "$S/k$n.pub" < /dev/null || { echo "prepare: ML-KEM-$n key failed"; exit 1; }
done
echo "prepared $S"
