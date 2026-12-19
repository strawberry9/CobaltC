// The redirect test server for std::http's client (plan item H1), loopback only. Four
// listeners on 127.0.0.1: two HTTPS origins (tls, tls2) and two plain-HTTP origins (plain,
// plain2). On every listener:
//
//	/r/CODE/TARGET   answers CODE (301, 302, 303, 307 or 308) with a Location on TARGET:
//	                 same (this listener), tls, tls2, plain or plain2, path /landed?via=CODE
//	/landed          answers 200 "landed on NAME" and prints what arrived
//	/loop            redirects to itself with 302 (for the redirect limit)
//	/nolocation      answers 302 without a Location
//
// It prints "PORTS tls=N tls2=N plain=N plain2=N" first, then one line per request that
// reached /landed:
//
//	LANDED on=plain method=POST url=/landed?via=307 authorization="..." cookie="..."
//	       x-api-key="..." x-custom="..." content-type="..." body="..."
//
// so a test can assert that a plaintext listener received nothing, or nothing secret.
//
//	redir -cert FULL.pem -key LEAF.key [-host localhost] [-timeout SECONDS]
//
// The certificate must name -host. The server exits after -timeout seconds (default 60).
package main

import (
	"crypto/tls"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
)

func main() {
	certFile := flag.String("cert", "", "certificate chain, leaf first (PEM)")
	keyFile := flag.String("key", "", "private key (PEM, PKCS#8)")
	host := flag.String("host", "localhost", "the host name written into Location headers")
	timeout := flag.Int("timeout", 60, "seconds before the server exits")
	flag.Parse()
	cert, err := tls.LoadX509KeyPair(*certFile, *keyFile)
	if err != nil {
		fmt.Printf("FATAL loading %s and %s: %v\n", *certFile, *keyFile, err)
		os.Exit(2)
	}
	names := []string{"tls", "tls2", "plain", "plain2"}
	listeners := map[string]net.Listener{}
	origin := map[string]string{}
	for _, n := range names {
		l, err := net.Listen("tcp", "127.0.0.1:0")
		if err != nil {
			fmt.Printf("FATAL listen: %v\n", err)
			os.Exit(2)
		}
		listeners[n] = l
		scheme := "http"
		if strings.HasPrefix(n, "tls") {
			scheme = "https"
		}
		origin[n] = fmt.Sprintf("%s://%s:%d", scheme, *host, l.Addr().(*net.TCPAddr).Port)
	}
	fmt.Printf("PORTS tls=%d tls2=%d plain=%d plain2=%d\n", listeners["tls"].Addr().(*net.TCPAddr).Port,
		listeners["tls2"].Addr().(*net.TCPAddr).Port, listeners["plain"].Addr().(*net.TCPAddr).Port,
		listeners["plain2"].Addr().(*net.TCPAddr).Port)
	var mu sync.Mutex
	for _, n := range names {
		name := n
		mux := http.NewServeMux()
		mux.HandleFunc("/r/", func(w http.ResponseWriter, r *http.Request) {
			io.Copy(io.Discard, r.Body)
			parts := strings.Split(strings.TrimPrefix(r.URL.Path, "/r/"), "/")
			code, err := strconv.Atoi(parts[0])
			if err != nil || len(parts) != 2 || (code != 301 && code != 302 && code != 303 && code != 307 && code != 308) {
				http.Error(w, "use /r/CODE/TARGET", 400)
				return
			}
			target := parts[1]
			if target == "same" {
				target = name
			}
			base, ok := origin[target]
			if !ok {
				http.Error(w, "unknown target", 400)
				return
			}
			w.Header().Set("Location", fmt.Sprintf("%s/landed?via=%d", base, code))
			w.WriteHeader(code)
		})
		mux.HandleFunc("/landed", func(w http.ResponseWriter, r *http.Request) {
			b, _ := io.ReadAll(io.LimitReader(r.Body, 1<<16))
			mu.Lock()
			fmt.Printf("LANDED on=%s method=%s url=%s authorization=%q cookie=%q x-api-key=%q x-custom=%q content-type=%q body=%q\n",
				name, r.Method, r.URL.String(), r.Header.Get("Authorization"), r.Header.Get("Cookie"),
				r.Header.Get("X-Api-Key"), r.Header.Get("X-Custom"), r.Header.Get("Content-Type"), string(b))
			mu.Unlock()
			fmt.Fprintf(w, "landed on %s\n", name)
		})
		mux.HandleFunc("/loop", func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Location", "/loop")
			w.WriteHeader(302)
		})
		mux.HandleFunc("/nolocation", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(302)
		})
		srv := &http.Server{Handler: mux, ReadTimeout: 10 * time.Second, WriteTimeout: 10 * time.Second}
		if strings.HasPrefix(name, "tls") {
			srv.TLSConfig = &tls.Config{Certificates: []tls.Certificate{cert}, MinVersion: tls.VersionTLS13}
			go srv.ServeTLS(listeners[name], "", "")
		} else {
			go srv.Serve(listeners[name])
		}
	}
	time.Sleep(time.Duration(*timeout) * time.Second)
}
