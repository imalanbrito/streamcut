"""Editor-neutral timeline of a summary: what an editable project (FCPXML, xmeml, ...) contains.

Built from the plan (EDL) + the spec (effects in VOD time) + the transcript. Everything is in
*output frames* at `fps`. Exporters only translate this object to a file format; they never read
the plan. No media is opened here: sound-effect files are found through `sfx_resolver`.

Items that hang from the main track (captions, titles, sound effects, markers) carry `order`, the
order in which they were created, so exporters can keep a stable output.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..timeline import chunk

FPS = 60


@dataclass
class Piece:                 # one cut on the main track
    kind: str                # "vod" | "insert"
    name: str | None         # insert name (None for the VOD)
    src_in: int              # first frame in the source
    dur: int
    offset: int              # position on the timeline
    scene: int = 0           # scene index: a new scene starts at each transition, insert or chapter


@dataclass
class Sfx:
    offset: int
    name: str
    path: str
    dur: int
    db: float
    lane: int                # 1, 2, ... (first free lane at that time)
    order: int = 0


@dataclass
class Caption:
    offset: int
    dur: int
    text: str
    order: int = 0


@dataclass
class Title:
    offset: int
    dur: int
    text: str
    style: str               # "sticker" | "card"
    order: int = 0


@dataclass
class Marker:
    offset: int
    dur: int
    text: str
    kind: str                # "chapter" | "todo" (zoom / camera pop-up / spec todo) | "note" (transition)
    order: int = 0


@dataclass
class Timeline:
    fps: int
    total: int
    pieces: list = field(default_factory=list)
    transitions: list = field(default_factory=list)     # offsets (frames) of cuts with a transition
    sfx: list = field(default_factory=list)
    captions: list = field(default_factory=list)
    titles: list = field(default_factory=list)
    markers: list = field(default_factory=list)
    sfx_files: dict = field(default_factory=dict)       # name -> (path, seconds)

    def anchored(self) -> list:
        """Captions, titles, sound effects and markers in creation order."""
        return sorted(self.captions + self.titles + self.sfx + self.markers, key=lambda x: x.order)

    def piece_at(self, frame: int) -> Piece | None:
        for p in self.pieces:
            if p.offset <= frame < p.offset + p.dur:
                return p
        return None




def vod_spans(pieces: list, ranges, fps: int = FPS) -> list:
    """Timeline spans [(offset, frames), ...] where VOD-time `ranges` play, one per piece they touch
    (not joined across cuts: FCPXML markers hang from a single clip)."""
    out: list = []
    for p in pieces:
        if p.kind != "vod":
            continue
        a, b = p.src_in / fps, (p.src_in + p.dur) / fps
        for r0, r1 in ranges:
            s, e = max(a, r0), min(b, r1)
            if e - s <= 0:
                continue
            off = p.offset + int(round((s - a) * fps))
            dur = max(int(round((e - s) * fps)), 1)
            out.append((off, dur))
    return out


def build(plan: dict, spec: dict, words: list, sfx_resolver=None, fps: int = FPS, lang: str | None = None) -> Timeline:
    """`sfx_resolver(name) -> (path, seconds)`; raises FileNotFoundError if the sound is missing.
    `lang`: language of the markers streamcut adds ("en", "es"; default: the creator profile's)."""
    from ..creator import labels
    L = labels(lang)
    import math

    def fr(t):
        return int(round(t * fps))

    tl = Timeline(fps=fps, total=0)
    counter = [0]

    def nxt():
        counter[0] += 1
        return counter[0]

    # ---------------- main track
    off = 0
    scene = 0
    chapter_marks = []
    for c in plan["chapters"]:
        scene += 1
        chapter_marks.append((off, c.get("title") or L["chapter"].format(n=int(c["id"]))))
        for i, it in enumerate(c["items"]):
            if i and (it["trans"] or it["kind"] == "insert" or c["items"][i - 1]["kind"] == "insert"):
                scene += 1
            if it["trans"]:
                tl.transitions.append(off)
            for a, b in it["segs"]:
                if it["kind"] == "insert":
                    s, d = 0, fr(b - a)
                else:
                    s, d = fr(a), fr(b) - fr(a)
                if d > 0:
                    tl.pieces.append(Piece(it["kind"], it.get("name"), s, d, off, scene))
                    off += d
    tl.total = off

    def vod_piece(t):
        f = fr(t)
        for p in tl.pieces:
            if p.kind == "vod" and p.src_in <= f < p.src_in + p.dur:
                return p
        return None

    def vod_to_tl(t):
        p = vod_piece(t)
        return None if p is None else p.offset + (fr(t) - p.src_in)

    def snap(t, fwd=True):
        r = vod_to_tl(t)
        if r is not None:
            return r
        best = None
        for p in tl.pieces:
            if p.kind != "vod":
                continue
            if fwd and 0 < p.src_in - fr(t) <= fr(1.2):
                best = p.offset if best is None else min(best, p.offset)
            if not fwd and 0 < fr(t) - (p.src_in + p.dur) <= fr(1.2):
                e = p.offset + p.dur
                best = e if best is None else max(best, e)
        return best

    # ---------------- captions (one per short phrase, never two at once, never across a scene change)
    by_scene: dict = {}
    for w in words:
        p = vod_piece(w["s"])
        if p is None:
            continue
        s = p.offset + (fr(w["s"]) - p.src_in)
        e = vod_to_tl(w["e"])
        by_scene.setdefault(p.scene, []).append(
            {"w": w["w"], "s": s / fps, "e": (e if (e is not None and e > s) else s + fr(0.3)) / fps})
    caps = []
    for sc in sorted(by_scene):
        caps += [[fr(c[0]["s"]), fr(c[-1]["e"]), " ".join(x["w"] for x in c)]
                 for c in chunk(sorted(by_scene[sc], key=lambda x: x["s"]), max_words=6, max_chars=42, max_gap=0.5)]
    caps.sort(key=lambda c: c[0])
    for i in range(len(caps) - 1):
        caps[i][1] = min(caps[i][1], caps[i + 1][0])
    for s, e, txt in caps:
        if e - s >= 6:
            tl.captions.append(Caption(s, e - s, txt, nxt()))

    # ---------------- effects
    lanes: list = []

    def sfx_lane(s, e):
        for i, last in enumerate(lanes):
            if s >= last:
                lanes[i] = e
                return i + 1
        lanes.append(e)
        return len(lanes)

    def add_sfx(s, name, vol=0.5, trim=None):
        path, secs = sfx_resolver(name)
        tl.sfx_files[name] = (path, secs)
        d = fr(min(trim or secs, secs))
        tl.sfx.append(Sfx(s, name, path, max(d, 1), round(20 * math.log10(max(vol, 1e-3)), 1),
                          sfx_lane(s, s + d), nxt()))

    for e in spec.get("effects", []):
        t0 = e.get("t0", e.get("t"))
        s = snap(t0, True)
        if s is None:
            continue
        kind = e["kind"]
        if kind == "sfx":
            add_sfx(s, e["name"], e.get("vol", 0.5), e.get("trim"))
        elif kind in ("sticker", "card") and plan.get("style") == "v05":
            continue                        # v05 has no text stickers
        elif kind in ("sticker", "card"):
            end = snap(e["t1"], False) or (s + fr(e["t1"] - t0))
            end = end if end > s else s + fr(1.5)
            tl.titles.append(Title(s, end - s, e["text"], kind, nxt()))
        elif kind in ("zoom", "cam"):
            end = snap(e["t1"], False) or (s + fr(e["t1"] - t0))
            label = e.get("label") or (L["zoom"] if kind == "zoom" else L["cam"])
            tl.markers.append(Marker(s, max(end - s, 1), label, "todo", nxt()))
    for e in spec.get("todo_markers", []):
        s = snap(e["t"], True) or snap(e["t"], False)
        if s is not None:
            tl.markers.append(Marker(min(s, tl.total - 1), 1, e["text"], "todo", nxt()))
    # what the rendered video does but the editable project can't carry: mark it on the timeline
    for key, label in (("blur", L["censor"]), ("music", L["music"])):
        for off, dur in vod_spans(tl.pieces, plan.get(key) or spec.get(key) or [], fps):
            tl.markers.append(Marker(off, dur, label, "todo", nxt()))
    if not plan.get("blur_chat"):
        for off, dur in vod_spans(tl.pieces, plan.get("chat_blur_ranges") or [], fps):
            tl.markers.append(Marker(off, dur, L["chat"], "todo", nxt()))
    if plan.get("style") == "v05":         # the camera card, chat cards and black and white, as to-do markers
        for key, label in (("face_ranges", L["cam"]), ("bw_ranges", L["bw"])):
            for off, dur in vod_spans(tl.pieces, plan.get(key) or [], fps):
                tl.markers.append(Marker(off, dur, label, "todo", nxt()))
        for text, a, b in plan.get("chat_cards") or []:
            for off, dur in vod_spans(tl.pieces, [[a, b]], fps)[:1]:
                tl.markers.append(Marker(off, dur, L["chat_card"].format(text=text), "todo", nxt()))
    for at, title in chapter_marks:
        tl.markers.append(Marker(at, 1, title, "chapter", nxt()))
        if plan.get("blur_chat"):           # the rendered summary blurs the chat box everywhere
            tl.markers.append(Marker(at, 1, L["chat"], "todo", nxt()))

    # the rendered summary plays a whoosh 0.15 s before every transition: same here
    whoosh = spec.get("whoosh", "whoosh")
    try:
        sfx_resolver(whoosh)
    except (FileNotFoundError, TypeError):
        whoosh = None
    for at in tl.transitions:
        tl.markers.append(Marker(at, 1, L["transition"], "note", nxt()))
        if whoosh:
            add_sfx(max(at - fr(0.15), 0), whoosh)
    return tl
