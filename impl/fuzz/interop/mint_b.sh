#!/bin/bash
# Mints the further x509 test material beside the families of mkcerts.sh.
#   usage: mint_b.sh CERTS OUT      CERTS: mkcerts.sh's output (read only); OUT: created, must not exist
# Every openssl call is bounded (timeout 60, standard input closed, -batch where it could prompt).
set -u
O="${OPENSSL:-/home/opt/openssl/bin/openssl}"
[ $# -eq 2 ] || { echo "usage: mint_b.sh CERTS OUT"; exit 2; }
CERTS="$(cd "$1" && pwd)" || exit 2
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$2"
[ -e "$OUT" ] && { echo "mint_b: $OUT exists"; exit 2; }
mkdir -p "$OUT" || exit 2
cd "$OUT" || exit 2
FAILED=0
die()
{
    echo "mint_b: $*"
    FAILED=1
}
ssl()
{
    timeout 60 "$O" "$@" < /dev/null
}

cat > ca.ext <<'XEOF'
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign,digitalSignature
XEOF
cat > leaf.ext <<'XEOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost,IP:127.0.0.1
XEOF
cat > urls.ext <<'XEOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost,IP:127.0.0.1
crlDistributionPoints=URI:http://crl.test/a.crl,URI:http://crl.test/b.crl
authorityInfoAccess=OCSP;URI:http://ocsp.test/,caIssuers;URI:http://ca.test/root.cer
XEOF

# key FILE KIND
key()
{
    case "$2" in
        p256)    ssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$1" 2>/dev/null ;;
        p384)    ssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 -out "$1" 2>/dev/null ;;
        rsa1024) ssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:1024 -out "$1" 2>/dev/null ;;
        rsa2048) ssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$1" 2>/dev/null ;;
        rsa3072) ssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$1" 2>/dev/null ;;
        mldsa44) ssl genpkey -algorithm ML-DSA-44 -out "$1" 2>/dev/null ;;
        mldsa65) ssl genpkey -algorithm ML-DSA-65 -out "$1" 2>/dev/null ;;
        mldsa87) ssl genpkey -algorithm ML-DSA-87 -out "$1" 2>/dev/null ;;
        *)       die "unknown key kind $2" ;;
    esac
    [ -s "$1" ] || die "key $1 ($2) not made"
}
md()
{
    case "$1" in
        p384|rsa3072|sha384) echo "-sha384" ;;
        p256|rsa1024|rsa2048) echo "-sha256" ;;
        *) echo "" ;;
    esac
}
# root DIR KIND SUBJECT [MDKIND]
root()
{
    mkdir -p "$1"
    key "$1/root.key" "$2"
    # shellcheck disable=SC2046
    ssl req -x509 -new -key "$1/root.key" -subj "/O=CobaltC interop/CN=$3" -days 3650 $(md "${4:-$2}") \
        -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign,cRLSign,digitalSignature \
        -out "$1/root.pem" 2>"$1/root.err" || die "root $1: $(tail -n 1 "$1/root.err")"
}
SERIAL=5000
# issue OUTBASE KIND SUBJECT ISSUERBASE MDKIND EXTFILE
issue()
{
    local out=$1 kind=$2 subj=$3 ib=$4 ik=$5 ext=$6
    SERIAL=$((SERIAL + 1))
    key "$out.key" "$kind"
    ssl req -new -key "$out.key" -subj "/O=CobaltC interop/CN=$subj" -out "$out.csr" 2>"$out.err" || die "csr $out: $(tail -n 1 "$out.err")"
    # shellcheck disable=SC2046
    ssl x509 -req -in "$out.csr" -CA "$ib.pem" -CAkey "$ib.key" -set_serial "$SERIAL" -days 365 $(md "$ik") \
        -extfile "$ext" -out "$out.pem" 2>"$out.err" || die "cert $out: $(tail -n 1 "$out.err")"
    rm -f "$out.csr" "$out.err"
}

# ---- X1 ----
# weakroot: an RSA-1024 root -> P-256 leaf.
root weakroot rsa1024 "weakroot root"
issue weakroot/leaf p256 "weakroot leaf" weakroot/root rsa1024 leaf.ext
# rsa2048s384: an RSA-2048 root signing with SHA-384 (below the cnsa1 floor by its size alone).
root rsa2048s384 rsa2048 "rsa2048s384 root" sha384
issue rsa2048s384/leaf rsa2048 "rsa2048s384 leaf" rsa2048s384/root sha384 leaf.ext
# urls: a leaf with CRL distribution points and authority information access; its serial as openssl prints it.
root urls p256 "urls root"
issue urls/leaf p256 "urls leaf" urls/root p256 urls.ext
ssl x509 -in urls/leaf.pem -noout -serial | sed 's/^serial=//' > urls/leaf.serial

# ---- X2 ----
# Chains minted by Go's crypto/x509 (go87, go65x, gomixed, goec).
timeout 60 "${GOCERTS:-$HERE/gocerts/gocerts}" . < /dev/null || die "gocerts"
# root_bc DIR KIND SUBJECT BASICCONSTRAINTS
root_bc()
{
    mkdir -p "$1"
    key "$1/root.key" "$2"
    ssl req -x509 -new -key "$1/root.key" -subj "/O=CobaltC interop/CN=$3" -days 3650 \
        -addext "basicConstraints=$4" -addext keyUsage=critical,keyCertSign,cRLSign,digitalSignature \
        -out "$1/root.pem" 2>"$1/root.err" || die "root $1: $(tail -n 1 "$1/root.err")"
}
cat > dnsleaf.ext <<'XEOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost
XEOF
cat > dnsleaf2.ext <<'XEOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:a.example.test
XEOF
cat > ca_nosign.ext <<'XEOF'
basicConstraints=critical,CA:TRUE
keyUsage=critical,digitalSignature
XEOF
cat > ca_nc.ext <<'XEOF'
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign
nameConstraints=critical,permitted;DNS:example.test
XEOF
cat > leaf_ke.ext <<'XEOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost
XEOF
if ssl list -signature-algorithms 2>/dev/null | grep -q 'ML-DSA-87'
then
    # mlpath: an ML-DSA root whose path length is 0, with an intermediate below it all the same.
    root_bc mlpath mldsa65 "mlpath root" "critical,CA:TRUE,pathlen:0"
    issue mlpath/int1 mldsa65 "mlpath intermediate" mlpath/root mldsa65 ca.ext
    issue mlpath/leaf mldsa44 "mlpath leaf" mlpath/int1 mldsa65 dnsleaf.ext
    issue mlpath/direct mldsa44 "mlpath direct leaf" mlpath/root mldsa65 dnsleaf.ext
    cat mlpath/leaf.pem mlpath/int1.pem > mlpath/full.pem
    # mlusage: an ML-DSA intermediate whose key usage does not let it sign certificates.
    root_bc mlusage mldsa65 "mlusage root" "critical,CA:TRUE"
    issue mlusage/int1 mldsa65 "mlusage intermediate" mlusage/root mldsa65 ca_nosign.ext
    issue mlusage/leaf mldsa65 "mlusage leaf" mlusage/int1 mldsa65 dnsleaf.ext
    cat mlusage/leaf.pem mlusage/int1.pem > mlusage/full.pem
    # mlnc: an ML-DSA intermediate constrained to example.test, with a leaf outside and one inside.
    root_bc mlnc mldsa87 "mlnc root" "critical,CA:TRUE"
    issue mlnc/int1 mldsa87 "mlnc intermediate" mlnc/root mldsa87 ca_nc.ext
    issue mlnc/leaf mldsa87 "mlnc leaf outside" mlnc/int1 mldsa87 dnsleaf.ext
    issue mlnc/inside mldsa87 "mlnc leaf inside" mlnc/int1 mldsa87 dnsleaf2.ext
    cat mlnc/leaf.pem mlnc/int1.pem > mlnc/full.pem
    cat mlnc/inside.pem mlnc/int1.pem > mlnc/inside_full.pem
    # mlku: an ML-DSA leaf whose key usage has keyEncipherment (RFC 9881 forbids it).
    root_bc mlku mldsa44 "mlku root" "critical,CA:TRUE"
    issue mlku/leaf mldsa44 "mlku leaf" mlku/root mldsa44 leaf_ke.ext
    # spki: the SubjectPublicKeyInfo of mkcerts' ML-DSA leaves, as openssl writes it.
    mkdir -p spki params
    for k in mldsa44 mldsa65 mldsa87
    do
        ssl pkey -in "$CERTS/$k/leaf.key" -pubout -outform DER -out "spki/$k.der" 2>/dev/null || die "spki $k"
    done
    # params: a certificate re-encoded unchanged, and with NULL parameters in its signature algorithm.
    python3 -I "$HERE/reencode.py" "$CERTS/mldsa44/leaf.pem" params/same.pem same || die "reencode same"
    python3 -I "$HERE/reencode.py" "$CERTS/mldsa44/leaf.pem" params/null.pem null || die "reencode null"
    python3 -I "$HERE/reencode.py" "$CERTS/p256/leaf.pem" params/ec_same.pem same || die "reencode ec same"
fi

# ---- X4 ----
cat > responder.ext <<'XEOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=OCSPSigning
XEOF
# ocsp_extra FAMILY RMD   (FAMILY of mkcerts with revocation material; RMD: -rmd NAME or empty)
ocsp_extra()
{
    local f=$1 rmd=$2 d="ocsp_$1"
    mkdir -p "$d"
    cp "$CERTS/$f/db/index.txt" "$d/index.txt"
    : > "$d/empty.txt"
    # shellcheck disable=SC2086
    local oc="ssl ocsp -no_nonce $rmd -CA $CERTS/$f/root.pem -issuer $CERTS/$f/root.pem -rsigner $CERTS/$f/root.pem -rkey $CERTS/$f/root.key -ndays 7"
    # unknown: the responder has no record of the leaf.
    $oc -index "$d/empty.txt" -cert "$CERTS/$f/leaf.pem" -respout "$d/unknown.der" >/dev/null 2>"$d/err" || die "ocsp unknown $f: $(tail -n 1 "$d/err")"
    # bykey: the responder named by the hash of its key.
    $oc -index "$d/index.txt" -resp_key_id -cert "$CERTS/$f/leaf.pem" -respout "$d/bykey.der" >/dev/null 2>"$d/err" || die "ocsp bykey $f: $(tail -n 1 "$d/err")"
    # nocerts: no certificate carried in the response.
    $oc -index "$d/index.txt" -resp_no_certs -cert "$CERTS/$f/leaf.pem" -respout "$d/nocerts.der" >/dev/null 2>"$d/err" || die "ocsp nocerts $f: $(tail -n 1 "$d/err")"
    # two: one response for the client and the leaf.
    $oc -index "$d/index.txt" -cert "$CERTS/$f/client.pem" -cert "$CERTS/$f/leaf.pem" -respout "$d/two.der" >/dev/null 2>"$d/err" || die "ocsp two $f: $(tail -n 1 "$d/err")"
    # other: signed by a responder with OCSPSigning that ANOTHER authority issued (urls/root).
    if [ ! -f other_responder.pem ]
    then
        issue other_responder p256 "other responder" urls/root p256 responder.ext
    fi
    ssl ocsp -no_nonce -rmd sha256 -index "$d/index.txt" -CA "$CERTS/$f/root.pem" -issuer "$CERTS/$f/root.pem" -rsigner other_responder.pem -rkey other_responder.key \
        -ndays 7 -cert "$CERTS/$f/leaf.pem" -respout "$d/other.der" >/dev/null 2>"$d/err" || die "ocsp other $f: $(tail -n 1 "$d/err")"
    # expired responder: a delegated responder whose certificate is out of date.
    key "$d/oldresp.key" p256
    ssl req -new -key "$d/oldresp.key" -subj "/O=CobaltC interop/CN=$f old responder" -out "$d/oldresp.csr" 2>"$d/err" || die "csr oldresp $f"
    # shellcheck disable=SC2046
    ssl x509 -req -in "$d/oldresp.csr" -CA "$CERTS/$f/root.pem" -CAkey "$CERTS/$f/root.key" -set_serial 5999 \
        -not_before 20240101000000Z -not_after 20240201000000Z $(md "$f") -extfile responder.ext -out "$d/oldresp.pem" 2>"$d/err" || die "cert oldresp $f: $(tail -n 1 "$d/err")"
    ssl ocsp -no_nonce -rmd sha256 -index "$d/index.txt" -CA "$CERTS/$f/root.pem" -issuer "$CERTS/$f/root.pem" -rsigner "$d/oldresp.pem" -rkey "$d/oldresp.key" \
        -ndays 7 -cert "$CERTS/$f/leaf.pem" -respout "$d/oldresp.der" >/dev/null 2>"$d/err" || die "ocsp oldresp $f: $(tail -n 1 "$d/err")"
    rm -f "$d/oldresp.csr"
}
ocsp_extra p384 "-rmd sha384"
# sha1: a response signed with SHA-1 (no policy lists it).
ssl ocsp -no_nonce -rmd sha1 -index ocsp_p384/index.txt -CA "$CERTS/p384/root.pem" -issuer "$CERTS/p384/root.pem" -rsigner "$CERTS/p384/root.pem" -rkey "$CERTS/p384/root.key" \
    -ndays 7 -cert "$CERTS/p384/leaf.pem" -respout ocsp_p384/sha1.der >/dev/null 2>ocsp_p384/err || echo "mint_b: note: no SHA-1 signed response ($(tail -n 1 ocsp_p384/err))"
if [ -d "$CERTS/mldsa87/db" ]
then
    ocsp_extra mldsa87 ""
fi
date -u +%s > ocsp.minted

# ---- X3 ----
# ca_conf DIR: an openssl ca configuration over DIR/db, with one section per kind of CRL.
ca_conf()
{
    cat > "$1/ca.cnf" <<XEOF
[ ca ]
default_ca = d
[ d ]
database = $1/db/index.txt
crlnumber = $1/db/crlnumber
new_certs_dir = $1/db
default_md = default
default_crl_days = 30
crl_extensions = crlext
unique_subject = no
[ crlext ]
authorityKeyIdentifier = keyid
[ crit ]
1.3.6.1.4.1.55555.1 = critical,DER:0500
[ noncrit ]
1.3.6.1.4.1.55555.1 = DER:0500
[ delta ]
2.5.29.27 = critical,DER:020101
[ indirect ]
issuingDistributionPoint = critical,@idp_indirect
[ idp_indirect ]
indirectCRL = TRUE
[ reasons ]
issuingDistributionPoint = critical,@idp_reasons
[ idp_reasons ]
onlysomereasons = keyCompromise
[ scope_a ]
issuingDistributionPoint = critical,@idp_a
[ idp_a ]
fullname = URI:http://crl.test/a.crl
onlyuser = TRUE
[ scope_c ]
issuingDistributionPoint = critical,@idp_c
[ idp_c ]
fullname = URI:http://crl.test/c.crl
[ scope_ca ]
issuingDistributionPoint = critical,@idp_ca
[ idp_ca ]
onlyCA = TRUE
[ scope_user ]
issuingDistributionPoint = critical,@idp_user
[ idp_user ]
onlyuser = TRUE
XEOF
}
# gencrl DIR ROOTBASE MD SECTION OUT.der
gencrl()
{
    # shellcheck disable=SC2086
    ssl ca -batch -config "$1/ca.cnf" -cert "$2.pem" -keyfile "$2.key" $3 -gencrl -crlexts "$4" -out "$5.pem" >/dev/null 2>"$1/ca.err" || die "gencrl $5: $(tail -n 1 "$1/ca.err")"
    ssl crl -in "$5.pem" -outform DER -out "$5" 2>/dev/null || die "crl der $5"
    rm -f "$5.pem"
}
# crl_extra FAMILY MD KEYFILE: odd CRLs of a mkcerts family's root (its database copied, so `revoked` is listed).
crl_extra()
{
    local f=$1 m=$2 d="crl_$1" k
    mkdir -p "$d/db"
    cp "$CERTS/$f/db/index.txt" "$d/db/index.txt"
    echo 4000 > "$d/db/crlnumber"
    ca_conf "$d"
    for k in crit noncrit delta indirect reasons scope_c scope_ca scope_user
    do
        gencrl "$d" "$CERTS/$f/root" "$m" "$k" "$d/$k.der"
    done
    timeout 60 "${GOCRL:-$HERE/gocrl/gocrl}" "$CERTS/$f/root.pem" "$CERTS/$f/$3" "$CERTS/$f/revoked.pem" "$d" < /dev/null || die "gocrl $f"
}
crl_extra p384 "-md sha384" root.key
if [ -d "$CERTS/mldsa87/db" ]
then
    crl_extra mldsa87 "" root.seed.key
fi
# samename: another key under the p384 root's own name, and a CRL it signs listing the p384 leaf.
mkdir -p samename/db
key samename/root.key p384
ssl req -x509 -new -key samename/root.key -subj "/O=CobaltC interop/CN=p384 root" -days 3650 -sha384 \
    -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign,cRLSign,digitalSignature \
    -out samename/root.pem 2>samename/root.err || die "samename root"
sed 's/^V\(.*03EB.*\)$/V\1/' "$CERTS/p384/db/index.txt" > samename/db/index.txt
echo 4100 > samename/db/crlnumber
ca_conf samename
ssl ca -batch -config samename/ca.cnf -cert samename/root.pem -keyfile samename/root.key -md sha384 -revoke "$CERTS/p384/leaf.pem" >/dev/null 2>samename/ca.err || die "samename revoke: $(tail -n 1 samename/ca.err)"
gencrl samename samename/root "-md sha384" crlext samename/crl.der
# scope: a root with a leaf that names the distribution points a.crl and b.crl, a leaf that names none, and a
# revoked leaf that names them; CRLs limited to a.crl + end-entity certificates, to c.crl, to CA certificates.
mkdir -p scope/db
root scope p256 "scope root"
issue scope/leaf p256 "scope leaf" scope/root p256 urls.ext
issue scope/plain p256 "scope plain leaf" scope/root p256 leaf.ext
issue scope/revoked p256 "scope revoked" scope/root p256 urls.ext
issue scope/revoked_plain p256 "scope revoked plain" scope/root p256 leaf.ext
: > scope/db/index.txt
echo 4200 > scope/db/crlnumber
ca_conf scope
for c in leaf plain
do
    ssl ca -batch -config scope/ca.cnf -cert scope/root.pem -keyfile scope/root.key -md sha256 -valid "scope/$c.pem" >/dev/null 2>scope/ca.err || die "scope valid $c"
done
for c in revoked revoked_plain
do
    ssl ca -batch -config scope/ca.cnf -cert scope/root.pem -keyfile scope/root.key -md sha256 -revoke "scope/$c.pem" >/dev/null 2>scope/ca.err || die "scope revoke $c: $(tail -n 1 scope/ca.err)"
done
for k in crlext scope_a scope_c scope_ca scope_user
do
    gencrl scope scope/root "-md sha256" "$k" "scope/$k.der"
done
# nocrlsign: a root whose key usage lets it sign certificates and not CRLs, and a CRL it signs all the same.
mkdir -p nocrlsign/db
key nocrlsign/root.key p256
ssl req -x509 -new -key nocrlsign/root.key -subj "/O=CobaltC interop/CN=nocrlsign root" -days 3650 -sha256 \
    -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign \
    -out nocrlsign/root.pem 2>nocrlsign/root.err || die "nocrlsign root"
issue nocrlsign/leaf p256 "nocrlsign leaf" nocrlsign/root p256 leaf.ext
: > nocrlsign/db/index.txt
echo 4300 > nocrlsign/db/crlnumber
ca_conf nocrlsign
gencrl nocrlsign nocrlsign/root "-md sha256" crlext nocrlsign/crl.der
# inter: a root, an intermediate and a leaf, with a CRL of each authority; and one where the root revokes
# the intermediate.
mkdir -p inter/db inter/idb
root inter p384 "inter root"
issue inter/int1 p384 "inter intermediate" inter/root p384 ca.ext
issue inter/leaf p256 "inter leaf" inter/int1 p384 leaf.ext
cat inter/leaf.pem inter/int1.pem > inter/full.pem
: > inter/db/index.txt
echo 4400 > inter/db/crlnumber
ca_conf inter
gencrl inter inter/root "-md sha384" crlext inter/root_crl.der
sed -i 's|inter/db|inter/idb|' inter/ca.cnf
: > inter/idb/index.txt
echo 4500 > inter/idb/crlnumber
gencrl inter inter/int1 "-md sha384" crlext inter/int_crl.der
sed -i 's|inter/idb|inter/db|' inter/ca.cnf
ssl ca -batch -config inter/ca.cnf -cert inter/root.pem -keyfile inter/root.key -md sha384 -revoke inter/int1.pem >/dev/null 2>inter/ca.err || die "inter revoke: $(tail -n 1 inter/ca.err)"
gencrl inter inter/root "-md sha384" crlext inter/root_crl_revoking.der

if [ $FAILED = 0 ]
then
    echo "mint_b: ok"
else
    echo "mint_b: FAILED"
    exit 1
fi
