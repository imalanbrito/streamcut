"""Assisted OBS profile: find where the facecam is and which audio track is which, from a recording.

* Facecam: OBS overlays don't move, the game does. Over ~30 frames spread through the VOD, edges
  that are present in almost every frame are the overlay borders; the facecam is the rectangle whose
  perimeter is best covered by those persistent edges (the frame border counts as an edge, for a
  facecam glued to a corner). Several candidates are returned, best first.
* Audio: OBS usually records the mix plus separate tracks. The mix is the track equal to the sum of
  two others; of those two, the microphone is the one that drops to near silence when nobody talks,
  the other is the game. Empty tracks are ignored.
* A preview image (detected box on the stream + the vertical S / Z / G views it produces) lets a
  human or an agent confirm before saving the profile.
"""
from __future__ import annotations

import itertools
import json
import os
import subprocess

import numpy as np

from .config import CANVAS_H, CANVAS_W, PROFILES_DIR, Layout
from .media import ffmpeg

SW, SH = 640, 360                 # analysis size
EDGE = 14                         # grey-level step that counts as an edge


# ------------------------------------------------------------------------------- facecam (pure)

def persistence(frames: np.ndarray, slack: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """(vertical-edge, horizontal-edge) maps: share of frames with an edge at each pixel (with `slack`,
    the max of each pixel and its two neighbours), frame border = 1. `frames`: (n, H, W[, 3])."""
    g = frames.astype(np.float32)
    if g.ndim == 4:
        g = g.mean(3)
    _, h, w = g.shape
    px, py = np.zeros((h, w)), np.zeros((h, w))
    px[:, 1:] = (np.abs(np.diff(g, axis=2)) > EDGE).mean(0)
    py[1:, :] = (np.abs(np.diff(g, axis=1)) > EDGE).mean(0)
    px[:, 0] = px[:, -1] = 1
    py[0, :] = py[-1, :] = 1
    if not slack:
        return px, py
    px = np.maximum(px, np.maximum(np.roll(px, 1, 1), np.roll(px, -1, 1)))
    py = np.maximum(py, np.maximum(np.roll(py, 1, 0), np.roll(py, -1, 0)))
    return px, py


def _longest_runs(mask: np.ndarray) -> np.ndarray:
    """Length of the longest run of True in each row of a boolean matrix."""
    best = np.zeros(mask.shape[0], int)
    cur = np.zeros(mask.shape[0], int)
    for j in range(mask.shape[1]):
        cur = np.where(mask[:, j], cur + 1, 0)
        best = np.maximum(best, cur)
    return best


def _line_candidates(m: np.ndarray, minlen: int, keep: int = 40) -> list[int]:
    """Rows of `m` with a run of > 0.5 values at least `minlen` long; neighbours closer than 3 rows
    merged; at most `keep` (the longest runs), so a very textured picture can't blow up the search."""
    runs = _longest_runs(m > 0.5)
    rows = [i for i in np.argsort(-runs, kind="stable") if runs[i] >= minlen]
    out: list[int] = []
    for i in rows:
        if all(abs(i - j) > 2 for j in out):
            out.append(int(i))
        if len(out) >= keep:
            break
    return sorted(out)


def find_boxes(frames: np.ndarray, top: int = 3, min_side: float = 0.08, max_area: float = 0.3,
               aspect=(0.9, 2.4)) -> list[dict]:
    """Best facecam rectangles in frame pixels: [{"box": (x0, y0, x1, y1), "score": 0-1, "sides": [...]}]."""
    px, py = persistence(frames)
    h, w = px.shape
    cx = np.cumsum(np.vstack([np.zeros((1, w)), px]), 0)
    cy = np.cumsum(np.hstack([np.zeros((h, 1)), py]), 1)
    ys = _line_candidates(py, int(w * 0.03))
    xs = _line_candidates(px.T, int(h * 0.055))
    res = []
    for y0, y1 in itertools.combinations(ys, 2):
        if y1 - y0 < h * min_side:
            continue
        for x0, x1 in itertools.combinations(xs, 2):
            bw, bh = x1 - x0, y1 - y0
            if bw < w * min_side or not aspect[0] <= bw / bh <= aspect[1] or bw * bh > max_area * w * h:
                continue
            if (x0 == 0) + (x1 == w - 1) + (y0 == 0) + (y1 == h - 1) > 2:
                continue                                   # mostly the frame itself
            sides = [(cy[y0, x1] - cy[y0, x0]) / bw, (cy[y1, x1] - cy[y1, x0]) / bw,
                     (cx[y1, x0] - cx[y0, x0]) / bh, (cx[y1, x1] - cx[y0, x1]) / bh]
            res.append({"box": (x0, y0, x1, y1), "score": round(float(0.5 * min(sides) + 0.5 * np.mean(sides)), 3),
                        "sides": [round(float(s), 2) for s in sides]})
    res.sort(key=lambda r: -r["score"])
    out = []
    for r in res:                                          # drop near-duplicates of a better box
        if all(max(abs(a - b) for a, b in zip(r["box"], o["box"])) > 6 for o in out):
            out.append(r)
        if len(out) >= top:
            break
    return out


def border_insets(frames: np.ndarray, box, look: int = 5, cap: int = 4, high: float = 0.35) -> tuple:
    """How many pixels each side (left, top, right, bottom) of `box` must move inwards to leave the
    overlay's frame. A frame shows up as persistent edges in the first pixels inside the box (its
    outer and inner lines); the inset ends after the last of them within `look` pixels (max `cap`).
    Sides on the edge of the picture have no frame (0)."""
    px, py = persistence(frames, slack=False)
    h, w = px.shape
    x0, y0, x1, y1 = box
    ya, yb = y0 + (y1 - y0) // 4, y1 - (y1 - y0) // 4          # middle half of each side: avoid corners
    xa, xb = x0 + (x1 - x0) // 4, x1 - (x1 - x0) // 4

    def inset(values, at_edge):
        if at_edge:
            return 0
        last, started = -1, False
        for k, v in enumerate(values[:look]):
            if v >= high:
                last, started = k, True
            elif started:
                break
        return min(last + 1, cap)
    return (inset([px[ya:yb, x0 + k].mean() for k in range(look)], x0 == 0),
            inset([py[y0 + k, xa:xb].mean() for k in range(look)], y0 == 0),
            inset([px[ya:yb, x1 - k].mean() for k in range(look)], x1 >= w - 1),
            inset([py[y1 - k, xa:xb].mean() for k in range(look)], y1 >= h - 1))


def to_canvas(box, size=(SW, SH), inset=(0, 0, 0, 0)) -> tuple:
    """(x0, y0, x1, y1) in analysis pixels -> (w, h, x, y) on the 2560x1440 canvas, each side moved
    inwards by `inset` = (left, top, right, bottom) analysis pixels (see border_insets)."""
    x0, y0, x1, y1 = box
    w, h = size
    x0, y0, x1, y1 = x0 + inset[0], y0 + inset[1], x1 - inset[2], y1 - inset[3]
    sx, sy = CANVAS_W / w, CANVAS_H / h
    X0, Y0 = int(round(x0 * sx)), int(round(y0 * sy))
    X1 = CANVAS_W if x1 >= w - 1 else int(round(x1 * sx))
    Y1 = CANVAS_H if y1 >= h - 1 else int(round(y1 * sy))
    return ((X1 - X0) // 2 * 2, (Y1 - Y0) // 2 * 2, X0, Y0)


# ------------------------------------------------------------------------------- does a profile fit a VOD?

FIT_MIN_SIDE = 0.45               # every side of the facecam box must lie on persistent overlay edges this much


def box_sides(px: np.ndarray, py: np.ndarray, cam: tuple, tol: int = 5) -> list:
    """How much of each side (top, bottom, left, right) of the canvas box `cam` (w, h, x, y) lies on the
    persistent edges of a recording (persistence(), analysis size), allowing `tol` analysis pixels of offset:
    a profile's box sits up to a few pixels inside the overlay's frame (border_insets)."""
    h_, w_ = px.shape
    w, h, x, y = cam
    sx, sy = w_ / CANVAS_W, h_ / CANVAS_H
    x0, y0 = round(x * sx), round(y * sy)
    x1, y1 = min(w_ - 1, round((x + w) * sx)), min(h_ - 1, round((y + h) * sy))
    if x1 <= x0 or y1 <= y0:
        return [0.0] * 4

    def row(r):
        return max(float(py[min(max(r + k, 0), h_ - 1), x0:x1].mean()) for k in range(-tol, tol + 1))

    def col(c):
        return max(float(px[y0:y1, min(max(c + k, 0), w_ - 1)].mean()) for k in range(-tol, tol + 1))
    return [round(row(y0), 2), round(row(y1), 2), round(col(x0), 2), round(col(x1), 2)]


def fits(sides: list) -> bool:
    return min(sides) >= FIT_MIN_SIDE


def check_fit(src: str, layout: Layout, n: int = 12, profiles_dir: str = PROFILES_DIR) -> dict:
    """Does the OBS profile's facecam box match this recording? An OBS overlay's borders show up in almost
    every frame while the game and the camera image change, so a right box lies on persistent edges on all
    four sides, and a box from another scene does not (even when it still frames a face: the Game Awards
    stream opened with the usual profile had the face inside a box cut out of a bigger camera). Returns
    {"ok", "sides", "matches": [saved profiles that fit, best first]}."""
    px, py = persistence(sample_frames(src, n))
    sides = box_sides(px, py, layout.cam)
    matches = []
    if os.path.isdir(profiles_dir):
        for f in sorted(os.listdir(profiles_dir)):
            if f.endswith(".json"):
                try:
                    s = box_sides(px, py, Layout.load(os.path.join(profiles_dir, f)).cam)
                except (ValueError, TypeError, OSError):
                    continue
                if fits(s):
                    matches.append((min(s) + float(np.mean(s)), f[:-5]))
    return {"ok": fits(sides), "sides": sides, "matches": [m for _s, m in sorted(matches, reverse=True)]}


def fit_warning(name: str, check: dict) -> str | None:
    """Text for the agent when the profile does not fit, with what to do; None when it fits."""
    if check.get("ok", True):
        return None
    worst = ["top", "bottom", "left", "right"][int(np.argmin(check["sides"]))]
    others = [m for m in check.get("matches", []) if m != name]
    fix = (f"a saved profile that fits: set_layout('{others[0]}')" if others else
           "run detect_layout(src, name) for this scene, check the preview, then set_layout(name)")
    return (f"the OBS profile {name!r} does not fit this VOD: its facecam box does not follow the scene's "
            f"overlay edges (its {worst} side matches {min(check['sides']):.0%}). Renders would crop the wrong "
            f"part. Look with get_frame, then {fix}.")


# ------------------------------------------------------------------------------- audio (pure)

def _db(x: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9))


def classify_tracks(signals: dict, rate: int = 8000) -> dict:
    """{track: mono samples} (same moments of every track) -> {"mix", "game", "mic", "empty", "notes"}."""
    active = {k: x for k, x in signals.items() if len(x) and _db(x) > -70}
    empty = sorted(k for k in signals if k not in active)
    out = {"mix": None, "game": None, "mic": None, "empty": empty, "notes": []}
    if not active:
        out["notes"].append("no audio")
        return out

    def floor(x):                                      # level of the quietest 10 % of 0.1 s windows
        win = max(int(0.1 * rate), 1)
        v = x[: len(x) // win * win].reshape(-1, win)
        return float(np.percentile(20 * np.log10(np.sqrt((v ** 2).mean(1)) + 1e-9), 10))

    best = None
    for a in active:
        for b, c in itertools.combinations([k for k in active if k != a], 2):
            r = _db(active[a] - active[b] - active[c]) - _db(active[a])
            if best is None or r < best[0]:
                best = (r, a, b, c)
    if best and best[0] < -20:
        _, mix, b, c = best
        mic, game = sorted((b, c), key=lambda k: floor(active[k]))
        out.update(mix=mix, mic=mic, game=game)
        out["notes"].append(f"track {mix} = track {game} + track {mic} (residual {best[0]:.0f} dB)")
    else:
        keys = sorted(active)
        out["mix"] = keys[0]
        rest = [k for k in keys if k != keys[0]]
        if rest:
            out["mic"] = min(rest, key=lambda k: floor(active[k]))
            out["notes"].append("no track is the sum of two others: mic guessed as the quietest-floor track")
        else:
            out["mic"] = keys[0]
            out["notes"].append("only one audio track: subtitles come from the mix and music can't be removed")
    return out


# ------------------------------------------------------------------------------- media

def _duration(src: str) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", src]).decode())


def sample_frames(src: str, n: int = 30) -> np.ndarray:
    d = _duration(src)
    frames = []
    for i in range(n):
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{d * (i + 0.5) / n:.2f}", "-i", src,
                              "-frames:v", "1", "-vf", f"scale={SW}:{SH}", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
                             capture_output=True).stdout
        if len(raw) == SW * SH:
            frames.append(np.frombuffer(raw, np.uint8).reshape(SH, SW))
    if len(frames) < 5:
        raise RuntimeError(f"could not read frames from {src}")
    return np.stack(frames)


def sample_tracks(src: str, n: int = 8, seconds: float = 8.0, rate: int = 8000) -> dict:
    d = _duration(src)
    count = len(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                                         "stream=index", "-of", "csv=p=0", src]).decode().split())
    sig = {k: [] for k in range(count)}
    for i in range(n):
        t = d * (i + 0.5) / n
        for k in range(count):
            raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{t:.1f}", "-t", str(seconds), "-i", src,
                                  "-map", f"0:a:{k}", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                                 capture_output=True).stdout
            sig[k].append(np.frombuffer(raw, np.int16).astype(np.float32)[: int(seconds * rate)] / 32768)
    m = min(sum(len(x) for x in v) for v in sig.values()) if sig else 0
    return {k: np.concatenate(v)[:m] for k, v in sig.items()}


def preview(src: str, layout: Layout, out: str, t: float | None = None) -> str:
    """One JPEG: the stream frame with the facecam box (yellow) and the game crops (violet), next to
    the vertical split (S), punch-in (Z) and full-game (G) views this layout produces."""
    t = _duration(src) * 0.37 if t is None else t
    cw, ch, cx, cy = layout.cam
    gw, gh, gx, gy = layout.game_full
    sw, sh, sx, sy = layout.game_split
    zw, zh = int(cw * 0.74) // 2 * 2, int(ch * 0.74) // 2 * 2
    zx, zy = cx + (cw - zw) // 2, cy + int((ch - zh) * layout.zoom_y)
    cam_h, game_h = 834, 1920 - 834
    fc = (f"[0:v]scale={CANVAS_W}:{CANVAS_H},split=5[a][b][c][d][e];"
          f"[a]drawbox=x={sx}:y={sy}:w={sw}:h={sh}:color=0x7b5cff@0.9:t=6,"
          f"drawbox=x={gx}:y={gy}:w={gw}:h={gh}:color=0x7b5cff@0.9:t=6,"
          f"drawbox=x={cx}:y={cy}:w={cw}:h={ch}:color=yellow:t=10,scale=1600:900[ann];"
          f"[b]crop={cw}:{ch}:{cx}:{cy},scale=1080:{cam_h}[cam];[c]crop={sw}:{sh}:{sx}:{sy},scale=1080:{game_h}[gs];"
          f"[cam][gs]vstack[S];[d]crop={zw}:{zh}:{zx}:{zy},scale=1080:{cam_h}[zc];[S]split[S1][S2];"
          f"[S2][zc]overlay=0:0[Z];[e]crop={gw}:{gh}:{gx}:{gy},scale=1080:1920[G];"
          f"[S1]scale=506:900[s];[Z]scale=506:900[z];[G]scale=506:900[g];"
          f"[ann][s][z][g]hstack=inputs=4,pad=iw+60:ih+20:10:10:color=0x18161f")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    ffmpeg("-ss", f"{t:.2f}", "-i", src, "-frames:v", "1", "-filter_complex", fc, "-q:v", "4", out)
    return out


# ------------------------------------------------------------------------------- the whole thing

def profile_path(name: str) -> str:
    return name if name.endswith(".json") else os.path.join(PROFILES_DIR, f"{name}.json")


def detect(src: str, name: str, candidate: int = 1, cam: tuple | None = None, base: Layout | None = None,
           frames: int = 30, viewer_count: tuple | None = None) -> dict:
    """Detect facecam + audio tracks, write the profile JSON and a preview JPEG next to it.
    `candidate` picks another detected box (1 = best); `cam` = (w, h, x, y) on the 2560x1440 canvas
    overrides the detection. Returns {"profile", "preview", "cam", "candidates", "tracks"}."""
    base = base or Layout()
    fr = sample_frames(src, frames)
    boxes = find_boxes(fr)
    cands = [{"n": i + 1, "cam": to_canvas(b["box"], inset=border_insets(fr, b["box"])), "score": b["score"]}
             for i, b in enumerate(boxes)]
    if cam is None:
        if not cands:
            raise RuntimeError("no facecam found: pass cam=(w, h, x, y) on the 2560x1440 canvas")
        cam = tuple(cands[min(max(candidate, 1), len(cands)) - 1]["cam"])
    tracks = classify_tracks(sample_tracks(src))
    layout = Layout(**{**base.dump(), "cam": tuple(int(v) for v in cam),
                       "audio_mix_track": tracks["mix"] if tracks["mix"] is not None else base.audio_mix_track,
                       "audio_mic_track": tracks["mic"] if tracks["mic"] is not None else base.audio_mic_track,
                       "audio_game_track": tracks["game"] if tracks["game"] is not None else base.audio_game_track,
                       "viewer_count": tuple(int(v) for v in viewer_count) if viewer_count else base.viewer_count})
    path = profile_path(name)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = {**layout.dump(), "_comment": f"Detected from {os.path.basename(src)}. Boxes are (w, h, x, y) on the "
                                         f"2560x1440 canvas. Audio: {'; '.join(tracks['notes'])}"}
    json.dump({k: list(v) if isinstance(v, tuple) else v for k, v in data.items()}, open(path, "w"),
              ensure_ascii=False, indent=1)
    prev = preview(src, layout, os.path.splitext(path)[0] + ".jpg")
    return {"profile": path, "preview": prev, "cam": list(layout.cam), "candidates": cands, "tracks": tracks}
