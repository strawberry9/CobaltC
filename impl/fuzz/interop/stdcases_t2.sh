# T2: configuration, profiles, the server's selection, TlsInfo. Written so that they hold before
# and after T3 (where a result depends on post-quantum groups the case restricts the groups).
C="groups=x25519,p384,p256 shares=x25519"
os "standard, RSA: server's suite and scheme" rsa3072 "standard $C" "" 'group=x25519 sig=rsa_pss_rsae_sha384 suite=TLS_AES_256_GCM_SHA384 verify=0 hrr=no.*info group=x25519 suite=aes256 scheme=rsa_pss_sha384 pq=false.*served hello'
os "server order beats the client's suite order" p256 "standard $C" "-ciphersuites TLS_CHACHA20_POLY1305_SHA256:TLS_AES_256_GCM_SHA384" 'suite=TLS_AES_256_GCM_SHA384 .*served hello'
os "only ChaCha20 offered: taken" p256 "standard $C" "-ciphersuites TLS_CHACHA20_POLY1305_SHA256" 'suite=TLS_CHACHA20_POLY1305_SHA256 .*info group=x25519 suite=chacha20 scheme=ecdsa_sha256'
os "a classical share is taken without a retry" p256 "standard groups=p384,x25519" "-groups X25519:P-384" 'group=x25519 .*hrr=no.*served hello'
os "no share for a common group: retry" p256 "standard groups=p384,x25519" "-groups P-256:P-384" 'group=secp384r1 .*hrr=yes.*served hello'
os "cnsa1 server: retry to P-384" p384 "cnsa1" "" 'sig=ecdsa_secp384r1_sha384 suite=TLS_AES_256_GCM_SHA384 verify=0 hrr=yes.*info group=p384 suite=aes256 scheme=ecdsa_sha384'
os "cnsa1 server, RSA-3072" rsa3072 "cnsa1" "-groups P-384" 'sig=rsa_pss_rsae_sha384 .*hrr=no.*served hello'
os "cnsa1 server, client with X25519 only: alert 40" p384 "cnsa1" "-groups X25519" 'alert handshake failure.*handshake failed: TLS handshake failed'
os "cnsa1 server, client with ChaCha20 only: alert 40" p384 "cnsa1" "-ciphersuites TLS_CHACHA20_POLY1305_SHA256" 'alert handshake failure.*handshake failed'
os "cnsa1 server with a P-256 key cannot start" p256 "cnsa1" "" 'handshake failed: TLS handshake failed'
so "standard client" p256 "" "standard $C" '^OK HTTP/1.0 200 ok \| info group=x25519 suite=aes256 scheme=ecdsa_sha256 pq=false'
so "standard client, retry to P-384" rsa3072 "-groups P-384" "standard $C" '^OK .*group=p384 suite=aes256 scheme=rsa_pss_sha'
so "cnsa1 client" p384 "" "cnsa1" '^OK .*group=p384 suite=aes256 scheme=ecdsa_sha384'
so "cnsa1 client, RSA-3072" rsa3072 "" "cnsa1" '^OK .*group=p384 suite=aes256 scheme=rsa_pss_sha384'
so "cnsa1 client, server with X25519 only: refused" p384 "-groups X25519" "cnsa1" '^ERR the peer refused the handshake \(alert 40\)'
so "cnsa1 client, server with ChaCha20 only: refused" p384 "-ciphersuites TLS_CHACHA20_POLY1305_SHA256" "cnsa1" '^ERR the peer refused the handshake \(alert 40\)'
so "cnsa1 client, P-256 chain: refused" p256 "" "cnsa1" '^ERR '
# OpenSSL obeys signature_algorithms_cert: it will not serve the SHA-256-signed chain at all.
so "cnsa1 client, RSA-2048 SHA-256 chain: refused" rsa2048 "" "cnsa1" '^ERR the peer refused the handshake \(alert 40\)'
so "empty group list: PolicyRefused" p384 "" "standard groups=" '^ERR the TLS configuration permits nothing'
ROOT=$CERTS/p256/root.pem so "untrusted root: alert 48" p384 "" "standard $C" '^ERR certificate signed by an unknown authority.*alert unknown ca'
so "expired: alert 45" expired "" "standard $C" '^ERR certificate expired.*alert certificate expired'
gs "standard server" rsa3072 "standard $C" "" '^OK group=(X25519|P-384|secp384r1) .*reply=echo'
gs "cnsa1 server" p384 "cnsa1" "" '^OK group=(P-384|secp384r1|CurveP384) suite=TLS_AES_256_GCM_SHA384'
gs "cnsa1 server, Go with X25519 only: alert 40" p384 "cnsa1" "-groups X25519" 'handshake failure.*handshake failed'
sg "standard client" p384 "" "standard $C" '^OK .* \| info group=(x25519|p384) suite=(aes256|aes128|chacha20) scheme=ecdsa_sha384'
sg "cnsa1 client" p384 "" "cnsa1" '^OK .*group=p384 suite=aes256 scheme=ecdsa_sha384'
sg "cnsa1 client, Go with X25519 only: refused" p384 "-groups X25519" "cnsa1" '^ERR the peer refused the handshake \(alert 40\)'
wire "cnsa1 ClientHello" "cnsa1" --expect-suites 1302 --expect-groups 0018 --expect-schemes 0503,0805 --expect-schemes-cert 0503,0805,0501 --expect-shares 0018
wire "classical standard ClientHello: PKCS#1 in signature_algorithms, no _cert" "standard $C" --expect-suites 1302,1303,1301 --expect-groups 001d,0018,0017 --expect-schemes 0906,0905,0904,0503,0403,0807,0805,0806,0804,0401,0501,0601 --expect-schemes-cert none --expect-shares 001d
