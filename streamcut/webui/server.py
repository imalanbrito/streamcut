"""`streamcut ui`: a local web page to follow what is happening with each stream.

Read-only for now. It reads the same files as the CLI and the MCP server (project.json, clips.json,
words.json, jobs.json, verify.json and the rendered videos), so it shows live what an agent is doing
from Claude Desktop. Standard library only; it listens on 127.0.0.1.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

from .. import project as P
from ..files import read_json, write_json
from ..verify import VERIFY_FILE

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_DEPTH = 3
SKIP = {"_trabajo", "media", "Compilados", "Final Cut", "capturas"}      # never projects, can be big


# ------------------------------------------------------------------------------- data

def find_projects(root: str) -> list[str]:
    """Folders under `root` (or root itself) that contain _trabajo/project.json, up to MAX_DEPTH."""
    root = os.path.abspath(os.path.expanduser(root))
    out = []
    for cur, dirs, _files in os.walk(root):
        depth = cur[len(root):].count(os.sep)
        if os.path.exists(os.path.join(cur, "_trabajo", "project.json")):
            out.append(cur)
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP] if depth < MAX_DEPTH else []
    return sorted(out)


def project_id(root: str, path: str) -> str:
    rel = os.path.relpath(path, os.path.abspath(os.path.expanduser(root)))
    return "." if rel == "." else rel


def inside(base: str, path: str) -> bool:
    base, path = os.path.realpath(base), os.path.realpath(path)
    return path == base or path.startswith(base + os.sep)


def project_card(root: str, path: str) -> dict:
    p = P.Project(path)
    meta = p.meta()
    cfg = read_json(p.clips_path, {"clips": []})
    jobs = P.read_jobs(p.work)
    from ..vertical import output_names
    names = output_names(cfg["clips"])
    busy = {j["kind"][len("render_"):] for j in jobs if j["state"] == "running" and j["kind"].startswith("render_")}
    done = sum(os.path.exists(os.path.join(path, n)) and c["id"] not in busy for c, n in zip(cfg["clips"], names))
    return {"id": project_id(root, path), "name": os.path.basename(path), "parent": parent_label(root, path),
            "src": os.path.basename(meta.get("src", "")),
            "transcript": os.path.exists(p.words_path), "n_clips": len(cfg["clips"]),
            "rendered": done,
            "running": sum(j["state"] == "running" for j in jobs), "updated": os.path.getmtime(p.clips_path)
            if os.path.exists(p.clips_path) else 0}


def parent_label(root: str, path: str) -> str:
    """Folders between the root and the project (empty for a stream folder right under the root)."""
    rel = os.path.relpath(os.path.dirname(path), os.path.abspath(os.path.expanduser(root)))
    return "" if rel in (".", "..") or rel.startswith("..") else rel.replace(os.sep, " / ")


def media_url(pid: str, rel: str) -> str:
    return "/media/" + quote(pid, safe="") + "/" + quote(rel)


def project_status(root: str, path: str) -> dict:
    from ..vertical import output_names
    p = P.Project(path)
    pid = project_id(root, path)
    meta = p.meta()
    cfg = read_json(p.clips_path, {"clips": []})
    words = p.words() if os.path.exists(p.words_path) else []
    ver = read_json(os.path.join(p.work, VERIFY_FILE), {})
    summary = {c["id"]: c for c in p.clip_summary(cfg)} if cfg["clips"] else {}
    jobs = P.read_jobs(p.work)
    rendering = {j["kind"][len("render_"):] for j in jobs if j["state"] == "running" and j["kind"].startswith("render_")}
    clips = []
    for c, name in zip(cfg["clips"], output_names(cfg["clips"])):
        f = os.path.join(path, name)
        exists = os.path.exists(f)
        v = ver.get(name) or ver.get(os.path.abspath(f))          # relative key (older: absolute)
        if v and exists and v.get("checked", 0) < os.path.getmtime(f) - 1:
            v = None                                  # file changed after the last check
        segs = []
        for a, b in c["segs"]:
            segs.append({"a": a, "b": b, "time": P.hms(a),
                         "text": " ".join(w["w"] for w in words if a <= w["s"] < b)})
        busy = c["id"] in rendering
        clips.append({"id": c["id"], "title": c.get("title") or c.get("name"), "kind": c.get("kind", "clip"),
                      "file": name, "url": media_url(pid, name) if exists and not busy else None, "rendering": busy,
                      "mtime": os.path.getmtime(f) if exists else None,
                      "duration_estimate": summary.get(c["id"], {}).get("duration_estimate"),
                      "verify": v, "segs": segs, "blur": c.get("blur_ranges", []), "keep": c.get("keep", []),
                      "music": c.get("music_ranges", []), "description": c.get("description") or "",
                      "viewer_count": bool(c.get("viewer_count"))})
    dur = meta.get("duration")
    return {"id": pid, "name": os.path.basename(path), "parent": parent_label(root, path), "out": path,
            "src": meta.get("src"),
            "layout": os.path.basename(meta.get("layout") or "") or "default",
            "duration": dur, "duration_hms": P.hms(dur) if dur else None,
            "transcript": {"present": bool(words), "words": len(words),
                           "progress": P.transcribe_progress(p.work)},
            "clips": clips, "jobs": jobs[:12], "now": time.time()}


def candidates_cached(path: str, top: int = 40) -> list:
    p = P.Project(path)
    cache = os.path.join(p.work, "candidates.json")
    if os.path.exists(cache) and os.path.exists(p.words_path) and os.path.getmtime(cache) >= os.path.getmtime(p.words_path):
        return read_json(cache, [])
    if not (os.path.exists(p.mic_wav) and os.path.exists(p.words_path)):
        return []
    from ..analyze import candidates
    res = candidates(p.mic_wav, p.words_path, top)
    write_json(cache, res, indent=None)
    return res


# ------------------------------------------------------------------------------- HTTP

def local_host(host: str | None) -> bool:
    """Is the request addressed to this machine by name? A web site can point its own domain at 127.0.0.1 and
    have the visitor's browser read the transcripts and clips; its Host header gives it away."""
    return re.sub(r":\d+$", "", (host or "").lower()) in ("127.0.0.1", "localhost", "[::1]")


class Handler(BaseHTTPRequestHandler):
    root = "."
    server_version = "streamcut-ui"

    def log_message(self, fmt, *args):          # quiet
        pass

    # ---- helpers
    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status, msg):
        self._json({"error": msg}, status)

    def _project_path(self, pid: str) -> str | None:
        root = os.path.abspath(os.path.expanduser(self.root))
        path = os.path.normpath(os.path.join(root, unquote(pid)))
        if not inside(root, path) or not os.path.exists(os.path.join(path, "_trabajo", "project.json")):
            return None
        return path

    # ---- routes
    def do_GET(self):
        if not local_host(self.headers.get("Host")):
            return self._error(403, "open this page at http://127.0.0.1")
        url = urlparse(self.path)
        parts = [unquote(x) for x in url.path.split("/") if x]
        try:
            if not parts:
                return self._file(os.path.join(HERE, "index.html"), "text/html; charset=utf-8")
            if parts == ["api", "config"]:
                from ..creator import load
                return self._json({"ui_language": load().get("ui_language") or "en"})
            if parts == ["api", "projects"]:
                return self._json([project_card(self.root, p) for p in find_projects(self.root)])
            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "project":
                path = self._project_path(parts[2])
                if not path:
                    return self._error(404, "project not found")
                what = parts[3] if len(parts) > 3 else "status"
                if what == "status":
                    return self._json(project_status(self.root, path))
                if what == "candidates":
                    return self._json(candidates_cached(path))
                if what == "transcript":
                    q = parse_qs(url.query)
                    t0, t1 = float(q.get("t0", ["0"])[0]), float(q.get("t1", ["60"])[0])
                    words = P.Project(path).words()
                    return self._json(P.transcript_lines(words, t0, min(t1, t0 + 900)))
                return self._error(404, "unknown endpoint")
            if parts[0] == "media" and len(parts) >= 3:
                path = self._project_path(parts[1])
                if not path:
                    return self._error(404, "project not found")
                f = os.path.normpath(os.path.join(path, *parts[2:]))
                if not inside(path, f) or not os.path.isfile(f):
                    return self._error(404, "file not found")
                return self._file(f)
            return self._error(404, "not found")
        except FileNotFoundError as e:
            return self._error(404, str(e))
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as e:                      # keep the page alive, show the reason
            return self._error(500, f"{type(e).__name__}: {e}")

    def _file(self, path: str, ctype: str | None = None):
        size = os.path.getsize(path)
        ctype = ctype or mimetypes.guess_type(path)[0] or "application/octet-stream"
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        m = re.match(r"bytes=(\d*)-(\d*)", rng or "")
        if m and size:
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            else:                                    # suffix range: last N bytes
                start = max(size - int(m.group(2) or 0), 0)
            end = min(end, size - 1)
            if start > end:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(path, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)


def serve(root: str, port: int = 8765, open_browser: bool = True) -> None:
    Handler.root = os.path.abspath(os.path.expanduser(root))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"streamcut ui: {url}  (projects under {Handler.root}; Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
