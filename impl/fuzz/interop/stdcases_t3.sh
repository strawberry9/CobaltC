# T3: ML-KEM alone and the hybrids; retries into and out of post-quantum groups.
os "standard server, default client: X25519MLKEM768, no retry" p256 "standard" "" 'group=X25519MLKEM768 .*hrr=no.*info group=x25519mlkem768 suite=aes256 scheme=ecdsa_sha256 pq=true.*served hello'
for g in X25519MLKEM768 SecP256r1MLKEM768 SecP384r1MLKEM1024 MLKEM768 MLKEM1024
do
    os "group $g" p384 "standard" "-groups $g" "group=$g .*hrr=no.*info group=$g .*pq=true.*served hello"
    so "group $g" p384 "-groups $g" "standard" "^OK .*info group=$g .*pq=true"
done
for g in X25519 P-256 P-384
do
    os "classical group $g only: taken" p384 "standard" "-groups $g" 'hrr=no.*pq=false.*served hello'
done
os "retry into a post-quantum group (X25519 share, MLKEM1024 supported)" p384 "standard" "-groups X25519:MLKEM1024" 'group=MLKEM1024 .*hrr=yes.*info group=mlkem1024 .*pq=true.*served hello'
os "retry out of a post-quantum group" p384 "standard groups=x25519" "-groups MLKEM1024:X25519" 'group=x25519 .*hrr=yes.*info group=x25519 .*pq=false.*served hello'
os "retry from one hybrid to another" p384 "standard groups=secp384r1mlkem1024" "-groups X25519MLKEM768:SecP384r1MLKEM1024" 'group=SecP384r1MLKEM1024 .*hrr=yes.*pq=true.*served hello'
os "two shares, the post-quantum one taken without a retry" p384 "standard" "-groups *X25519:*X25519MLKEM768" 'group=X25519MLKEM768 .*hrr=no.*pq=true.*served hello'
os "ism server, default client" p384 "ism" "" 'hrr=no.*info group=x25519mlkem768 suite=aes256 scheme=ecdsa_sha384 pq=true.*served hello'
os "ism server, client with X25519 only: alert 40" p384 "ism" "-groups X25519" 'alert handshake failure.*handshake failed'
so "standard client, default server" p256 "" "standard" '^OK .*info group=x25519mlkem768 suite=aes256 scheme=ecdsa_sha256 pq=true'
so "ism client, MLKEM1024 server: no retry" p384 "-groups MLKEM1024" "ism" '^OK .*info group=mlkem1024 suite=aes256 scheme=ecdsa_sha384 pq=true'
so "ism client, default server" p384 "" "ism" '^OK .*pq=true'
so "ism client, server with X25519 only: refused" p384 "-groups X25519" "ism" '^ERR the peer refused the handshake \(alert 40\)'
gs "standard server, default Go client" p384 "standard" "" '^OK group=X25519MLKEM768 .*hrr=false.*info group=x25519mlkem768 .*pq=true'
for g in X25519MLKEM768 SecP256r1MLKEM768 SecP384r1MLKEM1024 MLKEM1024
do
    gs "group $g" p384 "standard" "-groups $g" "^OK group=$g .*info group=$g .*pq=true"
    sg "group $g" p384 "-groups $g" "standard" "^OK .*info group=$g .*pq=true"
done
gs "retry out of a post-quantum group" p384 "standard groups=p256" "-groups X25519MLKEM768,P-256" '^OK group=P-256 .*hrr=true.*pq=false'
sg "standard client, default Go server" p384 "" "standard" '^OK .*info group=x25519mlkem768 .*pq=true'
sg "ism client, default Go server" p384 "" "ism" '^OK .*pq=true'
wire "standard ClientHello" "standard" --expect-suites 1302,1303,1301 --expect-groups 11ec,11ed,0202,11eb,0201,001d,0018,0017 --expect-schemes 0906,0905,0904,0503,0403,0807,0805,0806,0804,0401,0501,0601 --expect-schemes-cert none --expect-shares 11ec,001d
wire "ism ClientHello" "ism" --expect-suites 1302,1301 --expect-groups 0202,11ed,0201,11eb,11ec,0018,0017 --expect-schemes 0906,0905,0503,0403,0805,0806,0804 --expect-schemes-cert 0906,0905,0503,0403,0805,0806,0804,0401,0501,0601 --expect-shares 0202,0018
wire "cnsa2 ClientHello: 0x1302, 0x0202, 0x0906 and nothing else" "cnsa2" --expect-suites 1302 --expect-groups 0202 --expect-schemes 0906 --expect-schemes-cert none --expect-shares 0202
