"""Vertical clip style "v04": a face-tracked card over the game, word-by-word captions, chat cards.

Two framings instead of the classic split/zoom/game:
  S "card": the game fills the 1080x1920 frame (game_full crop), darkened at the top; the facecam sits on
    it as a rounded 1000x640 card at (40, 70) with a shadow.
  Z "face": the face fills 1080x1180 at the top (a window that follows the face) over a 1080x740 band of
    game (game_strip), split by a 4 px white line.
Scene changes (scenes.py): where the stream shows only the camera, the framing is "C" (the camera, full
screen, following the face, cropped inside the lit part of the frame); where there is no camera, "N" (the
game as in S, without the card).
A 0.15 s punch-in (scale 1.06 -> 1.0 over 9 frames) marks every change of framing. Captions show one word
at a time with a pop-in; key words in the accent colour. Optional: chat cards (drawn, not cropped from the
stream), the creator's channel name on a tag next to the facecam (v0.4.1: it pops in on the first cut to the
face for a few seconds and again at the end; `handle_mode` "fixed" keeps the v0.4 pill all through the clip),
black and white stretches, the scene's viewer counter.

The cut is the one `vertical.render_clip` makes (refine_long_words + tighten + quantize, stage-1 pieces with
blur already applied to the game), so frames and audio are exactly those of the classic render. This module
only composes the frames (OpenCV + Pillow, frame by frame) and puts the same audio chain under them.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys

import numpy as np

from .audio import exact_length, find_sfx, loudnorm, sfx_mix
from .censor import output_ranges
from .config import CANVAS_W, Layout
from .files import replacing
from .media import ffmpeg
from .timeline import FPS, n_frames

WO, HO = 1080, 1920                  # output
SRC_W, SRC_H = 1920, 1080            # frames are read at this size
K = SRC_W / CANVAS_W                 # canvas (2560x1440) -> frame coordinates

CARD = (1000, 640, 40, 70, 44)       # w, h, x, y, radius
FACE_H, STRIP_H = 1180, 740
CAPTION_Y = {"S": 600, "Z": 1000, "C": 1250, "N": 1350, "W": 1480}    # caption centre (caption_mode "fixed")
WORD_BELOW = 0.95                    # caption_mode "face": word centre this many face heights below the face centre
CARD_Y = {"S": 700, "Z": 1110, "C": 1350, "N": 700, "W": 360}       # chat card top
COUNTER_Y = {"S": 95, "Z": 30, "N": 30}                    # no counter in C (another scene)
COUNTER_SCALE = 1.6
PILL_Y = 1560                        # handle_mode "fixed" (v0.4): pill top, whole clip
TAG_Y = {"S": CARD[3] + CARD[1], "Z": FACE_H, "C": 1800, "W": 1800}    # handle_mode "tag": tag centre on the card's
                                                              # bottom edge / the split; not shown in N
# framing "vlog" (videos without a facecam: vlogs, podcasts filmed with one camera): every frame is "C" (a 9:16
# crop of the whole frame following the face) except `wide_ranges`, shown "W": the whole 16:9 frame at full width,
# centred, over a blurred copy of itself (landscapes, a stage, a group shot).
FRAMINGS = ("stream", "vlog")
WIDE_H = 608
WIDE_Y = (1920 - WIDE_H) // 2
C_FACE_AT = 0.36                     # framing C: face centre at this fraction of the crop's height
TAG_SIZE, TAG_H, TAG_BORDER, TAG_ALPHA = 32, 62, 4, 0.92
TAG_DELAY, TAG_FIRST_Z, TAG_OUT, TAG_OUTRO, TAG_MIN_CLIP = 0.3, 8.0, 0.25, 2.0, 8.0
POP = [0.55, 0.8, 1.04, 1.12, 1.08, 1.02, 1.0]   # pop-in scale per frame (captions, chat cards)
PUNCH_FRAMES, PUNCH = 9, 0.06
MAX_WORD, LAST_WORD = 0.9, 0.6
CAPTION_SIZE, CARD_SIZE, PILL_SIZE = 104, 50, 44
_PUNCT = ",.;:¡!¿?…\"'«»()"
# game_view "fit" (reactions to trailers, shows...): the whole 16:9 stream frame at full width under the face,
# over a blurred copy of itself, so nothing of what is on screen is cropped away.
FIT_TOP = 1060                       # face area height (Z: face window; S: whole cam box, centred in it)
FIT_GAME_Y = FIT_TOP + 4             # top of the 1080x608 game panel (a 4 px white line above it)
FIT_GAME_H = 608
FIT_CARD_Y = FIT_GAME_Y + FIT_GAME_H + 24   # chat cards under the game panel
GAME_VIEWS = ("crop", "fit")
COVER_PAD = 8                        # px (1920 frame) around a box covered in the fit panel: the overlay's frame


# ------------------------------------------------------------------------------- pure helpers

def piece_bounds(segs) -> list:
    """[(f0, f1), ...] output frame range of each cut."""
    out, f = [], 0
    for a, b in segs:
        n = n_frames(b - a)
        out.append((f, f + n))
        f += n
    return out


def spans_out(segs, ranges) -> list:
    """VOD-time ranges -> output-time spans."""
    return output_ranges(segs, ranges)


def card_spans(segs, cards) -> list:
    """chat_cards [[text, t0, t1], ...] (VOD time) -> [(text, start, end)] in output time; a card whose
    range falls in a removed pause is dropped."""
    out = []
    for text, t0, t1 in cards:
        sp = output_ranges(segs, [[t0, t1]])
        if sp:
            out.append((str(text), sp[0][0], sp[-1][1]))
    return out


def frame_modes(n: int, bounds: list, keep: list, blocks: list | None, cards: list, forced: list | None) -> list:
    """'S' (card) or 'Z' (face) for every output frame.
    `forced` (the clip's `layout`, output time, S/Z; G counts as S) wins. Otherwise `blocks` (auto layout
    from the mic: speech -> Z, quiet -> S), with `keep` pieces (silent gameplay) and chat cards on S."""
    modes = ["Z"] * n
    if forced:
        modes = ["S"] * n
        for t0, t1, lay in forced:
            for f in range(max(0, int(round(t0 * FPS))), min(n, int(round(t1 * FPS)))):
                modes[f] = "Z" if lay == "Z" else "S"
        return modes
    for t0, t1, lay in blocks or []:
        for f in range(max(0, int(round(t0 * FPS))), min(n, int(round(t1 * FPS)))):
            modes[f] = "S" if lay == "G" else "Z"
    for i in keep or []:
        if 0 <= i < len(bounds):
            for f in range(*bounds[i]):
                modes[f] = "S"
    for _text, s, e in cards:
        for f in range(max(0, int(round(s * FPS))), min(n, int(round(e * FPS)))):
            modes[f] = "S"
    return modes


def vlog_modes(n: int, segs: list, wide_ranges: list, content: list | None = None) -> tuple:
    """framing "vlog": (modes, contents) for the n output frames: "C" over the whole frame (or over `content`,
    the clip's `content_box` (w, h, x, y) on the 2560x1440 canvas, e.g. to leave out captions burned into the
    video), "W" inside `wide_ranges` (VOD time)."""
    modes = ["C"] * n
    for s, e in spans_out(segs, wide_ranges):
        for f in range(max(0, int(round(s * FPS))), min(n, int(round(e * FPS)))):
            modes[f] = "W"
    box = tuple(float(v) * K for v in content) if content else (SRC_W, SRC_H, 0, 0)
    return modes, [box] * n


def handle_profile(prof: dict, clip: dict) -> tuple:
    """The creator profile with the clip's channel name, and the tag's icon. A clip's `"handle": "<key>"` picks
    one of the profile's `handles` ({"youtube": {"text": "@me", "color": [r, g, b], "icon": "a.png"|"none"}}):
    its text and colour replace `handle` / `handle_color` for that clip. icon: a PNG file (drawn at the left of
    the tag), "none" (text only) or missing (the speech-bubble glyph)."""
    key = clip.get("handle")
    if not isinstance(key, str):
        return prof, None
    spec = (prof.get("handles") or {}).get(key)
    if not spec:
        raise ValueError(f"handle {key!r} is not in the creator profile's handles")
    out = {**prof, "handle": spec.get("text", "")}
    if spec.get("color"):
        out["handle_color"] = spec["color"]
    if "border" in spec:
        out["handle_border"] = spec["border"]
    icon = spec.get("icon")
    if icon and icon != "none":
        icon = os.path.expanduser(icon)
        if not os.path.exists(icon):
            print(f"warning: handle icon {icon!r} not found; text only", file=sys.stderr)
            icon = "none"
    return out, icon


def apply_scenes(modes: list, labels: list | None) -> list:
    """Frame modes with the scene of each frame (scenes.per_frame): camera-only -> "C", no camera -> "N"."""
    if not labels:
        return modes
    to = {"cam_only": "C", "no_cam": "N"}
    return [to.get(lab, m) for m, lab in zip(modes, labels)]


def c_window(fx: float, fy: float, content: tuple, out_w: int = WO, out_h: int = HO,
             face_at: float = C_FACE_AT) -> tuple:
    """Framing C: (x0, y0, w, h) in frame pixels, the output's aspect, as tall as the lit area `content`
    (w, h, x, y) allows, centred on the face horizontally with the face at `face_at` of the height."""
    cw, ch, cx, cy = content
    h = ch
    w = h * out_w / out_h
    if w > cw:
        w, h = cw, cw * out_h / out_w
    x0 = min(max(fx - w / 2, cx), cx + cw - w)
    y0 = min(max(fy - h * face_at, cy), cy + ch - h)
    return x0, y0, w, h


def punch_scale(modes: list, f: int) -> float:
    """1.06 on the first frame of a new framing, easing to 1.0 over 9 frames; 1.0 otherwise."""
    for d in range(PUNCH_FRAMES):
        j = f - d
        if j <= 0:
            break
        if modes[j] != modes[j - 1]:
            return 1.0 + PUNCH * (1 - d / PUNCH_FRAMES)
    return 1.0


def fit_cam_box(cam_w: float, cam_h: float) -> tuple:
    """game_view "fit", S: the whole cam box at full width, centred in the face area (w, h, x, y)."""
    h = int(min(FIT_TOP, WO * cam_h / cam_w))
    return (WO, h, 0, (FIT_TOP - h) // 2)


def cover_boxes(fr: np.ndarray, boxes: list, pad: int = COVER_PAD) -> np.ndarray:
    """A copy of the frame with each box (w, h, x, y; frame pixels) smeared beyond recognition: the fit panel
    shows the whole stream, where the scene's own small facecam (shown big above it), viewer counter and chat
    (viewers' names) would otherwise be seen."""
    import cv2
    out = fr.copy()
    H, W = out.shape[:2]
    for b in boxes:
        if not b:
            continue
        w, h, x, y = b
        x0, y0 = max(0, int(x) - pad), max(0, int(y) - pad)
        x1, y1 = min(W, int(x + w) + pad), min(H, int(y + h) + pad)
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        reg = out[y0:y1, x0:x1]
        small = cv2.resize(reg, (max(2, (x1 - x0) // 20), max(2, (y1 - y0) // 20)), interpolation=cv2.INTER_AREA)
        smear = cv2.resize(small, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR)
        out[y0:y1, x0:x1] = cv2.GaussianBlur(smear, (0, 0), max(4.0, max(x1 - x0, y1 - y0) / 30))
    return out


def face_on_screen(mode: str, fx: float, fy: float, fh: float, cam_w: float, cam_h: float,
                   fit: bool = False) -> tuple:
    """(x, y, height) of the tracked face in the output frame, and the box it is shown in (w, h, x, y):
    the card (S) or the face area (Z). fx, fy, fh are in cam-box pixels."""
    if fit and mode == "S":
        box = fit_cam_box(cam_w, cam_h)
        x0, y0, w, h = 0.0, 0.0, cam_w, cam_h
    elif fit:
        x0, y0, w, h = face_window(fx, fy, cam_w, cam_h, WO, FIT_TOP)
        box = (WO, FIT_TOP, 0, 0)
    elif mode == "S":
        x0, y0, w, h = card_window(fy, cam_w, cam_h, CARD[0] / CARD[1])
        box = (CARD[0], CARD[1], CARD[2], CARD[3])
    else:
        x0, y0, w, h = face_window(fx, fy, cam_w, cam_h, WO, FACE_H)
        box = (WO, FACE_H, 0, 0)
    bw, bh, bx, by = box
    return (bx + (fx - x0) / w * bw, by + (fy - y0) / h * bh, fh / h * bh), box


def word_on_face(box: tuple, face: tuple, size: tuple, punch: float = 1.0, bottom: int = 8) -> tuple:
    """Top-left of a word image of `size` (w, h) on the chest: under the face (WORD_BELOW face heights below
    its centre), following it, kept inside `box` (w, h, x, y) with `bottom` px free at the bottom. `punch`:
    the frame's punch-in scale around the centre of the output."""
    bw, bh, bx, by = box
    fx, fy, fh = face
    w, h = size
    px = min(max(fx, bx + 20 + w / 2), bx + bw - 20 - w / 2)
    py = min(max(fy + WORD_BELOW * fh, by + h / 2 + 10), by + bh - h / 2 - bottom)
    if punch != 1.0:
        px, py = WO / 2 + (px - WO / 2) * punch, HO / 2 + (py - HO / 2) * punch
        px = min(max(px, w / 2), WO - w / 2)
        py = min(max(py, h / 2), HO - h / 2)
    return int(px - w / 2), int(py - h / 2)


def sfx_events(segs: list, clip: dict, prof: dict, handle: list) -> list:
    """Sound effects of a clip in output time: [(t, name, vol, trim)]. The clip's `sfx`
    ([{"t": VOD time, "name": ..., "vol": 0.4, "trim": None}, ...]; an effect in a removed pause snaps to the
    next kept moment, one outside every segment is dropped) plus the creator's `handle_sfx` each time the
    channel-name tag pops in (not with handle_mode "fixed")."""
    out = []
    for e in clip.get("sfx") or []:
        t, off = float(e["t"]), 0.0
        for a, b in segs:
            if a <= t < b:
                out.append((off + t - a, e["name"], float(e.get("vol", 0.4)), e.get("trim")))
                break
            if t < a and t > a - 0.75:            # just before a kept segment: snap to its start
                out.append((off, e["name"], float(e.get("vol", 0.4)), e.get("trim")))
                break
            off += n_frames(b - a) / FPS
    name = prof.get("handle_sfx")
    if name and (prof.get("handle_mode") or "tag") == "tag":
        for t0, _t1 in handle:
            out.append((t0, name, float(prof.get("handle_sfx_vol", 0.5)), None))
    return sorted(out)


def captions(words: list) -> list:
    """One word at a time: [(start, end, text)] in output time, from the word's start to the next one's
    (at most 0.9 s), punctuation stripped, empty words dropped."""
    ws = sorted((w for w in words if w.get("s") is not None), key=lambda w: w["s"])
    out = []
    for k, w in enumerate(ws):
        nxt = ws[k + 1]["s"] if k + 1 < len(ws) else w["s"] + LAST_WORD
        text = w["w"].strip().strip(_PUNCT).strip()
        if text:
            out.append((w["s"], min(nxt, w["s"] + MAX_WORD), text))
    return out


def handle_spans(modes: list, n: int, cards: list, prof: dict, clip: dict | None = None) -> list:
    """When the channel-name tag shows: [(start, end)] in output time.
    "tag" (default): it pops in on the first cut to the face (0.3 s in if the clip opens on the face, or on
    the card if there is no face shot in the first 8 s), stays `handle_seconds` and leaves in 0.25 s; with
    `handle_outro` it comes back for the last 2 s (clips of 8 s or more). If a chat card covers the entry,
    the entry moves to when the card leaves. "fixed": the whole clip. "off", no handle, or the clip's
    `"handle": false`: never."""
    mode = prof.get("handle_mode") or "tag"
    if not prof.get("handle") or mode == "off" or (clip or {}).get("handle") is False:
        return []
    dur = n / FPS
    if mode == "fixed":
        return [(0.0, dur)]
    if mode != "tag":
        raise ValueError(f"unknown handle_mode {mode!r} (tag, fixed or off)")
    stay = float(prof.get("handle_seconds", 3.5)) + TAG_OUT
    first_z = next((f for f in range(min(n, len(modes))) if modes[f] == "Z"), None)
    if first_z is None or first_z / FPS > TAG_FIRST_Z or first_z == 0:
        t0 = TAG_DELAY
    else:
        t0 = first_z / FPS
    moved = True
    while moved:                                   # yield to chat cards: start after the one in the way
        moved = False
        for _text, s, e in sorted(cards, key=lambda c: c[1]):
            if s < t0 + stay and e > t0:
                t0, moved = e, True
    spans = [(t0, min(t0 + stay, dur))] if t0 < dur - 0.2 else []
    if prof.get("handle_outro", True) and dur >= TAG_MIN_CLIP:
        a = dur - TAG_OUTRO
        if spans and a <= spans[-1][1]:
            spans[-1] = (spans[-1][0], dur)
        else:
            spans.append((a, dur))
    return spans


def tag_look(t: float, span: tuple, dur: float) -> tuple:
    """(scale, alpha) of the tag at time t inside `span`: pop in, then shrink to 0.9 and fade out over the
    last 0.25 s (not at the very end of the clip)."""
    s0, e0 = span
    s, a = pop_scale(t, s0), 1.0
    if e0 < dur - 1e-6 and e0 - t < TAG_OUT:
        k = max(0.0, (e0 - t) / TAG_OUT)
        s, a = min(s, 0.9 + 0.1 * k), k
    return s, a


def is_key(text: str, keys: set) -> bool:
    return text.lower().strip(_PUNCT) in keys


def pop_scale(t: float, start: float, end: float | None = None, out_s: float = 0.12) -> float:
    f = int((t - start) * FPS)
    s = POP[f] if 0 <= f < len(POP) else 1.0
    if end is not None and end - t < out_s:
        s = min(s, max(0.01, (end - t) / out_s))
    return s


def wrap(text: str, measure, width: float) -> list:
    lines = [""]
    for w in text.split():
        t = (lines[-1] + " " + w).strip()
        if lines[-1] and measure(t) > width:
            lines.append(w)
        else:
            lines[-1] = t
    return lines


def face_window(fx: float, fy: float, cam_w: float, cam_h: float, out_w: int, out_h: int,
                frac_h: float = 0.99, face_at: float = 0.42) -> tuple:
    """(x0, y0, w, h) inside the cam box: as tall as the box allows, the output's aspect, centred on the
    face horizontally with the face at `face_at` of its height."""
    h = cam_h * frac_h
    w = h * out_w / out_h
    if w > cam_w:
        w, h = cam_w, cam_w * out_h / out_w
    x0 = min(max(fx - w / 2, 0), cam_w - w)
    y0 = min(max(fy - h * face_at, 0), cam_h - h)
    return x0, y0, w, h


def card_window(fy: float, cam_w: float, cam_h: float, aspect: float, face_at: float = 0.48) -> tuple:
    """(x0, y0, w, h) of the full-width crop of the cam box shown on the card, following the face vertically."""
    w = cam_w
    h = min(cam_h, w / aspect)
    y0 = min(max(fy - h * face_at, 0), cam_h - h)
    return 0.0, y0, w, h


# ------------------------------------------------------------------------------- graphics

def font_file(family: str, style: str = "Bold") -> str | None:
    """A font file for `family` + `style` (e.g. Poppins-Bold.ttf/otf) from the usual font folders or fc-match."""
    import glob
    import shutil
    names = [f"{family}-{style}", f"{family}{style}", f"{family} {style}"]
    dirs = ["~/Library/Fonts", "/Library/Fonts", "/System/Library/Fonts", "~/.local/share/fonts", "~/.fonts",
            "/usr/share/fonts", "/usr/local/share/fonts", "C:/Windows/Fonts"]
    for d in dirs:
        for n in names:
            for ext in ("ttf", "otf"):
                hits = glob.glob(os.path.join(os.path.expanduser(d), "**", f"{n}.{ext}"), recursive=True)
                if hits:
                    return hits[0]
    if shutil.which("fc-match"):
        p = subprocess.run(["fc-match", "-f", "%{file}", f"{family}:style={style}"], capture_output=True, text=True)
        if p.returncode == 0 and os.path.exists(p.stdout) and family.lower() in os.path.basename(p.stdout).lower():
            return p.stdout
    return None


class Graphics:
    """Pre-drawn overlays (BGRA numpy images), with a cache for caption words."""

    def __init__(self, font: str, accent=(255, 214, 0), handle_color=(145, 70, 255), handle_border=(255, 255, 255)):
        from PIL import ImageFont
        self.ImageFont = ImageFont
        self.path = font_file(font, "Bold")
        if not self.path:
            print(f"warning: no bold file for font {font!r}; using Pillow's default font", file=sys.stderr)
        self.accent = tuple(accent)
        self.handle_color = tuple(handle_color)
        self.handle_border = tuple(handle_border) if handle_border else None      # None: no border
        self.cache: dict = {}

    def font(self, size: int):
        if self.path:
            return self.ImageFont.truetype(self.path, size)
        return self.ImageFont.load_default(size=size)

    @staticmethod
    def _bgra(im):
        import cv2
        return cv2.cvtColor(np.array(im), cv2.COLOR_RGBA2BGRA)

    def word(self, text: str, key: bool):
        if (text, key) in self.cache:
            return self.cache[(text, key)]
        from PIL import Image, ImageDraw, ImageFilter
        f = self.font(CAPTION_SIZE)
        bb = f.getbbox(text, stroke_width=11)
        im = Image.new("RGBA", (bb[2] - bb[0] + 30, bb[3] - bb[1] + 30), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((15 - bb[0], 15 - bb[1]), text, font=f, fill=self.accent if key else (255, 255, 255),
                                stroke_width=11, stroke_fill=(0, 0, 0))
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.putalpha(im.split()[3].filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.6)))
        out = Image.new("RGBA", (im.width, im.height + 8), (0, 0, 0, 0))
        out.alpha_composite(sh, (0, 8))
        out.alpha_composite(im, (0, 0))
        self.cache[(text, key)] = self._bgra(out)
        return self.cache[(text, key)]

    def chat_card(self, text: str, label: str = "CHAT", size: int = CARD_SIZE, width: int = 760):
        from PIL import Image, ImageDraw, ImageFilter
        f, fl = self.font(size), self.font(30)
        lh = round(size * 1.24)                                  # line height
        lines = wrap(text, f.getlength, width)
        w = int(max(f.getlength(ln) for ln in lines) + 80)
        h = int(70 + lh * len(lines) + 30)
        im = Image.new("RGBA", (w + 40, h + 60), (0, 0, 0, 0))
        sh = Image.new("L", im.size, 0)
        ImageDraw.Draw(sh).rounded_rectangle((20, 38, 20 + w, 38 + h), radius=36, fill=140)
        im.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(14)))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((20, 30, 20 + w, 30 + h), radius=36, fill=(255, 255, 255, 255),
                            outline=self.accent + (255,), width=6)
        d.rounded_rectangle((44, 10, 194, 62), radius=26, fill=self.accent + (255,))
        d.text((119, 36), label, font=fl, fill=(20, 20, 20, 255), anchor="mm")
        for k, ln in enumerate(lines):
            d.text((60, 92 + lh * k), ln, font=f, fill=(20, 20, 20, 255), anchor="lm")
        return self._bgra(im)

    def pill(self, text: str, size: int = PILL_SIZE, h: int = 86, border: int = 6, icon: str | None = None):
        """The channel name on a pill with a speech-bubble glyph (v0.4: 44 px text, 86 px high; the tag of
        v0.4.1: 32 px, 62 px high, 4 px border)."""
        from PIL import Image, ImageDraw
        k = h / 86
        f = self.font(size)
        gx = lambda v: int(round(v * k))                                          # glyph scaled with the pill
        c = self.handle_color + (255,)
        logo = None
        if icon and icon != "none":                                               # the creator's own icon file
            logo = Image.open(icon).convert("RGBA")
            lh = gx(44)
            logo = logo.resize((max(1, round(logo.width * lh / logo.height)), lh), Image.LANCZOS)
        lead = gx(30) if icon == "none" else (gx(26) + logo.width + gx(18) if logo else gx(92))
        w = int(f.getlength(text) + lead + gx(58 if icon == "none" else 58))
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if self.handle_border:
            d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=self.handle_border + (255,))
            d.rounded_rectangle((border, border, w - 1 - border, h - 1 - border), radius=h // 2 - border, fill=c)
        else:
            d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=c)
        if icon:
            if logo:
                im.alpha_composite(logo, (gx(26), (h - logo.height) // 2))
            d.text((lead, h / 2), text, font=f, fill=(255, 255, 255, 255), anchor="lm")
            return self._bgra(im)
        d.rounded_rectangle((gx(26), gx(20), gx(72), gx(58)), radius=gx(8), fill=(255, 255, 255, 255))   # bubble
        d.polygon([(gx(34), gx(56)), (gx(34), gx(70)), (gx(48), gx(56))], fill=(255, 255, 255, 255))
        d.rectangle((gx(40), gx(30), gx(45), gx(45)), fill=c)
        d.rectangle((gx(53), gx(30), gx(58), gx(45)), fill=c)
        d.text((gx(92), h / 2), text, font=f, fill=(255, 255, 255, 255), anchor="lm")
        return self._bgra(im)

    def tag(self, text: str, icon: str | None = None):
        return self.pill(text, TAG_SIZE, TAG_H, TAG_BORDER, icon=icon)


def rounded_mask(w: int, h: int, r: int) -> np.ndarray:
    from PIL import Image, ImageDraw
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    return np.array(m)[..., None] / 255.0


def blend(dst: np.ndarray, rgba: np.ndarray, x: int, y: int, alpha: float = 1.0) -> None:
    h, w = rgba.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, dst.shape[1]), min(y + h, dst.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    s = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[..., 3:4] / 255.0 * alpha
    dst[y0:y1, x0:x1] = (dst[y0:y1, x0:x1] * (1 - a) + s[..., :3] * a).astype(np.uint8)


# ------------------------------------------------------------------------------- render

def _boxes(layout: Layout) -> dict:
    sc = lambda b: tuple(float(v) * K for v in b) if b else None
    return {"cam": sc(layout.cam), "game": sc(layout.game_full), "strip": sc(layout.game_strip),
            "viewers": sc(layout.viewer_count)}


def _frames(list_path: str, vf: str, w: int, h: int):
    """Decoded frames (BGR, numpy) of the stage-1 pieces, renumbered at 60 fps."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-f", "concat", "-safe", "0", "-i", list_path, "-map", "0:v:0",
           "-vf", f"setpts=N/({FPS}*TB),{vf}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = w * h * 3
    try:
        while True:
            raw = p.stdout.read(size)
            if len(raw) < size:
                break
            yield np.frombuffer(raw, np.uint8).reshape(h, w, 3)
    finally:
        p.stdout.close()
        p.wait()


def track_face(list_path: str, cam: tuple, n: int, bounds: list, sigma_s: float = 0.23, zoom: float = 2.0) -> tuple:
    """Per-frame face centre (x, y) and height inside the box `cam` (w, h, x, y; frame pixels): YuNet at 10 fps
    on the box scaled by `zoom`, interpolated to 60 fps and smoothed inside each cut. Returns (fx, fy, fh, found)."""
    from .faces import FaceDetector, smooth_track
    x, y, w, h = cam[2], cam[3], cam[0], cam[1]
    W2, H2 = int(w * zoom) // 2 * 2, int(h * zoom) // 2 * 2
    det = FaceDetector()
    ts, xs, ys, hs = [], [], [], []
    vf = f"fps=10,scale={SRC_W}:{SRC_H},crop={int(w)}:{int(h)}:{int(x)}:{int(y)},scale={W2}:{H2}"
    for k, fr in enumerate(_frames(list_path, vf, W2, H2)):
        f = det.detect(np.ascontiguousarray(fr))
        if f:
            ts.append(k / 10)
            xs.append(f[0] * w / W2)
            ys.append(f[1] * h / H2)
            hs.append(f[3] * h / H2)
    fx = smooth_track(ts, xs, n, bounds, sigma_s=sigma_s, default=w / 2)
    fy = smooth_track(ts, ys, n, bounds, sigma_s=sigma_s, default=h * 0.45)
    fh = smooth_track(ts, hs, n, bounds, sigma_s=sigma_s, default=h * 0.45)
    return fx, fy, fh, len(ts)


def render(list_path: str, segs: list, words_out: list, clip: dict, layout: Layout, prof: dict,
           mic_blocks: list | None, out: str, tmp: str, scenes: dict | None = None) -> str:
    """Compose the clip in style v04 from the stage-1 pieces in `list_path` and write `out` (video + audio).
    `scenes`: scenes.analyze() of the clip's segments (camera-only / no-camera stretches)."""
    try:
        import cv2
        import PIL  # noqa: F401
    except ImportError:
        raise RuntimeError("style v04 needs OpenCV and Pillow: pip install 'streamcut[faces]'") from None
    B = _boxes(layout)
    cw, ch, cx, cy = B["cam"]
    n = sum(n_frames(b - a) for a, b in segs)
    dur = n / FPS
    bounds = piece_bounds(segs)
    cards = card_spans(segs, clip.get("chat_cards") or [])
    forced = clip.get("layout")
    if not forced and clip.get("face_ranges") is not None:      # face (Z) inside these VOD ranges, card elsewhere
        forced = [[0, dur, "S"]] + [[s, e, "Z"] for s, e in spans_out(segs, clip["face_ranges"])]
    modes = frame_modes(n, bounds, clip.get("keep", []), mic_blocks, cards, forced)
    contents = [None] * n
    if scenes:
        from .scenes import per_frame
        labels, contents = per_frame(n, segs, scenes["spans"], (SRC_W, SRC_H, 0, 0))
        modes = apply_scenes(modes, labels)
    framing = clip.get("framing") or prof.get("framing") or "stream"
    if framing not in FRAMINGS:
        raise ValueError(f"unknown framing {framing!r} (stream or vlog)")
    if framing == "vlog":
        modes, contents = vlog_modes(n, segs, clip.get("wide_ranges") or [], clip.get("content_box"))
    bw = spans_out(segs, clip.get("bw_ranges") or [])
    keys = {str(k).lower() for k in list(prof.get("key_words") or []) + list(clip.get("key_words") or [])}
    caps = captions(words_out)
    if any(m in "SZ" for m in modes):
        fx, fy, fh, found = track_face(list_path, B["cam"], n, bounds)
    else:                                   # only C / W / N frames: the facecam box is never shown
        fx = fy = fh = [0.0] * n
        found = True
    cap_mode = clip.get("caption_mode") or prof.get("caption_mode") or "face"
    if cap_mode not in ("face", "fixed"):
        raise ValueError(f"unknown caption_mode {cap_mode!r} (face or fixed)")
    if not found and any(m in "SZ" for m in modes):
        print(f"warning: clip {clip.get('id')}: no face found in the camera box; framing on its centre",
              file=sys.stderr)
    if "C" in modes:                       # camera-only scene: follow the face in the whole frame
        gx_, gy_, gh_, _ = track_face(list_path, (SRC_W, SRC_H, 0, 0), n, bounds, zoom=0.5)
    else:
        gx_ = gy_ = gh_ = None

    prof, hicon = handle_profile(prof, clip)
    g = Graphics(layout.font, prof.get("accent_color") or (255, 214, 0), prof.get("handle_color") or (145, 70, 255),
                 prof.get("handle_border", (255, 255, 255)))
    card_imgs = [(s, e, g.chat_card(t)) for t, s, e in cards]
    handle_mode = prof.get("handle_mode") or "tag"
    handle = handle_spans(modes, n, cards, prof, clip)
    pill = None
    if handle:
        pill = g.pill(prof["handle"], icon=hicon) if handle_mode == "fixed" else g.tag(prof["handle"], icon=hicon)
    cmask = rounded_mask(CARD[0], CARD[1], CARD[4])
    vbox = B["viewers"] if clip.get("viewer_count") else None
    if clip.get("viewer_count") and not vbox:
        print(f"warning: clip {clip.get('id')}: viewer_count asked but this OBS profile has no viewer_count box; "
              f"ignored", file=sys.stderr)
    vmask = None
    if vbox:
        vw, vh = int(vbox[0] * COUNTER_SCALE), int(vbox[1] * COUNTER_SCALE)
        vmask = rounded_mask(vw + 24, vh + 24, 26)

    def sharpen(img):
        return cv2.addWeighted(img, 1.6, cv2.GaussianBlur(img, (0, 0), 2.0), -0.6, 0)

    game_view = clip.get("game_view") or prof.get("game_view") or "crop"
    if game_view not in GAME_VIEWS:
        raise ValueError(f"unknown game_view {game_view!r} (crop or fit)")
    fit = game_view == "fit"
    fitbox = fit_cam_box(cw, ch)
    chat_box = tuple(float(v) * K for v in layout.chat) if layout.chat else None
    panel_cover = [B["cam"], B["viewers"], chat_box]                # what the fit panel must not show

    co_chat = tuple(int(v * K) for v in layout.cam_only_chat) if layout.cam_only_chat else None

    def compose_c(fr, f):
        if co_chat:                            # the camera-only scene's chat: no viewer names in a clip
            w, h, x, y = co_chat
            fr = fr.copy()
            fr[y:y + h, x:x + w] = cv2.GaussianBlur(fr[y:y + h, x:x + w], (0, 0), 14)
        x0, y0, w, h = c_window(gx_[f], gy_[f], contents[f])
        crop = fr[int(y0):int(y0 + h), int(x0):int(x0 + w)]
        return sharpen(cv2.resize(crop, (WO, HO), interpolation=cv2.INTER_LANCZOS4))

    def compose_fit(fr, mode, fxv, fyv):
        small = cv2.resize(fr, (192, 108), interpolation=cv2.INTER_AREA)
        bg = cv2.resize(cv2.GaussianBlur(small, (0, 0), 3), (int(HO * 16 / 9), HO), interpolation=cv2.INTER_LINEAR)
        ox = (bg.shape[1] - WO) // 2
        cv = (bg[:, ox:ox + WO].astype(np.float32) * 0.42).astype(np.uint8)
        panel = cv2.resize(cover_boxes(fr, panel_cover), (WO, FIT_GAME_H), interpolation=cv2.INTER_AREA)
        if mode == "N":                                  # no camera: only the stream panel
            cv[FIT_GAME_Y:FIT_GAME_Y + FIT_GAME_H] = panel
            return cv
        if mode == "S":
            bw_, bh_, bx_, by_ = fitbox
            crop = fr[int(cy):int(cy + ch), int(cx):int(cx + cw)]
            cv[by_:by_ + bh_, bx_:bx_ + bw_] = sharpen(cv2.resize(crop, (bw_, bh_), interpolation=cv2.INTER_LANCZOS4))
        else:
            x0, y0, w, h = face_window(fxv, fyv, cw, ch, WO, FIT_TOP)
            crop = fr[int(cy + y0):int(cy + y0 + h), int(cx + x0):int(cx + x0 + w)]
            cv[0:FIT_TOP] = sharpen(cv2.resize(crop, (WO, FIT_TOP), interpolation=cv2.INTER_LANCZOS4))
        cv[FIT_GAME_Y:FIT_GAME_Y + FIT_GAME_H] = panel
        cv2.line(cv, (0, FIT_TOP + 1), (WO, FIT_TOP + 1), (255, 255, 255), 4)
        return cv

    def compose_w(fr):
        small = cv2.resize(fr, (192, 108), interpolation=cv2.INTER_AREA)
        bg = cv2.resize(cv2.GaussianBlur(small, (0, 0), 3), (int(HO * 16 / 9), HO), interpolation=cv2.INTER_LINEAR)
        ox = (bg.shape[1] - WO) // 2
        cv = (bg[:, ox:ox + WO].astype(np.float32) * 0.42).astype(np.uint8)
        cv[WIDE_Y:WIDE_Y + WIDE_H] = cv2.resize(fr, (WO, WIDE_H), interpolation=cv2.INTER_AREA)
        return cv

    def compose(fr, mode, fxv, fyv, f):
        if mode == "C":
            return compose_c(fr, f)
        if mode == "W":
            return compose_w(fr)
        if fit:
            return compose_fit(fr, mode, fxv, fyv)
        if mode in "SN":
            gw, gh, gx, gy = B["game"]
            cv = cv2.resize(fr[int(gy):int(gy + gh), int(gx):int(gx + gw)], (WO, HO))
            top = cv[0:780].astype(np.float32)
            cv[0:780] = (top * np.linspace(0.35, 1.0, 780)[:, None, None]).astype(np.uint8)
            if mode == "N":                              # no camera: the game alone
                return cv
            x0, y0, w, h = card_window(fyv, cw, ch, CARD[0] / CARD[1])
            crop = fr[int(cy + y0):int(cy + y0 + h), int(cx + x0):int(cx + x0 + w)]
            card = sharpen(cv2.resize(crop, CARD[:2], interpolation=cv2.INTER_LANCZOS4))
            X, Y = CARD[2], CARD[3]
            sh = cv[Y + 26:Y + 26 + CARD[1], X + 12:X + 12 + CARD[0]]
            cv[Y + 26:Y + 26 + CARD[1], X + 12:X + 12 + CARD[0]] = (sh * 0.55).astype(np.uint8)
            reg = cv[Y:Y + CARD[1], X:X + CARD[0]].astype(np.float32)
            cv[Y:Y + CARD[1], X:X + CARD[0]] = (reg * (1 - cmask) + card * cmask).astype(np.uint8)
            return cv
        cv = np.zeros((HO, WO, 3), np.uint8)
        x0, y0, w, h = face_window(fxv, fyv, cw, ch, WO, FACE_H)
        crop = fr[int(cy + y0):int(cy + y0 + h), int(cx + x0):int(cx + x0 + w)]
        cv[0:FACE_H] = sharpen(cv2.resize(crop, (WO, FACE_H), interpolation=cv2.INTER_LANCZOS4))
        sw, sh_, sx, sy = B["strip"]
        cv[FACE_H:HO] = cv2.resize(fr[int(sy):int(sy + sh_), int(sx):int(sx + sw)], (WO, STRIP_H))
        cv2.line(cv, (0, FACE_H), (WO, FACE_H), (255, 255, 255), 4)
        return cv

    def counter(fr):
        x, y, w, h = vbox[2], vbox[3], vbox[0], vbox[1]
        cnt = cv2.resize(fr[int(y):int(y + h), int(x):int(x + w)], (int(w * COUNTER_SCALE), int(h * COUNTER_SCALE)),
                         interpolation=cv2.INTER_LANCZOS4)
        box = np.zeros((cnt.shape[0] + 24, cnt.shape[1] + 24, 4), np.uint8)
        box[..., 3] = 140
        box[12:12 + cnt.shape[0], 12:12 + cnt.shape[1], :3] = cnt
        box[12:12 + cnt.shape[0], 12:12 + cnt.shape[1], 3] = 255
        box[..., 3] = (box[..., 3] * vmask[..., 0]).astype(np.uint8)
        return box

    def scaled(img, s):
        return img if abs(s - 1) < 1e-3 else cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_LINEAR)

    video = os.path.join(tmp, "v04_video.mp4")
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", f"{WO}x{HO}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "18", "-profile:v", "high", "-g", "120", "-pix_fmt", "yuv420p", video],
                           stdin=subprocess.PIPE)
    ci = 0
    last = None
    frames = _frames(list_path, f"scale={SRC_W}:{SRC_H}", SRC_W, SRC_H)
    for f in range(n):
        fr = next(frames, None)
        fr = last if fr is None else fr                      # never short a frame
        last = fr
        t = f / FPS
        mode = modes[f]
        cv = compose(fr, mode, fx[f], fy[f], f)
        if vbox and mode not in "CW":
            box = counter(fr)
            blend(cv, box, WO - box.shape[1] - 30, COUNTER_Y[mode])
        if any(s <= t < e for s, e in bw):
            cv = cv2.cvtColor(cv2.cvtColor(cv, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        s = punch_scale(modes, f)
        if s > 1:
            big = cv2.resize(cv, None, fx=s, fy=s)
            oy, ox = (big.shape[0] - HO) // 2, (big.shape[1] - WO) // 2
            cv = np.ascontiguousarray(big[oy:oy + HO, ox:ox + WO])
        if pill is not None and handle_mode == "fixed":
            blend(cv, pill, (WO - pill.shape[1]) // 2, PILL_Y)
        elif pill is not None and mode != "N" and not any(s0 <= t < e0 for _x, s0, e0 in cards):
            span = next((sp for sp in handle if sp[0] <= t < sp[1]), None)
            if span:
                sc, al = tag_look(t, span, dur)
                im = scaled(pill, sc)
                blend(cv, im, (WO - im.shape[1]) // 2, int((FIT_TOP if fit and mode not in "CW" else TAG_Y[mode])
                                                            - im.shape[0] / 2),
                      TAG_ALPHA * al)
        for s0, e0, img in card_imgs:
            if s0 <= t < e0:
                im = scaled(img, pop_scale(t, s0, e0))
                y = int((FIT_CARD_Y if fit and mode not in "CW" else CARD_Y[mode]) + 6 * math.sin(2 * math.pi * (t - s0) / 1.8) - (im.shape[0] - img.shape[0]) / 2)
                blend(cv, im, (WO - im.shape[1]) // 2, y)
        while ci < len(caps) and caps[ci][1] <= t:
            ci += 1
        if ci < len(caps) and caps[ci][0] <= t < caps[ci][1]:
            s0, _e, text = caps[ci]
            img = g.word(text, is_key(text, keys))
            sc = pop_scale(t, s0)
            wmax = 1000 if cap_mode == "fixed" else (CARD[0] if mode == "S" and not fit else WO) - 60
            if img.shape[1] * sc > wmax:
                sc *= wmax / (img.shape[1] * sc)
            im = scaled(img, sc)
            if cap_mode == "fixed" or mode in "NW":      # N, W: no face to follow
                y = FIT_TOP - 160 if fit and mode not in "CW" else CAPTION_Y[mode]
                blend(cv, im, (WO - im.shape[1]) // 2, int(y - im.shape[0] / 2))
            elif mode == "C":                            # on the chest of the full-screen camera
                x0, y0, w, h = c_window(gx_[f], gy_[f], contents[f])
                face = ((gx_[f] - x0) / w * WO, (gy_[f] - y0) / h * HO, gh_[f] / h * HO)
                blend(cv, im, *word_on_face((WO, HO, 0, 0), face, (im.shape[1], im.shape[0]), s, bottom=260))
            else:                                    # on the chest, following the head
                face, box = face_on_screen(mode, fx[f], fy[f], fh[f], cw, ch, fit)
                blend(cv, im, *word_on_face(box, face, (im.shape[1], im.shape[0]), s,
                                            bottom=40 if mode == "S" else 50))
        enc.stdin.write(cv.tobytes())
    frames.close()
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("style v04: the video encoder failed")

    # the same audio as the classic render, under the composed video, plus the sound effects
    events = sfx_events(segs, clip, prof, handle)
    dirs = [prof.get("sfx_dir"), prof.get("assets")]
    fx_inputs = []
    for _t, name, _v, _tr in events:
        fx_inputs += ["-i", find_sfx(name, dirs)]
    lines = [f"[1:a]asetpts=PTS-STARTPTS,{loudnorm()}[voice]"]
    more, lab = sfx_mix("voice", [(t, v, tr) for t, _n, v, tr in events], 2)
    lines += more
    lines.append(f"[{lab}]afade=t=out:st={max(dur - 0.25, 0):.3f}:d=0.25,{exact_length(dur)}[aout]")
    audio = ";".join(lines)
    with replacing(out) as part:
        ffmpeg("-i", video, "-f", "concat", "-safe", "0", "-i", list_path, *fx_inputs, "-filter_complex", audio,
               "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
               "-movflags", "+faststart", part)
    return out
