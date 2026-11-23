"""Export a summary EDL as an editable Final Cut Pro project (FCPXML 1.10).

* Primary storyline: video from the original recording (no audio components, so OBS's extra
  tracks don't play on top of each other) with its slice of the main mix connected below.
* Connected: captions (editable iTT role), stickers/cards as Basic Titles, sound effects.
* Markers: chapter markers and to-do markers for zooms / camera pop-ups (apply them in FCP).
* Transitions: Cross Dissolve where the rendered video uses an xfade.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
from urllib.parse import quote
from xml.sax.saxutils import escape

from ..media import duration, ffmpeg
from ..timeline import chunk

FPS = 60


def _fr(t):
    return int(round(t * FPS))


def _ft(n):
    return f"{n}/{FPS}s" if n else "0s"


def _url(p):
    return "file://" + quote(os.path.abspath(p))


def _probe_video(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height", "-of", "csv=p=0", path]).decode().strip()
    w, h = out.split(",")[:2]
    return int(w), int(h)


def export(plan_path: str, spec_path: str, words_path: str, src: str, assets: str, out_path: str,
           mix_track: int = 0, project_name: str = "Resumen (editable)", event_name: str = "streamcut") -> str:
    plan = json.load(open(plan_path))
    spec = json.load(open(spec_path))
    words = json.load(open(words_path))
    out_dir = os.path.dirname(os.path.abspath(out_path))
    media = os.path.join(out_dir, "media")
    os.makedirs(media, exist_ok=True)
    mix = os.path.join(media, "audio_mix.m4a")
    if not os.path.exists(mix):
        ffmpeg("-i", src, "-map", f"0:a:{mix_track}", "-c", "copy", mix)
    vod_dur = duration(src)
    vw, vh = _probe_video(src)

    # ---------------- primary storyline
    clips, chapter_marks, trans_at, off = [], [], [], 0
    for c in plan["chapters"]:
        chapter_marks.append((off, c.get("title") or f"Capítulo {int(c['id'])}"))
        for it in c["items"]:
            if it["trans"]:
                trans_at.append(off)
            for a, b in it["segs"]:
                if it["kind"] == "insert":
                    s, d = 0, _fr(b - a)
                else:
                    s, d = _fr(a), _fr(b) - _fr(a)
                if d > 0:
                    clips.append({"kind": it["kind"], "name": it.get("name"), "start": s, "dur": d, "off": off,
                                  "anch": []})
                    off += d
    total = off

    def vod_to_tl(t):
        f = _fr(t)
        for c in clips:
            if c["kind"] == "vod" and c["start"] <= f < c["start"] + c["dur"]:
                return c["off"] + (f - c["start"])
        return None

    def snap(t, fwd=True):
        r = vod_to_tl(t)
        if r is not None:
            return r
        best = None
        for c in clips:
            if c["kind"] != "vod":
                continue
            if fwd and 0 < c["start"] - _fr(t) <= _fr(1.2):
                best = c["off"] if best is None else min(best, c["off"])
            if not fwd and 0 < _fr(t) - (c["start"] + c["dur"]) <= _fr(1.2):
                e = c["off"] + c["dur"]
                best = e if best is None else max(best, e)
        return best

    def attach(tl, xml):
        for c in clips:
            if c["off"] <= tl < c["off"] + c["dur"]:
                c["anch"].append(xml.replace("@OFF@", _ft(c["start"] + (tl - c["off"]))))
                return True
        return False

    # ---------------- captions
    ws = []
    for w in words:
        s = vod_to_tl(w["s"])
        if s is None:
            continue
        e = vod_to_tl(w["e"])
        ws.append({"w": w["w"], "s": s / FPS, "e": (e if (e is not None and e > s) else s + _fr(0.3)) / FPS})
    caps = [[_fr(c[0]["s"]), _fr(c[-1]["e"]), " ".join(x["w"] for x in c)]
            for c in chunk(sorted(ws, key=lambda x: x["s"]), max_words=6, max_chars=42, max_gap=0.5)]
    for i in range(len(caps) - 1):
        caps[i][1] = min(caps[i][1], caps[i + 1][0])
    n = 0
    for s, e, txt in caps:
        if e - s < 6:
            continue
        n += 1
        attach(s, f'<caption lane="1" offset="@OFF@" duration="{_ft(e - s)}" role="iTT?captionFormat=ITT.es">'
                  f'<text placement="top"><text-style ref="cs{n}">{escape(txt)}</text-style></text>'
                  f'<text-style-def id="cs{n}"><text-style font=".AppleSystemUIFont" fontSize="13" '
                  f'fontFace="Regular" fontColor="1 1 1 1" backgroundColor="0 0 0 1"/></text-style-def></caption>')

    # ---------------- effects
    sfx_files, lanes, nt = {}, [], 0

    def sfx_lane(s, e):
        for i, last in enumerate(lanes):
            if s >= last:
                lanes[i] = e
                return -(i + 2)
        lanes.append(e)
        return -(len(lanes) + 1)

    from .render import _sfx_path

    def add_sfx(s, name, vol=0.5, trim=None):
        p = _sfx_path(assets, name)
        sfx_files[name] = (p, duration(p))
        d = _fr(min(trim or sfx_files[name][1], sfx_files[name][1]))
        db = 20 * math.log10(max(vol, 1e-3))
        attach(s, f'<asset-clip ref="sfx_{name}" lane="{sfx_lane(s, s + d)}" offset="@OFF@" '
                  f'name="SFX {escape(name)}" start="0s" duration="{_ft(max(d, 1))}" audioRole="effects">'
                  f'<adjust-volume amount="{db:.1f}dB"/></asset-clip>')

    for e in spec.get("effects", []):
        t0 = e.get("t0", e.get("t"))
        s = snap(t0, True)
        if s is None:
            continue
        kind = e["kind"]
        if kind == "sfx":
            add_sfx(s, e["name"], e.get("vol", 0.5), e.get("trim"))
        elif kind in ("sticker", "card"):
            end = snap(e["t1"], False) or (s + _fr(e["t1"] - t0))
            end = end if end > s else s + _fr(1.5)
            nt += 1
            style = ('font="Poppins" fontSize="120" fontFace="Bold" fontColor="1 0.898 0 1" bold="1" '
                     'strokeColor="0 0 0 1" strokeWidth="-8" alignment="center"') if kind == "sticker" else \
                    ('font="Poppins" fontSize="64" fontFace="Bold Italic" fontColor="1 1 1 1" bold="1" italic="1" '
                     'strokeColor="0 0 0 1" strokeWidth="-4" alignment="center"')
            attach(s, f'<title ref="basic_title" lane="2" offset="@OFF@" name="{escape(e["text"])}" start="3600s" '
                      f'duration="{_ft(end - s)}"><text><text-style ref="tt{nt}">{escape(e["text"])}</text-style>'
                      f'</text><text-style-def id="tt{nt}"><text-style {style}/></text-style-def></title>')
        elif kind in ("zoom", "cam"):
            end = snap(e["t1"], False) or (s + _fr(e["t1"] - t0))
            label = e.get("label") or ("ZOOM" if kind == "zoom" else "CÁMARA EN GRANDE (reacción)")
            attach(s, f'<marker start="@OFF@" duration="{_ft(max(end - s, 1))}" value="{escape(label)}" completed="0"/>')
    for e in spec.get("todo_markers", []):
        s = snap(e["t"], True) or snap(e["t"], False)
        if s is not None:
            attach(min(s, total - 1), f'<marker start="@OFF@" duration="1/60s" value="{escape(e["text"])}" completed="0"/>')
    for tl, title in chapter_marks:
        attach(tl, f'<chapter-marker start="@OFF@" duration="1/60s" value="{escape(title)}" posterOffset="0s"/>')
    # the rendered summary plays a whoosh 0.15 s before every transition: same here
    whoosh = spec.get("whoosh", "whoosh")
    try:
        _sfx_path(assets, whoosh)
    except FileNotFoundError:
        whoosh = None
    for tl in trans_at:
        attach(tl, '<marker start="@OFF@" duration="1/60s" value="TRANSICIÓN + whoosh"/>')
        if whoosh:
            add_sfx(max(tl - _fr(0.15), 0), whoosh)

    # ---------------- resources
    res = [
        '<format id="r1" name="FFVideoFormat1080p60" frameDuration="1/60s" width="1920" height="1080" '
        'colorSpace="1-1-1 (Rec. 709)"/>',
        f'<format id="r_vod" frameDuration="1/60s" width="{vw}" height="{vh}" colorSpace="1-1-1 (Rec. 709)"/>',
        f'<asset id="vod" name="{escape(os.path.basename(src))}" start="0s" duration="{_ft(_fr(vod_dur))}" '
        f'hasVideo="1" format="r_vod" videoSources="1" hasAudio="1" audioSources="1" audioChannels="2" '
        f'audioRate="48000"><media-rep kind="original-media" src="{_url(src)}"/></asset>',
        f'<asset id="mix" name="Audio mix" start="0s" duration="{_ft(_fr(vod_dur))}" hasAudio="1" audioSources="1" '
        f'audioChannels="2" audioRate="48000"><media-rep kind="original-media" src="{_url(mix)}"/></asset>',
        '<effect id="basic_title" name="Basic Title" '
        'uid=".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti"/>',
        '<effect id="xdiss" name="Cross Dissolve" uid="FxPlug:4731E73A-8DAC-4113-9A30-AE85B1761265"/>',
    ]
    for name, ins in plan.get("inserts", {}).items():
        p = ins["file"] if os.path.isabs(ins["file"]) else os.path.join(assets, ins["file"])
        iw, ih = _probe_video(p)
        res.append(f'<format id="r_ins_{name}" frameDuration="1/60s" width="{iw}" height="{ih}"/>')
        res.append(f'<asset id="ins_{name}" name="{escape(name)}" start="0s" duration="{_ft(_fr(duration(p)))}" '
                   f'hasVideo="1" format="r_ins_{name}" videoSources="1" hasAudio="1" audioSources="1" '
                   f'audioChannels="2" audioRate="48000"><media-rep kind="original-media" src="{_url(p)}"/></asset>')
    for name, (p, d) in sfx_files.items():
        res.append(f'<asset id="sfx_{name}" name="{escape(name)}" start="0s" duration="{_ft(max(_fr(d), 1))}" '
                   f'hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000">'
                   f'<media-rep kind="original-media" src="{_url(p)}"/></asset>')

    spine, td, tset = [], 24, set(trans_at)
    for c in clips:
        if c["off"] in tset and spine:
            spine.append(f'<transition name="Cross Dissolve" offset="{_ft(c["off"] - td // 2)}" duration="{_ft(td)}">'
                         f'<filter-video ref="xdiss" name="Cross Dissolve"/></transition>')
        anchors = [a for a in c["anch"] if not a.startswith(("<marker", "<chapter-marker"))]
        marks = [a for a in c["anch"] if a.startswith(("<marker", "<chapter-marker"))]
        inner = "".join(anchors) + "".join(marks)   # DTD order: anchored items, then markers
        if c["kind"] == "vod":
            spine.append(f'<video ref="vod" offset="{_ft(c["off"])}" name="VOD" start="{_ft(c["start"])}" '
                         f'duration="{_ft(c["dur"])}"><audio ref="mix" lane="-1" offset="{_ft(c["start"])}" '
                         f'name="Audio" start="{_ft(c["start"])}" duration="{_ft(c["dur"])}" role="dialogue"/>'
                         f'{inner}</video>')
        else:
            spine.append(f'<asset-clip ref="ins_{c["name"]}" offset="{_ft(c["off"])}" name="{escape(c["name"])}" '
                         f'start="0s" duration="{_ft(c["dur"])}" audioRole="effects">{inner}</asset-clip>')

    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.10">\n<resources>\n'
           + "\n".join(res) + f'\n</resources>\n<library>\n<event name="{escape(event_name)}">\n'
           f'<project name="{escape(project_name)}">\n<sequence format="r1" duration="{_ft(total)}" tcStart="0s" '
           'tcFormat="NDF" audioLayout="stereo" audioRate="48k">\n<spine>\n' + "\n".join(spine) +
           '\n</spine>\n</sequence>\n</project>\n</event>\n</library>\n</fcpxml>\n')
    open(out_path, "w").write(xml)
    print(f"FCPXML: {len(clips)} clips, {n} captions, {nt} titles, {len(trans_at)} transitions, "
          f"{total / FPS:.1f}s -> {out_path}")
    return out_path
