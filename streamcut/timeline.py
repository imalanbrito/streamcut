"""Timeline helpers shared by clips and summaries: dead-air trimming and time mapping."""
from __future__ import annotations

import re


QUIET_GAP = 0.45     # shortest pause between words that is checked against `quiet`
QUIET_LEN = 0.5      # shortest silent stretch that forces a cut (verify flags 0.6 s)
QUIET_KEEP = 0.15    # silence left on each side of a cut made at a silent stretch


def quiet_split(prev: dict, nxt: dict, quiet) -> tuple | None:
    """The silent stretch [q0, q1] (VOD time) that sits in the pause between words `prev` and `nxt`, or
    None. It must touch the pause and last >= QUIET_LEN inside [prev start, next end]: Whisper often puts
    word edges inside the silence, so the stretch may run into the words."""
    if nxt["s"] - prev["e"] < QUIET_GAP:
        return None
    for q0, q1 in quiet:
        if q0 < nxt["s"] and q1 > prev["e"] and min(q1, nxt["e"]) - max(q0, prev["s"]) >= QUIET_LEN:
            return (max(q0, prev["s"]), min(q1, nxt["e"]))
    return None


def tighten(segs, words, keep=(), sub_from=0.0, pad_in=0.12, pad_out=0.22, max_gap=0.9, quiet=()):
    """Cut dead air.

    Each [a, b] segment is trimmed to the speech it contains and split wherever the speaker
    pauses longer than `max_gap` seconds. Segments whose index is in `keep` (gameplay moments
    where nobody talks but something happens) are left untouched.

    `quiet`: [q0, q1] stretches (VOD time) where the published mix is silent (analyze.mix_quiet). A
    shorter pause that falls on one is cut too, leaving QUIET_KEEP s of it on each side (so the pieces end
    up >= 0.2 s apart and are not merged back): the game's sound usually fills those pauses, but when it is
    muted they become silences that `verify` rejects.
    """
    out = []
    for k, (a, b) in enumerate(segs):
        ws = [w for w in words if a - 0.05 <= w["s"] < b and w["e"] <= b + 0.3 and w["s"] >= sub_from - 0.05]
        if k in keep or not ws:
            out.append([a, b])
            continue
        groups, cur, cut = [], [ws[0]], None   # groups: (words, silent stretch before, after)
        for w in ws[1:]:
            q = None if w["s"] - cur[-1]["e"] > max_gap else quiet_split(cur[-1], w, quiet)
            if q or w["s"] - cur[-1]["e"] > max_gap:
                groups.append((cur, cut, q))
                cur, cut = [], q
            cur.append(w)
        groups.append((cur, cut, None))
        for g, q_in, q_out in groups:
            s0, e0 = max(a, g[0]["s"] - pad_in), min(b, g[-1]["e"] + pad_out)
            if q_in:       # into the word if it is silent there, but keep some of it
                s0 = max(s0, min(q_in[1] - QUIET_KEEP, g[0]["e"] - 0.1))
            if q_out:
                e0 = min(e0, max(q_out[0] + QUIET_KEEP, g[-1]["s"] + 0.1))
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
