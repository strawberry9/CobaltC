# Status through std::x509: CRLs from the configuration, the delegated responder, and
# what the peers staple, verified (signature, responder, issuer, currency).
M=$CERTS/mldsa87
so "cnsa2 client with the CRL, no staple" mldsa87 "-groups MLKEM1024" "cnsa2 crls=$M/crl.pem" '^OK .*scheme=mldsa87 pq=true status=true'
so "cnsa2 client with an expired CRL: refused" mldsa87 "-groups MLKEM1024" "cnsa2 crls=$M/crl_expired.pem" '^ERR certificate status could not be established'
so "cnsa2 client, a delegated responder's staple" mldsa87 "-groups MLKEM1024 -status_file $M/ocsp_delegated.der" "cnsa2" '^OK .*status=true'
so "cnsa2 client, a staple signed without the OCSP-signing usage: alert 113" mldsa87 "-groups MLKEM1024 -status_file $M/ocsp_noeku.der" "cnsa2" '^ERR certificate status could not be established.*SSL alert number 113'
sg "cnsa2 client with the CRL, Go without a staple" mldsa87 "-groups MLKEM1024" "cnsa2 crls=$M/crl.pem" '^OK .*scheme=mldsa87 pq=true status=true'
sg "a client with the CRL, Go with a revoked certificate" p384 "-cert $CERTS/p384/revoked_full.pem -key $CERTS/p384/revoked.key" "standard crls=$CERTS/p384/crl.pem" '^ERR certificate revoked'
os "cnsa2 server with the CRL verifies a client certificate's status" mldsa87 "cnsa2 crls=$M/crl.pem client_roots=$M/root.pem" "-groups MLKEM1024 -cert $M/client.pem -key $M/client.key" 'verify=0 .*served hello'
