package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"syscall"
)

// A private staging directory on a separate mounted data volume, not exposed by the file API.
// A single owner account is shared by all authenticated sessions. The random ID is a capability.
const chunkLimit int64 = 4 << 20
const fileLimit int64 = 20 << 30
const stageBudget int64 = 24 << 30
const stageReserve int64 = 64 << 20

var idPattern = regexp.MustCompile(`^[0-9a-f]{32}$`)
var hashPattern = regexp.MustCompile(`^[0-9a-f]{64}$`)
var uploadMu sync.Mutex

type uploadMeta struct {
	Volume   string `json:"volume"`
	Path     string `json:"path"`
	Size     int64  `json:"size"`
	SHA256   string `json:"sha256"`
	Complete bool   `json:"complete"`
}

func validTarget(m uploadMeta) bool {
	if m.Size < 0 || m.Size > fileLimit || !hashPattern.MatchString(m.SHA256) || m.Volume == "" || len(m.Volume) > 128 || len(m.Path) > 4096 || strings.ContainsAny(m.Volume, "/\\\x00") {
		return false
	}
	for _, s := range strings.Split(m.Path, "/") {
		if s == "" || s == "." || s == ".." || strings.ContainsAny(s, "\\\x00") {
			return false
		}
	}
	return true
}
func storeMeta(dir string, m uploadMeta) error {
	b, e := json.Marshal(m)
	if e != nil {
		return e
	}
	f, e := os.CreateTemp(dir, "meta-")
	if e != nil {
		return e
	}
	p := f.Name()
	defer os.Remove(p)
	if _, e = f.Write(b); e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e == nil {
		e = ce
	}
	if e != nil {
		return e
	}
	if e = os.Rename(p, filepath.Join(dir, "meta.json")); e != nil {
		return e
	}
	d, e := os.Open(dir)
	if e != nil {
		return e
	}
	defer d.Close()
	return d.Sync()
}
func readMeta(dir string) (uploadMeta, error) {
	var m uploadMeta
	b, e := os.ReadFile(filepath.Join(dir, "meta.json"))
	if e == nil {
		e = json.Unmarshal(b, &m)
	}
	return m, e
}
func stageSize(dir string) (int64, error) {
	s, e := os.Stat(filepath.Join(dir, "part"))
	if e != nil {
		return 0, e
	}
	return s.Size(), nil
}
func uploadState(w http.ResponseWriter, m uploadMeta, n int64) {
	jsonResponse(w, 200, map[string]any{"offset": n, "size": m.Size, "sha256": m.SHA256, "complete": m.Complete})
}
func hashReader(r io.Reader) (string, int64, error) {
	h := sha256.New()
	n, e := io.Copy(h, r)
	return hex.EncodeToString(h.Sum(nil)), n, e
}
func (g *gateway) backendContent(r *http.Request, m uploadMeta, method string, body io.Reader) (*http.Response, error) {
	u := *g.backend
	u.Path = "/api/v1/content"
	u.RawQuery = url.Values{"volume": {m.Volume}, "path": {m.Path}}.Encode()
	req, e := http.NewRequestWithContext(r.Context(), method, u.String(), body)
	if e != nil {
		return nil, e
	}
	if method == "PUT" {
		req.ContentLength = m.Size
		req.Header.Set("Content-Type", "application/octet-stream")
	}
	req.Host = envOr("WEXUS_BACKEND_HOST", g.backend.Host)
	return g.httpClient.Do(req)
}
func (g *gateway) matchesBackend(r *http.Request, m uploadMeta) bool {
	res, e := g.backendContent(r, m, "GET", nil)
	if e != nil {
		return false
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return false
	}
	h, n, e := hashReader(io.LimitReader(res.Body, m.Size+1))
	return e == nil && n == m.Size && h == m.SHA256
}
func (g *gateway) resumable(w http.ResponseWriter, r *http.Request) {
	root := g.uploadDir
	if root == "" {
		http.Error(w, "Resumable upload disabled", 503)
		return
	}
	suffix := strings.TrimPrefix(r.URL.Path, "/api/v1/uploads/")
	parts := strings.Split(suffix, "/")
	if len(parts) > 2 || !idPattern.MatchString(parts[0]) || (len(parts) == 2 && parts[1] != "commit" && parts[1] != "chunk") {
		http.Error(w, "Invalid session", 400)
		return
	}
	uploadMu.Lock()
	defer uploadMu.Unlock()
	dir := filepath.Join(root, parts[0])
	m, e := readMeta(dir)
	if len(parts) == 1 && r.Method == "PUT" {
		var req uploadMeta
		dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 8192))
		dec.DisallowUnknownFields()
		if dec.Decode(&req) != nil || !validTarget(req) || req.Complete {
			http.Error(w, "Invalid upload metadata", 400)
			return
		}
		if e == nil {
			if m.Volume != req.Volume || m.Path != req.Path || m.Size != req.Size || m.SHA256 != req.SHA256 {
				http.Error(w, "Session conflict", 409)
				return
			}
		}
		if errors.Is(e, os.ErrNotExist) {
			entries, err := os.ReadDir(root)
			if err != nil {
				http.Error(w, "Staging volume unavailable", 503)
				return
			}
			var declared, remaining int64
			for _, entry := range entries {
				if !entry.IsDir() || !idPattern.MatchString(entry.Name()) {
					continue
				}
				old, err := readMeta(filepath.Join(root, entry.Name()))
				if err != nil || old.Complete {
					continue
				}
				sz, err := stageSize(filepath.Join(root, entry.Name()))
				if err != nil {
					continue
				}
				declared += old.Size
				remaining += old.Size - sz
			}
			var fs syscall.Statfs_t
			if syscall.Statfs(root, &fs) != nil || declared+req.Size > stageBudget || int64(fs.Bavail)*int64(fs.Bsize) < remaining+req.Size+stageReserve {
				http.Error(w, "Not enough staging space", 507)
				return
			}
			if len(entries) >= 32 {
				http.Error(w, "Too many staged sessions; remove old sessions", 507)
				return
			}
			if err = os.Mkdir(dir, 0700); err != nil {
				http.Error(w, "Staging conflict", 409)
				return
			}
			f, err := os.OpenFile(filepath.Join(dir, "part"), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
			if err == nil {
				err = f.Close()
			}
			if err == nil {
				err = storeMeta(dir, req)
			}
			if err != nil {
				os.RemoveAll(dir)
				http.Error(w, "Staging unavailable", 507)
				return
			}
			m = req
			e = nil
		}
		if e != nil {
			http.Error(w, "Invalid session", 500)
			return
		}
	}
	if e != nil {
		http.Error(w, "Unknown session", 404)
		return
	}
	if len(parts) == 1 && r.Method == "DELETE" {
		if e = os.RemoveAll(dir); e != nil {
			http.Error(w, "Cannot delete session", 500)
			return
		}
		w.WriteHeader(204)
		return
	}
	if m.Complete {
		if (len(parts) == 1 && (r.Method == "GET" || r.Method == "PUT")) || (len(parts) == 2 && parts[1] == "commit" && r.Method == "POST") {
			uploadState(w, m, m.Size)
			return
		}
		http.Error(w, "Already complete", 409)
		return
	}
	n, e := stageSize(dir)
	if e != nil || n > m.Size {
		http.Error(w, "Staging file unavailable", 500)
		return
	}
	if len(parts) == 1 && (r.Method == "GET" || r.Method == "PUT") {
		uploadState(w, m, n)
		return
	}
	if (len(parts) == 1 && r.Method == "PATCH") || (len(parts) == 2 && parts[1] == "chunk" && r.Method == "POST") {
		offset, e := strconv.ParseInt(r.Header.Get("Upload-Offset"), 10, 64)
		if e != nil || offset != n {
			w.Header().Set("Upload-Offset", strconv.FormatInt(n, 10))
			http.Error(w, "Offset conflict", 409)
			return
		}
		size := r.ContentLength
		if size <= 0 || size > chunkLimit || size > m.Size-n {
			http.Error(w, "Invalid chunk length", 400)
			return
		}
		// Read only a bounded chunk before changing the staged file; interrupted bodies leave offset intact.
		buf, e := io.ReadAll(io.LimitReader(r.Body, size+1))
		if e != nil || int64(len(buf)) != size {
			http.Error(w, "Incomplete chunk", 400)
			return
		}
		var fs syscall.Statfs_t
		if syscall.Statfs(root, &fs) != nil || int64(fs.Bavail)*int64(fs.Bsize) < size+stageReserve {
			http.Error(w, "Not enough staging space", 507)
			return
		}
		f, e := os.OpenFile(filepath.Join(dir, "part"), os.O_WRONLY, 0600)
		if e != nil {
			http.Error(w, "Staging unavailable", 507)
			return
		}
		defer f.Close()
		written, e := f.WriteAt(buf, n)
		if e == nil && written == len(buf) {
			e = f.Sync()
		}
		if e != nil || written != len(buf) {
			_ = f.Truncate(n)
			_ = f.Sync()
			http.Error(w, "Cannot save chunk", 507)
			return
		}
		uploadState(w, m, n+size)
		return
	}
	if len(parts) == 2 && parts[1] == "commit" && r.Method == "POST" {
		if n != m.Size {
			http.Error(w, "Incomplete upload", 409)
			return
		}
		f, e := os.Open(filepath.Join(dir, "part"))
		if e != nil {
			http.Error(w, "Cannot read stage", 500)
			return
		}
		defer f.Close()
		h, count, e := hashReader(f)
		if e != nil || count != m.Size || h != m.SHA256 {
			http.Error(w, "SHA-256 mismatch", 422)
			return
		}
		// A retry after a lost commit response may find the same bytes already published. Never overwrite.
		if !g.matchesBackend(r, m) {
			if _, e = f.Seek(0, io.SeekStart); e != nil {
				http.Error(w, "Cannot rewind", 500)
				return
			}
			res, e := g.backendContent(r, m, "PUT", f)
			if e != nil {
				http.Error(w, "Backend unavailable; retry commit", 502)
				return
			}
			code := res.StatusCode
			res.Body.Close()
			if code != 201 && code != 409 {
				http.Error(w, "Backend rejected upload", code)
				return
			}
			if !g.matchesBackend(r, m) {
				http.Error(w, "Destination differs or unavailable; not completed", 409)
				return
			}
		}
		m.Complete = true
		if e = storeMeta(dir, m); e != nil {
			http.Error(w, "Cannot store completion", 500)
			return
		}
		_ = os.Remove(filepath.Join(dir, "part"))
		uploadState(w, m, m.Size)
		return
	}
	http.Error(w, "Method not allowed", 405)
}
