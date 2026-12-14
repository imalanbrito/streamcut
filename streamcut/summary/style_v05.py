"""Summary style "v05": the clips' v04 look on the horizontal 1920x1080 summary.

Every VOD item of a chapter (the pieces between two transitions) is composed frame by frame **before**
the chapter's xfades, so a transition blends two finished pictures:
  * the facecam becomes a rounded 4:3 card with a white border and a soft shadow, covering the scene's
    camera (and viewer counter) box, cropped around the tracked face (YuNet, smoothed inside each cut);
  * inside `face_ranges` (VOD time) the card grows to 900 px wide, anchored bottom left (smoothstep,
    ~0.23 s), with a slightly tighter crop: punchlines, reactions to chat, a blurred game;
  * one word at a time over the chest, inside the card, sized to the card (it grows with it);
  * chat cards (`chat_cards`) at the top, right of the card; the chapter title (number + title) at the
    start of each chapter; the scene's viewer counter for chapters with `viewer_count`; black and white
    stretches (`bw_ranges`).
Scene changes (scenes.py, analysed when planning): camera-only stretches fill the frame with the camera
(cropped inside its lit area, following the face; words on the chest), stretches without a camera show the
stream without the card (words at the bottom).
No text stickers (the plan drops them) and no channel name. Audio is untouched: the composed video
replaces only the video of each item; `render.encode` still reads the audio from the cut pieces.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys

import numpy as np

from ..censor import output_ranges
from ..config import CANVAS_H, CANVAS_W, Layout
from ..timeline import FPS, n_frames
from .. import style_v04 as V

W, H = 1920, 1080
BIG_W = 900                    # card width in reaction mode
EDGE = 24                      # margin of the big card to the bottom of the frame
GROW_FRAMES = 14               # ~0.23 s from small to big card
RADIUS, BORDER = 30, 6
SHADOW_BLUR, SHADOW_OPACITY, SHADOW_DY = 16, 0.6, 6
TIGHTER = 0.135                # the crop is this much tighter (in height) on the big card
FACE_AT = 0.45                 # face centre at this fraction of the crop's height
WORD_H = 0.16                  # letter height relative to the card height
WORD_BELOW = 0.95              # word centre this many face heights below the face centre
CHAT_Y, TITLE_Y, TITLE_T = 150, 40, (0.2, 2.7)
CHAT_SIZE, CHAT_WRAP = 46, 820
COUNTER_SCALE = 1.5
SIGMA = 0.15                   # face track smoothing, seconds


# ------------------------------------------------------------------------------- pure helpers

def card_box(layout: Layout) -> tuple:
    """(w, h, x, y) of the small camera card on the 1920x1080 frame: the profile's `summary_card`, or a
    4:3 card anchored bottom-left on the facecam box (plus the viewer counter box, if any) with 16 px of
    margin, so the scene's own camera and counter are covered."""
    if layout.summary_card:
        return tuple(int(v) for v in layout.summary_card)
    sx, sy = W / CANVAS_W, H / CANVAS_H
    boxes = [layout.cam] + ([layout.viewer_count] if layout.viewer_count else [])
    x0 = min(b[2] for b in boxes) * sx
    y0 = min(b[3] for b in boxes) * sy
    x1 = max(b[2] + b[0] for b in boxes) * sx
    y1 = max(b[3] + b[1] for b in boxes) * sy
    h = max(y1 - y0 + 32, (x1 - x0 + 32) * 3 / 4)
    w = h * 4 / 3
    x = max(x0 - 16, 0)
    y = min(y1 + 16, H) - h
    return int(round(w)), int(round(h)), int(round(x)), int(round(max(y, 0)))


def grow_progress(targets: list) -> np.ndarray:
    """Card size per frame, 0 (small) .. 1 (big), moving 1/14 per frame towards the target; an item starts
    already at its first frame's target."""
    out = np.zeros(len(targets))
    p = float(targets[0]) if len(targets) else 0.0
    for i, t in enumerate(targets):
        p += float(np.clip(t - p, -1 / GROW_FRAMES, 1 / GROW_FRAMES))
        out[i] = p
    return out


def smoothstep(x: float) -> float:
    return x * x * (3 - 2 * x)


def card_at(base: tuple, e: float) -> tuple:
    """(w, h, x, y) of the card at growth e (0..1, already eased): same aspect, left edge fixed, bottom moves
    from the small card's bottom to EDGE px from the frame's bottom."""
    w0, h0, x0, y0 = base
    w = w0 + (BIG_W - w0) * e
    h = w * h0 / w0
    bottom = (y0 + h0) + ((H - EDGE) - (y0 + h0)) * e
    return int(round(w)), int(round(h)), x0, int(round(bottom - h))


def crop_window(fx: float, fy: float, cam_w: float, cam_h: float, aspect: float, e: float) -> tuple:
    """(x0, y0, w, h) inside the cam box for the card: the box's height (a bit less on the big card), the
    card's aspect, centred on the face with the face at FACE_AT of the height."""
    h = cam_h * (1 - TIGHTER * e)
    w = h * aspect
    if w > cam_w:
        w, h = cam_w, cam_w / aspect
    x0 = min(max(fx - w / 2, 0), cam_w - w)
    y0 = min(max(fy - h * FACE_AT, 0), cam_h - h)
    return x0, y0, w, h


def word_place(card: tuple, face: tuple, size: tuple) -> tuple:
    """Top-left of a word image of `size` (w, h) on the chest: x of the face, WORD_BELOW face heights below
    its centre, kept inside the card. `face` = (x, y, height) in frame pixels."""
    cw, ch, cx, cy = card
    fx, fy, fh = face
    w, h = size
    px = min(max(fx, cx + 20 + w / 2), cx + cw - 20 - w / 2)
    py = min(max(fy + WORD_BELOW * fh, cy + h / 2 + 10), cy + ch - h / 2 - 8)
    return int(px - w / 2), int(py - h / 2)


def item_spans(segs: list, ranges: list) -> list:
    """VOD ranges -> spans in the item's own output time."""
    return output_ranges(segs, ranges)


# ------------------------------------------------------------------------------- graphics

def _rgba_to_bgra(im):
    import cv2
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGBA2BGRA)


def title_image(g: V.Graphics, num: str, text: str, accent=(255, 214, 0)):
    """Chapter title: dark pill, the number in an accent circle, the title in white."""
    from PIL import Image, ImageDraw, ImageFilter
    f, fn = g.font(44), g.font(40)
    w, h = int(f.getlength(text) + 150), 84
    im = Image.new("RGBA", (w + 30, h + 30), (0, 0, 0, 0))
    sh = Image.new("L", im.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((15, 22, 15 + w, 22 + h), radius=42, fill=150)
    im.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((15, 15, 15 + w, 15 + h), radius=42, fill=(20, 19, 30, 255))
    d.ellipse((25, 25, 89, 89), fill=tuple(accent) + (255,))
    d.text((57, 57), num, font=fn, fill=(20, 20, 20, 255), anchor="mm")
    d.text((110, 57), text, font=f, fill=(255, 255, 255, 255), anchor="lm")
    return _rgba_to_bgra(im)


class CardArt:
    """Masks for the card at each size (cached): the picture, the white border and the shadow."""

    def __init__(self):
        self.cache: dict = {}

    def get(self, w: int, h: int):
        if (w, h) not in self.cache:
            from PIL import Image, ImageDraw, ImageFilter
            pic = V.rounded_mask(w, h, RADIUS)
            ring = V.rounded_mask(w + 2 * BORDER, h + 2 * BORDER, RADIUS + BORDER)
            pad = 3 * SHADOW_BLUR
            sh = Image.new("L", (w + 2 * BORDER + 2 * pad, h + 2 * BORDER + 2 * pad), 0)
            ImageDraw.Draw(sh).rounded_rectangle((pad, pad, pad + w + 2 * BORDER - 1, pad + h + 2 * BORDER - 1),
                                                 radius=RADIUS + BORDER, fill=255)
            shadow = np.array(sh.filter(ImageFilter.GaussianBlur(SHADOW_BLUR)))[..., None] / 255.0 * SHADOW_OPACITY
            self.cache[(w, h)] = (pic, ring, shadow, pad)
        return self.cache[(w, h)]


def _paint(dst, alpha, color_or_img, x, y):
    """dst[y:y+h, x:x+w] = blend of `color_or_img` with `alpha` (h, w, 1), clipped to the frame."""
    h, w = alpha.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, dst.shape[1]), min(y + h, dst.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    a = alpha[y0 - y:y1 - y, x0 - x:x1 - x]
    src = color_or_img[y0 - y:y1 - y, x0 - x:x1 - x] if isinstance(color_or_img, np.ndarray) else color_or_img
    reg = dst[y0:y1, x0:x1].astype(np.float32)
    dst[y0:y1, x0:x1] = (reg * (1 - a) + np.asarray(src, np.float32) * a).astype(np.uint8)


# ------------------------------------------------------------------------------- compose one item

def compose_item(list_path: str, segs: list, out: str, *, layout: Layout, words: list, chapter: dict,
                 item_start: float, face_ranges: list, bw_ranges: list, chat_cards: list, keys: set,
                 prof: dict, tmp: str, titles: bool = True, scenes: dict | None = None) -> str:
    """Compose the video of one VOD item (its cut pieces in `list_path`) in style v05 and write `out`
    (video only, whole frames). `words`: the item's words in its own output time; `item_start`: where the
    item starts in the chapter (chapter title timing); `scenes`: the plan's scene analysis."""
    import cv2
    n = sum(n_frames(b - a) for a, b in segs)
    bounds = V.piece_bounds(segs)
    cam = layout.cam_at(W, H)                                    # (w, h, x, y) on the 1920x1080 frame
    cam_w, cam_h, cam_x, cam_y = cam
    fx, fy, fh, found = V.track_face(list_path, cam, n, bounds, sigma_s=SIGMA)
    labels, contents = ["normal"] * n, [None] * n
    if scenes:
        from ..scenes import per_frame
        labels, contents = per_frame(n, segs, scenes["spans"], (W, H, 0, 0))
    if not found and "normal" in labels:
        print("warning: summary v05: no face found in the camera box of an item; framing on its centre",
              file=sys.stderr)
    if "cam_only" in labels:               # camera-only scene: follow the face in the whole frame
        gx, gy, gh, _ = V.track_face(list_path, (W, H, 0, 0), n, bounds, sigma_s=SIGMA, zoom=0.5)
    base = card_box(layout)
    aspect = base[0] / base[1]
    face = item_spans(segs, face_ranges)
    targets = [1.0 if any(a <= f / FPS < b for a, b in face) else 0.0 for f in range(n)]
    prog = grow_progress(targets)
    bw = item_spans(segs, bw_ranges)
    caps = V.captions(words)
    g = V.Graphics(layout.font, prof.get("accent_color") or (255, 214, 0))
    cards = [(s, e, g.chat_card(t, size=CHAT_SIZE, width=CHAT_WRAP)) for t, s, e in V.card_spans(segs, chat_cards)]
    t0, t1 = TITLE_T
    title = None
    if titles and item_start < t1:
        title = title_image(g, chapter["id"], chapter.get("title") or "", prof.get("accent_color") or (255, 214, 0))
    vbox = None
    if chapter.get("viewer_count"):
        if layout.viewer_count:
            k = W / CANVAS_W
            vbox = tuple(v * k for v in layout.viewer_count)
        else:
            print("warning: summary v05: viewer_count asked but this OBS profile has no viewer_count box; ignored",
                  file=sys.stderr)
    art = CardArt()

    def sharpen(img):
        return cv2.addWeighted(img, 1.5, cv2.GaussianBlur(img, (0, 0), 1.6), -0.5, 0)

    def scaled(img, s):
        return img if abs(s - 1) < 1e-3 else cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_LINEAR)

    def counter(fr):
        w, h, x, y = vbox
        c = cv2.resize(fr[int(y):int(y + h), int(x):int(x + w)], (int(w * COUNTER_SCALE), int(h * COUNTER_SCALE)),
                       interpolation=cv2.INTER_LANCZOS4)
        box = np.zeros((c.shape[0] + 24, c.shape[1] + 24, 4), np.uint8)
        box[..., 3] = 150
        box[12:-12, 12:-12, :3] = c
        box[12:-12, 12:-12, 3] = 255
        box[..., 3] = (box[..., 3] * V.rounded_mask(box.shape[1], box.shape[0], 24)[..., 0]).astype(np.uint8)
        return box

    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "15", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    frames = V._frames(list_path, f"scale={W}:{H}", W, H)
    last, ci = None, 0
    for f in range(n):
        fr = next(frames, None)
        fr = last if fr is None else fr
        last = fr
        t = f / FPS
        lab = labels[f]
        cnt = counter(fr) if vbox and lab != "cam_only" else None
        if lab == "cam_only":                  # the camera fills the frame
            x0, y0, ww, wh = V.c_window(gx[f], gy[f], contents[f], W, H, FACE_AT)
            crop = fr[int(y0):int(y0 + wh), int(x0):int(x0 + ww)]
            cv = sharpen(cv2.resize(crop, (W, H), interpolation=cv2.INTER_LANCZOS4))
            w, h, x, y = W, H, 0, 0
            word_h = BIG_W * 3 / 4                     # words as big as on the big card
            face_on_card = ((gx[f] - x0) / ww * W, (gy[f] - y0) / wh * H, gh[f] / wh * H)
        elif lab == "no_cam":                  # no camera: the stream as it is, no card
            cv = fr.copy()
            w, h, x, y = W, H, 0, 0
            word_h = base[1]
            face_on_card = None
        else:                                  # camera card
            cv = fr.copy()
            e = smoothstep(prog[f])
            w, h, x, y = card_at(base, e)
            x0, y0, ww, wh = crop_window(fx[f], fy[f], cam_w, cam_h, aspect, e)
            crop = fr[int(cam_y + y0):int(cam_y + y0 + wh), int(cam_x + x0):int(cam_x + x0 + ww)]
            pic = sharpen(cv2.resize(crop, (w, h), interpolation=cv2.INTER_LANCZOS4))
            pmask, ring, shadow, pad = art.get(w, h)
            _paint(cv, shadow, (0, 0, 0), x - BORDER - pad, y - BORDER - pad + SHADOW_DY)
            _paint(cv, ring, (255, 255, 255), x - BORDER, y - BORDER)
            _paint(cv, pmask, pic, x, y)
            word_h = h
            face_on_card = (x + (fx[f] - x0) / ww * w, y + (fy[f] - y0) / wh * h, fh[f] / wh * h)
        if cnt is not None:
            V.blend(cv, cnt, W - cnt.shape[1] - 24, 24)
        tc = item_start + t                                     # chapter time
        if title is not None and t0 <= tc < t1:
            im = scaled(title, V.pop_scale(tc, t0, t1, 0.18))
            V.blend(cv, im, (W - im.shape[1]) // 2, TITLE_Y + (title.shape[0] - im.shape[0]) // 2)
        right = (x + w + W) // 2 if lab == "normal" else W // 2
        for s0, e0, img in cards:
            if s0 <= t < e0:
                im = scaled(img, V.pop_scale(t, s0, e0))
                V.blend(cv, im, right - im.shape[1] // 2, int(CHAT_Y + 6 * math.sin(2 * math.pi * (t - s0) / 1.8)))
        while ci < len(caps) and caps[ci][1] <= t:
            ci += 1
        if ci < len(caps) and caps[ci][0] <= t < caps[ci][1]:
            s0, _e, text = caps[ci]
            img = g.word(text, V.is_key(text, keys))
            sc = V.pop_scale(t, s0) * (word_h * WORD_H * 1.45 / img.shape[0])
            if img.shape[1] * sc > w - 40:
                sc *= (w - 40) / (img.shape[1] * sc)
            im = scaled(img, sc)
            if face_on_card is None:                   # no face: bottom centre
                V.blend(cv, im, (W - im.shape[1]) // 2, H - 60 - im.shape[0])
            else:
                V.blend(cv, im, *word_place((w, h, x, y), face_on_card, (im.shape[1], im.shape[0])))
        if any(a <= t < b for a, b in bw):
            cv = cv2.cvtColor(cv2.cvtColor(cv, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        enc.stdin.write(np.ascontiguousarray(cv).tobytes())
    frames.close()
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("summary v05: the video encoder failed")
    return out


def compose_chapter(plan: dict, work: str, cid: str, layout: Layout, prof: dict | None = None) -> None:
    """Compose every VOD item of chapter `cid` (after render.cut): writes i{NN}_v05.mkv next to the pieces,
    which render.encode then uses as the item's video."""
    try:
        import cv2  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        raise RuntimeError("summary style v05 needs OpenCV and Pillow: pip install 'streamcut[faces]'") from None
    if prof is None:
        from .. import creator
        prof = creator.load()
    c = next(x for x in plan["chapters"] if x["id"] == cid)
    d = os.path.join(work, f"ch{cid}")
    keys = {str(k).lower() for k in list(prof.get("key_words") or []) + list(plan.get("key_words") or [])}
    titles = plan.get("chapter_titles")
    if titles is None:
        titles = prof.get("summary_titles", True)
    for i, it in enumerate(c["items"]):
        if it["kind"] != "vod":
            continue
        compose_item(os.path.join(d, f"i{i:02d}.txt"), it["segs"], os.path.join(d, f"i{i:02d}_v05.mkv"),
                     layout=layout, words=it.get("words") or [], chapter=c, item_start=it["out_start"],
                     face_ranges=plan.get("face_ranges") or [], bw_ranges=plan.get("bw_ranges") or [],
                     chat_cards=plan.get("chat_cards") or [], keys=keys, prof=prof, tmp=d, titles=titles,
                     scenes=plan.get("scenes"))
