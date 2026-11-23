#!/usr/bin/env python3
"""Render one vertical clip (1080x1920) from the 2560x1440 VOD.

make_clip.py CLIPS_JSON CLIP_ID OUT_DIR
clips.json: {"src":..., "mic_wav":..., "words":..., "font":..., "clips":[
   {"id":"01", "name":"...", "segs":[[a,b],...], "sub_from": optional abs time}]}
Segments are jump-cut together. Layout switches automatically from mic level:
  Z = split + zoom on face (loud reaction), S = split (talking), G = game full.
"""
import json, sys, subprocess, wave, re
import numpy as np

CAM = (358, 276, 60, 662)
GAME_FULL = (810, 1440, 875, 0)
GAME_SPLIT = (1432, 1440, 564, 0)
CAM_H = 834
GAME_H = 1920 - CAM_H
PRE = 3.0

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,1,0,0,0,100,100,1,0,1,8,4,5,40,40,0,1
Style: Hook,{font},86,&H00FFFFFF,&H00FFFFFF,&H28000000,&H28000000,1,0,0,0,100,100,0,0,3,14,0,8,50,50,40,1
Style: Game,{font},48,&H00FFFFFF,&H00FFFFFF,&H60000000,&H60000000,1,1,0,0,100,100,0,0,3,10,0,2,70,70,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
YELLOW = r"{\c&H00E5FF&}"
WHITE = r"{\c&HFFFFFF&}"


def ts(t):
    t = max(t, 0)
    return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"


def map_time(t, segs):
    """absolute VOD time -> output time (None if outside segments)"""
    off = 0.0
    for a, b in segs:
        if a <= t <= b:
            return off + (t - a)
        off += b - a
    return None


def mic_levels(wav, segs, step=0.25):
    w = wave.open(wav); sr = w.getframerate()
    out = []
    for a, b in segs:
        w.setpos(int(a * sr)); n = int((b - a) * sr)
        x = np.frombuffer(w.readframes(n), np.int16).astype(np.float32) / 32768
        k = int(step * sr); m = len(x) // k
        if m:
            x = x[:m * k].reshape(m, k)
            out += list(20 * np.log10(np.sqrt((x ** 2).mean(1)) + 1e-9))
    return np.array(out), step


def auto_layout(levels, step, dur, min_len=1.4, max_same=4.5):
    talk = levels > -45
    loud_thr = max(np.percentile(levels[talk], 85) if talk.any() else -20, -26)
    blocks = []
    t = 0.0
    while t < dur - 0.05:
        i0, i1 = int(t / step), int(min(t + min_len, dur) / step)
        win = levels[i0:max(i1, i0 + 1)]
        if (win > loud_thr).mean() > 0.3:
            lay = "Z"
        elif (win > -45).mean() > 0.35:
            lay = "S"
        else:
            lay = "G"
        blocks.append([t, min(t + min_len, dur), lay]); t += min_len
    # merge equal neighbours, break up long runs for dynamism
    merged = []
    for b in blocks:
        if merged and merged[-1][2] == b[2]:
            merged[-1][1] = b[1]
        else:
            merged.append(b)
    out = []
    for a, b, l in merged:
        while b - a > max_same:
            alt = {"S": "G", "G": "S", "Z": "S"}[l]
            out.append([a, a + max_same * 0.7, l]); out.append([a + max_same * 0.7, min(a + max_same * 0.7 + 1.6, b), alt])
            a = min(a + max_same * 0.7 + 1.6, b)
        if b - a > 0.05:
            out.append([a, b, l])
    out[0][2] = "S" if out[0][2] == "G" else out[0][2]   # open on the face (hook)
    return out


def chunk(words, max_words=3, max_chars=16, max_gap=0.6):
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or len(" ".join(x["w"] for x in cur + [w])) > max_chars
                    or w["s"] - cur[-1]["e"] > max_gap or re.search(r"[.!?]$", cur[-1]["w"])):
            out.append(cur); cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def make_ass(words, segs, font, sub_from, path, y=834, extra=(), hook=None):
    ws = []
    for w in words:
        if w["s"] < sub_from:
            continue
        s = map_time(w["s"], segs)
        if s is None:
            continue
        e = map_time(w["e"], segs)
        if e is None or e <= s:
            e = s + 0.3
        ws.append({"w": w["w"], "s": s, "e": e})
    ws.sort(key=lambda w: w["s"])
    lines = [HEADER.format(font=font)]
    pos = rf"{{\an5\pos(540,{y})}}"
    pop = r"{\fscx80\fscy80\t(0,100,\fscx100\fscy100)}"
    events = []
    for c in chunk(ws):
        toks = [re.sub(r"[.,;:]+$", "", w["w"]).upper() for w in c]
        for i, w in enumerate(c):
            s = w["s"]
            e = c[i + 1]["s"] if i + 1 < len(c) else max(w["e"], s + 0.3)
            if e <= s:
                continue
            txt = " ".join((YELLOW + t + WHITE) if j == i else t for j, t in enumerate(toks))
            events.append([s, e, f"{pos}{pop if i == 0 else ''}{txt}"])
    events.sort(key=lambda x: x[0])
    for k, ev in enumerate(events):          # never show two captions at once
        if k + 1 < len(events):
            ev[1] = min(ev[1], events[k + 1][0])
        if ev[1] - ev[0] >= 0.02:
            lines.append(f"Dialogue: 0,{ts(ev[0])},{ts(ev[1])},Cap,,0,0,0,,{ev[2]}")
    if hook:
        lines.append("Dialogue: 2,0:00:00.00,0:00:03.20,Hook,,0,0,0,,{\\an8\\pos(540,56)\\q0\\fad(0,250)\\fscx85\\fscy85\\t(0,140,\\fscx100\\fscy100)}" + hook)
    # game dialogue (second track, bottom): [abs_start, abs_end, speaker, text]
    off = 0.0
    for a, b in segs:
        for gs, ge, who, txt in extra:
            s0, e0 = max(gs, a), min(ge, b)
            if e0 - s0 > 0.3:
                col = {"LUCÍA": "&HB46EFF&", "JASON": "&HFFC86E&"}.get(who, "&HFFFFFF&")
                lines.append(f"Dialogue: 1,{ts(off + s0 - a)},{ts(off + e0 - a)},Game,,0,0,0,,{{\\an5\\pos(540,1814)\\q0}}{{\\c{col}}}{who}:{{\\c&HFFFFFF&}} {txt}")
        off += b - a
    open(path, "w").write("\n".join(lines) + "\n")


def tighten(segs, words, keep, sub_from, pad_in=0.12, pad_out=0.22, max_gap=0.9):
    """Cut dead air: each segment is trimmed to its speech and split at pauses > max_gap.
    Segments listed in `keep` (by index) are left untouched (gameplay moments)."""
    out = []
    for k, (a, b) in enumerate(segs):
        ws = [w for w in words if w["s"] >= a - 0.05 and w["e"] <= b + 0.3 and w["s"] < b and w["s"] >= sub_from - 0.05]
        if k in keep or not ws:
            out.append([a, b]); continue
        groups, cur = [], [ws[0]]
        for w in ws[1:]:
            if w["s"] - cur[-1]["e"] > max_gap:
                groups.append(cur); cur = []
            cur.append(w)
        groups.append(cur)
        for g in groups:
            s0 = max(a, g[0]["s"] - pad_in); e0 = min(b, g[-1]["e"] + pad_out)
            if e0 - s0 > 0.25:
                out.append([s0, e0])
    # merge segments that end up touching
    merged = []
    for a, b in out:
        if merged and 0 <= a - merged[-1][1] < 0.15:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def face_x(src, a, b, default):
    """x offset of an 810-wide crop centred on the face (positions pre-computed in faces.json)."""
    import os
    fj = os.path.join(os.path.dirname(os.path.abspath(__file__)), "faces.json")
    pts = {float(k): v for k, v in json.load(open(fj)).items()} if os.path.exists(fj) else {}
    xs = [v for t, v in pts.items() if a - 0.3 <= t <= b + 0.3]
    if not xs:
        return default
    cx = float(np.median(xs))
    return int(min(max(cx - 600, 0), 2560 - 1200)) // 2 * 2


def en(segs, names):
    p = [f"between(t,{a:.3f},{b:.3f})" for a, b, l in segs if l in names]
    return "+".join(p) if p else "0"


def main():
    cfg = json.load(open(sys.argv[1])); cid = sys.argv[2]; outdir = sys.argv[3]
    clip = next(c for c in cfg["clips"] if c["id"] == cid)
    words = json.load(open(cfg["words"]))
    segs = tighten(clip["segs"], words, clip.get("keep", []), clip.get("sub_from", 0))
    dur = sum(b - a for a, b in segs)
    print("segs", [[round(a, 2), round(b, 2)] for a, b in segs])
    base = f"{outdir}/{cid} - {clip['name']}"
    ass = f"/tmp/clip_{cid}.ass"
    cam_mode = clip.get("mode") == "cam"
    make_ass(words, segs, cfg["font"], clip.get("sub_from", 0), ass, y=1764 if cam_mode else 834, extra=clip.get("game_subs", []), hook=clip.get("hook"))
    lv, step = mic_levels(cfg["mic_wav"], segs)
    lay = clip.get("layout") or auto_layout(lv, step, dur)
    if clip.get("blur_ranges"):
        bo, off = [], 0.0
        for a, b in segs:
            if any(a < y1 and b > y0 for y0, y1 in clip["blur_ranges"]):
                bo.append((off, off + b - a))
            off += b - a
        lay = [[a, b, "S" if (l == "G" and any(a < q and b > p for p, q in bo)) else l] for a, b, l in lay]
    if clip.get("no_full_game"):
        lay = [[a, b, "S" if l == "G" else l] for a, b, l in lay]
    json.dump(lay, open(f"/tmp/clip_{cid}_layout.json", "w"))

    cw, ch, cx, cy = CAM; gw, gh, gx, gy = GAME_FULL; sw, sh, sx, sy = GAME_SPLIT
    zw, zh = int(cw * 0.74) // 2 * 2, int(ch * 0.74) // 2 * 2
    zx, zy = cx + (cw - zw) // 2, cy + int((ch - zh) * 0.85)
    # stage 1: cut each segment into its own intermediate (single-input seek = exact timestamps)
    tmp = f"/tmp/seg_{cid}"; subprocess.run(["mkdir", "-p", tmp])
    cam_mode = clip.get("mode") == "cam"
    # cam mode: split segments into <=3.5 s pieces, each cropped around the detected face
    pieces = []
    for a, b in segs:
        if cam_mode:
            n = max(1, int(np.ceil((b - a) / 3.5)))
            for j in range(n):
                pieces.append((a + (b - a) * j / n, a + (b - a) * (j + 1) / n, j == 0, j == n - 1))
        else:
            pieces.append((a, b, True, True))
    lst = []
    for i, (a, b, fi, fo) in enumerate(pieces):
        f = f"{tmp}/{i:02d}.mkv"
        vf = f"scale=2560:1440:flags=lanczos,fps=60,trim=duration={b-a:.3f}"
        if any(a < y1 and b > y0 for y0, y1 in clip.get("blur_ranges", [])):
            vf = vf.replace(",fps=60", ",split[m][c];[m]boxblur=40:4[bl];[c]crop=386:288:45:656[cc];[bl][cc]overlay=45:656,fps=60")
        if clip.get("mask_band"):
            y0, y1 = clip["mask_band"]
            vf = vf.replace(",fps=60", f",drawbox=x=0:y={y0}:w=2560:h={y1-y0}:color=black@0.85:t=fill,fps=60")
        if cam_mode:
            vf = f"scale=2560:1440:flags=lanczos,crop=1200:1440:{face_x(cfg['src'], a, b, clip.get('cam_x', 800))}:0,fps=60,trim=duration={b-a:.3f}"
        af = "aformat=sample_fmts=s16:sample_rates=48000:channel_layouts=stereo"
        if fi: af += ",afade=t=in:d=0.015"
        if fo: af += f",afade=t=out:st={max(b-a-0.025,0):.3f}:d=0.025"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b-a:.3f}",
                        "-i", cfg["src"], "-map", "0:v:0", "-map", f"0:a:{cfg.get('audio_track',0)}",
                        "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12",
                        "-af", af, "-c:a", "pcm_s16le", "-t", f"{b-a:.3f}", f], check=True)
        lst.append(f"file '{f}'")
    open(f"{tmp}/list.txt", "w").write("\n".join(lst) + "\n")
    inputs = ["-f", "concat", "-safe", "0", "-i", f"{tmp}/list.txt"]
    fc = "[0:v]setpts=PTS-STARTPTS[vc];[0:a]asetpts=PTS-STARTPTS[ac];"
    if cam_mode:
        fc += (f"[vc]split=2[ca][cb];[ca]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=40:4,eq=brightness=-0.12[bg];[cb]scale=1080:1296:flags=lanczos[fg];[bg][fg]overlay=0:312,setsar=1,"
               f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,ass={ass},format=yuv420p[vout];"
               f"[ac]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,afade=t=out:st={max(dur-0.25,0):.3f}:d=0.25[aout]")
        lay = [[0, dur, "C"]]
    else:
     fc += (
        f"[vc]split=4[x1][x2][x3][x4];"
        f"[x1]crop={gw}:{gh}:{gx}:{gy},scale=1080:1920:flags=lanczos,setsar=1[G];"
        f"[x2]crop={cw}:{ch}:{cx}:{cy},scale=1080:{CAM_H}:flags=lanczos[cam];"
        f"[x3]crop={sw}:{sh}:{sx}:{sy},scale=1080:{GAME_H}:flags=lanczos[gs];"
        f"[cam][gs]vstack,setsar=1,split=2[S][S2];"
        f"[x4]crop={zw}:{zh}:{zx}:{zy},scale=1080:{CAM_H}:flags=lanczos[zc];"
        f"[S2][zc]overlay=0:0[Z];"
        f"[G][S]overlay=0:0:enable='{en(lay,'S')}'[GS];"
        f"[GS][Z]overlay=0:0:enable='{en(lay,'Z')}'[L];"
        f"[L]drawbox=x=0:y={CAM_H-3}:w=1080:h=6:color=white@0.9:t=fill:enable='{en(lay,'SZ')}'[L2];"
        f"[L2]trim=duration={dur:.3f},setpts=PTS-STARTPTS,ass={ass},format=yuv420p[vout];"
        f"[ac]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,afade=t=out:st={max(dur-0.25,0):.3f}:d=0.25[aout]"
    )
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *inputs,
           "-filter_complex", fc, "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high",
           "-r", "60", "-g", "120", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", base + ".mp4"]
    subprocess.run(cmd, check=True)
    import shutil; shutil.rmtree(tmp, ignore_errors=True)
    print("OK", base + ".mp4", f"{dur:.1f}s", lay)


if __name__ == "__main__":
    main()
