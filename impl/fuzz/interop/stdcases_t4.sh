# T4: ML-DSA authentication.
M=$CERTS/mldsa87
for p in 44 65 87
do
    os "ML-DSA-$p server key and chain" mldsa$p "standard" "" "sig=mldsa$p .*verify=0 .*info .*scheme=mldsa$p .*served hello"
    so "ML-DSA-$p server key and chain" mldsa$p "" "standard" "^OK .*scheme=mldsa$p "
    gs "ML-DSA-$p server key and chain" mldsa$p "standard" "" "^OK .*leaf=mldsa$p.*info .*scheme=mldsa$p "
    sg "ML-DSA-$p server key and chain" mldsa$p "" "standard" "^OK .*scheme=mldsa$p "
done
os "an ML-DSA-87 chain with two intermediates" mldsa87x2 "standard" "" 'sig=mldsa87 .*verify=0 .*served hello'
so "an ML-DSA-87 chain with two intermediates" mldsa87x2 "" "standard" '^OK .*scheme=mldsa87 '
so "an ML-DSA-87 leaf under a P-384 root" mldsa87ec "" "standard" '^OK .*scheme=mldsa87 '
so "a mixed chain" mixed "" "standard" '^OK '
os "an ML-DSA-65 key, a client that accepts only ML-DSA-87: alert 40" mldsa65 "standard" "-sigalgs mldsa87" 'alert handshake failure.*handshake failed: TLS handshake failed'
os "cnsa2 server, a client with ML-KEM-1024" mldsa87 "cnsa2" "-groups MLKEM1024" 'group=MLKEM1024 sig=mldsa87 suite=TLS_AES_256_GCM_SHA384 verify=0 hrr=no.*info group=mlkem1024 suite=aes256 scheme=mldsa87 pq=true.*served hello'
os "cnsa2 server, a client with hybrids only: alert 40" mldsa87 "cnsa2" "-groups X25519MLKEM768:SecP384r1MLKEM1024" 'alert handshake failure.*handshake failed'
os "cnsa2 server, a client with AES-128 only: alert 40" mldsa87 "cnsa2" "-groups MLKEM1024 -ciphersuites TLS_AES_128_GCM_SHA256" 'alert handshake failure.*handshake failed'
os "cnsa2 server, a client that accepts only ECDSA: alert 40" mldsa87 "cnsa2" "-groups MLKEM1024 -sigalgs ecdsa_secp384r1_sha384" 'alert handshake failure.*handshake failed'
os "cnsa2 server with an ML-DSA-65 key cannot start" mldsa65 "cnsa2" "-groups MLKEM1024" 'handshake failed: TLS handshake failed'
so "cnsa2 client, a server with ML-KEM-1024 and a stapled status" mldsa87 "-groups MLKEM1024 -status_file $M/ocsp_good.der" "cnsa2" '^OK .*info group=mlkem1024 suite=aes256 scheme=mldsa87 pq=true'
so "cnsa2 client, a server with X25519MLKEM768 only: refused" mldsa87 "-groups X25519MLKEM768" "cnsa2" '^ERR the peer refused the handshake \(alert 40\)'
so "cnsa2 client, a server with a P-384 key: refused" p384 "-groups MLKEM1024" "cnsa2" '^ERR the peer refused the handshake \(alert 40\)'
so "cnsa2 client, an ML-DSA-65 server: refused" mldsa65 "-groups MLKEM1024" "cnsa2" '^ERR the peer refused the handshake \(alert 40\)'
so "cnsa2 client, an ML-DSA-87 leaf under a P-384 root: refused" mldsa87ec "-groups MLKEM1024" "cnsa2" '^ERR '
os "an ML-DSA-87 client certificate presented" p256 "standard client_roots=$M/root.pem require=1" "-cert $M/client.pem -key $M/client.key" 'info .*peer=mldsa87 client.*served hello'
so "an ML-DSA-87 identity sent" p256 "-Verify 3 -CAfile $M/root.pem -verify_return_error" "standard cert=$M/client_full.pem key=$M/client.key" '^OK HTTP/1.0 200 ok'
so "cnsa2 client with its identity, a server that requires one" mldsa87 "-groups MLKEM1024 -status_file $M/ocsp_good.der -Verify 3 -CAfile $M/root.pem -verify_return_error" "cnsa2 cert=$M/client_full.pem key=$M/client.key" '^OK HTTP/1.0 200 ok'
so "cnsa2 client without an identity, a server that asks: PolicyRefused" mldsa87 "-groups MLKEM1024 -status_file $M/ocsp_good.der -verify 3 -CAfile $M/root.pem" "cnsa2" '^ERR the TLS configuration permits nothing'
gs "cnsa2 server, Go with ML-KEM-1024" mldsa87 "cnsa2" "-groups MLKEM1024" '^OK group=MLKEM1024 suite=TLS_AES_256_GCM_SHA384 .*leaf=mldsa87.*info group=mlkem1024 suite=aes256 scheme=mldsa87'
gs "an ML-DSA-87 client certificate presented by Go" p256 "standard client_roots=$M/root.pem require=1" "-cert $M/client_full.pem -key $M/client.seed.key" '^OK .*info .*peer=mldsa87 client'
sg "an ML-DSA-87 identity sent to Go" p256 "-clientauth require -ca $M/root.pem" "standard cert=$M/client_full.pem key=$M/client.key" '^OK .*client=.mldsa87 client'
