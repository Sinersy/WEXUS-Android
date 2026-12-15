package main

import (
	"bytes"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
	"time"
)

func TestGateway(t *testing.T) {
	file := []byte("WEXUS SHA-256 integrity test\x00\xff")
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "" {
			t.Error("token leaked to backend")
		}
		switch r.URL.Path {
		case "/api/v1/volumes":
			w.Write([]byte(`[{"id":"USB1","name":"USB1"}]`))
		case "/api/v1/content":
			if r.Method == "PUT" {
				b, e := io.ReadAll(r.Body)
				if e != nil {
					t.Error(e)
				}
				file = b
				w.WriteHeader(201)
			} else {
				w.Write(file)
			}
		default:
			w.WriteHeader(404)
		}
	}))
	defer backend.Close()
	u, _ := url.Parse(backend.URL)
	salt := []byte("0123456789abcdef")
	g := newGateway(u, salt, derive([]byte("correct-passphrase"), salt))
	s := httptest.NewUnstartedServer(g)
	s.TLS = &tls.Config{MinVersion: tls.VersionTLS13, MaxVersion: tls.VersionTLS13}
	s.StartTLS()
	defer s.Close()
	// Explicit trust of the test certificate; no insecure skip verification.
	ca := x509.NewCertPool()
	ca.AddCert(s.Certificate())
	c := &http.Client{Transport: &http.Transport{TLSClientConfig: &tls.Config{RootCAs: ca, MinVersion: tls.VersionTLS13}}}
	defer c.CloseIdleConnections()
	if _, err := http.Get(s.URL + "/api/v1/volumes"); err == nil {
		t.Fatal("untrusted cert accepted")
	}
	send := func(method, path, token string, body io.Reader) (int, []byte) {
		r, _ := http.NewRequest(method, s.URL+path, body)
		if token != "" {
			r.Header.Set("Authorization", "Bearer "+token)
		}
		res, e := c.Do(r)
		if e != nil {
			t.Fatal(e)
		}
		defer res.Body.Close()
		b, _ := io.ReadAll(res.Body)
		return res.StatusCode, b
	}
	for _, path := range []string{"/api/v1/volumes", "/api/v1/files", "/api/v1/hash?volume=USB1&path=x", "/api/v1/content?volume=USB1&path=x"} {
		if st, _ := send("GET", path, "", nil); st != 401 {
			t.Fatal(path, st)
		}
	}
	if st, _ := send("PUT", "/api/v1/content?volume=USB1&path=x", "", strings.NewReader("x")); st != 401 {
		t.Fatal(st)
	}
	if st, _ := send("POST", "/api/v1/auth/login", "", strings.NewReader(`{"password":"wrong-password"}`)); st != 401 {
		t.Fatal(st)
	}
	st, b := send("POST", "/api/v1/auth/login", "", strings.NewReader(`{"password":"correct-passphrase"}`))
	if st != 200 {
		t.Fatal(st, string(b))
	}
	var login struct {
		Token string `json:"token"`
		TLS   string `json:"tls"`
	}
	if json.Unmarshal(b, &login) != nil || len(login.Token) != 43 || login.TLS != "TLS 1.3" {
		t.Fatal("bad login")
	}
	if st, _ := send("GET", "/api/v1/auth/session", login.Token, nil); st != 200 {
		t.Fatal(st)
	}
	if st, _ := send("GET", "/api/v1/volumes", login.Token, nil); st != 200 {
		t.Fatal(st)
	}
	payload := []byte("new file from Android\x00\x01")
	if st, _ := send("PUT", "/api/v1/content?volume=USB1&path=test.bin", login.Token, bytes.NewReader(payload)); st != 201 {
		t.Fatal(st)
	}
	if st, b = send("GET", "/api/v1/content?volume=USB1&path=test.bin", login.Token, nil); st != 200 || !bytes.Equal(b, payload) {
		t.Fatal("download mismatch", st)
	}
	st, b = send("GET", "/api/v1/hash?volume=USB1&path=test.bin", login.Token, nil)
	var result struct {
		SHA256 string `json:"sha256"`
		Size   int    `json:"size"`
	}
	json.Unmarshal(b, &result)
	h := sha256.Sum256(payload)
	if st != 200 || result.SHA256 != hex.EncodeToString(h[:]) || result.Size != len(payload) {
		t.Fatal("hash mismatch", string(b))
	}
	g.mu.Lock()
	g.tokens[sha256.Sum256([]byte(login.Token))] = time.Now().Add(-time.Second)
	g.mu.Unlock()
	if st, _ = send("GET", "/api/v1/volumes", login.Token, nil); st != 401 {
		t.Fatal("expired token accepted")
	}
	if _, err := parseBackend("http://192.168.50.1:8080"); err == nil {
		t.Fatal("non-loopback accepted")
	}
}
