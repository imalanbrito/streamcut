"""Export a summary EDL as an editable Final Cut Pro project (FCPXML 1.10).

* Primary storyline: video from the original recording (no audio components, so OBS's extra
  tracks don't play on top of each other) with its slice of the main mix connected below.
* Connected: captions (editable iTT role), stickers/cards as Basic Titles, sound effects.
* Markers: chapter markers and to-do markers for zooms / camera pop-ups (apply them in FCP).
* Transitions: Cross Dissolve where the rendered video uses an xfade.
"""
from __future__ import annotations

import os
import re
import subprocess
from urllib.parse import quote
from xml.sax.saxutils import escape

from ..files import read_json, replacing, write_text
from ..media import duration, ffmpeg
from . import timeline_model

FPS = 60


def _fr(t):
    return int(round(t * FPS))


def _ft(n):
    return f"{n}/{FPS}s" if n else "0s"


def _url(p):
    return "file://" + quote(os.path.abspath(p))


def _attr(text) -> str:
    """Text inside a double-quoted attribute (a chapter title may have quotes)."""
    return escape(str(text), {'"': "&quot;"})


def _id(prefix: str, name: str) -> str:
    """A valid XML id for a sound effect or insert: they are named by people ("vine boom")."""
    return prefix + re.sub(r"[^A-Za-z0-9_.-]", lambda m: f"_{ord(m.group()):x}_", name)


def _probe_video(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height", "-of", "csv=p=0", path]).decode().strip()
    w, h = out.split(",")[:2]
    return int(w), int(h)


def sfx_resolver(assets: str):
    """name -> (path, seconds) for timeline_model.build, from the assets folder."""
    from .render import _sfx_path
    cache: dict = {}

    def resolve(name):
        if name not in cache:
            path = _sfx_path(assets, name)
            cache[name] = (path, duration(path))
        return cache[name]
    return resolve


def load_timeline(plan_path: str, spec_path: str, words_path: str, assets: str) -> timeline_model.Timeline:
    return timeline_model.build(read_json(plan_path), read_json(spec_path),
                                read_json(words_path), sfx_resolver(assets), FPS)


def extract_mix(src: str, out_dir: str, mix_track: int = 0) -> str:
    media = os.path.join(out_dir, "media")
    os.makedirs(media, exist_ok=True)
    mix = os.path.join(media, "audio_mix.m4a")
    if not os.path.exists(mix):
        with replacing(mix) as tmp:
            ffmpeg("-i", src, "-map", f"0:a:{mix_track}", "-c", "copy", tmp)
    return mix


def export(plan_path: str, spec_path: str, words_path: str, src: str, assets: str, out_path: str,
           mix_track: int = 0, project_name: str = "Summary (editable)", event_name: str = "streamcut") -> str:
    from .. import creator
    plan = read_json(plan_path)
    tl = load_timeline(plan_path, spec_path, words_path, assets)
    mix = extract_mix(src, os.path.dirname(os.path.abspath(out_path)), mix_track)
    vod_dur = duration(src)
    vw, vh = _probe_video(src)
    xml = to_fcpxml(tl, src, mix, vod_dur, (vw, vh), plan.get("inserts", {}), assets, project_name, event_name,
                    creator.load().get("language") or "en")
    write_text(out_path, xml)
    print(f"FCPXML: {len(tl.pieces)} clips, {len(tl.captions)} captions, {len(tl.titles)} titles, "
          f"{len(tl.transitions)} transitions, {tl.total / FPS:.1f}s -> {out_path}")
    return out_path


def _anchor_xml(item, rel: str, n_cap: dict, n_title: dict, lang: str) -> str:
    """One item hanging from a main-track clip; `rel` is its position in that clip's source time."""
    tm = timeline_model
    if isinstance(item, tm.Caption):
        n = n_cap[id(item)]
        return (f'<caption lane="1" offset="{rel}" duration="{_ft(item.dur)}" role="iTT?captionFormat=ITT.{lang}">'
                f'<text placement="top"><text-style ref="cs{n}">{escape(item.text)}</text-style></text>'
                f'<text-style-def id="cs{n}"><text-style font=".AppleSystemUIFont" fontSize="13" '
                f'fontFace="Regular" fontColor="1 1 1 1" backgroundColor="0 0 0 1"/></text-style-def></caption>')
    if isinstance(item, tm.Sfx):
        return (f'<asset-clip ref="{_id("sfx_", item.name)}" lane="{-(item.lane + 1)}" offset="{rel}" '
                f'name="SFX {_attr(item.name)}" start="0s" duration="{_ft(item.dur)}" audioRole="effects">'
                f'<adjust-volume amount="{item.db:.1f}dB"/></asset-clip>')
    if isinstance(item, tm.Title):
        n = n_title[id(item)]
        style = ('font="Poppins" fontSize="120" fontFace="Bold" fontColor="1 0.898 0 1" bold="1" '
                 'strokeColor="0 0 0 1" strokeWidth="-8" alignment="center"') if item.style == "sticker" else \
                ('font="Poppins" fontSize="64" fontFace="Bold Italic" fontColor="1 1 1 1" bold="1" italic="1" '
                 'strokeColor="0 0 0 1" strokeWidth="-4" alignment="center"')
        return (f'<title ref="basic_title" lane="2" offset="{rel}" name="{_attr(item.text)}" start="3600s" '
                f'duration="{_ft(item.dur)}"><text><text-style ref="tt{n}">{escape(item.text)}</text-style>'
                f'</text><text-style-def id="tt{n}"><text-style {style}/></text-style-def></title>')
    if item.kind == "chapter":
        return f'<chapter-marker start="{rel}" duration="1/60s" value="{_attr(item.text)}" posterOffset="0s"/>'
    if item.kind == "note":
        return f'<marker start="{rel}" duration="1/60s" value="{_attr(item.text)}"/>'
    return f'<marker start="{rel}" duration="{_ft(item.dur)}" value="{_attr(item.text)}" completed="0"/>'


def to_fcpxml(tl, src: str, mix: str, vod_dur: float, vod_size: tuple, inserts: dict, assets: str,
              project_name: str, event_name: str, lang: str = "en") -> str:
    """`lang`: language of the captions (their iTT role)."""
    vw, vh = vod_size
    n_cap = {id(c): i + 1 for i, c in enumerate(tl.captions)}
    n_title = {id(t): i + 1 for i, t in enumerate(tl.titles)}
    anch: dict = {id(p): [] for p in tl.pieces}
    for item in tl.anchored():
        p = tl.piece_at(item.offset)
        if p is not None:
            anch[id(p)].append(_anchor_xml(item, _ft(p.src_in + (item.offset - p.offset)), n_cap, n_title, lang))

    res = [
        '<format id="r1" name="FFVideoFormat1080p60" frameDuration="1/60s" width="1920" height="1080" '
        'colorSpace="1-1-1 (Rec. 709)"/>',
        f'<format id="r_vod" frameDuration="1/60s" width="{vw}" height="{vh}" colorSpace="1-1-1 (Rec. 709)"/>',
        f'<asset id="vod" name="{_attr(os.path.basename(src))}" start="0s" duration="{_ft(_fr(vod_dur))}" '
        f'hasVideo="1" format="r_vod" videoSources="1" hasAudio="1" audioSources="1" audioChannels="2" '
        f'audioRate="48000"><media-rep kind="original-media" src="{_url(src)}"/></asset>',
        f'<asset id="mix" name="Audio mix" start="0s" duration="{_ft(_fr(vod_dur))}" hasAudio="1" audioSources="1" '
        f'audioChannels="2" audioRate="48000"><media-rep kind="original-media" src="{_url(mix)}"/></asset>',
        '<effect id="basic_title" name="Basic Title" '
        'uid=".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti"/>',
        '<effect id="xdiss" name="Cross Dissolve" uid="FxPlug:4731E73A-8DAC-4113-9A30-AE85B1761265"/>',
    ]
    for name, ins in inserts.items():
        p = ins["file"] if os.path.isabs(ins["file"]) else os.path.join(assets, ins["file"])
        iw, ih = _probe_video(p)
        res.append(f'<format id="{_id("r_ins_", name)}" frameDuration="1/60s" width="{iw}" height="{ih}"/>')
        res.append(f'<asset id="{_id("ins_", name)}" name="{_attr(name)}" start="0s" duration="{_ft(_fr(duration(p)))}" '
                   f'hasVideo="1" format="{_id("r_ins_", name)}" videoSources="1" hasAudio="1" audioSources="1" '
                   f'audioChannels="2" audioRate="48000"><media-rep kind="original-media" src="{_url(p)}"/></asset>')
    for name, (p, d) in tl.sfx_files.items():
        res.append(f'<asset id="{_id("sfx_", name)}" name="{_attr(name)}" start="0s" duration="{_ft(max(_fr(d), 1))}" '
                   f'hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000">'
                   f'<media-rep kind="original-media" src="{_url(p)}"/></asset>')

    spine, td, tset = [], 24, set(tl.transitions)
    for p in tl.pieces:
        if p.offset in tset and spine:
            spine.append(f'<transition name="Cross Dissolve" offset="{_ft(p.offset - td // 2)}" duration="{_ft(td)}">'
                         f'<filter-video ref="xdiss" name="Cross Dissolve"/></transition>')
        items = anch[id(p)]
        anchors = [a for a in items if not a.startswith(("<marker", "<chapter-marker"))]
        marks = [a for a in items if a.startswith(("<marker", "<chapter-marker"))]
        inner = "".join(anchors) + "".join(marks)   # DTD order: anchored items, then markers
        if p.kind == "vod":
            spine.append(f'<video ref="vod" offset="{_ft(p.offset)}" name="VOD" start="{_ft(p.src_in)}" '
                         f'duration="{_ft(p.dur)}"><audio ref="mix" lane="-1" offset="{_ft(p.src_in)}" '
                         f'name="Audio" start="{_ft(p.src_in)}" duration="{_ft(p.dur)}" role="dialogue"/>'
                         f'{inner}</video>')
        else:
            spine.append(f'<asset-clip ref="{_id("ins_", p.name)}" offset="{_ft(p.offset)}" name="{_attr(p.name)}" '
                         f'start="0s" duration="{_ft(p.dur)}" audioRole="effects">{inner}</asset-clip>')

    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.10">\n<resources>\n'
            + "\n".join(res) + f'\n</resources>\n<library>\n<event name="{_attr(event_name)}">\n'
            f'<project name="{_attr(project_name)}">\n<sequence format="r1" duration="{_ft(tl.total)}" tcStart="0s" '
            'tcFormat="NDF" audioLayout="stereo" audioRate="48k">\n<spine>\n' + "\n".join(spine) +
            '\n</spine>\n</sequence>\n</project>\n</event>\n</library>\n</fcpxml>\n')
