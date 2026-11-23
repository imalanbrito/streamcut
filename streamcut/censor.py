"""Censorship: blur the game (keep the facecam sharp) during given VOD-time ranges.

Ranges are always in *VOD time* (seconds in the original recording). Rendering cuts the VOD
into pieces, so the blur is applied per piece, only on the part of the piece that intersects a
range. In vertical clips, layout blocks that show the full game (`G`) during a blurred span are
turned into split (`S`) so the face is always visible.
"""
from __future__ import annotations


def intersect(a: float, b: float, ranges) -> list:
    """Parts of [a, b] covered by any of `ranges`, merged and sorted (VOD time)."""
    hits = sorted((max(a, r0), min(b, r1)) for r0, r1 in ranges if r0 < b and r1 > a)
    out: list = []
    for s, e in hits:
        if e - s <= 1e-6:
            continue
        if out and s <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def piece_windows(a: float, b: float, ranges) -> list:
    """Blur windows of the piece [a, b] in *piece-local* time (0 = start of the piece)."""
    return [[round(s - a, 3), round(e - a, 3)] for s, e in intersect(a, b, ranges)]


def output_ranges(segs, ranges) -> list:
    """Blurred spans in *output* time for a clip made of `segs` played back to back."""
    out, off = [], 0.0
    for a, b in segs:
        for s, e in intersect(a, b, ranges):
            out.append([round(off + s - a, 3), round(off + e - a, 3)])
        off += b - a
    return out


def force_split(blocks, blurred) -> list:
    """Layout blocks [t0, t1, lay] (output time): `G` blocks overlapping a blurred span -> `S`."""
    return [[t0, t1, "S" if lay == "G" and any(t0 < q and t1 > p for p, q in blurred) else lay]
            for t0, t1, lay in blocks]


def pad_box(box, pad: int, frame_w: int, frame_h: int) -> tuple:
    """(w, h, x, y) box grown by `pad` px on every side, clamped to the frame, even sizes."""
    w, h, x, y = box
    x0, y0 = max(x - pad, 0), max(y - pad, 0)
    x1, y1 = min(x + w + pad, frame_w), min(y + h + pad, frame_h)
    return ((x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2, x0, y0)


def blur_filter(windows, dur: float, keep_box, strength: str) -> str:
    """ffmpeg filter fragment (single input -> single output) that blurs the frame except
    `keep_box` (w, h, x, y) during `windows` (piece-local time). Empty string if no window."""
    if not windows:
        return ""
    w, h, x, y = keep_box
    sharp = f"[bc][kc]overlay={x}:{y}"
    full = len(windows) == 1 and windows[0][0] <= 0.001 and windows[0][1] >= dur - 0.001
    if full:
        return f"split[bm][bk];[bm]boxblur={strength}[bc];[bk]crop={w}:{h}:{x}:{y}[kc];{sharp}"
    enable = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in windows)
    return (f"setpts=PTS-STARTPTS,split=3[bo][bm][bk];[bm]boxblur={strength}[bc];"
            f"[bk]crop={w}:{h}:{x}:{y}[kc];{sharp}[bb];[bo][bb]overlay=0:0:enable='{enable}'")
