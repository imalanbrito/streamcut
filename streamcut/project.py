"""A stream project: one output folder per stream, driven step by step (used by the MCP server).

Layout of a project folder (same as the CLI workflow):

    <out>/                       final clips "NN - Title.mp4", Compilados/, summary, Final Cut/
    <out>/_trabajo/project.json  {"src": VOD path, "layout": layout JSON path or null}
    <out>/_trabajo/clips.json    clips config (src, mic_wav, words, clips: [...])
    <out>/_trabajo/mic.wav, words.json, segments.txt   (from transcribe)
    <out>/_trabajo/frames/       stills and contact sheets for the agent to look at

Pure helpers (search, transcript ranges, clip editing) are separate from the media operations so they
can be tested without video.
"""
from __future__ import annotations

import os
import re
import threading
import time
import traceback
import unicodedata
import uuid
from contextlib import contextmanager

from .config import Layout
from .files import lock, read_json, write_json, write_text
from .media import duration, ffmpeg
from .timeline import tighten


# ------------------------------------------------------------------------------- pure helpers

def norm(text: str) -> str:
    """Lowercase, no accents, no punctuation: 'Canción!' -> 'cancion'."""
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w\s]", "", t).strip()


def to_seconds(t) -> float:
    """3725, 3725.5, "3725.5", "1:02:05", "62:05" or "1:02:05.5" -> seconds."""
    if isinstance(t, (int, float)):
        return float(t)
    parts = str(t).strip().split(":")
    if not 1 <= len(parts) <= 3:
        raise ValueError(f"bad time {t!r}")
    sec = 0.0
    for p in parts:
        sec = sec * 60 + float(p)
    return sec


def hms(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}"


def search_words(words: list, query: str, context: int = 10, limit: int = 30, min_gap: float = 20.0) -> list:
    """Find a word or phrase (accent/case/punctuation-insensitive). Returns
    [{"t": start, "end": end, "time": "h:mm:ss", "text": words around}] — hits closer than `min_gap`
    seconds to the previous one are merged into it."""
    q = [norm(x) for x in query.split() if norm(x)]
    if not q:
        return []
    keys = [norm(w["w"]) for w in words]
    out = []
    for i in range(len(words) - len(q) + 1):
        if all(keys[i + j] == q[j] or (j == len(q) - 1 and keys[i + j].startswith(q[j])) for j in range(len(q))):
            t, end = words[i]["s"], words[i + len(q) - 1]["e"]
            if out and t - out[-1]["end"] < min_gap:
                out[-1]["end"] = end
                out[-1]["hits"] += 1
                continue
            a, b = max(0, i - context), min(len(words), i + len(q) + context)
            out.append({"t": t, "end": end, "time": hms(t), "hits": 1,
                        "text": " ".join(w["w"] for w in words[a:b])})
            if len(out) >= limit:
                break
    return out


def transcript_lines(words: list, t0: float, t1: float, max_gap: float = 0.8, max_words: int = 18) -> list:
    """Words in [t0, t1) grouped into lines (new line at pauses > max_gap): [{"s","e","text"}]."""
    lines, cur = [], []
    for w in words:
        if w["s"] < t0 or w["s"] >= t1:
            continue
        if cur and (w["s"] - cur[-1]["e"] > max_gap or len(cur) >= max_words):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return [{"s": round(c[0]["s"], 2), "e": round(c[-1]["e"], 2), "text": " ".join(w["w"] for w in c)} for c in lines]


def validate_segs(segs, vod_dur: float | None = None) -> list:
    """[[a, b], ...] as floats; raises ValueError on empty, reversed or out-of-range segments."""
    out = []
    if not segs:
        raise ValueError("segs is empty")
    for s in segs:
        if len(s) != 2:
            raise ValueError(f"segment {s} must be [start, end]")
        a, b = float(s[0]), float(s[1])
        if not 0 <= a < b:
            raise ValueError(f"segment [{a}, {b}]: start must be >= 0 and before end")
        if vod_dur and b > vod_dur + 0.5:
            raise ValueError(f"segment [{a}, {b}] ends after the VOD ({vod_dur:.1f} s)")
        out.append([round(a, 3), round(b, 3)])
    return out


CLIP_FIELDS = {"title", "segs", "keep", "sub_from", "mode", "layout", "blur_ranges", "music_ranges", "kind", "n",
               "cam_x", "description", "viewer_count", "style", "chat_cards", "bw_ranges", "key_words",
               "face_ranges", "handle", "caption_mode", "sfx", "game_view", "scene_check",
               "framing", "wide_ranges", "content_box"}


def next_id(clips: list, kind: str | None) -> str:
    prefix = "K" if kind == "compilado" else ""
    used = {c["id"] for c in clips}
    n = 1
    while f"{prefix}{n:02d}" in used:
        n += 1
    return f"{prefix}{n:02d}"


def check_values(fields: dict) -> None:
    """Reject values of clip fields that the render would refuse, while the agent is still writing the clip."""
    if fields.get("game_view") not in (None, "crop", "fit"):
        raise ValueError(f"game_view must be \"crop\" or \"fit\", not {fields['game_view']!r}")
    if fields.get("framing") not in (None, "stream", "vlog"):
        raise ValueError(f"framing must be \"stream\" or \"vlog\", not {fields['framing']!r}")
    box = fields.get("content_box")
    if box is not None and (len(box) != 4 or min(box[:2]) <= 0):
        raise ValueError(f"content_box must be [w, h, x, y] on the 2560x1440 canvas, not {box!r}")


TIME_RANGES = ("segs", "blur_ranges", "music_ranges", "face_ranges", "bw_ranges", "wide_ranges")


def parse_times(fields: dict) -> dict:
    """A copy of clip fields with every VOD time in seconds: the agent may write "1:02:05" anywhere. None stays
    None (update_clip: remove the field)."""
    out = dict(fields)
    for k in TIME_RANGES:
        if out.get(k):
            out[k] = [[to_seconds(a), to_seconds(b)] for a, b in out[k]]
    if out.get("sub_from") is not None:
        out["sub_from"] = to_seconds(out["sub_from"])
    if out.get("chat_cards"):
        out["chat_cards"] = [[str(t), to_seconds(a), to_seconds(b)] for t, a, b in out["chat_cards"]]
    if out.get("sfx"):
        out["sfx"] = [{"t": to_seconds(e["t"]), "name": str(e["name"]), "vol": float(e.get("vol", 0.4)),
                       **({"trim": float(e["trim"])} if e.get("trim") else {})} for e in out["sfx"]]
    return out


def add_clip(cfg: dict, title: str, segs, vod_dur: float | None = None, **opts) -> dict:
    unknown = set(opts) - CLIP_FIELDS
    if unknown:
        raise ValueError(f"unknown clip fields: {sorted(unknown)}")
    check_values(opts)
    clip = {"id": next_id(cfg["clips"], opts.get("kind")), "title": title, "segs": validate_segs(segs, vod_dur)}
    clip.update({k: v for k, v in opts.items() if v is not None})
    cfg["clips"].append(clip)
    return clip


def find_clip(cfg: dict, clip_id: str) -> dict:
    for c in cfg["clips"]:
        if c["id"] == clip_id:
            return c
    raise KeyError(f"no clip with id {clip_id!r} (have: {[c['id'] for c in cfg['clips']]})")


def update_clip(cfg: dict, clip_id: str, vod_dur: float | None = None, **changes) -> dict:
    """Set fields of a clip; a value of None removes that field (except title/segs)."""
    unknown = set(changes) - CLIP_FIELDS
    if unknown:
        raise ValueError(f"unknown clip fields: {sorted(unknown)}")
    check_values(changes)
    c = find_clip(cfg, clip_id)
    for k, v in changes.items():
        if v is None:
            if k not in ("title", "segs"):
                c.pop(k, None)
        elif k == "segs":
            c["segs"] = validate_segs(v, vod_dur)
        else:
            c[k] = v
    return c


def remove_clip(cfg: dict, clip_id: str) -> dict:
    c = find_clip(cfg, clip_id)
    cfg["clips"].remove(c)
    return c


# ------------------------------------------------------------------------------- background jobs

class Jobs:
    """Long operations (transcribe, render) run in a thread; the agent polls `status(id)`.

    With `log_dir`, the job is also written to `<log_dir>/jobs.json` at start and end, so other
    processes (the web UI) can show it."""

    def __init__(self):
        self._jobs: dict = {}
        self._lock = threading.Lock()

    def start(self, kind: str, fn, *args, log_dir: str | None = None, label: str | None = None,
              progress: bool = False, **kwargs) -> str:
        """`progress`: `fn` gets a `progress(dict)` callback whose last value shows in the job's status.
        ValueError if the same job (kind, label, project) is still running: both would write the same files."""
        jid = f"{kind}-{uuid.uuid4().hex[:6]}"
        job = {"id": jid, "kind": kind, "label": label or kind, "state": "running", "started": time.time(),
               "result": None, "error": None, "pid": os.getpid(), "log_dir": log_dir}
        with self._lock:
            for j in self._jobs.values():
                if j["state"] == "running" and all(j[k] == job[k] for k in ("kind", "label", "log_dir")):
                    raise ValueError(f"already running: {j['label']} (job {j['id']}); wait for it with job_status")
            self._jobs[jid] = job
        self._log(job)
        if progress:
            kwargs["progress"] = lambda d: job.__setitem__("progress", d)

        def run():
            try:
                job["result"] = fn(*args, **kwargs)
                job["state"] = "done"
            except BaseException as e:            # SystemExit from failed verification included
                job["error"] = f"{type(e).__name__}: {e}"
                job["trace"] = traceback.format_exc(limit=5)
                job["state"] = "failed"
            job["elapsed"] = round(time.time() - job["started"], 1)
            job["finished"] = time.time()
            self._log(job)

        threading.Thread(target=run, daemon=True).start()
        return jid

    def _log(self, job: dict) -> None:
        if not job.get("log_dir"):
            return
        write_job(job["log_dir"], {k: v for k, v in job.items() if k not in ("log_dir", "trace")})

    def status(self, jid: str) -> dict:
        if jid not in self._jobs:
            raise KeyError(f"no job {jid!r}")
        j = dict(self._jobs[jid])
        if j["state"] == "running":
            j["elapsed"] = round(time.time() - j["started"], 1)
        for k in ("started", "finished", "pid", "log_dir"):
            j.pop(k, None)
        return j

    def all(self) -> list:
        with self._lock:
            ids = list(self._jobs)
        return [self.status(j) for j in ids]


JOBS_FILE = "jobs.json"


def write_job(work: str, job: dict, keep: int = 50) -> None:
    """Insert or replace `job` (by id) in <work>/jobs.json, keeping the latest `keep` jobs."""
    path = os.path.join(work, JOBS_FILE)
    with lock(path):
        jobs = [j for j in read_json(path, []) if j.get("id") != job["id"]] + [job]
        write_json(path, jobs[-keep:], default=str)


def pid_alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


def read_jobs(work: str) -> list:
    """Jobs logged in <work>/jobs.json, newest first; a "running" job whose process is gone is
    reported as "interrupted"."""
    jobs = read_json(os.path.join(work, JOBS_FILE), [])
    now = time.time()
    for j in jobs:
        if j.get("state") == "running":
            if not pid_alive(j.get("pid")):
                j["state"] = "interrupted"
            else:
                j["elapsed"] = round(now - j.get("started", now), 1)
    return sorted(jobs, key=lambda j: j.get("started", 0), reverse=True)


def transcribe_progress(work: str) -> dict | None:
    """{"done": s, "total": s, "fraction": 0-1} from progress.txt written by transcribe."""
    try:
        with open(os.path.join(work, "progress.txt"), encoding="utf-8") as f:
            line = f.readline()
    except OSError:
        return None
    m = re.match(r"(\d+)/(\d+) s", line)
    if not m:
        return None
    done, total = int(m.group(1)), int(m.group(2))
    return {"done": done, "total": total, "fraction": round(done / total, 3) if total else 0}


# ------------------------------------------------------------------------------- project

def relative(path: str, base: str) -> str:
    """`path` relative to `base` (so renaming or moving the stream folder keeps it valid)."""
    if not path:
        return path
    try:
        return os.path.relpath(os.path.abspath(os.path.expanduser(path)), base)
    except ValueError:                       # another drive (Windows): keep it absolute
        return os.path.abspath(path)


def absolute(path: str, base: str) -> str:
    """Inverse of `relative`; absolute paths (older projects) are returned as they are."""
    if not path:
        return path
    path = os.path.expanduser(path)
    return path if os.path.isabs(path) else os.path.normpath(os.path.join(base, path))


PATH_KEYS = ("src", "mic_wav", "words", "faces")


class Project:
    def __init__(self, out: str):
        self.out = os.path.abspath(os.path.expanduser(out))
        self.work = os.path.join(self.out, "_trabajo")
        self.meta_path = os.path.join(self.work, "project.json")
        self.clips_path = os.path.join(self.work, "clips.json")

    # ---- setup
    @classmethod
    def open(cls, out: str, src: str | None = None, layout: str | None = None,
             check_layout: bool = False) -> "Project":
        p = cls(out)
        os.makedirs(p.work, exist_ok=True)
        meta = p.meta()
        if src:
            src = os.path.abspath(os.path.expanduser(src))
            if not os.path.exists(src):
                raise FileNotFoundError(src)
            if meta.get("src") and absolute(meta["src"], p.work) != src:
                meta.pop("duration", None)                                     # another VOD: measure it again
            meta["src"] = relative(src, p.work)
        elif meta.get("src"):
            meta["src"] = relative(absolute(meta["src"], p.work), p.work)      # older projects: absolute
        new = not os.path.exists(p.meta_path)
        if layout:
            from .config import resolve_layout
            path = os.path.abspath(os.path.expanduser(resolve_layout(layout)))
            new = new or path != meta.get("layout")
            meta["layout"] = path
        if not meta.get("src"):
            raise ValueError("new project: pass the VOD path (src)")
        with lock(p.meta_path):
            write_json(p.meta_path, meta)
        if new and check_layout:
            p.check_layout()
        if not os.path.exists(p.clips_path):
            p.save_clips({"src": p.src, "mic_wav": p.mic_wav, "words": p.words_path, "clips": []})
        else:
            with p.edit_clips() as cfg:          # saving rewrites its paths relative to _trabajo
                if src:
                    cfg["src"] = src
        return p

    def meta(self) -> dict:
        return read_json(self.meta_path) if os.path.exists(self.meta_path) else {}

    def update_meta(self, **fields) -> dict:
        """Set fields of project.json (the only way it is changed: jobs and tools do it at the same time)."""
        with lock(self.meta_path):
            meta = {**self.meta(), **fields}
            write_json(self.meta_path, meta)
        return meta

    @property
    def src(self) -> str:
        return absolute(self.meta()["src"], self.work)

    @property
    def layout(self) -> Layout:
        return Layout.load(self.meta().get("layout"))

    @property
    def mic_wav(self) -> str:
        return os.path.join(self.work, "mic.wav")

    @property
    def words_path(self) -> str:
        return os.path.join(self.work, "words.json")

    def vod_duration(self) -> float:
        meta = self.meta()
        if "duration" not in meta:
            meta = self.update_meta(duration=round(duration(self.src), 3))
        return meta["duration"]

    # ---- transcript
    _words_cache: dict = {}          # words.json path -> (mtime, words), shared by all instances

    def words(self) -> list:
        if not os.path.exists(self.words_path):
            raise FileNotFoundError("no transcript yet: run transcribe first")
        m = os.path.getmtime(self.words_path)
        hit = Project._words_cache.get(self.words_path)
        if hit is None or hit[0] != m:
            hit = (m, read_json(self.words_path))
            Project._words_cache[self.words_path] = hit
        return hit[1]

    # ---- clips
    def clips(self) -> dict:
        """clips.json with its file paths made absolute (they are stored relative to _trabajo)."""
        cfg = read_json(self.clips_path)
        for k in PATH_KEYS:
            if cfg.get(k):
                cfg[k] = absolute(cfg[k], self.work)
        return cfg

    def save_clips(self, cfg: dict) -> None:
        cfg = dict(cfg)
        for k in PATH_KEYS:
            if cfg.get(k):
                cfg[k] = relative(absolute(cfg[k], self.work), self.work)
        write_json(self.clips_path, cfg)

    @contextmanager
    def edit_clips(self):
        """`with p.edit_clips() as cfg:` change the clips and save them. Agents call several tools at once: without
        the lock, each would save its own copy of the list and only the last clip added would survive."""
        with lock(self.clips_path):
            cfg = self.clips()
            yield cfg
            self.save_clips(cfg)

    # ---- moving things around
    def _rewrite_exports(self, old: str, new: str) -> list:
        """Editable projects (.fcpxml, .xml) keep absolute file URLs: point the ones under `old` to `new`."""
        from urllib.parse import quote
        changed = []
        pairs = [(quote(os.path.abspath(old)), quote(os.path.abspath(new))),
                 (os.path.abspath(old), os.path.abspath(new))]
        for root, _dirs, files in os.walk(self.out):
            if "_trabajo" in root.split(os.sep):
                continue
            for f in files:
                if f.endswith((".fcpxml", ".xml")) and not f.startswith("._"):   # ._ = AppleDouble on exFAT
                    path = os.path.join(root, f)
                    try:
                        with open(path, encoding="utf-8") as fh:
                            text = fh.read()
                    except (UnicodeDecodeError, OSError):
                        continue
                    new_text = text
                    for a, b in pairs:
                        new_text = new_text.replace(a, b)
                    if new_text != text:
                        write_text(path, new_text)
                        changed.append(os.path.relpath(path, self.out))
        return changed

    def rename(self, new_name: str) -> "Project":
        """Rename the stream folder (same parent). Paths inside are relative, so only the editable
        projects need their absolute URLs rewritten. Returns the project at its new place."""
        new_name = new_name.strip().strip("/")
        if not new_name or os.sep in new_name:
            raise ValueError("give a folder name, not a path")
        dst = os.path.join(os.path.dirname(self.out), new_name)
        if os.path.exists(dst):
            raise ValueError(f"{dst} already exists")
        running = [j for j in read_jobs(self.work) if j["state"] == "running"]
        if running:
            raise ValueError(f"wait for {running[0]['label']} to finish before renaming")
        old = self.out
        os.rename(old, dst)
        p = Project(dst)
        p._rewrite_exports(old, dst)
        return p

    def relink(self, src: str) -> list:
        """Point the project (and its editable projects) to the VOD at its new place."""
        src = os.path.abspath(os.path.expanduser(src))
        if not os.path.exists(src):
            raise FileNotFoundError(src)
        old = self.src
        self.update_meta(src=relative(src, self.work))
        with self.edit_clips() as cfg:
            cfg["src"] = src
        return self._rewrite_exports(old, src)

    def clip_summary(self, cfg: dict | None = None) -> list:
        from .vertical import output_names
        cfg = cfg or self.clips()
        words = self.words() if os.path.exists(self.words_path) else []
        out = []
        for c, name in zip(cfg["clips"], output_names(cfg["clips"])):
            segs = tighten(c["segs"], words, c.get("keep", []), c.get("sub_from", 0)) if words else c["segs"]
            path = os.path.join(self.out, name)
            row = {"id": c["id"], "title": c.get("title") or c.get("name"), "kind": c.get("kind", "clip"),
                   "file": name, "rendered": os.path.exists(path), "n_segs": len(c["segs"]),
                   "duration_estimate": round(sum(b - a for a, b in segs), 1)}
            warns = self.scene_warnings(c["segs"], run=False) if c.get("scene_check", True) else []
            if warns:
                row["scene_warnings"] = warns
            out.append(row)
        return out

    # ---- OBS profile
    def check_layout(self) -> dict | None:
        """Check that the project's OBS profile fits the VOD (profile.check_fit, ~5 s) and keep the result in
        project.json (`layout_check`). None if it can't be checked (no VOD, unreadable frames)."""
        from .profile import check_fit
        try:
            res = check_fit(self.src, self.layout)
        except (RuntimeError, OSError, ValueError):
            return None
        self.update_meta(layout_check={**res, "layout": self.meta().get("layout")})
        return res

    def layout_name(self) -> str:
        lay = self.meta().get("layout")
        return os.path.splitext(os.path.basename(lay))[0] if lay else "default"

    def layout_warning(self) -> str | None:
        """The stored check's warning, if it was made for the current profile and failed."""
        from .profile import fit_warning
        meta = self.meta()
        chk = meta.get("layout_check")
        if not chk or chk.get("layout") != meta.get("layout"):
            return None
        return fit_warning(self.layout_name(), chk)

    def set_layout(self, name: str) -> dict | None:
        """Use another OBS profile (a saved name or a JSON path) for this project from now on; clips already
        rendered stay as they are. Checks the new one against the VOD."""
        from .config import resolve_layout
        path = resolve_layout(name)
        if not path or not os.path.exists(path):
            raise FileNotFoundError(f"no OBS profile {name!r} (saved profiles: ~/.streamcut/profiles; create one "
                                    f"with detect_layout)")
        Layout.load(path)                              # a readable profile
        self.update_meta(layout=os.path.abspath(path))
        return self.check_layout()

    # ---- scene changes (camera-only scene, camera off)
    def scene_warnings(self, segs: list, run: bool = True) -> list:
        """Warnings for segments (VOD time) where the stream shows only the camera or no camera (scenes.py).
        `run`: analyse what isn't cached yet (decodes the video at 2 fps); otherwise only what is cached."""
        from . import scenes
        if not segs:
            return []
        sc = (scenes.analyze(self.src, segs, self.layout, self.work) if run
              else scenes.cached(segs, self.layout, self.work, self.src))
        if not sc:
            return []
        return ([sc["skipped"]] if sc.get("skipped") else []) + scenes.segment_warnings(segs, sc["spans"])

    # ---- looking at the video
    def frame(self, t: float, width: int = 960) -> str:
        """JPEG still of the VOD at time t (seconds)."""
        d = os.path.join(self.work, "frames")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"frame_{t:.2f}_{width}.jpg")
        if not os.path.exists(path):
            ffmpeg("-ss", f"{t:.3f}", "-i", self.src, "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "4", path)
        return path

    def contact_sheet(self, t0: float, t1: float, n: int = 6, cols: int = 3, width: int = 480) -> str:
        """n evenly spaced stills between t0 and t1 tiled into one JPEG (a cheap preview of a range)."""
        if t1 <= t0:
            raise ValueError("t1 must be after t0")
        n = max(2, min(n, 12))
        times = [t0 + (t1 - t0) * (i + 0.5) / n for i in range(n)]
        stills = [self.frame(t, width) for t in times]
        d = os.path.join(self.work, "frames")
        path = os.path.join(d, f"sheet_{t0:.1f}_{t1:.1f}_{n}.jpg")
        if not os.path.exists(path):
            rows = (n + cols - 1) // cols
            args = []
            for st in stills:
                args += ["-i", st]
            fc = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0,tile={cols}x{rows}:padding=4"
            ffmpeg(*args, "-filter_complex", fc, "-frames:v", "1", "-q:v", "4", path)
        return path

    # ---- long operations (called inside jobs)
    def transcribe(self, model: str = "small", language: str | None = None, force: bool = False) -> dict:
        """Transcribe in the creator's language (auto-detected without one) and apply the creator's
        usual corrections (corrections_map)."""
        from . import creator
        from .corrections import fix
        from .transcribe import transcribe
        prof = creator.load()
        out = transcribe(self.src, self.work, self.layout.audio_mic_track, model, language or prof.get("language"),
                         force=force)
        if prof.get("corrections_map"):
            fix(self.work, {"map": prof["corrections_map"]})
        return {"words": out, "n_words": len(read_json(out))}

    # ---- summary (horizontal supercut)
    @property
    def spec_path(self) -> str:
        return os.path.join(self.work, "summary_spec.json")

    @property
    def plan_path(self) -> str:
        return os.path.join(self.work, "summary_plan.json")

    @property
    def assets(self) -> str:
        a = self.meta().get("assets")
        return absolute(a, self.work) if a else os.path.join(self.out, "assets")

    def set_assets(self, path: str) -> None:
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(path):
            raise FileNotFoundError(f"assets folder not found: {path}")
        self.update_meta(assets=relative(path, self.work))

    def stream_date(self) -> str:
        m = re.match(r"(\d{4}-\d{2}-\d{2})", os.path.basename(self.out)) or \
            re.match(r"(\d{4}-\d{2}-\d{2})", os.path.basename(self.src))
        return m.group(1) if m else time.strftime("%Y-%m-%d")

    @property
    def summary_out(self) -> str:
        from . import creator
        return os.path.join(self.out, creator.summary_file(creator.load(), self.stream_date()))

    def plan_summary(self, spec: dict) -> dict:
        """Save the spec and build the plan (EDL). Returns chapters, total and warnings."""
        import contextlib
        import io
        from .summary.plan import build_file
        write_json(self.spec_path, spec)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            plan = build_file(self.spec_path, self.words_path, self.plan_path, self.layout.font, self.assets,
                              src=self.src, mix_track=self.layout.audio_mix_track, layout=self.layout,
                              work=self.work)
        chapters = [{"id": c["id"], "title": c["title"], "dur": c["dur"],
                     "cuts": sum(len(i["segs"]) for i in c["items"]),
                     "transitions": sum(1 for i in c["items"] if i["trans"])} for c in plan["chapters"]]
        return {"plan": self.plan_path, "chapters": chapters, "total_s": round(sum(c["dur"] for c in chapters), 2),
                "warnings": [ln.replace("warning: ", "") for ln in err.getvalue().splitlines() if ln.strip()]}

    def render_summary(self, chapters: list | None = None) -> dict:
        from .summary.render import music_silences, render
        from .verify import record as record_verify, verify
        if not os.path.exists(self.plan_path):
            raise FileNotFoundError("no summary plan: call plan_summary first")
        work = os.path.join(self.work, "summary")
        render(self.plan_path, self.src, work, self.summary_out, self.layout, self.assets, chapters, check=False)
        plan = read_json(self.plan_path)
        if chapters:
            targets = [(os.path.join(work, f"chapter_{c}.mp4"), music_silences(plan, c)) for c in chapters]
        else:
            targets = [(self.summary_out, music_silences(plan))]
        reps = []
        for path, allow in targets:
            rep = verify(path, allow_silence=allow)
            record_verify(self.work, rep)
            reps.append({"file": path, "ok": rep.ok, "video_s": round(rep.video, 2), "audio_s": round(rep.audio, 2),
                         "problems": rep.problems})
        return {"files": reps, "ok": all(r["ok"] for r in reps)}

    def export_project(self, fmt: str = "fcpxml") -> dict:
        """Editable project of the summary: Final Cut Pro (fcpxml) or Premiere Pro / DaVinci Resolve (xmeml)."""
        import contextlib
        import io
        if not os.path.exists(self.plan_path) or not os.path.exists(self.spec_path):
            raise FileNotFoundError("no summary plan: call plan_summary first")
        from . import creator
        name = creator.editable_name(creator.load(), self.stream_date())
        if fmt == "fcpxml":
            from .summary.fcpxml import export
            out = os.path.join(self.out, "Final Cut", f"{name}.fcpxml")
        elif fmt == "xmeml":
            from .summary.xmeml import export
            out = os.path.join(self.out, "Premiere-Resolve", f"{name}.xml")
        else:
            raise ValueError('format must be "fcpxml" (Final Cut Pro) or "xmeml" (Premiere Pro / DaVinci Resolve)')
        os.makedirs(os.path.dirname(out), exist_ok=True)
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            export(self.plan_path, self.spec_path, self.words_path, self.src, self.assets, out,
                   self.layout.audio_mix_track, name)
        return {"file": out, "summary": log.getvalue().strip()}

    def render(self, clip_id: str) -> dict:
        from .vertical import (chronology_problems, is_compilation, music_silences, output_names, render_clip,
                               write_description)
        from .verify import record as record_verify, verify
        cfg = self.clips()
        names = dict(zip([c["id"] for c in cfg["clips"]], output_names(cfg["clips"])))
        clip = find_clip(cfg, clip_id)
        warnings = chronology_problems(clip["segs"]) if is_compilation(clip) else []
        faces = {}
        fp = os.path.join(self.work, "faces.json")
        if os.path.exists(fp):
            faces = {float(k): v for k, v in read_json(fp).items()}
        path = render_clip(self.src, clip, self.words(), self.mic_wav, os.path.join(self.out, names[clip_id]),
                           self.layout, faces, self.work)
        rep = verify(path, allow_silence=music_silences(clip, self.words(), self.mic_wav, self.src,
                                                        self.layout.audio_mix_track))
        record_verify(self.work, rep)
        desc = write_description(clip, path)
        return {"file": path, "description_file": desc, "ok": rep.ok, "video_s": round(rep.video, 2), "audio_s": round(rep.audio, 2),
                "problems": rep.problems, "warnings": warnings}
