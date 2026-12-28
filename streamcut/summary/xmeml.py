"""Export the summary timeline as Final Cut Pro 7 XML (xmeml v5) + SRT captions.

xmeml is the interchange format that Adobe Premiere Pro (Windows/macOS) and DaVinci Resolve
(Windows/macOS/Linux) import. Layout of the sequence:

  V1  VOD pieces and inserts, Cross Dissolve transitions at scene changes
  V2  titles (stickers / cards) as "Text" generators
  A1  the stream's main mix under each VOD piece, the insert's own audio under each insert
  A2+ sound effects (one track per lane), with their level
  markers on the sequence: chapters, to-dos (zoom / camera pop-up), transitions

Captions go to a separate .srt (both editors import SRT as a caption track).
Clips next to a transition use -1 as start/end, as FCP7 does: the transition defines the edge.
"""
from __future__ import annotations

import os
from urllib.parse import quote
from xml.sax.saxutils import escape

from ..files import read_json, write_text
from . import timeline_model
from .fcpxml import _id

TRANSITION = 24          # frames (0.4 s at 60 fps), centred on the cut


def _url(p: str) -> str:
    return "file://localhost" + quote(os.path.abspath(p))


def _rate(fps: int) -> str:
    return f"<rate><timebase>{fps}</timebase><ntsc>FALSE</ntsc></rate>"


class _Files:
    """First use of a file writes the full <file>, later uses only reference its id."""

    def __init__(self, fps: int):
        self.fps, self.seen = fps, set()

    def ref(self, fid: str, path: str, frames: int, video: tuple | None, audio: bool) -> str:
        if fid in self.seen:
            return f'<file id="{fid}"/>'
        self.seen.add(fid)
        media = ""
        if video:
            media += (f"<video><samplecharacteristics>{_rate(self.fps)}<width>{video[0]}</width>"
                      f"<height>{video[1]}</height></samplecharacteristics></video>")
        if audio:
            media += ("<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate>"
                      "</samplecharacteristics><channelcount>2</channelcount></audio>")
        return (f'<file id="{fid}"><name>{escape(os.path.basename(path))}</name><pathurl>{_url(path)}</pathurl>'
                f"{_rate(self.fps)}<duration>{frames}</duration><media>{media}</media></file>")


def _clip(cid: str, name: str, start: int, end: int, src_in: int, dur: int, file_xml: str, fps: int,
          audio: bool = False, extra: str = "") -> str:
    src = "<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>" if audio else ""
    return (f'<clipitem id="{cid}"><name>{escape(name)}</name><enabled>TRUE</enabled><duration>{dur}</duration>'
            f"{_rate(fps)}<start>{start}</start><end>{end}</end><in>{src_in}</in><out>{src_in + dur}</out>"
            f"{file_xml}{src}{extra}</clipitem>")


def _level(db: float) -> str:
    lin = 10 ** (db / 20)
    return ("<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid>"
            "<effectcategory>audiolevels</effectcategory><effecttype>audiolevels</effecttype>"
            "<mediatype>audio</mediatype><parameter><parameterid>level</parameterid><name>Level</name>"
            f"<valuemin>0</valuemin><valuemax>3.98109</valuemax><value>{lin:.5f}</value></parameter>"
            "</effect></filter>")


def _text_generator(gid: str, t: timeline_model.Title, fps: int) -> str:
    size = 120 if t.style == "sticker" else 64
    params = [("str", "Text", escape(t.text)), ("fontname", "Font", "Poppins"), ("fontsize", "Size", str(size)),
              ("fontstyle", "Style", "4" if t.style == "sticker" else "2"), ("fontalign", "Alignment", "2")]
    ps = "".join(f"<parameter><parameterid>{i}</parameterid><name>{n}</name><value>{v}</value></parameter>"
                 for i, n, v in params)
    return (f'<generatoritem id="{gid}"><name>{escape(t.text)}</name><enabled>TRUE</enabled>'
            f"<duration>{t.dur}</duration>{_rate(fps)}<start>{t.offset}</start><end>{t.offset + t.dur}</end>"
            f"<in>0</in><out>{t.dur}</out><anamorphic>FALSE</anamorphic><alphatype>black</alphatype>"
            "<effect><name>Text</name><effectid>Text</effectid><effectcategory>Text</effectcategory>"
            f"<effecttype>generator</effecttype><mediatype>video</mediatype>{ps}</effect></generatoritem>")


def _transition(at: int, fps: int) -> str:
    return (f"<transitionitem><start>{at - TRANSITION // 2}</start><end>{at + TRANSITION // 2}</end>"
            f"<alignment>center</alignment>{_rate(fps)}<effect><name>Cross Dissolve</name>"
            "<effectid>Cross Dissolve</effectid><effectcategory>Dissolve</effectcategory>"
            "<effecttype>transition</effecttype><mediatype>video</mediatype></effect></transitionitem>")


def to_xmeml(tl: timeline_model.Timeline, src: str, mix: str, vod_frames: int, vod_size: tuple,
             inserts: dict, name: str = "Summary (editable)") -> str:
    """`inserts`: {name: (path, frames, (width, height))}."""
    fps = tl.fps
    files = _Files(fps)
    trans = set(tl.transitions)
    pieces = tl.pieces

    def edges(i):
        p = pieces[i]
        start = -1 if (p.offset in trans and i > 0) else p.offset
        nxt = pieces[i + 1].offset if i + 1 < len(pieces) else None
        end = -1 if (nxt is not None and nxt in trans) else p.offset + p.dur
        return start, end

    v1, a1 = [], []
    for i, p in enumerate(pieces):
        if p.offset in trans and i > 0:
            v1.append(_transition(p.offset, fps))
        start, end = edges(i)
        if p.kind == "vod":
            v1.append(_clip(f"v-{i + 1}", "VOD", start, end, p.src_in, p.dur,
                            files.ref("file-vod", src, vod_frames, vod_size, True), fps))
            a1.append(_clip(f"a-{i + 1}", "Mezcla", p.offset, p.offset + p.dur, p.src_in, p.dur,
                            files.ref("file-mix", mix, vod_frames, None, True), fps, audio=True))
        else:
            path, frames, size = inserts[p.name]
            fref = files.ref(_id("file-ins-", p.name), path, frames, size, True)
            v1.append(_clip(f"v-{i + 1}", p.name, start, end, p.src_in, p.dur, fref, fps))
            a1.append(_clip(f"a-{i + 1}", p.name, p.offset, p.offset + p.dur, p.src_in, p.dur,
                            f'<file id="{_id("file-ins-", p.name)}"/>', fps, audio=True))

    v2 = [_text_generator(f"t-{k + 1}", t, fps) for k, t in enumerate(sorted(tl.titles, key=lambda t: t.offset))]
    lanes: dict = {}
    for k, s in enumerate(sorted(tl.sfx, key=lambda s: s.offset)):
        fref = files.ref(_id("file-sfx-", s.name), s.path, max(int(round(tl.sfx_files[s.name][1] * fps)), 1), None, True)
        lanes.setdefault(s.lane, []).append(
            _clip(f"s-{k + 1}", f"SFX {s.name}", s.offset, s.offset + s.dur, 0, s.dur, fref, fps, audio=True,
                  extra=_level(s.db)))

    def track(items):
        return "<track>" + "".join(items) + "</track>"

    video = track(v1) + (track(v2) if v2 else "")
    audio = track(a1) + "".join(track(lanes[k]) for k in sorted(lanes))
    markers = "".join(f"<marker><name>{escape(m.text)}</name><comment>{m.kind}</comment>"
                      f"<in>{m.offset}</in><out>{m.offset + m.dur if m.dur > 1 else -1}</out></marker>"
                      for m in sorted(tl.markers, key=lambda m: (m.offset, m.order)))
    w, h = 1920, 1080
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="5">\n'
            f'<sequence id="sequence-1"><name>{escape(name)}</name><duration>{tl.total}</duration>{_rate(fps)}'
            f"<timecode>{_rate(fps)}<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat>"
            f"</timecode><media><video><format><samplecharacteristics>{_rate(fps)}<width>{w}</width>"
            f"<height>{h}</height><pixelaspectratio>square</pixelaspectratio></samplecharacteristics></format>"
            f"{video}</video><audio><numOutputChannels>2</numOutputChannels>{audio}</audio></media>"
            f"{markers}</sequence>\n</xmeml>\n")


def srt_time(frames: int, fps: int) -> str:
    ms = int(round(frames * 1000 / fps))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def to_srt(tl: timeline_model.Timeline) -> str:
    out = []
    for i, c in enumerate(sorted(tl.captions, key=lambda c: c.offset)):
        out.append(f"{i + 1}\n{srt_time(c.offset, tl.fps)} --> {srt_time(c.offset + c.dur, tl.fps)}\n{c.text}\n")
    return "\n".join(out)


def export(plan_path: str, spec_path: str, words_path: str, src: str, assets: str, out_path: str,
           mix_track: int = 0, project_name: str = "Summary (editable)") -> str:
    """Write `out_path` (.xml, FCP7 xmeml) and the captions next to it (.srt)."""
    from ..media import duration
    from .fcpxml import _probe_video, extract_mix, load_timeline

    plan = read_json(plan_path)
    tl = load_timeline(plan_path, spec_path, words_path, assets)
    mix = extract_mix(src, os.path.dirname(os.path.abspath(out_path)), mix_track)
    inserts = {}
    for name, ins in plan.get("inserts", {}).items():
        p = ins["file"] if os.path.isabs(ins["file"]) else os.path.join(assets, ins["file"])
        inserts[name] = (p, int(round(duration(p) * tl.fps)), _probe_video(p))
    xml = to_xmeml(tl, src, mix, int(round(duration(src) * tl.fps)), _probe_video(src), inserts, project_name)
    write_text(out_path, xml)
    srt = os.path.splitext(out_path)[0] + ".srt"
    write_text(srt, to_srt(tl))
    print(f"xmeml: {len(tl.pieces)} clips, {len(tl.titles)} titles, {len(tl.sfx)} sound effects, "
          f"{len(tl.transitions)} transitions, {tl.total / tl.fps:.1f}s -> {out_path} (+ {os.path.basename(srt)})")
    return out_path
