#!/usr/bin/env python3
"""Final Cut Pro project (FCPXML 1.10) for the v2 summary.

Primary storyline: video from the original VOD (no audio components, to avoid the 6 OBS tracks),
each clip with its slice of the main audio mix connected below. Meme clip inline.
Connected: captions (editable, Spanish iTT), stickers/cards as Basic Titles, sound effects.
Markers: chapter markers, to-do markers for zooms, camera pop-ups and voice-over/drawing slots.
"""
import os, json, re, sys, subprocess, math
from urllib.parse import quote
from xml.sax.saxutils import escape

EDL, WORDS, BUILD, OUT = sys.argv[1:5]
E = json.load(open(EDL)); W = json.load(open(WORDS))
ns = {}
_argv = sys.argv; sys.argv = [BUILD, WORDS, "/dev/null"]
exec(open(BUILD).read().split("plan = {")[0], ns)
sys.argv = _argv; W = ns["W"]        # EFFECTS, chunk(), constants
EFFECTS = ns["EFFECTS"]; chunk = ns["chunk"]

FPS = 60
def fr(t): return int(round(t * FPS))
def ft(n): return f"{n}/{FPS}s" if n else "0s"

HOME = os.path.expanduser("~/Desktop")  # adjust: folder where the VOD and the media/ folder live
ASSETS = "assets"  # folder with sfx_*.wav
def url(p): return "file://" + quote(p)
VOD = f"{HOME}/2026-11-18 22-21-32.mp4"
MEDIA = f"{HOME}/Clips stream 2026-11-19/Final Cut/media"
VOD_DUR = 7052.7; MEME_DUR = 2.2

SFX_DUR = {}
for name in sorted({e[3][0] for e in EFFECTS if e[0] == "sfx"} | {"whoosh"}):
    d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                       "csv=p=0", f"{ASSETS}/sfx_{name}.wav"]).decode())
    SFX_DUR[name] = d

# ---------------------------------------------------------------- primary storyline
clips = []      # dict(kind, start(frames, source), dur(frames), off(frames, timeline))
chapter_marks = []
TITLES = ["Intro y el TikTok que pegó", "Persecución de Arnold", "Gym y la casa para Lucía", "Rumbo al tacón", "Dentro del tacón",
          "Pobre y mexicano", "Pintando la casa y el gym", "De pobre a armado", "Buceo y el tiburón", "Arreglando la casa", "Náufrago"]
off = 0; trans_at = []
for ci, c in enumerate(E["chapters"]):
    chapter_marks.append((off, TITLES[ci]))
    for it in c["items"]:
        if it["trans"]:
            trans_at.append(off)
        for a, b in it["segs"]:
            if it["kind"] == "meme":
                s, d = 0, fr(b - a)
            else:
                s, d = fr(a), fr(b) - fr(a)
            if d <= 0:
                continue
            clips.append({"kind": it["kind"], "start": s, "dur": d, "off": off, "anch": []})
            off += d
TOTAL = off


def vod_to_tl(t):
    f = fr(t)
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
        if fwd and 0 < c["start"] - fr(t) <= fr(1.2):
            best = c["off"] if best is None else min(best, c["off"])
        if not fwd and 0 < fr(t) - (c["start"] + c["dur"]) <= fr(1.2):
            e = c["off"] + c["dur"]; best = e if best is None else max(best, e)
    return best


def attach(tl, xml):
    """attach an anchored element at timeline frame tl to the spine clip containing it"""
    for c in clips:
        if c["off"] <= tl < c["off"] + c["dur"]:
            local = c["start"] + (tl - c["off"])
            c["anch"].append(xml.replace("@OFF@", ft(local)))
            return True
    return False


# ---------------------------------------------------------------- captions (phrase level)
ws = []
for w in W:
    s = vod_to_tl(w["s"])
    if s is None:
        continue
    e = vod_to_tl(w["e"]); e = e if (e is not None and e > s) else s + fr(0.3)
    ws.append({"w": w["w"], "s": s / FPS, "e": e / FPS})
ws.sort(key=lambda x: x["s"])
caps = []
for ch_ in chunk(ws, max_words=6, max_chars=42, max_gap=0.5):
    caps.append([fr(ch_[0]["s"]), fr(ch_[-1]["e"]), " ".join(x["w"] for x in ch_)])
for i in range(len(caps) - 1):
    caps[i][1] = min(caps[i][1], caps[i + 1][0])
nts = 0
for s, e, txt in caps:
    if e - s < 6:
        continue
    nts += 1
    attach(s, f'<caption lane="1" offset="@OFF@" duration="{ft(e-s)}" role="iTT?captionFormat=ITT.es">'
              f'<text placement="top"><text-style ref="cs{nts}">{escape(txt)}</text-style></text>'
              f'<text-style-def id="cs{nts}"><text-style font=".AppleSystemUIFont" fontSize="13" fontFace="Regular" '
              f'fontColor="1 1 1 1" backgroundColor="0 0 0 1"/></text-style-def></caption>')

# ---------------------------------------------------------------- effects
ZNAME = {}
for k, v in ns.items():
    if k.startswith("Z_"):
        ZNAME[v] = k[2:].lower()
nt = 0; sfx_lanes = []
def sfx_lane(s, e):
    for i, last in enumerate(sfx_lanes):
        if s >= last:
            sfx_lanes[i] = e; return -(i + 2)
    sfx_lanes.append(e); return -(len(sfx_lanes) + 1)

for kind, t0, t1, data in EFFECTS:
    s = snap(t0, True)
    if s is None:
        continue
    if kind == "sfx":
        name, vol, trim = data
        d = fr(min(trim or SFX_DUR[name], SFX_DUR[name]))
        db = 20 * math.log10(vol)
        lane = sfx_lane(s, s + d)
        attach(s, f'<asset-clip ref="sfx_{name}" lane="{lane}" offset="@OFF@" name="SFX {name}" start="0s" '
                  f'duration="{ft(d)}" audioRole="effects"><adjust-volume amount="{db:.1f}dB"/></asset-clip>')
    elif kind in ("sticker", "card"):
        e = snap(t1, False) or (s + fr(t1 - t0))
        if e <= s:
            e = s + fr(1.5)
        nt += 1
        if kind == "sticker":
            style = ('font="Poppins" fontSize="120" fontFace="Bold" fontColor="1 0.898 0 1" bold="1" '
                     'strokeColor="0 0 0 1" strokeWidth="-8" alignment="center"')
        else:
            style = ('font="Poppins" fontSize="64" fontFace="Bold Italic" fontColor="1 1 1 1" bold="1" italic="1" '
                     'strokeColor="0 0 0 1" strokeWidth="-4" alignment="center"')
        attach(s, f'<title ref="basic_title" lane="2" offset="@OFF@" name="{escape(data)}" start="3600s" duration="{ft(e-s)}">'
                  f'<text><text-style ref="tt{nt}">{escape(data)}</text-style></text>'
                  f'<text-style-def id="tt{nt}"><text-style {style}/></text-style-def></title>')
    elif kind in ("zoom", "cam"):
        e = snap(t1, False) or (s + fr(t1 - t0))
        NICE = {"link1": "Link (Nenuco)", "mido": "Mido", "link2": "Link", "girl": "la chica de los Bombchus",
                "talon": "Talon", "win": "Ganondorf", "impa": "Impa", "center": "la escena"}
        label = (f"ZOOM a {NICE.get(ZNAME.get(tuple(data), ''), 'la escena')}" if kind == "zoom"
                 else "CÁMARA EN GRANDE (reacción)")
        attach(s, f'<marker start="@OFF@" duration="{ft(max(e-s,1))}" value="{escape(label)}" completed="0"/>')

VO = [] and [(657.4, "VO 01: después del 'faaa durísimo'"), (850.0, "VO 02: Link despertando"),
      (1588.7, "DIBUJO 03: Mido"), (2334.0, "VO 04: puzle 2-3-1"), (2829.5, "DIBUJO 05: victoria vs Gohma"),
      (3317.5, "VO 06: muerte del Árbol Deku"), (4760.5, "DIBUJO 07: Talon / Mario"),
      (5306.7, "VO 08: Ganondorf side eye"), (5725.0, "VO 09: cierre")]
for t, label in VO:
    s = snap(t, True) or snap(t, False)
    if s is not None:
        attach(min(s, TOTAL - 1), f'<marker start="@OFF@" duration="1/60s" value="{escape(label)}" completed="0"/>')
for tl, title in chapter_marks:
    attach(tl, f'<chapter-marker start="@OFF@" duration="1/60s" value="{escape(title)}" posterOffset="0s"/>')
for tl in trans_at:
    attach(tl, '<marker start="@OFF@" duration="1/60s" value="TRANSICIÓN + whoosh"/>')

# ---------------------------------------------------------------- XML
res = [
 '<format id="r1" name="FFVideoFormat1080p60" frameDuration="1/60s" width="1920" height="1080" colorSpace="1-1-1 (Rec. 709)"/>',
 '<format id="r_vod" frameDuration="1/60s" width="1920" height="1080" colorSpace="1-1-1 (Rec. 709)"/>',
 '<format id="r_meme" frameDuration="1/24s" width="1280" height="720"/>',
 f'<asset id="vod" name="VOD 2026-11-19" start="0s" duration="{ft(fr(VOD_DUR))}" hasVideo="1" format="r_vod" '
 f'videoSources="1" hasAudio="1" audioSources="6" audioChannels="2" audioRate="48000">'
 f'<media-rep kind="original-media" src="{url(VOD)}"/></asset>',
 f'<asset id="mix" name="Audio mezcla stream" start="0s" duration="{ft(fr(VOD_DUR))}" hasAudio="1" audioSources="1" '
 f'audioChannels="2" audioRate="48000"><media-rep kind="original-media" src="{url(MEDIA + "/audio_mezcla_stream.m4a")}"/></asset>',
 f'<asset id="meme" name="Meme Es hermoso" start="0s" duration="{ft(fr(MEME_DUR))}" hasVideo="1" format="r_meme" '
 f'videoSources="1" hasAudio="1" audioSources="1" audioChannels="2" audioRate="44100">'
 f'<media-rep kind="original-media" src="{url(MEDIA + "/meme_es_hermoso.mp4")}"/></asset>',
 '<effect id="basic_title" name="Basic Title" uid=".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti"/>',
 '<effect id="xdiss" name="Cross Dissolve" uid="FxPlug:4731E73A-8DAC-4113-9A30-AE85B1761265"/>',
]
for name, d in SFX_DUR.items():
    res.append(f'<asset id="sfx_{name}" name="sfx_{name}" start="0s" duration="{ft(max(fr(d),1))}" hasAudio="1" '
               f'audioSources="1" audioChannels="2" audioRate="48000">'
               f'<media-rep kind="original-media" src="{url(MEDIA + "/sfx/sfx_" + name + ".wav")}"/></asset>')

spine = []
TD = 24   # transition length in frames (0.4 s)
tset = set(trans_at)
for c in clips:
    if c["off"] in tset and spine:
        spine.append(f'<transition name="Cross Dissolve" offset="{ft(c["off"] - TD//2)}" duration="{ft(TD)}">'
                     f'<filter-video ref="xdiss" name="Cross Dissolve"/></transition>')
    # DTD order: anchored items first, then markers
    anchors = [a for a in c["anch"] if not a.startswith(("<marker", "<chapter-marker"))]
    marks = [a for a in c["anch"] if a.startswith(("<marker", "<chapter-marker"))]
    inner = "".join(anchors) + "".join(marks)
    if c["kind"] == "vod":
        spine.append(f'<video ref="vod" offset="{ft(c["off"])}" name="VOD" start="{ft(c["start"])}" duration="{ft(c["dur"])}">'
                     f'<audio ref="mix" lane="-1" offset="{ft(c["start"])}" name="Audio" start="{ft(c["start"])}" '
                     f'duration="{ft(c["dur"])}" role="dialogue"/>{inner}</video>')
    else:
        spine.append(f'<asset-clip ref="meme" offset="{ft(c["off"])}" name="Meme Es hermoso" start="0s" '
                     f'duration="{ft(c["dur"])}" audioRole="effects">{inner}</asset-clip>')

xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.10">\n<resources>\n'
       + "\n".join(res) + '\n</resources>\n<library>\n<event name="Stream GTA VI día 2 2026-11-19">\n'
       f'<project name="Resumen 2026-11-19 (editable)">\n<sequence format="r1" duration="{ft(TOTAL)}" tcStart="0s" tcFormat="NDF" '
       'audioLayout="stereo" audioRate="48k">\n<spine>\n' + "\n".join(spine) + '\n</spine>\n</sequence>\n</project>\n'
       '</event>\n</library>\n</fcpxml>\n')
open(OUT, "w").write(xml)
print("clips", len(clips), "captions", nts, "titles", nt, "transitions", len(trans_at),
      "duration", round(TOTAL / FPS, 2), "s", "sfx lanes", len(sfx_lanes))
