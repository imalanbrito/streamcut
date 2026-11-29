"""Timeline helpers shared by clips and summaries: dead-air trimming and time mapping."""
from __future__ import annotations

import re


def tighten(segs, words, keep=(), sub_from=0.0, pad_in=0.12, pad_out=0.22, max_gap=0.9):
    """Cut dead air.

    Each [a, b] segment is trimmed to the speech it contains and split wherever the speaker
    pauses longer than `max_gap` seconds. Segments whose index is in `keep` (gameplay moments
    where nobody talks but something happens) are left untouched.
    """
    out = []
    for k, (a, b) in enumerate(segs):
        ws = [w for w in words if a - 0.05 <= w["s"] < b and w["e"] <= b + 0.3 and w["s"] >= sub_from - 0.05]
        if k in keep or not ws:
            out.append([a, b])
            continue
        groups, cur = [], [ws[0]]
        for w in ws[1:]:
            if w["s"] - cur[-1]["e"] > max_gap:
                groups.append(cur)
                cur = []
            cur.append(w)
        groups.append(cur)
        for g in groups:
            s0, e0 = max(a, g[0]["s"] - pad_in), min(b, g[-1]["e"] + pad_out)
            if e0 - s0 > 0.25:
                out.append([round(s0, 3), round(e0, 3)])
    # Merge pieces that end up touching. Only merge forward in time: segments may be
    # non-chronological (compilations, clips that jump back), and `a < prev_end` must not merge.
    merged = []
    for a, b in out:
        if merged and 0 <= a - merged[-1][1] < 0.15:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def map_time(t, segs, offsets=None):
    """Source (VOD) time -> output time, or None if t falls outside every segment."""
    off = 0.0
    for i, (a, b) in enumerate(segs):
        o = offsets[i] if offsets else off
        if a - 1e-6 <= t <= b + 1e-6:
            return o + (t - a)
        off += b - a
    return None


def chunk(words, max_words=3, max_chars=16, max_gap=0.6):
    """Group words into short caption lines."""
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or len(" ".join(x["w"] for x in cur + [w])) > max_chars
                    or w["s"] - cur[-1]["e"] > max_gap or re.search(r"[.!?]$", cur[-1]["w"])):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def ass_time(t: float) -> str:
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


FPS = 60


def n_frames(d: float, fps: int = FPS) -> int:
    """Whole frames in `d` seconds (nearest)."""
    return int(round(d * fps))


def quantize(segs, fps: int = FPS) -> list:
    """Make every segment last a whole number of frames: b = a + round((b - a) * fps) / fps.
    Video is cut in frames and audio in samples; a segment that is not a whole number of frames
    leaves video and audio up to half a frame apart, and that adds up over many cuts. Segments
    shorter than one frame are dropped."""
    out = []
    for a, b in segs:
        n = n_frames(b - a, fps)
        if n >= 1:
            out.append([round(a, 6), round(a + n / fps, 6)])
    return out


def split_frames(a: float, b: float, parts: int, fps: int = FPS) -> list:
    """Split [a, b] (a whole number of frames) into `parts` pieces of whole frames."""
    n = n_frames(b - a, fps)
    parts = max(1, min(parts, n))
    cuts = [round(n * k / parts) for k in range(parts + 1)]
    return [[round(a + cuts[k] / fps, 6), round(a + cuts[k + 1] / fps, 6)] for k in range(parts)]
