// WEXUS HTTPS gateway for the existing Go storage API. The backend must listen on loopback only.
package main

import (
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"strings"
	"sync"
	"time"
)

const iterations = 600000
const sessionTTL = time.Hour

// RFC 8018 PBKDF2-HMAC-SHA256, one 32-byte block.
func derive(password, salt []byte) []byte {
	m := hmac.New(sha256.New, password)
	m.Write(salt)
	m.Write([]byte{0, 0, 0, 1})
	u := m.Sum(nil)
	out := append([]byte(nil), u...)
	for i := 1; i < iterations; i++ {
		m.Reset()
		m.Write(u)
		u = m.Sum(u[:0])
		for j := range out {
			out[j] ^= u[j]
		}
	}
	return out
}

type attempt struct {
	count int
	until time.Time
}
type gateway struct {
	uploadDir    string
	backend      *url.URL
	proxy        *httputil.ReverseProxy
	httpClient   *http.Client
	salt, secret []byte
	mu           sync.Mutex
	tokens       map[[32]byte]time.Time
	attempts     map[string]attempt
	loginSlots   chan struct{}
	now          func() time.Time
}

func newGateway(backend *url.URL, salt, secret []byte) *gateway {
	tr := &http.Transport{Proxy: nil, DialContext: (&net.Dialer{Timeout: 5 * time.Second}).DialContext, ResponseHeaderTimeout: 30 * time.Second, DisableCompression: true}
	p := httputil.NewSingleHostReverseProxy(backend)
	old := p.Director
	p.Director = func(r *http.Request) {
		old(r)
		r.Header.Del("Authorization")
		r.Header.Del("Cookie")
		r.Header.Del("Origin")
		r.Header.Del("Referer")
		r.Host = envOr("WEXUS_BACKEND_HOST", backend.Host)
	}
	p.Transport = tr
	p.ErrorHandler = func(w http.ResponseWriter, r *http.Request, e error) {
		http.Error(w, "Storage backend unavailable", http.StatusBadGateway)
	}
	return &gateway{backend: backend, proxy: p, httpClient: &http.Client{Transport: tr, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}, salt: salt, secret: secret, tokens: make(map[[32]byte]time.Time), attempts: make(map[string]attempt), loginSlots: make(chan struct{}, 2), now: time.Now}
}
func jsonResponse(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(v)
}
func unauthorized(w http.ResponseWriter) {
	w.Header().Set("WWW-Authenticate", `Bearer realm="WEXUS"`)
	jsonResponse(w, 401, map[string]string{"error": "Authorization required"})
}
func (g *gateway) allowAttempt(r *http.Request) bool {
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		host = r.RemoteAddr
	}
	now := g.now()
	g.mu.Lock()
	defer g.mu.Unlock()
	for k, a := range g.attempts {
		if !a.until.After(now) {
			delete(g.attempts, k)
		}
	}
	a := g.attempts[host]
	if a.count >= 5 || len(g.attempts) >= 4096 && a.count == 0 {
		return false
	}
	if a.count == 0 {
		a.until = now.Add(time.Minute)
	}
	a.count++
	g.attempts[host] = a
	return true
}
func (g *gateway) login(w http.ResponseWriter, r *http.Request) {
	if !g.allowAttempt(r) {
		w.Header().Set("Retry-After", "60")
		http.Error(w, "Try later", 429)
		return
	}
	select {
	case g.loginSlots <- struct{}{}:
		defer func() { <-g.loginSlots }()
	default:
		http.Error(w, "Try later", 429)
		return
	}
	r.Body = http.MaxBytesReader(w, r.Body, 4096)
	var v struct {
		Password string `json:"password"`
	}
	d := json.NewDecoder(r.Body)
	d.DisallowUnknownFields()
	if d.Decode(&v) != nil || len(v.Password) > 1024 || len(v.Password) == 0 {
		http.Error(w, "Invalid request", 400)
		return
	}
	if subtle.ConstantTimeCompare(derive([]byte(v.Password), g.salt), g.secret) != 1 {
		unauthorized(w)
		return
	}
	b := make([]byte, 32)
	if _, err := rand.Read(b); err != nil {
		http.Error(w, "Unable to create session", 500)
		return
	}
	token := base64.RawURLEncoding.EncodeToString(b)
	key := sha256.Sum256([]byte(token))
	now := g.now()
	exp := now.Add(sessionTTL)
	g.mu.Lock()
	for k, t := range g.tokens {
		if !t.After(now) {
			delete(g.tokens, k)
		}
	}
	if len(g.tokens) >= 4096 {
		g.mu.Unlock()
		http.Error(w, "Too many sessions", 503)
		return
	}
	g.tokens[key] = exp
	g.mu.Unlock()
	jsonResponse(w, 200, map[string]any{"token": token, "expiresAt": exp.UTC().Format(time.RFC3339), "tls": "TLS 1.3"})
}
func (g *gateway) session(r *http.Request) ([32]byte, time.Time, bool) {
	raw := r.Header.Get("Authorization")
	key := [32]byte{}
	if !strings.HasPrefix(raw, "Bearer ") {
		return key, time.Time{}, false
	}
	token := strings.TrimPrefix(raw, "Bearer ")
	if len(token) != 43 {
		return key, time.Time{}, false
	}
	key = sha256.Sum256([]byte(token))
	g.mu.Lock()
	defer g.mu.Unlock()
	exp, ok := g.tokens[key]
	if !ok || !exp.After(g.now()) {
		delete(g.tokens, key)
		return key, time.Time{}, false
	}
	return key, exp, true
}
func (g *gateway) hash(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	if q.Get("volume") == "" || q.Get("path") == "" {
		http.Error(w, "Missing volume/path", 400)
		return
	}
	u := *g.backend
	u.Path = "/api/v1/content"
	u.RawQuery = url.Values{"volume": {q.Get("volume")}, "path": {q.Get("path")}}.Encode()
	req, err := http.NewRequestWithContext(r.Context(), http.MethodGet, u.String(), nil)
	if err != nil {
		http.Error(w, "Bad path", 400)
		return
	}
	req.Host = envOr("WEXUS_BACKEND_HOST", g.backend.Host)
	resp, err := g.httpClient.Do(req)
	if err != nil {
		http.Error(w, "Storage backend unavailable", 502)
		return
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		http.Error(w, "Cannot read source", resp.StatusCode)
		return
	}
	h := sha256.New()
	n, err := io.Copy(h, resp.Body)
	if err != nil || resp.ContentLength >= 0 && n != resp.ContentLength {
		http.Error(w, "Incomplete source", 502)
		return
	}
	jsonResponse(w, 200, map[string]any{"sha256": hex.EncodeToString(h.Sum(nil)), "size": n})
}
func (g *gateway) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
	if r.TLS == nil || r.TLS.Version != tls.VersionTLS13 {
		http.Error(w, "TLS 1.3 required", 400)
		return
	}
	path := r.URL.Path
	if path == "/api/v1/auth/login" && r.Method == "POST" {
		g.login(w, r)
		return
	}
	key, exp, ok := g.session(r)
	if !ok {
		unauthorized(w)
		return
	}
	if path == "/api/v1/auth/session" && r.Method == "GET" {
		jsonResponse(w, 200, map[string]any{"authenticated": true, "expiresAt": exp.UTC().Format(time.RFC3339), "tls": "TLS 1.3"})
		return
	}
	if path == "/api/v1/auth/logout" && r.Method == "POST" {
		g.mu.Lock()
		delete(g.tokens, key)
		g.mu.Unlock()
		w.WriteHeader(204)
		return
	}
	if strings.HasPrefix(path, "/api/v1/uploads/") {
		g.resumable(w, r)
		return
	}
	if path == "/api/v1/hash" && r.Method == "GET" {
		g.hash(w, r)
		return
	}
	allowed := map[string]map[string]bool{"/api/v1/volumes": {"GET": true}, "/api/v1/files": {"GET": true, "DELETE": true}, "/api/v1/storage": {"GET": true}, "/api/v1/content": {"GET": true, "PUT": true}, "/api/v1/directories": {"POST": true}, "/api/v1/move": {"POST": true}}
	if !allowed[path][r.Method] {
		http.Error(w, "Not found or method not allowed", 404)
		return
	}
	g.proxy.ServeHTTP(w, r)
}
func parseBackend(raw string) (*url.URL, error) {
	u, err := url.Parse(raw)
	if err != nil || u.Scheme != "http" || u.User != nil || u.Path != "" || u.RawQuery != "" || u.Fragment != "" {
		return nil, errors.New("backend must be a loopback http URL without path")
	}
	ip := net.ParseIP(u.Hostname())
	if ip == nil || !ip.IsLoopback() {
		return nil, errors.New("backend must use a loopback IP")
	}
	return u, nil
}
func envOr(k, v string) string {
	if x := os.Getenv(k); x != "" {
		return x
	}
	return v
}
func main() {
	if len(os.Args) == 2 && (os.Args[1] == "hash-password" || os.Args[1] == "hash-demo-password") {
		var password []byte
		var err error
		if os.Args[1] == "hash-demo-password" {
			// Deliberately public classroom credential; never enabled automatically.
			password = []byte("qwerty123")
			log.Print("WARNING: public demonstration password; use test data only")
		} else {
			password, err = io.ReadAll(io.LimitReader(os.Stdin, 1025))
			if err != nil || len(password) < 12 || len(password) > 1024 {
				log.Fatal("Password must be 12–1024 bytes; supply via stdin without newline")
			}
		}
		salt := make([]byte, 16)
		if _, err = rand.Read(salt); err != nil {
			log.Fatal(err)
		}
		fmt.Printf("%x:%x\n", salt, derive(password, salt))
		return
	}
	u, err := parseBackend(envOr("WEXUS_BACKEND", "http://127.0.0.1:8080"))
	if err != nil {
		log.Fatal(err)
	}
	raw, err := os.ReadFile(envOr("WEXUS_PASSWORD_FILE", "password.hash"))
	if err != nil {
		log.Fatal("Password hash file unavailable")
	}
	parts := strings.Split(strings.TrimSpace(string(raw)), ":")
	if len(parts) != 2 {
		log.Fatal("Invalid password hash file")
	}
	salt, e1 := hex.DecodeString(parts[0])
	secret, e2 := hex.DecodeString(parts[1])
	if e1 != nil || e2 != nil || len(salt) != 16 || len(secret) != 32 {
		log.Fatal("Invalid password hash file")
	}
	g := newGateway(u, salt, secret)
	g.uploadDir = os.Getenv("WEXUS_UPLOAD_DIR")
	if g.uploadDir != "" {
		st, err := os.Stat(g.uploadDir)
		if err != nil || !st.IsDir() {
			log.Fatal("WEXUS_UPLOAD_DIR must be an existing private directory on mounted storage")
		}
	}
	srv := &http.Server{Addr: envOr("WEXUS_LISTEN", "192.168.50.1:443"), Handler: g, ReadHeaderTimeout: 10 * time.Second, IdleTimeout: 60 * time.Second, MaxHeaderBytes: 16384, TLSConfig: &tls.Config{MinVersion: tls.VersionTLS13, MaxVersion: tls.VersionTLS13}, BaseContext: func(net.Listener) context.Context { return context.Background() }}
	log.Printf("WEXUS HTTPS gateway listening on %s", srv.Addr)
	log.Fatal(srv.ListenAndServeTLS(envOr("WEXUS_CERT", "server.crt"), envOr("WEXUS_KEY", "server.key")))
}
