#!/usr/bin/env bash
# Peer against peer on loopback: proves the peer invocations the std::tls interop suite will
# use, before any std code depends on them. No CobaltC program takes part.
#
#   usage: OPENSSL=/home/opt/openssl/bin/openssl GOPEER=/path/to/gopeer CERTS=/path/to/certs \
#          matrix.sh [oo] [og] [go] [gg] [RESULTS.md]
#
#   oo  OpenSSL s_client  against OpenSSL s_server
#   og  OpenSSL s_client  against the Go server
#   go  the Go client     against OpenSSL s_server
#   gg  the Go client     against the Go server
# With no section named, all four run. A last argument ending in .md gets the results table
# appended. Exit status 1 when a check failed, 2 when a tool is missing.
set -u
H="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=lib.sh
. "$H/lib.sh"
[ -d "${CERTS:-}" ] || { echo "matrix: set CERTS to the directory mkcerts.sh made"; exit 2; }
command -v "$O" >/dev/null || { echo "matrix: $O not found"; exit 2; }
C="$CERTS"
SECTIONS=""
RESULTS=""
for a in "$@"
do
    case "$a" in
        *.md) RESULTS="$a" ;;
        oo|og|go|gg) SECTIONS="$SECTIONS $a" ;;
        *) echo "matrix: unknown argument $a"; exit 2 ;;
    esac
done
[ -n "$SECTIONS" ] || SECTIONS="oo og go gg"
PQ=1
[ -e "$C/NO_PQ" ] && PQ=0
HAVE_GO=1
[ -n "$GOPEER" ] && [ -x "$GOPEER" ] || HAVE_GO=0
cd "$W" || exit 2

# The groups in scope: OpenSSL's name, Go's name ("-" when Go has none), post-quantum or not.
GROUPS_ALL="X25519:X25519:0 P-256:P-256:0 P-384:P-384:0 X25519MLKEM768:X25519MLKEM768:1 SecP256r1MLKEM768:SecP256r1MLKEM768:1 SecP384r1MLKEM1024:SecP384r1MLKEM1024:1 MLKEM768:-:1 MLKEM1024:MLKEM1024:1"
# OpenSSL reports the classical groups under other names.
report_name()
{
    case "$1" in
        P-256) echo prime256v1 ;;
        P-384) echo secp384r1 ;;
        X25519) echo x25519 ;;
        *) echo "$1" ;;
    esac
}
# The signature schemes in scope: scheme name, certificate family, post-quantum or not.
SCHEMES_ALL="ecdsa_secp256r1_sha256:p256:0 ecdsa_secp384r1_sha384:p384:0 rsa_pss_rsae_sha256:rsa3072:0 rsa_pss_rsae_sha384:rsa3072:0 rsa_pss_rsae_sha512:rsa3072:0 ed25519:ed25519:0 mldsa44:mldsa44:1 mldsa65:mldsa65:1 mldsa87:mldsa87:1"
# The private key file of a family for Go: ML-DSA keys in the seed-only shape.
go_key()
{
    case "$1" in
        mldsa*|mixed*) echo "$C/$1/${2:-leaf}.seed.key" ;;
        *) echo "$C/$1/${2:-leaf}.key" ;;
    esac
}

# expect PAIR CASE SUMMARY WANT...: ok when SUMMARY contains every WANT word.
expect()
{
    local pair=$1 label=$2 got=$3 w
    shift 3
    for w in "$@"
    do
        case " $got " in
            *" $w "*) ;;
            *) bad "$pair" "$label" "want $w; got $got"; return ;;
        esac
    done
    ok "$pair" "$label" "$got"
}

# ---- OpenSSL client against OpenSSL server ----
oo_case() # LABEL FAMILY WANT... -- s_server options... -- s_client options...
{
    local label=$1 fam=$2
    shift 2
    local wants=() sopts=() copts=()
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do wants+=("$1"); shift; done
    shift
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do sopts+=("$1"); shift; done
    [ $# -gt 0 ] && shift
    copts=("$@")
    start_s_server ss.log "$C/$fam" "${sopts[@]}" || { bad oo "$label" "s_server did not start: $(tail -n 1 ss.log)"; stop_server; return; }
    run_s_client sc.log "$PORT" "$C/$fam/root.pem" "${copts[@]}"
    stop_server
    expect oo "$label" "$(s_client_summary sc.log)" "${wants[@]}"
}

section_oo()
{
    echo "== OpenSSL s_client against OpenSSL s_server ($("$O" version | cut -d' ' -f1-2))"
    local e g gg pq s fam
    for e in $GROUPS_ALL
    do
        g=${e%%:*}; pq=${e##*:}
        [ "$pq" = 1 ] && [ $PQ = 0 ] && { skip oo "group $g" "this OpenSSL has no ML-KEM"; continue; }
        oo_case "group $g" p256 "group=$(report_name "$g")" verify=0 hrr=no -- -groups "$g" -- -groups "$g"
    done
    for e in $SCHEMES_ALL
    do
        s=${e%%:*}; pq=${e##*:}; fam=${e#*:}; fam=${fam%%:*}
        [ "$pq" = 1 ] && [ $PQ = 0 ] && { skip oo "scheme $s" "this OpenSSL has no ML-DSA"; continue; }
        oo_case "scheme $s" "$fam" "sig=$s" verify=0 -- -- -sigalgs "$s"
    done
    for s in TLS_AES_256_GCM_SHA384 TLS_AES_128_GCM_SHA256 TLS_CHACHA20_POLY1305_SHA256
    do
        oo_case "suite $s" p256 "suite=$s" verify=0 -- -ciphersuites "$s" --
    done
    # HelloRetryRequest: the client sends a share for its first group only.
    oo_case "HRR classical to classical (X25519 share, server P-384)" p256 group=secp384r1 hrr=yes verify=0 -- -groups P-384 -- -groups X25519:P-384
    if [ $PQ = 1 ]
    then
        oo_case "HRR into a PQ group (X25519 share, server MLKEM1024)" p256 group=MLKEM1024 hrr=yes verify=0 -- -groups MLKEM1024 -- -groups X25519:MLKEM1024
        oo_case "HRR into a hybrid (X25519 share, server X25519MLKEM768)" p256 group=X25519MLKEM768 hrr=yes verify=0 -- -groups X25519MLKEM768 -- -groups X25519:X25519MLKEM768
        oo_case "HRR out of a PQ group (X25519MLKEM768 share, server P-384)" p256 group=secp384r1 hrr=yes verify=0 -- -groups P-384 -- -groups X25519MLKEM768:P-384
        oo_case "HRR hybrid to hybrid (X25519MLKEM768 share, server SecP384r1MLKEM1024)" p256 group=SecP384r1MLKEM1024 hrr=yes verify=0 -- -groups SecP384r1MLKEM1024 -- -groups X25519MLKEM768:SecP384r1MLKEM1024
        oo_case "two shares, no HRR (X25519MLKEM768 and X25519 shares, server X25519)" p256 group=x25519 hrr=no verify=0 -- -groups X25519 -- -groups '*X25519MLKEM768:*X25519'
        oo_case "chain: mixed (ML-DSA-65 root, P-384 intermediate, ML-DSA-44 leaf)" mixed sig=mldsa44 verify=0 -- --
        oo_case "chain: ML-DSA-87 with two intermediates" mldsa87x2 sig=mldsa87 verify=0 -- --
        oo_case "profile cnsa2 (MLKEM1024, AES-256-GCM, mldsa87)" mldsa87 group=MLKEM1024 suite=TLS_AES_256_GCM_SHA384 sig=mldsa87 verify=0 hrr=no \
            -- -groups MLKEM1024 -ciphersuites TLS_AES_256_GCM_SHA384 -sigalgs mldsa87 -- -groups MLKEM1024 -ciphersuites TLS_AES_256_GCM_SHA384 -sigalgs mldsa87
    fi
    oo_case "profile cnsa1 (P-384, AES-256-GCM, ecdsa_secp384r1_sha384)" p384 group=secp384r1 suite=TLS_AES_256_GCM_SHA384 sig=ecdsa_secp384r1_sha384 verify=0 \
        -- -groups P-384 -ciphersuites TLS_AES_256_GCM_SHA384 -sigalgs ecdsa_secp384r1_sha384 -- -groups P-384 -ciphersuites TLS_AES_256_GCM_SHA384 -sigalgs ecdsa_secp384r1_sha384
    oo_case "chain: P-256 with two intermediates" p256x2 sig=ecdsa_secp256r1_sha256 verify=0 -- --
    # Client certificates.
    local fams="p384"
    [ $PQ = 1 ] && fams="p384 mldsa87 mldsa87x2"
    for fam in $fams
    do
        start_s_server ss.log "$C/p256" -Verify 4 -CAfile "$C/$fam/root.pem" -verify_return_error || { bad oo "client certificate $fam" "s_server did not start"; stop_server; continue; }
        run_s_client sc.log "$PORT" "$C/p256/root.pem" $(client_cert_opts "$C/$fam")
        sleep 0.3
        stop_server
        if grep -q 'Verify return code: 0' sc.log && grep -q "$fam client" ss.log && ! grep -q 'alert' sc.log
        then
            ok oo "client certificate $fam (-Verify, -cert)" "$(s_client_summary sc.log); the server saw the client's subject"
        else
            bad oo "client certificate $fam (-Verify, -cert)" "$(s_client_summary sc.log); server: $(grep -i 'error\|subject' ss.log | head -n 2 | tr '\n' ' ')"
        fi
    done
    start_s_server ss.log "$C/p256" -Verify 4 -CAfile "$C/p384/root.pem" -verify_return_error
    INPUT="GET / HTTP/1.0" run_s_client sc.log "$PORT" "$C/p256/root.pem"
    stop_server
    if grep -q 'alert certificate required\|alert number 116' sc.log
    then
        ok oo "client certificate required and absent" "the client reads alert 116"
    else
        bad oo "client certificate required and absent" "no alert 116: $(grep -i alert sc.log | head -n 2 | tr '\n' ' ')"
    fi
    # OCSP stapling.
    fams="p384 rsa3072"
    [ $PQ = 1 ] && fams="p384 rsa3072 mldsa87"
    for fam in $fams
    do
        oo_case "OCSP staple $fam (-status_file, -status)" "$fam" status=yes verify=0 -- -status_file "$C/$fam/ocsp_good.der" -- -status
    done
    oo_case "no staple configured, -status asked" p384 status=no verify=0 -- -- -status
}

# ---- OpenSSL client against the Go server ----
og_case() # LABEL FAMILY WANT... -- gopeer options... -- s_client options...
{
    local label=$1 fam=$2
    shift 2
    local wants=() sopts=() copts=()
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do wants+=("$1"); shift; done
    shift
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do sopts+=("$1"); shift; done
    [ $# -gt 0 ] && shift
    copts=("$@")
    start_go_server gs.log -cert "$C/$fam/full.pem" -key "$(go_key "$fam")" "${sopts[@]}" || { bad og "$label" "the Go server did not start: $(tail -n 1 gs.log)"; stop_server; return; }
    INPUT="hello" run_s_client sc.log "$PORT" "$C/$fam/root.pem" "${copts[@]}"
    sleep 0.2
    stop_server
    local sum
    sum="$(s_client_summary sc.log) reply=$(grep -c '^echo hello' sc.log) server:$(sed -n 's/^conn \(.*\) line=.*/\1/p' gs.log | tr ' ' ',')"
    expect og "$label" "$sum" "${wants[@]}" reply=1
}

section_og()
{
    echo "== OpenSSL s_client against the Go server"
    local e g gg pq s fam
    for e in $GROUPS_ALL
    do
        g=${e%%:*}; pq=${e##*:}; gg=${e#*:}; gg=${gg%%:*}
        [ "$pq" = 1 ] && [ $PQ = 0 ] && { skip og "group $g" "this OpenSSL has no ML-KEM"; continue; }
        [ "$gg" = "-" ] && { skip og "group $g" "Go has no pure MLKEM768 group"; continue; }
        og_case "group $g" p256 "group=$(report_name "$g")" verify=0 hrr=no -- -groups "$gg" -- -groups "$g"
    done
    for e in $SCHEMES_ALL
    do
        s=${e%%:*}; pq=${e##*:}; fam=${e#*:}; fam=${fam%%:*}
        [ "$pq" = 1 ] && [ $PQ = 0 ] && { skip og "scheme $s" "this OpenSSL has no ML-DSA"; continue; }
        og_case "scheme $s" "$fam" "sig=$s" verify=0 -- -sigalgs "$s" -- -sigalgs "$s"
    done
    og_case "HRR classical to classical (X25519 share, server P-384)" p256 group=secp384r1 hrr=yes verify=0 -- -groups P-384 -- -groups X25519:P-384
    if [ $PQ = 1 ]
    then
        og_case "HRR into a PQ group (X25519 share, server MLKEM1024)" p256 group=MLKEM1024 hrr=yes verify=0 -- -groups MLKEM1024 -- -groups X25519:MLKEM1024
        og_case "HRR out of a PQ group (X25519MLKEM768 share, server P-384)" p256 group=secp384r1 hrr=yes verify=0 -- -groups P-384 -- -groups X25519MLKEM768:P-384
        og_case "default OpenSSL client, default Go server" p256 group=X25519MLKEM768 verify=0 -- --
        og_case "chain: mixed" mixed sig=mldsa44 verify=0 -- --
        og_case "chain: ML-DSA-87 with two intermediates" mldsa87x2 sig=mldsa87 verify=0 -- --
        og_case "profile cnsa2 shape (MLKEM1024, AES-256-GCM, mldsa87)" mldsa87 group=MLKEM1024 suite=TLS_AES_256_GCM_SHA384 sig=mldsa87 verify=0 \
            -- -groups MLKEM1024 -- -groups MLKEM1024 -ciphersuites TLS_AES_256_GCM_SHA384 -sigalgs mldsa87
    fi
    local fams="p384"
    [ $PQ = 1 ] && fams="p384 mldsa87ec"
    for fam in $fams
    do
        start_go_server gs.log -cert "$C/p256/full.pem" -key "$C/p256/leaf.key" -clientauth require -ca "$C/$fam/root.pem" || { bad og "client certificate $fam" "the Go server did not start"; stop_server; continue; }
        INPUT="hello" run_s_client sc.log "$PORT" "$C/p256/root.pem" $(client_cert_opts "$C/$fam")
        sleep 0.2
        stop_server
        if grep -q "client=\"$fam client\"/" gs.log && grep -q '^echo hello' sc.log
        then
            ok og "client certificate $fam (RequireAndVerifyClientCert)" "server: $(sed -n 's/^conn //p' gs.log)"
        else
            bad og "client certificate $fam (RequireAndVerifyClientCert)" "server: $(tail -n 1 gs.log)"
        fi
    done
    if [ $PQ = 1 ]
    then
        # Go's CertificateRequest carries signature_algorithms_cert without ML-DSA, so OpenSSL
        # answers with an empty Certificate when its client certificate was signed by ML-DSA.
        start_go_server gs.log -cert "$C/p256/full.pem" -key "$C/p256/leaf.key" -clientauth require -ca "$C/mldsa87/root.pem"
        INPUT="hello" run_s_client sc.log "$PORT" "$C/p256/root.pem" $(client_cert_opts "$C/mldsa87")
        sleep 0.2
        stop_server
        if grep -q "client didn't provide a certificate" gs.log
        then
            ok og "client certificate mldsa87 signed by ML-DSA: OpenSSL sends none (Go's signature_algorithms_cert has no ML-DSA)" "server: $(tail -n 1 gs.log)"
        else
            bad og "client certificate mldsa87 signed by ML-DSA: expected OpenSSL to send none" "server: $(tail -n 1 gs.log)"
        fi
    fi
    start_go_server gs.log -cert "$C/p256/full.pem" -key "$C/p256/leaf.key" -clientauth require -ca "$C/p384/root.pem"
    INPUT="hello" run_s_client sc.log "$PORT" "$C/p256/root.pem"
    sleep 0.2
    stop_server
    if grep -q 'alert certificate required\|alert number 116' sc.log
    then
        ok og "client certificate required and absent" "the client reads alert 116; server: $(tail -n 1 gs.log)"
    else
        bad og "client certificate required and absent" "no alert 116: $(grep -i alert sc.log | head -n 2 | tr '\n' ' ')"
    fi
    fams="p384"
    [ $PQ = 1 ] && fams="p384 mldsa87"
    for fam in $fams
    do
        og_case "OCSP staple $fam (Certificate.OCSPStaple, -status)" "$fam" status=yes verify=0 -- -staple "$C/$fam/ocsp_good.der" -- -status
    done
}

# ---- the Go client against OpenSSL s_server ----
go_case() # LABEL FAMILY WANT... -- s_server options... -- gopeer options...
{
    local label=$1 fam=$2
    shift 2
    local wants=() sopts=() copts=()
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do wants+=("$1"); shift; done
    shift
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do sopts+=("$1"); shift; done
    [ $# -gt 0 ] && shift
    copts=("$@")
    start_s_server ss.log "$C/$fam" "${sopts[@]}" || { bad go "$label" "s_server did not start: $(tail -n 1 ss.log)"; stop_server; return; }
    local got
    got=$(timeout -k 2 30 "$GOPEER" -mode client -addr "127.0.0.1:$PORT" -ca "$C/$fam/root.pem" -http "${copts[@]}" 2>&1 | head -n 1)
    stop_server
    # reply=HTTP/1.0 200 ok holds spaces: compare on the part before it.
    local sum=${got%% reply=*}
    case "$got" in
        *"reply=HTTP/1.0 200"*) sum="$sum reply=200" ;;
    esac
    expect go "$label" "$sum" "${wants[@]}"
}

section_go()
{
    echo "== the Go client against OpenSSL s_server"
    local e g gg pq s fam
    for e in $GROUPS_ALL
    do
        g=${e%%:*}; pq=${e##*:}; gg=${e#*:}; gg=${gg%%:*}
        [ "$pq" = 1 ] && [ $PQ = 0 ] && { skip go "group $g" "this OpenSSL has no ML-KEM"; continue; }
        [ "$gg" = "-" ] && { skip go "group $g" "Go has no pure MLKEM768 group"; continue; }
        go_case "group $g" p256 OK "group=$gg" hrr=false reply=200 -- -groups "$g" -- -groups "$gg"
    done
    for e in $SCHEMES_ALL
    do
        s=${e%%:*}; pq=${e##*:}; fam=${e#*:}; fam=${fam%%:*}
        [ "$pq" = 1 ] && [ $PQ = 0 ] && { skip go "scheme $s" "this OpenSSL has no ML-DSA"; continue; }
        if [ "$pq" = 1 ]
        then
            # Go 1.27 sends signature_algorithms_cert without ML-DSA (go.dev/issue/82536), and
            # OpenSSL will not present a leaf whose own signature is outside that list: the
            # pair works only with an ML-DSA leaf that a classical key signed.
            go_case "scheme $s, leaf signed by ECDSA P-384" "${fam}ec" OK "leaf=$fam" reply=200 -- -sigalgs "$s" --
            go_case "scheme $s, leaf signed by ML-DSA: OpenSSL refuses (Go's signature_algorithms_cert has no ML-DSA)" "$fam" "ERR" "handshake" -- -sigalgs "$s" --
        else
            go_case "scheme $s" "$fam" OK reply=200 -- -sigalgs "$s" --
        fi
    done
    for s in TLS_AES_256_GCM_SHA384 TLS_AES_128_GCM_SHA256 TLS_CHACHA20_POLY1305_SHA256
    do
        go_case "suite $s" p256 OK "suite=$s" reply=200 -- -ciphersuites "$s" --
    done
    # Go's client sends a share for the group it prefers most among -groups (post-quantum
    # before classical, P-384 before X25519; with its defaults, X25519MLKEM768 and P-384), so
    # a server restricted to another of them forces a HelloRetryRequest. A retry from a
    # classical share into a post-quantum group cannot be provoked from a Go client.
    go_case "HRR classical to classical (Go sends a P-384 share, server X25519)" p256 OK group=X25519 hrr=true reply=200 -- -groups X25519 -- -groups X25519,P-384
    if [ $PQ = 1 ]
    then
        go_case "HRR hybrid to pure PQ (Go sends an X25519MLKEM768 share, server MLKEM1024)" p256 OK group=MLKEM1024 hrr=true reply=200 -- -groups MLKEM1024 -- -groups X25519MLKEM768,MLKEM1024
        go_case "HRR out of a PQ group (Go offers X25519MLKEM768 and P-256, server P-256)" p256 OK group=P-256 hrr=true reply=200 -- -groups P-256 -- -groups X25519MLKEM768,P-256
        go_case "default Go client, default OpenSSL server" p256 OK group=X25519MLKEM768 hrr=false reply=200 -- --
        go_case "chain: mixed" mixed OK leaf=mldsa44 reply=200 -- --
        go_case "chain: ML-DSA-87 with two intermediates: OpenSSL refuses (as above)" mldsa87x2 "ERR" "handshake" -- --
        go_case "profile cnsa2 shape (MLKEM1024, AES-256-GCM, mldsa87), leaf signed by ECDSA P-384" mldsa87ec OK group=MLKEM1024 suite=TLS_AES_256_GCM_SHA384 leaf=mldsa87 reply=200 \
            -- -groups MLKEM1024 -ciphersuites TLS_AES_256_GCM_SHA384 -sigalgs mldsa87 -- -groups MLKEM1024
    fi
    local fams="p384"
    [ $PQ = 1 ] && fams="p384 mldsa87 mldsa87ec mldsa87x2"
    for fam in $fams
    do
        start_s_server ss.log "$C/p256" -Verify 4 -CAfile "$C/$fam/root.pem" -verify_return_error || { bad go "client certificate $fam" "s_server did not start"; stop_server; continue; }
        local got
        got=$(timeout -k 2 30 "$GOPEER" -mode client -addr "127.0.0.1:$PORT" -ca "$C/p256/root.pem" -http -cert "$C/$fam/client_full.pem" -key "$(go_key "$fam" client)" 2>&1 | head -n 1)
        sleep 0.2
        stop_server
        case "$got" in
            OK*"reply=HTTP/1.0 200"*) ok go "client certificate $fam (-Verify)" "${got%% reply=*}" ;;
            *) bad go "client certificate $fam (-Verify)" "$got" ;;
        esac
    done
    start_s_server ss.log "$C/p256" -Verify 4 -CAfile "$C/p384/root.pem" -verify_return_error
    local got
    got=$(timeout -k 2 30 "$GOPEER" -mode client -addr "127.0.0.1:$PORT" -ca "$C/p256/root.pem" -http 2>&1 | head -n 1)
    stop_server
    case "$got" in
        ERR*"certificate required"*) ok go "client certificate required and absent" "$got" ;;
        *) bad go "client certificate required and absent" "$got" ;;
    esac
    fams="p384"
    [ $PQ = 1 ] && fams="p384 mldsa87ec"
    for fam in $fams
    do
        local n
        n=$(wc -c < "$C/$fam/ocsp_good.der")
        start_s_server ss.log "$C/$fam" -status_file "$C/$fam/ocsp_good.der" || { bad go "OCSP staple $fam" "s_server did not start"; stop_server; continue; }
        got=$(timeout -k 2 30 "$GOPEER" -mode client -addr "127.0.0.1:$PORT" -ca "$C/$fam/root.pem" -http 2>&1 | head -n 1)
        stop_server
        case "$got" in
            OK*" staple=$n:"*) ok go "OCSP staple $fam (-status_file)" "${got%% reply=*}; the file has $n bytes" ;;
            *) bad go "OCSP staple $fam (-status_file)" "want staple=$n; got $got" ;;
        esac
    done
}

# ---- the Go client against the Go server ----
gg_case() # LABEL FAMILY WANT... -- server options... -- client options...
{
    local label=$1 fam=$2
    shift 2
    local wants=() sopts=() copts=()
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do wants+=("$1"); shift; done
    shift
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do sopts+=("$1"); shift; done
    [ $# -gt 0 ] && shift
    copts=("$@")
    start_go_server gs.log -cert "$C/$fam/full.pem" -key "$(go_key "$fam")" "${sopts[@]}" || { bad gg "$label" "the Go server did not start: $(tail -n 1 gs.log)"; stop_server; return; }
    local got
    got=$(timeout -k 2 30 "$GOPEER" -mode client -addr "127.0.0.1:$PORT" -ca "$C/$fam/root.pem" "${copts[@]}" 2>&1 | head -n 1)
    sleep 0.1
    stop_server
    local sum=${got%% reply=*}
    case "$got" in
        *"reply=echo hello from go") sum="$sum reply=echo" ;;
    esac
    expect gg "$label" "$sum" "${wants[@]}"
}

section_gg()
{
    echo "== the Go client against the Go server"
    local e g gg pq s fam
    for e in $GROUPS_ALL
    do
        gg=${e#*:}; gg=${gg%%:*}; g=${e%%:*}
        [ "$gg" = "-" ] && { skip gg "group $g" "Go has no pure MLKEM768 group"; continue; }
        gg_case "group $g" p256 OK "group=$gg" hrr=false reply=echo -- -groups "$gg" -- -groups "$gg"
    done
    for fam in p256 p384 rsa3072 ed25519
    do
        gg_case "certificate $fam" "$fam" OK reply=echo -- --
    done
    if [ $PQ = 1 ]
    then
        for fam in mldsa44 mldsa65 mldsa87 mixed mldsa87x2
        do
            gg_case "certificate $fam" "$fam" OK reply=echo -- --
        done
        gg_case "HRR hybrid to pure PQ" p256 OK group=MLKEM1024 hrr=true reply=echo -- -groups MLKEM1024 -- -groups X25519MLKEM768,MLKEM1024
        gg_case "HRR classical to classical" p256 OK group=X25519 hrr=true reply=echo -- -groups X25519 -- -groups X25519,P-384
        start_go_server gs.log -cert "$C/p256/full.pem" -key "$C/p256/leaf.key" -clientauth require -ca "$C/mldsa87/root.pem"
        local got
        got=$(timeout -k 2 30 "$GOPEER" -mode client -addr "127.0.0.1:$PORT" -ca "$C/p256/root.pem" -cert "$C/mldsa87/client_full.pem" -key "$C/mldsa87/client.seed.key" 2>&1 | head -n 1)
        sleep 0.1
        stop_server
        if grep -q 'client="mldsa87 client"' gs.log
        then
            ok gg "client certificate mldsa87" "server: $(sed -n 's/^conn //p' gs.log)"
        else
            bad gg "client certificate mldsa87" "$got; server: $(tail -n 1 gs.log)"
        fi
    fi
}

for s in $SECTIONS
do
    case "$s" in
        oo) section_oo ;;
        og|go|gg)
            if [ $HAVE_GO = 1 ]
            then
                "section_$s"
            else
                skip "$s" "all" "GOPEER is not set to a built gopeer"
            fi
            ;;
    esac
done
echo "matrix: $PASS passed, $FAIL failed, $SKIP skipped"
[ -n "$RESULTS" ] && write_results "$RESULTS" "matrix.sh$SECTIONS with $("$O" version | cut -d' ' -f1-2)"
[ $FAIL -eq 0 ]
