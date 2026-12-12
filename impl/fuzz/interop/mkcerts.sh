#!/usr/bin/env bash
# Mints every key, certificate, chain, CRL and OCSP response the interop suite uses.
#
#   usage: OPENSSL=/home/opt/openssl/bin/openssl mkcerts.sh OUTDIR
#
# OUTDIR is created (it must not exist). With an OpenSSL that has no ML-DSA (3.0) only the
# classical families are made and `OUTDIR/NO_PQ` is written, so callers can skip the PQ checks.
#
# Families (each directory holds root.key root.pem leaf.key leaf.pem full.pem chain.pem
# client.key client.pem client_full.pem):
#   p256 p384 rsa2048 rsa3072 ed25519          classical, root -> leaf
#   mldsa44 mldsa65 mldsa87                    ML-DSA, root -> leaf
#   mldsa44ec mldsa65ec mldsa87ec              ECDSA P-384 root -> ML-DSA leaf and client
#   mixed       ML-DSA-65 root -> ECDSA P-384 intermediate -> ML-DSA-44 leaf
#   mldsa87x2   ML-DSA-87 root -> two ML-DSA-87 intermediates -> ML-DSA-87 leaf (about 22 kB)
#   p256x2      ECDSA P-256 root -> two intermediates -> leaf
#   slhdsa      SLH-DSA-SHA2-128s root -> P-256 leaf (an algorithm std does not have)
#   weak        P-256 root -> RSA-1024 intermediate -> P-256 leaf
#   expired     P-256 root -> a leaf that expired in 2021
# full.pem is the leaf followed by its intermediates (what a server sends); chain.pem is the
# intermediates alone (for `s_server -cert_chain`), possibly empty. Every leaf names
# DNS:localhost and IP:127.0.0.1 and has the serverAuth usage; every client certificate has
# clientAuth.
#
# Revocation material, in p384, rsa3072, mldsa87 and mldsa87ec (the families the profiles need):
#   revoked.key revoked.pem revoked_full.pem   a second leaf, revoked
#   crl.pem crl.der            a current CRL listing `revoked`
#   crl_expired.pem            the same with nextUpdate in the past
#   crl_badsig.der             crl.der with one signature bit flipped
#   ocsp_good.der              OCSP response for leaf: good, signed by the root, SHA-1 CertID
#   ocsp_good_sha256.der       the same with a SHA-256 CertID
#   ocsp_revoked.der           OCSP response for `revoked`: revoked
#   ocsp_wrong.der             a good response for another certificate (client)
#   ocsp_stale.der             a good response for leaf whose nextUpdate is 1 minute after minting
#   ocsp_delegated.der         good, signed by responder.pem (issued by the root, OCSPSigning)
#   ocsp_noeku.der             good, signed by noeku.pem (issued by the root, no OCSPSigning)
#   responder.{key,pem} noeku.{key,pem}
# Every ML-DSA key NAME.key (OpenSSL's default PKCS#8 shape: seed and expanded key) also exists as
# NAME.seed.key (seed only: the shape Go reads and std writes) and NAME.priv.key (expanded only).
# No name of a person appears in any subject.
set -u
O="${OPENSSL:-openssl}"
[ $# -eq 1 ] || { echo "usage: mkcerts.sh OUTDIR"; exit 2; }
OUT="$1"
[ -e "$OUT" ] && { echo "mkcerts: $OUT exists"; exit 2; }
mkdir -p "$OUT" || exit 2
cd "$OUT" || exit 2
PQ=1
"$O" list -signature-algorithms 2>/dev/null | grep -q 'ML-DSA-87' || PQ=0
[ $PQ = 1 ] || echo "this OpenSSL has no ML-DSA" > NO_PQ

cat > ca.ext <<'EOF'
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign,digitalSignature
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
EOF
cat > leaf.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost,IP:127.0.0.1
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
EOF
cat > client.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=clientAuth
subjectAltName=DNS:client.test
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
EOF
cat > responder.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=OCSPSigning
noCheck=ignored
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
EOF
cat > noeku.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
EOF

FAILED=0
die()
{
    echo "mkcerts: $*"
    FAILED=1
}

# key FILE KIND
key()
{
    case "$2" in
        p256)    "$O" genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$1" 2>/dev/null ;;
        p384)    "$O" genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 -out "$1" 2>/dev/null ;;
        rsa1024) "$O" genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:1024 -out "$1" 2>/dev/null ;;
        rsa2048) "$O" genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$1" 2>/dev/null ;;
        rsa3072) "$O" genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$1" 2>/dev/null ;;
        ed25519) "$O" genpkey -algorithm ED25519 -out "$1" 2>/dev/null ;;
        mldsa44) "$O" genpkey -algorithm ML-DSA-44 -out "$1" 2>/dev/null ;;
        mldsa65) "$O" genpkey -algorithm ML-DSA-65 -out "$1" 2>/dev/null ;;
        mldsa87) "$O" genpkey -algorithm ML-DSA-87 -out "$1" 2>/dev/null ;;
        slhdsa)  "$O" genpkey -algorithm SLH-DSA-SHA2-128s -out "$1" 2>/dev/null ;;
        *)       die "unknown key kind $2" ;;
    esac
    [ -s "$1" ] || die "key $1 ($2) not made"
    case "$2" in
        mldsa*)
            # OpenSSL writes the seed and the expanded key together; Go reads only the seed form.
            "$O" pkey -in "$1" -provparam ml-dsa.output_formats=seed-only -out "${1%.key}.seed.key" 2>/dev/null
            "$O" pkey -in "$1" -provparam ml-dsa.output_formats=priv-only -out "${1%.key}.priv.key" 2>/dev/null
            [ -s "${1%.key}.seed.key" ] && [ -s "${1%.key}.priv.key" ] || die "seed/priv forms of $1 not made"
            ;;
    esac
}

# The digest option for a signature made with an issuer key of KIND. RSA roots sign with SHA-384
# so that the rsa3072 family fits the cnsa1 profile.
md()
{
    case "$1" in
        p384|rsa3072) echo "-sha384" ;;
        p256|rsa1024|rsa2048) echo "-sha256" ;;
        *) echo "" ;;
    esac
}

SERIAL=1000
# root DIR KIND SUBJECT
root()
{
    mkdir -p "$1"
    key "$1/root.key" "$2"
    # shellcheck disable=SC2046
    "$O" req -x509 -new -key "$1/root.key" -subj "/O=CobaltC interop/CN=$3" -days 3650 $(md "$2") \
        -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign,cRLSign,digitalSignature \
        -out "$1/root.pem" 2>"$1/root.err" || die "root $1: $(tail -n 1 "$1/root.err")"
}

# issue OUTBASE KIND SUBJECT ISSUERBASE ISSUERKIND EXTFILE [x509 options...]
# Makes OUTBASE.key and OUTBASE.pem signed by ISSUERBASE.{key,pem}.
issue()
{
    local out=$1 kind=$2 subj=$3 ib=$4 ik=$5 ext=$6
    shift 6
    SERIAL=$((SERIAL + 1))
    key "$out.key" "$kind"
    "$O" req -new -key "$out.key" -subj "/O=CobaltC interop/CN=$subj" -out "$out.csr" 2>"$out.err" || die "csr $out: $(tail -n 1 "$out.err")"
    # shellcheck disable=SC2046
    "$O" x509 -req -in "$out.csr" -CA "$ib.pem" -CAkey "$ib.key" -set_serial "$SERIAL" -days 365 $(md "$ik") \
        -extfile "$ext" "$@" -out "$out.pem" 2>"$out.err" || die "cert $out: $(tail -n 1 "$out.err")"
    rm -f "$out.csr" "$out.err"
}

# family DIR KIND: root -> leaf, and a client certificate.
family()
{
    local d=$1 k=$2
    root "$d" "$k" "$d root"
    issue "$d/leaf" "$k" "$d leaf" "$d/root" "$k" leaf.ext
    issue "$d/client" "$k" "$d client" "$d/root" "$k" client.ext
    cp "$d/leaf.pem" "$d/full.pem"
    : > "$d/chain.pem"
    cp "$d/client.pem" "$d/client_full.pem"
}

# revocation DIR KIND: a revoked leaf, CRLs and OCSP responses under DIR's root.
revocation()
{
    local d=$1 k=$2 m
    m=$(md "$k")
    issue "$d/revoked" "$k" "$d revoked" "$d/root" "$k" leaf.ext
    cp "$d/revoked.pem" "$d/revoked_full.pem"
    issue "$d/responder" "$k" "$d responder" "$d/root" "$k" responder.ext
    issue "$d/noeku" "$k" "$d no eku" "$d/root" "$k" noeku.ext
    mkdir -p "$d/db"
    : > "$d/db/index.txt"
    echo 2000 > "$d/db/crlnumber"
    cat > "$d/ca.cnf" <<EOF
[ ca ]
default_ca = d
[ d ]
database = $d/db/index.txt
crlnumber = $d/db/crlnumber
new_certs_dir = $d/db
default_md = ${m:+${m#-}}
default_crl_days = 30
crl_extensions = crlext
unique_subject = no
[ crlext ]
authorityKeyIdentifier = keyid
EOF
    [ -n "$m" ] || sed -i 's/^default_md = $/default_md = default/' "$d/ca.cnf"
    local ca="$O ca -batch -config $d/ca.cnf -cert $d/root.pem -keyfile $d/root.key"
    $ca -valid "$d/leaf.pem" >/dev/null 2>"$d/ca.err" || die "ca -valid $d: $(tail -n 1 "$d/ca.err")"
    $ca -valid "$d/client.pem" >/dev/null 2>>"$d/ca.err" || die "ca -valid client $d"
    $ca -revoke "$d/revoked.pem" -crl_reason keyCompromise >/dev/null 2>>"$d/ca.err" || die "ca -revoke $d: $(tail -n 1 "$d/ca.err")"
    $ca -gencrl -out "$d/crl.pem" >/dev/null 2>>"$d/ca.err" || die "gencrl $d: $(tail -n 1 "$d/ca.err")"
    $ca -gencrl -crl_lastupdate 20250101000000Z -crl_nextupdate 20250201000000Z -out "$d/crl_expired.pem" >/dev/null 2>>"$d/ca.err" || die "gencrl expired $d: $(tail -n 1 "$d/ca.err")"
    "$O" crl -in "$d/crl.pem" -outform DER -out "$d/crl.der" 2>/dev/null || die "crl der $d"
    python3 - "$d/crl.der" "$d/crl_badsig.der" <<'EOF'
import sys
b = bytearray(open(sys.argv[1], "rb").read())
b[-3] ^= 0x04
open(sys.argv[2], "wb").write(bytes(b))
EOF
    local rmd=""
    [ -n "$m" ] && rmd="-rmd ${m#-}"
    local oc="$O ocsp -no_nonce $rmd -index $d/db/index.txt -CA $d/root.pem -issuer $d/root.pem"
    $oc -rsigner "$d/root.pem" -rkey "$d/root.key" -cert "$d/leaf.pem" -ndays 7 -respout "$d/ocsp_good.der" >/dev/null 2>"$d/ocsp.err" || die "ocsp good $d: $(tail -n 1 "$d/ocsp.err")"
    # shellcheck disable=SC2086
    "$O" ocsp -no_nonce $rmd -index "$d/db/index.txt" -CA "$d/root.pem" -issuer "$d/root.pem" -sha256 -rsigner "$d/root.pem" -rkey "$d/root.key" -cert "$d/leaf.pem" -ndays 7 -respout "$d/ocsp_good_sha256.der" >/dev/null 2>>"$d/ocsp.err" || die "ocsp sha256 $d: $(tail -n 1 "$d/ocsp.err")"
    $oc -rsigner "$d/root.pem" -rkey "$d/root.key" -cert "$d/revoked.pem" -ndays 7 -respout "$d/ocsp_revoked.der" >/dev/null 2>>"$d/ocsp.err" || die "ocsp revoked $d"
    $oc -rsigner "$d/root.pem" -rkey "$d/root.key" -cert "$d/client.pem" -ndays 7 -respout "$d/ocsp_wrong.der" >/dev/null 2>>"$d/ocsp.err" || die "ocsp wrong $d"
    $oc -rsigner "$d/root.pem" -rkey "$d/root.key" -cert "$d/leaf.pem" -nmin 1 -respout "$d/ocsp_stale.der" >/dev/null 2>>"$d/ocsp.err" || die "ocsp stale $d"
    $oc -rsigner "$d/responder.pem" -rkey "$d/responder.key" -cert "$d/leaf.pem" -ndays 7 -respout "$d/ocsp_delegated.der" >/dev/null 2>>"$d/ocsp.err" || die "ocsp delegated $d"
    $oc -rsigner "$d/noeku.pem" -rkey "$d/noeku.key" -cert "$d/leaf.pem" -ndays 7 -respout "$d/ocsp_noeku.der" >/dev/null 2>>"$d/ocsp.err" || die "ocsp noeku $d"
    date -u +%s > "$d/ocsp_stale.minted"
}

for k in p256 p384 rsa2048 rsa3072 ed25519; do family $k $k; done
revocation p384 p384
revocation rsa3072 rsa3072

# p256x2: two intermediates.
root p256x2 p256 "p256x2 root"
issue p256x2/int1 p256 "p256x2 intermediate 1" p256x2/root p256 ca.ext
issue p256x2/int2 p256 "p256x2 intermediate 2" p256x2/int1 p256 ca.ext
issue p256x2/leaf p256 "p256x2 leaf" p256x2/int2 p256 leaf.ext
cat p256x2/int2.pem p256x2/int1.pem > p256x2/chain.pem
cat p256x2/leaf.pem p256x2/chain.pem > p256x2/full.pem

# weak: an RSA-1024 intermediate.
root weak p256 "weak root"
issue weak/int1 rsa1024 "weak intermediate" weak/root p256 ca.ext
issue weak/leaf p256 "weak leaf" weak/int1 rsa1024 leaf.ext
cp weak/int1.pem weak/chain.pem
cat weak/leaf.pem weak/chain.pem > weak/full.pem

# expired: `openssl x509 -req` takes explicit dates with -not_before/-not_after (3.4 and later);
# older ones go through `openssl ca`.
root expired p256 "expired root"
key expired/leaf.key p256
"$O" req -new -key expired/leaf.key -subj "/O=CobaltC interop/CN=expired leaf" -out expired/leaf.csr 2>/dev/null
mkdir -p expired/db
: > expired/db/index.txt
echo 3000 > expired/db/serial
cat > expired/ca.cnf <<EOF
[ ca ]
default_ca = d
[ d ]
database = expired/db/index.txt
serial = expired/db/serial
new_certs_dir = expired/db
default_md = sha256
policy = p
copy_extensions = none
x509_extensions = leaf
[ p ]
organizationName = optional
commonName = supplied
[ leaf ]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = DNS:localhost,IP:127.0.0.1
EOF
"$O" ca -batch -config expired/ca.cnf -cert expired/root.pem -keyfile expired/root.key -startdate 20200101000000Z -enddate 20210101000000Z \
    -in expired/leaf.csr -out expired/leaf.pem >/dev/null 2>expired/ca.err || die "expired leaf: $(tail -n 1 expired/ca.err)"
cp expired/leaf.pem expired/full.pem
: > expired/chain.pem

if [ $PQ = 1 ]
then
    for k in mldsa44 mldsa65 mldsa87; do family $k $k; done
    revocation mldsa87 mldsa87

    root mixed mldsa65 "mixed root"
    issue mixed/int1 p384 "mixed intermediate" mixed/root mldsa65 ca.ext
    issue mixed/leaf mldsa44 "mixed leaf" mixed/int1 p384 leaf.ext
    cp mixed/int1.pem mixed/chain.pem
    cat mixed/leaf.pem mixed/chain.pem > mixed/full.pem

    root mldsa87x2 mldsa87 "mldsa87x2 root"
    issue mldsa87x2/int1 mldsa87 "mldsa87x2 intermediate 1" mldsa87x2/root mldsa87 ca.ext
    issue mldsa87x2/int2 mldsa87 "mldsa87x2 intermediate 2" mldsa87x2/int1 mldsa87 ca.ext
    issue mldsa87x2/leaf mldsa87 "mldsa87x2 leaf" mldsa87x2/int2 mldsa87 leaf.ext
    issue mldsa87x2/client mldsa87 "mldsa87x2 client" mldsa87x2/int2 mldsa87 client.ext
    cat mldsa87x2/int2.pem mldsa87x2/int1.pem > mldsa87x2/chain.pem
    cat mldsa87x2/leaf.pem mldsa87x2/chain.pem > mldsa87x2/full.pem
    cat mldsa87x2/client.pem mldsa87x2/chain.pem > mldsa87x2/client_full.pem

    # ML-DSA leaves under a classical root: the handshake signature is ML-DSA, every certificate
    # signature ECDSA. Go 1.27 leaves ML-DSA out of signature_algorithms_cert, and OpenSSL then
    # will not present a certificate that an ML-DSA key signed; these families still let that
    # pair exercise ML-DSA in CertificateVerify.
    for k in mldsa44 mldsa65 mldsa87
    do
        root ${k}ec p384 "${k}ec root"
        issue ${k}ec/leaf $k "${k}ec leaf" ${k}ec/root p384 leaf.ext
        issue ${k}ec/client $k "${k}ec client" ${k}ec/root p384 client.ext
        cp ${k}ec/leaf.pem ${k}ec/full.pem
        : > ${k}ec/chain.pem
        cp ${k}ec/client.pem ${k}ec/client_full.pem
    done
    revocation mldsa87ec p384

    root slhdsa slhdsa "slhdsa root"
    issue slhdsa/leaf p256 "slhdsa leaf" slhdsa/root slhdsa leaf.ext
    cp slhdsa/leaf.pem slhdsa/full.pem
    : > slhdsa/chain.pem
fi

# Every root in one file, for peers that trust all of them.
cat ./*/root.pem > all_roots.pem

# Verify what was made with the same OpenSSL: every leaf against its root and chain.
for d in */
do
    d=${d%/}
    [ -s "$d/leaf.pem" ] || continue
    case "$d" in
        expired|weak) continue ;;
    esac
    if [ -s "$d/chain.pem" ]
    then
        "$O" verify -CAfile "$d/root.pem" -untrusted "$d/chain.pem" "$d/leaf.pem" >/dev/null 2>&1 || die "verify $d/leaf.pem"
    else
        "$O" verify -CAfile "$d/root.pem" "$d/leaf.pem" >/dev/null 2>&1 || die "verify $d/leaf.pem"
    fi
done
for d in p384 rsa3072 mldsa87 mldsa87ec
do
    [ -d "$d/db" ] || continue
    "$O" crl -in "$d/crl.pem" -CAfile "$d/root.pem" -noout 2>&1 | grep -q 'verify OK' || die "crl $d does not verify"
    "$O" ocsp -no_nonce -respin "$d/ocsp_good.der" -CAfile "$d/root.pem" -issuer "$d/root.pem" -cert "$d/leaf.pem" 2>&1 | grep -q ': good' || die "ocsp_good $d does not verify"
    "$O" ocsp -no_nonce -respin "$d/ocsp_revoked.der" -CAfile "$d/root.pem" -issuer "$d/root.pem" -cert "$d/revoked.pem" 2>&1 | grep -q ': revoked' || die "ocsp_revoked $d"
    "$O" ocsp -no_nonce -respin "$d/ocsp_delegated.der" -CAfile "$d/root.pem" -issuer "$d/root.pem" -cert "$d/leaf.pem" 2>&1 | grep -q ': good' || die "ocsp_delegated $d"
done
rm -f ./*.ext.bak
if [ $FAILED = 0 ]
then
    echo "mkcerts: ok ($(ls -d */ | wc -l) families in $OUT, pq=$PQ)"
else
    echo "mkcerts: FAILED"
    exit 1
fi
