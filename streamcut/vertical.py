"""Vertical (9:16) clips for TikTok / Reels / Shorts.

Layouts, switched automatically from the microphone level ("dynamic cuts"):
  S  split: facecam on top, game below
  Z  split with a punch-in on the face (loud reactions)
  G  game full screen
  C  camera-only scenes (mode="cam"): face-tracked crop over a blurred copy of itself

Rendering is two-stage on purpose: every segment is first cut into its own intermediate file
with *both* video and audio forced to the exact same length (single-input seek), then the
pieces are concatenated. Cutting many segments in one ffmpeg graph drifts audio vs. video.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile

import numpy as np

from .config import Layout
from .faces import crop_x
from .media import ffmpeg, wav_levels
from .subtitles import vertical_ass
from .timeline import map_time, tighten

CAM_H = 834                  # height of the camera band in the split layout (1080 * 272/352)
GAME_H = 1920 - CAM_H


def auto_layout(levels: np.ndarray, step: float, dur: float, min_len=1.4, max_same=4.5) -> list:
    """Pick S / Z / G blocks from mic levels; break long runs so the clip keeps moving."""
    talk = levels > -45
    loud_thr = max(np.percentile(levels[talk], 85) if talk.any() else -20, -26)
    blocks, t = [], 0.0
    while t < dur - 0.05:
        i0, i1 = int(t / step), int(min(t + min_len, dur) / step)
        win = levels[i0:max(i1, i0 + 1)]
        if len(win) and (win > loud_thr).mean() > 0.3:
            lay = "Z"
        elif len(win) and (win > -45).mean() > 0.35:
            lay = "S"
        else:
            lay = "G"
        blocks.append([t, min(t + min_len, dur), lay])
        t += min_len
    merged = []
    for b in blocks:
        if merged and merged[-1][2] == b[2]:
            merged[-1][1] = b[1]
        else:
            merged.append(b)
    out = []
    for a, b, lay in merged:
        while b - a > max_same:
            alt = {"S": "G", "G": "S", "Z": "S"}[lay]
            out.append([a, a + max_same * 0.7, lay])
            out.append([a + max_same * 0.7, min(a + max_same * 0.7 + 1.6, b), alt])
            a = min(a + max_same * 0.7 + 1.6, b)
        if b - a > 0.05:
            out.append([a, b, lay])
    if out and out[0][2] == "G":
        out[0][2] = "S"                                     # open on the face (hook)
    return out


def _enable(blocks, names):
    p = [f"between(t,{a:.3f},{b:.3f})" for a, b, lay in blocks if lay in names]
    return "+".join(p) if p else "0"


def render_clip(src: str, clip: dict, words: list, mic_wav: str, out_dir: str, layout: Layout,
                faces: dict | None = None) -> str:
    """clip = {"id","name","segs":[[a,b],...], "keep":[idx], "sub_from":t, "mode":"cam"|None, "layout":[...]}"""
    segs = tighten(clip["segs"], words, clip.get("keep", []), clip.get("sub_from", 0))
    dur = sum(b - a for a, b in segs)
    cam_mode = clip.get("mode") == "cam"
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{clip['id']} - {clip['name']}.mp4")
    tmp = tempfile.mkdtemp(prefix=f"streamcut_{clip['id']}_")
    try:
        # subtitles in output time
        sub_from = clip.get("sub_from", 0)
        wout = []
        for w in words:
            if w["s"] < sub_from:
                continue
            s = map_time(w["s"], segs)
            if s is None:
                continue
            e = map_time(w["e"], segs)
            wout.append({"w": w["w"], "s": s, "e": e if (e is not None and e > s) else s + 0.3})
        ass = os.path.join(tmp, "subs.ass")
        open(ass, "w").write(vertical_ass(wout, layout.font, 1764 if cam_mode else CAM_H))

        blocks = clip.get("layout") or auto_layout(wav_levels(mic_wav, segs), 0.25, dur)

        # stage 1: exact-length pieces (camera mode: <=3.5 s pieces, each centred on the face)
        pieces = []
        for a, b in segs:
            n = max(1, int(np.ceil((b - a) / 3.5))) if cam_mode else 1
            for j in range(n):
                pieces.append((a + (b - a) * j / n, a + (b - a) * (j + 1) / n, j == 0, j == n - 1))
        lst = []
        for i, (a, b, first, last) in enumerate(pieces):
            f = os.path.join(tmp, f"{i:03d}.mkv")
            vf = "scale=2560:1440:flags=lanczos,"
            if cam_mode:
                x = crop_x(faces or {}, a, b, layout.cam_crop_w, clip.get("cam_x", 800))
                vf += f"crop={layout.cam_crop_w}:1440:{x}:0,"
            vf += f"fps=60,trim=duration={b - a:.3f}"
            af = "aformat=sample_fmts=s16:sample_rates=48000:channel_layouts=stereo"
            if first:
                af += ",afade=t=in:d=0.015"
            if last:
                af += f",afade=t=out:st={max(b - a - 0.025, 0):.3f}:d=0.025"
            ffmpeg("-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, "-map", "0:v:0",
                   "-map", f"0:a:{layout.audio_mix_track}", "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast",
                   "-crf", "12", "-af", af, "-c:a", "pcm_s16le", "-t", f"{b - a:.3f}", f)
            lst.append(f"file '{f}'")
        open(os.path.join(tmp, "list.txt"), "w").write("\n".join(lst) + "\n")

        # stage 2: layout, subtitles, loudness
        fc = "[0:v]setpts=PTS-STARTPTS[vc];[0:a]asetpts=PTS-STARTPTS[ac];"
        audio = (f"[ac]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
                 f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                 f"afade=t=out:st={max(dur - 0.25, 0):.3f}:d=0.25[aout]")
        tail = f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,ass={ass},format=yuv420p[vout];"
        if cam_mode:
            fc += ("[vc]split=2[ca][cb];[ca]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                   "boxblur=40:4,eq=brightness=-0.12[bg];[cb]scale=1080:1296:flags=lanczos[fg];"
                   "[bg][fg]overlay=0:312,setsar=1," + tail + audio)
        else:
            cw, ch, cx, cy = layout.cam
            gw, gh, gx, gy = layout.game_full
            sw, sh, sx, sy = layout.game_split
            zw, zh = int(cw * 0.74) // 2 * 2, int(ch * 0.74) // 2 * 2
            zx, zy = cx + (cw - zw) // 2, cy + int((ch - zh) * 0.3)
            fc += (f"[vc]split=4[x1][x2][x3][x4];"
                   f"[x1]crop={gw}:{gh}:{gx}:{gy},scale=1080:1920:flags=lanczos,setsar=1[G];"
                   f"[x2]crop={cw}:{ch}:{cx}:{cy},scale=1080:{CAM_H}:flags=lanczos[cam];"
                   f"[x3]crop={sw}:{sh}:{sx}:{sy},scale=1080:{GAME_H}:flags=lanczos[gs];"
                   f"[cam][gs]vstack,setsar=1,split=2[S][S2];"
                   f"[x4]crop={zw}:{zh}:{zx}:{zy},scale=1080:{CAM_H}:flags=lanczos[zc];"
                   f"[S2][zc]overlay=0:0[Z];"
                   f"[G][S]overlay=0:0:enable='{_enable(blocks, 'S')}'[GS];"
                   f"[GS][Z]overlay=0:0:enable='{_enable(blocks, 'Z')}'[L];"
                   f"[L]drawbox=x=0:y={CAM_H - 3}:w=1080:h=6:color=white@0.9:t=fill:"
                   f"enable='{_enable(blocks, 'SZ')}'," + tail + audio)
        script = os.path.join(tmp, "graph.txt")
        open(script, "w").write(fc)
        ffmpeg("-f", "concat", "-safe", "0", "-i", os.path.join(tmp, "list.txt"), "-filter_complex_script", script,
               "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-profile:v", "high", "-r", "60", "-g", "120", "-c:a", "aac", "-b:a", "192k",
               "-movflags", "+faststart", out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def render_all(clips_json: str, out_dir: str, layout: Layout, only: list | None = None) -> list:
    """clips.json: {"src","mic_wav","words","faces"(optional),"clips":[...]}"""
    cfg = json.load(open(clips_json))
    words = json.load(open(cfg["words"]))
    faces = json.load(open(cfg["faces"])) if cfg.get("faces") and os.path.exists(cfg["faces"]) else {}
    faces = {float(k): v for k, v in faces.items()}
    done = []
    for clip in cfg["clips"]:
        if only and clip["id"] not in only:
            continue
        done.append(render_clip(cfg["src"], clip, words, cfg["mic_wav"], out_dir, layout, faces))
        print("ok", done[-1])
    return done
