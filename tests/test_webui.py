import json
import os
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from streamcut import project as P
from streamcut.webui import server as S


@pytest.fixture
def root(tmp_path):
    vod = tmp_path / "vod.mp4"
    vod.write_bytes(b"")
    p = P.Project.open(str(tmp_path / "Clips" / "2026-11-23 Juego dia 7"), str(vod))
    meta = json.load(open(p.meta_path))
    meta["duration"] = 600.0
    json.dump(meta, open(p.meta_path, "w"))
    cfg = p.clips()
    P.add_clip(cfg, "Primero: el tacón", [[10, 20], [30, 40]])
    p.save_clips(cfg)
    json.dump([{"w": "hola", "s": 11.0, "e": 11.4}], open(p.words_path, "w"))
    (tmp_path / "Clips" / "2026-11-23 Juego dia 7" / "01 - Primero - el tacón.mp4").write_bytes(bytes(range(256)) * 4)
    P.write_job(p.work, {"id": "render_01-x", "kind": "render_01", "label": "Render", "state": "running",
                         "pid": 999999999, "started": time.time() - 5})
    (tmp_path / "Clips" / "viejo" / "_trabajo").mkdir(parents=True)          # legacy folder: not a project
    P.Project.open(str(tmp_path / "Clips" / "viejo" / "_prueba v0.2" / "mcp"), str(vod))   # nested test project
    return str(tmp_path / "Clips")


@pytest.fixture
def base(root):
    S.Handler.root = root
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_projects_and_status(base):
    code, _, body = get(base + "/api/projects")
    projects = json.loads(body)
    assert code == 200 and sorted(p["name"] for p in projects) == ["2026-11-23 Juego dia 7", "mcp"]
    projects = [p for p in projects if p["name"] != "mcp"]
    assert projects[0]["rendered"] == 1 and projects[0]["n_clips"] == 1
    pid = urllib.parse.quote(projects[0]["id"], safe="")
    st = json.loads(get(f"{base}/api/project/{pid}/status")[2])
    c = st["clips"][0]
    assert c["file"] == "01 - Primero - el tacón.mp4" and c["url"].startswith("/media/")
    assert c["segs"][0]["text"] == "hola" and c["verify"] is None
    assert st["jobs"][0]["state"] == "interrupted"                 # its process does not exist
    lines = json.loads(get(f"{base}/api/project/{pid}/transcript?t0=0&t1=60")[2])
    assert lines[0]["text"] == "hola"


def test_media_range_and_path_safety(base):
    pid = urllib.parse.quote("2026-11-23 Juego dia 7", safe="")
    url = f"{base}/media/{pid}/" + urllib.parse.quote("01 - Primero - el tacón.mp4")
    code, h, body = get(url, {"Range": "bytes=10-19"})
    assert code == 206 and h["Content-Range"] == "bytes 10-19/1024" and body == bytes(range(10, 20))
    code, _, body = get(url)
    assert code == 200 and len(body) == 1024
    assert get(f"{base}/media/{pid}/..%2F..%2Fvod.mp4")[0] == 404
    assert get(f"{base}/api/project/..%2F..%2Fetc/status")[0] == 404
    assert get(base + "/")[0] == 200


def test_transcribe_progress(tmp_path):
    (tmp_path / "progress.txt").write_text("900/9917 s of audio, 108 s elapsed, 1797 words\n")
    assert P.transcribe_progress(str(tmp_path)) == {"done": 900, "total": 9917, "fraction": 0.091}
    assert P.transcribe_progress(str(tmp_path / "nope")) is None
