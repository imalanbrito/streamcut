"""Scene changes inside a stream: is the facecam where the OBS profile says it is?

A stream can switch scenes (a camera-only scene at the end, a "be right back" screen) or lose the camera
(it freezes or turns off and the box shows what is behind it). The vertical style v04 and the summary style
v05 crop the facecam box of the OBS profile, so there they would show a curtain, an empty box or black.

Every segment is sampled at 2 frames per second and each sample labelled:
  "normal"    a face inside the profile's facecam box, or the box still looks like the camera (the room
              behind the streamer barely changes; compared with thumbnails of the box taken where a face
              was found, across the VOD and in the segment): a streamer looking down is still there;
  "cam_only"  none of that, but a big face elsewhere in the frame: a camera-only scene;
  "no_cam"    none of that and no big face: the camera is off or the box is empty.
Faces alone are not enough: on a reaction stream the show is full of big faces, and streamers look down.
Short runs are absorbed by their neighbours. Results are cached in <work>/scenes.json. v04 shows camera-only stretches with the framing "C" (the
camera, following the face, full screen) and no-camera stretches without the card; v05 shows them full
screen / without the card. The agent gets a warning per segment before rendering.
"""
from __future__ import annotations

import base64
import os

import numpy as np

from .config import CANVAS_W, Layout
from .files import lock, read_json, write_json

SAMPLE_FPS = 2.0
CAM_LIKE = 0.5            # correlation with a reference thumbnail of the box above which the camera is there
THUMB = (48, 36)          # box thumbnails (grey) compared with each other
N_REFERENCE = 24          # frames spread over the VOD for the reference thumbnails
BIG_FACE = 0.1            # cam_only: the face is at least this fraction of the frame height
MIN_RUN = {"normal": 0.0, "cam_only": 4.0, "no_cam": 4.0}    # seconds a label must last to count: a streamer
                          # leaning into the camera over a game close-up looks camera-only for a moment
FRAME_W, FRAME_H = 1920, 1080
LABELS = ("normal", "cam_only", "no_cam")


# ------------------------------------------------------------------------------- pure helpers

def inside(pt: tuple, box: tuple, margin: float = 0.0) -> bool:
    """Is point (x, y) inside box (w, h, x, y), grown by `margin` px?"""
    w, h, x, y = box
    return x - margin <= pt[0] <= x + w + margin and y - margin <= pt[1] <= y + h + margin


def classify(cam_face, full_face, cam_box: tuple, cam_like: bool = False, frame_h: float = FRAME_H) -> str:
    """Label of one sample. `cam_face`: face found in the facecam box (or None); `full_face`: biggest face in
    the whole frame, (cx, cy, w, h) in frame pixels (or None); `cam_box`: (w, h, x, y) in frame pixels;
    `cam_like`: the box looks like the camera does when a face is found in it."""
    if cam_face or cam_like:
        return "normal"
    if full_face:
        if inside(full_face[:2], cam_box, 0.1 * cam_box[1]):
            return "normal"                    # the box detector missed it; it is there
        if full_face[3] >= BIG_FACE * frame_h:
            return "cam_only"
    return "no_cam"


def smooth(times: list, labels: list, step: float = 1 / SAMPLE_FPS) -> list:
    """Labels with the runs shorter than MIN_RUN[label] replaced by the previous run's label (the next one's
    at the start). A run that is the only one stays: a short segment may be all camera-only."""
    labels = list(labels)
    changed = True
    while changed:
        changed = False
        runs, i = [], 0
        while i < len(labels):
            j = i
            while j + 1 < len(labels) and labels[j + 1] == labels[i]:
                j += 1
            runs.append((i, j))
            i = j + 1
        if len(runs) < 2:
            break
        for k, (i, j) in enumerate(runs):
            if (j - i + 1) * step < MIN_RUN[labels[i]] - 1e-9:
                fill = labels[runs[k - 1][0]] if k else labels[runs[k + 1][0]]
                labels[i:j + 1] = [fill] * (j - i + 1)
                changed = True
                break
    return labels


def to_spans(a: float, b: float, times: list, labels: list) -> list:
    """[[t0, t1, label], ...] covering [a, b] (VOD time): each sample owns the time up to halfway to the next."""
    out = []
    for k, (t, lab) in enumerate(zip(times, labels)):
        t0 = a if k == 0 else (times[k - 1] + t) / 2
        t1 = b if k == len(times) - 1 else (t + times[k + 1]) / 2
        if out and out[-1][2] == lab:
            out[-1][1] = round(t1, 3)
        else:
            out.append([round(t0, 3), round(t1, 3), lab])
    return out


def segment_warnings(segs: list, spans: list, names: list | None = None) -> list:
    """One line per segment with camera-only or no-camera time, e.g.
    'segment 4 (0:59:56-1:00:10): camera-only scene for 6.5 s (shown full screen, not as a card)'.
    `names`: how to call each segment (default "segment N")."""
    from .project import hms
    out = []
    for i, (a, b) in enumerate(segs):
        name = names[i] if names else f"segment {i + 1}"
        for lab, text in (("cam_only", "camera-only scene for {:.1f} s (shown full screen, not as a card)"),
                          ("no_cam", "no face in the facecam box nor anywhere for {:.1f} s (camera off, frozen or "
                                     "empty: shown without the camera)")):
            d = sum(max(0.0, min(b, sp[1]) - max(a, sp[0])) for sp in spans if sp[2] == lab)
            if d >= 0.5:
                out.append(f"{name} ({hms(a)}-{hms(b)}): " + text.format(d))
    return out


def per_frame(n: int, segs: list, spans: list, default: tuple = (FRAME_W, FRAME_H, 0, 0)) -> tuple:
    """(labels, contents) for each of the `n` output frames of the cut `segs` (VOD time): the label of the
    span the frame comes from, and for camera-only frames the camera's lit area there: a camera-only span's
    4th item is [[t, (w, h, x, y)], ...] per sample (each owns the time up to halfway to the next) or one box;
    `default` without either."""
    from .censor import output_ranges
    from .timeline import FPS
    labels, contents = ["normal"] * n, [None] * n
    for sp in spans:
        if sp[2] == "normal":
            continue
        boxes = sp[3] if len(sp) > 3 and sp[3] else None
        if boxes and not isinstance(boxes[0], (list, tuple)):
            boxes = [[sp[0], boxes]]
        pieces = [(sp[0], sp[1], default)]
        if sp[2] == "cam_only" and boxes:
            ts = [t for t, _b in boxes]
            pieces = [(sp[0] if k == 0 else (ts[k - 1] + t) / 2, sp[1] if k == len(ts) - 1 else (t + ts[k + 1]) / 2,
                       tuple(b)) for k, (t, b) in enumerate(boxes)]
        for t0, t1, box in pieces:
            for s, e in output_ranges(segs, [[t0, t1]]):
                for f in range(max(0, int(round(s * FPS))), min(n, int(round(e * FPS)))):
                    labels[f], contents[f] = sp[2], (box if sp[2] == "cam_only" else None)
    return labels, contents


def correlation(a: np.ndarray, b: np.ndarray) -> float:
    """Pearson correlation of two thumbnails (0 if either is flat, e.g. a black box)."""
    a = a.astype(np.float32) - a.mean()
    b = b.astype(np.float32) - b.mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum()) / den if den > 1e-6 else 0.0


def looks_like_cam(thumb: np.ndarray, refs: list) -> bool:
    return any(correlation(thumb, r) >= CAM_LIKE for r in refs)


def content_box(img: np.ndarray, face: tuple, dark: int = 18) -> tuple:
    """(w, h, x, y) of the lit area around `face` (cx, cy, ...) in a BGR frame: the connected region of
    not-black pixels that holds the face. A camera-only scene may show the camera on part of a black frame;
    cropping inside this keeps the black out. The whole frame if it can't tell."""
    import cv2
    H, W = img.shape[:2]
    k = 320 / W
    small = cv2.resize(img, (320, int(round(H * k))), interpolation=cv2.INTER_AREA)
    mask = (small.max(axis=2) > dark).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    fx, fy = int(min(max(face[0] * k, 0), small.shape[1] - 1)), int(min(max(face[1] * k, 0), small.shape[0] - 1))
    c = lab[fy, fx]
    if c == 0:
        return (W, H, 0, 0)
    x, y, w, h = stats[c][:4]
    return (int(w / k), int(h / k), int(x / k), int(y / k))


# ------------------------------------------------------------------------------- sampling

def _cam_box(layout: Layout) -> tuple:
    k = FRAME_W / CANVAS_W
    return tuple(float(v) * k for v in layout.cam)


def _thumb(fr: np.ndarray, cam_box: tuple) -> np.ndarray:
    import cv2
    w, h, x, y = cam_box
    box = fr[int(y):int(y + h), int(x):int(x + w)]
    return cv2.cvtColor(cv2.resize(box, THUMB, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)


class _Detectors:
    def __init__(self, cam_box: tuple):
        from .faces import FaceDetector
        self.cam_box = cam_box
        self.box, self.full = FaceDetector(), FaceDetector()

    def look(self, fr: np.ndarray) -> tuple:
        """(face in the box, biggest face in the frame (frame px) or None, thumbnail of the box)."""
        import cv2
        w, h, x, y = self.cam_box
        box = fr[int(y):int(y + h), int(x):int(x + w)]
        cam = self.box.detect(cv2.resize(box, (int(w) // 2 * 4, int(h) // 2 * 4)))
        half = self.full.detect(cv2.resize(fr, (FRAME_W // 2, FRAME_H // 2), interpolation=cv2.INTER_AREA))
        return bool(cam), (tuple(v * 2 for v in half) if half else None), _thumb(fr, self.cam_box)


def _decode(src: str, a: float, b: float, fps: float):
    """Frames (1920x1080 BGR) every 1/fps s of [a, b]."""
    import subprocess
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, "-map", "0:v:0",
           "-vf", f"fps={fps},scale={FRAME_W}:{FRAME_H}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = FRAME_W * FRAME_H * 3
    try:
        while True:
            raw = p.stdout.read(size)
            if len(raw) < size:
                break
            yield np.frombuffer(raw, np.uint8).reshape(FRAME_H, FRAME_W, 3)
    finally:
        p.stdout.close()
        p.wait()


def reference(src: str, cam_box: tuple, duration: float, n: int = N_REFERENCE) -> list:
    """Thumbnails of the facecam box at up to `n` moments spread over the VOD where a face is in it."""
    det = _Detectors(cam_box)
    out = []
    for t in np.linspace(min(60.0, duration / 4), max(duration - 60.0, duration * 3 / 4), n):
        fr = next(_decode(src, float(t), float(t) + 0.5, 2.0), None)
        if fr is not None:
            cam, _full, th = det.look(fr)
            if cam:
                out.append(th)
    return out


def sample(src: str, a: float, b: float, cam_box: tuple, refs: list, fps: float = SAMPLE_FPS) -> list:
    """[[t, label, content box or None], ...] for frames sampled every 1/fps s in [a, b] of the VOD. `refs`:
    reference thumbnails of the box (reference()); the samples of this segment with a face add theirs."""
    det = _Detectors(cam_box)
    raw = []
    for k, fr in enumerate(_decode(src, a, b, fps)):
        cam, full, th = det.look(fr)
        box = content_box(fr, full) if (full and not cam) else None
        raw.append((round(a + k / fps, 3), cam, full, th, box))
    refs = list(refs) + [r[3] for r in raw if r[1]]
    out = []
    for t, cam, full, th, box in raw:
        lab = classify(cam, full, cam_box, cam or looks_like_cam(th, refs))
        out.append([t, lab, list(box) if lab == "cam_only" and box else None])
    return out


def available() -> bool:
    """Scene analysis needs OpenCV with a face detector (pip install 'streamcut[faces]')."""
    try:
        import cv2
    except ImportError:
        return False
    return hasattr(cv2, "FaceDetectorYN") or hasattr(cv2, "CascadeClassifier")


SKIPPED = ("no face found in the facecam box anywhere in the VOD (wrong OBS profile? a face the detector "
           "doesn't see?): scene check skipped")


def _key(a: float, b: float, fps: float) -> str:
    return f"{a:.3f}-{b:.3f}@{fps:g}"


def _load(path: str | None, cam_box: tuple, src: str) -> dict:
    cache = read_json(path, {}) if path else {}
    key_cam = ",".join(f"{v:.0f}" for v in cam_box)
    if cache.get("cam") != key_cam or cache.get("src") != os.path.basename(src):
        cache = {"cam": key_cam, "src": os.path.basename(src), "segments": {}}
    return cache


def _result(cache: dict, segs: list, fps: float) -> dict:
    """analyze()'s result from a cache that has every segment."""
    if not cache.get("reference"):
        return {"spans": [[a, b, "normal"] for a, b in segs], "skipped": SKIPPED}
    spans = []
    for a, b in segs:
        smp = cache["segments"][_key(a, b, fps)]
        if not smp:
            spans.append([a, b, "normal"])
            continue
        labels = smooth([x[0] for x in smp], [x[1] for x in smp], 1 / fps)
        for sp in to_spans(a, b, [x[0] for x in smp], labels):
            if sp[2] == "cam_only":       # the camera's lit area, per sample: it can change (resized live)
                sp.append([[x[0], x[2]] for x, lab in zip(smp, labels)
                           if lab == "cam_only" and x[2] and sp[0] <= x[0] <= sp[1]])
            spans.append(sp)
    return {"spans": spans}


def analyze(src: str, segs: list, layout: Layout, work: str | None = None, fps: float = SAMPLE_FPS) -> dict:
    """Scene of every segment (VOD time): {"spans": [[t0, t1, label], ...]}, camera-only spans with a 4th item,
    the camera's lit area (w, h, x, y; frame pixels, 1920x1080) or None; plus "skipped" with the reason when
    it can't tell (no face in the facecam box anywhere in the VOD: everything "normal"). Cached in
    <work>/scenes.json per segment, facecam box and sampling rate. Without OpenCV: everything "normal"."""
    if not available() or not src or not os.path.exists(src):
        return {"spans": [[a, b, "normal"] for a, b in segs]}
    cam_box = _cam_box(layout)
    path = os.path.join(work, "scenes.json") if work else None
    cache = _load(path, cam_box, src)
    missing = [(a, b) for a, b in segs if _key(a, b, fps) not in cache["segments"]]
    if missing:
        if "reference" not in cache:
            from .media import duration
            cache["reference"] = [base64.b64encode(r.tobytes()).decode()
                                  for r in reference(src, cam_box, duration(src))]
        refs = [np.frombuffer(base64.b64decode(r), np.uint8).reshape(THUMB[1], THUMB[0]) for r in cache["reference"]]
        if refs:
            for a, b in missing:
                cache["segments"][_key(a, b, fps)] = sample(src, a, b, cam_box, refs, fps)
        if path:
            with lock(path):                     # keep what another thread analysed meanwhile
                other = _load(path, cam_box, src)["segments"]
                cache["segments"] = {**other, **cache["segments"]}
                write_json(path, cache, indent=None)
    return _result(cache, segs, fps)


def cached(segs: list, layout: Layout, work: str | None, src: str, fps: float = SAMPLE_FPS) -> dict | None:
    """analyze() from the cache only (no video decoding), or None if some segment was never analysed."""
    path = os.path.join(work, "scenes.json") if work else None
    if not path or not os.path.exists(path):
        return None
    cache = _load(path, _cam_box(layout), src)
    if "reference" not in cache:
        return None
    if cache["reference"] and any(_key(a, b, fps) not in cache["segments"] for a, b in segs):
        return None
    return _result(cache, segs, fps)
