# T5: status_request and stapling (wire format and plumbing; the OCSP response itself is only
# read by a stub until x509's verifier exists).
for f in p384 rsa3072 mldsa87
do
    os "staple sent when asked ($f)" $f "standard staple=$CERTS/$f/ocsp_good.der" "-status" 'verify=0 .*status=yes.*served hello'
    so "staple read ($f)" $f "-status_file $CERTS/$f/ocsp_good.der" "standard" '^OK .*status=true'
    gs "staple sent to Go ($f)" $f "standard staple=$CERTS/$f/ocsp_good.der" "" '^OK .*staple=[1-9][0-9]*:.*served hello'
    sg "staple read from Go ($f)" $f "-staple $CERTS/$f/ocsp_good.der" "standard" '^OK .*status=true'
done
os "no staple for a client that does not ask" p384 "standard staple=$CERTS/p384/ocsp_good.der" "" 'verify=0 .*status=no.*served hello'
os "a server without a staple, a client that asks" p384 "standard" "-status" 'verify=0 .*status=no.*served hello'
so "no staple offered: status not established, accepted" p384 "" "standard" '^OK .*status=false'
so "a client that does not ask" p384 "-status_file $CERTS/p384/ocsp_good.der" "standard status=0" '^OK .*status=false'
so "a staple for another certificate, status not required: passed over" p384 "-status_file $CERTS/p384/ocsp_wrong.der" "standard" '^OK .*status=false'
M=$CERTS/mldsa87
so "cnsa2 client, good staple" mldsa87 "-groups MLKEM1024 -status_file $M/ocsp_good.der" "cnsa2" '^OK .*info group=mlkem1024 suite=aes256 scheme=mldsa87 pq=true status=true'
so "cnsa2 client, no staple: refused" mldsa87 "-groups MLKEM1024" "cnsa2" '^ERR certificate status could not be established'
# s_server reports nothing about this refusal in its log; the alert (113, or 46 when it sends no
# response at all) is checked by the loopback cases, where the std server reads it.
so "cnsa2 client, a server given a staple for another certificate: refused" mldsa87 "-groups MLKEM1024 -status_file $M/ocsp_wrong.der" "cnsa2" '^ERR certificate status could not be established'
so "cnsa2 client, a stale staple: alert 113" mldsa87 "-groups MLKEM1024 -status_file $M/ocsp_stale.der" "cnsa2" '^ERR certificate status could not be established.*SSL alert number 113'
sg "cnsa2 client, Go with ML-KEM-1024 and a staple" mldsa87 "-groups MLKEM1024 -staple $M/ocsp_good.der" "cnsa2" '^OK .*info group=mlkem1024 suite=aes256 scheme=mldsa87 pq=true status=true'
sg "cnsa2 client, Go without a staple: refused" mldsa87 "-groups MLKEM1024" "cnsa2" '^ERR certificate status could not be established'
os "cnsa2 server with a staple, a client with ML-KEM-1024" mldsa87 "cnsa2 staple=$M/ocsp_good.der" "-groups MLKEM1024 -status" 'group=MLKEM1024 sig=mldsa87 .*verify=0 .*status=yes.*served hello'
