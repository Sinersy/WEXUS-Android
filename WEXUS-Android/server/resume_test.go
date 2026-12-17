package main

import (
	"bytes"
	"crypto/sha256"
	"crypto/tls"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"testing"
	"time"
)

func TestResumableUpload(t *testing.T) {
	var file []byte
	exists := false
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.Method {
		case "GET":
			if !exists {
				http.Error(w, "absent", 404)
				return
			}
			http.ServeContent(w, r, "data", time.Unix(1, 0), bytes.NewReader(file))
		case "PUT":
			if exists {
				w.WriteHeader(409)
				return
			}
			file, _ = io.ReadAll(r.Body)
			exists = true
			w.WriteHeader(201)
		default:
			w.WriteHeader(404)
		}
	}))
	defer backend.Close()
	u, _ := url.Parse(backend.URL)
	g := newGateway(u, nil, nil)
	g.uploadDir = t.TempDir()
	token := "abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"
	g.tokens[sha256.Sum256([]byte(token))] = time.Now().Add(time.Hour)
	call := func(method, path string, body []byte, offset string, auth bool) (int, map[string]any) {
		r := httptest.NewRequest(method, "https://device"+path, bytes.NewReader(body))
		r.TLS = &tls.ConnectionState{Version: tls.VersionTLS13}
		if auth {
			r.Header.Set("Authorization", "Bearer "+token)
		}
		if offset != "" {
			r.Header.Set("Upload-Offset", offset)
		}
		w := httptest.NewRecorder()
		g.ServeHTTP(w, r)
		var m map[string]any
		_ = json.Unmarshal(w.Body.Bytes(), &m)
		return w.Code, m
	}
	data := []byte("abcdefghij")
	hash := sha256.Sum256(data)
	id := "/api/v1/uploads/0123456789abcdef0123456789abcdef"
	meta := []byte(fmt.Sprintf(`{"volume":"USB1","path":"test.bin","size":10,"sha256":"%s"}`, hex.EncodeToString(hash[:])))
	check := func(code, want int) {
		t.Helper()
		if code != want {
			t.Fatalf("code %d want %d", code, want)
		}
	}
	st, _ := call("PUT", id, meta, "", false)
	check(st, 401)
	st, m := call("PUT", id, meta, "", true)
	check(st, 200)
	if m["offset"] != float64(0) {
		t.Fatal(m)
	}
	st, m = call("PATCH", id, data[:4], "0", true)
	check(st, 200)
	if m["offset"] != float64(4) {
		t.Fatal(m)
	}
	st, _ = call("PATCH", id, data[:4], "0", true)
	check(st, 409)
	// Simulate a broken connection: declared length exceeds received body, no bytes committed.
	broken := httptest.NewRequest("POST", "https://device"+id+"/chunk", bytes.NewReader([]byte("ef")))
	broken.ContentLength = 6
	broken.TLS = &tls.ConnectionState{Version: tls.VersionTLS13}
	broken.Header.Set("Authorization", "Bearer "+token)
	broken.Header.Set("Upload-Offset", "4")
	rw := httptest.NewRecorder()
	g.ServeHTTP(rw, broken)
	check(rw.Code, 400)
	st, m = call("GET", id, nil, "", true)
	check(st, 200)
	if m["offset"] != float64(4) {
		t.Fatal(m)
	}
	// Recreate gateway (simulated process restart): persisted metadata and actual staged bytes survive.
	root := g.uploadDir
	g = newGateway(u, nil, nil)
	g.uploadDir = root
	g.tokens[sha256.Sum256([]byte(token))] = time.Now().Add(time.Hour)
	st, m = call("GET", id, nil, "", true)
	check(st, 200)
	if m["offset"] != float64(4) {
		t.Fatal(m)
	}
	st, _ = call("POST", id+"/commit", nil, "", true)
	check(st, 409)
	st, _ = call("POST", id+"/chunk", data[4:], "4", true)
	check(st, 200)
	st, m = call("POST", id+"/commit", nil, "", true)
	check(st, 200)
	if m["complete"] != true || !bytes.Equal(file, data) {
		t.Fatal(m, file)
	}
	st, m = call("POST", id+"/commit", nil, "", true)
	check(st, 200)
	if m["complete"] != true {
		t.Fatal(m)
	}
	st, _ = call("DELETE", id, nil, "", true)
	check(st, 204)
	// Range proxy preserves resume headers.
	r := httptest.NewRequest("GET", "https://device/api/v1/content?volume=USB1&path=test.bin", nil)
	r.TLS = &tls.ConnectionState{Version: tls.VersionTLS13}
	r.Header.Set("Authorization", "Bearer "+token)
	r.Header.Set("Range", "bytes=4-")
	w := httptest.NewRecorder()
	g.ServeHTTP(w, r)
	check(w.Code, 206)
	if !bytes.Equal(w.Body.Bytes(), data[4:]) {
		t.Fatal(w.Body.String())
	}
	// Wrong hash must not publish the file.
	id = "/api/v1/uploads/1123456789abcdef0123456789abcdef"
	meta = []byte(fmt.Sprintf(`{"volume":"USB1","path":"wrong.bin","size":10,"sha256":"%064x"}`, 0))
	st, _ = call("PUT", id, meta, "", true)
	check(st, 200)
	st, _ = call("PATCH", id, data, "0", true)
	check(st, 200)
	st, _ = call("POST", id+"/commit", nil, "", true)
	check(st, 422)
}
