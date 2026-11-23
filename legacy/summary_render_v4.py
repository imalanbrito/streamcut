#!/usr/bin/env python3
"""Render the v2 horizontal summary from edl.json (built in the cloud).

render_v2.py cut    EDL SRC ASSETS WORK CH
render_v2.py encode EDL SRC ASSETS WORK CH
render_v2.py final  EDL SRC ASSETS WORK OUT.mp4
"""
import json, os, subprocess, sys

mode, edl_f, src, assets, work = sys.argv[1:6]
E = json.load(open(edl_f)); T = E["T"]; LEAD = E["LEAD"]
CAM = (280, 208, 39, 497)          # facecam box (stream 2026-11-17 layout)


def run(cmd):
    subprocess.run(cmd, check=True)


def chap(cid):
    return next(c for c in E["chapters"] if c["id"] == cid)


def cut_piece(a, b, out):
    vf = f"scale=1920:1080:flags=lanczos,fps=60,trim=duration={b-a:.3f}"
    if any(a < y1 and b > y0 for y0, y1 in E.get("BLUR", [])):
        vf = vf.replace(",fps=60", ",split[m][c];[m]boxblur=30:3[bl];[c]crop=290:217:34:492[cc];[bl][cc]overlay=34:492,fps=60")
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b-a:.3f}", "-i", src,
         "-map", "0:v:0", "-map", "0:a:0",
         "-vf", vf,
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14",
         "-af", f"aformat=sample_fmts=s16:sample_rates=48000:channel_layouts=stereo,"
                f"afade=t=in:d=0.02,afade=t=out:st={max(b-a-0.03,0):.3f}:d=0.03",
         "-c:a", "pcm_s16le", "-t", f"{b-a:.3f}", out])


if mode == "cut":
    c = chap(sys.argv[6]); d = f"{work}/v2ch{c['id']}"; os.makedirs(d, exist_ok=True)
    for i, it in enumerate(c["items"]):
        lst = []
        if it["kind"] == "meme":
            f = f"{d}/i{i:02d}_meme.mkv"
            run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", f"{assets}/meme_hermoso.mkv",
                 "-vf", f"fps=60,trim=duration={it['segs'][0][1]:.3f}", "-c:v", "libx264", "-preset", "ultrafast",
                 "-crf", "14", "-af", "aformat=sample_fmts=s16:sample_rates=48000:channel_layouts=stereo",
                 "-c:a", "pcm_s16le", "-t", f"{it['segs'][0][1]:.3f}", f])
            lst.append(f"file '{f}'")
        else:
            for j, (a, b) in enumerate(it["segs"]):
                f = f"{d}/i{i:02d}_{j:03d}.mkv"
                cut_piece(a, b, f); lst.append(f"file '{f}'")
            if it["lead"]:
                a0 = it["segs"][0][0]
                run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{a0-LEAD:.3f}", "-t", f"{LEAD:.3f}",
                     "-i", src, "-map", "0:a:0", "-af",
                     "aformat=sample_fmts=s16:sample_rates=48000:channel_layouts=stereo",
                     "-c:a", "pcm_s16le", "-t", f"{LEAD:.3f}", f"{d}/i{i:02d}_lead.wav"])
        open(f"{d}/i{i:02d}.txt", "w").write("\n".join(lst) + "\n")
    print("cut", c["id"], "ok")

elif mode == "encode":
    c = chap(sys.argv[6]); d = f"{work}/v2ch{c['id']}"; dur = c["dur"]
    open(f"{d}/subs.ass", "w").write(c["ass"])
    inputs, fc = [], []
    n_in = 0
    lens = []
    for i, it in enumerate(c["items"]):
        # separate demuxer instances for video and audio so one branch never forces the other to buffer
        inputs += ["-f", "concat", "-safe", "0", "-i", f"{d}/i{i:02d}.txt"]
        fc.append(f"[{n_in}:v]setpts=PTS-STARTPTS,fps=60,settb=AVTB,format=yuv420p,setsar=1[v{i}]")
        n_in += 1
        inputs += ["-f", "concat", "-safe", "0", "-i", f"{d}/i{i:02d}.txt"]
        fc.append(f"[{n_in}:a]asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a{i}]")
        n_in += 1
        lens.append(sum(b - a for a, b in it["segs"]))
        if it["lead"]:
            inputs += ["-i", f"{d}/i{i:02d}_lead.wav"]
            fc.append(f"[{n_in}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[l{i}]")
            fc.append(f"[l{i}][a{i}]concat=n=2:v=0:a=1[al{i}]")
            n_in += 1
    vcur, acur, L = "v0", "a0", lens[0]
    for i in range(1, len(c["items"])):
        it = c["items"][i]
        if it["trans"]:
            fc.append(f"[{vcur}][v{i}]xfade=transition={it['trans']}:duration={T}:offset={L-T:.3f}[vx{i}]")
            fc.append(f"[{acur}][al{i}]acrossfade=d={T+LEAD:.3f}:c1=tri:c2=tri[ax{i}]")
            L += lens[i] - T
        else:
            fc.append(f"[{vcur}][v{i}]concat=n=2:v=1:a=0[vx{i}]")
            fc.append(f"[{acur}][a{i}]concat=n=2:v=0:a=1[ax{i}]")
            L += lens[i]
        vcur, acur = f"vx{i}", f"ax{i}"
    # --- video effects
    zooms = c["fx"]["zoom"]; cams = c["fx"]["cam"]
    if zooms:
        fc.append(f"[{vcur}]split={len(zooms)+1}[zb0]" + "".join(f"[zs{k}]" for k in range(len(zooms))))
        cur = "zb0"
        for k, (t0, t1, x, y, w, h) in enumerate(zooms):
            fc.append(f"[zs{k}]crop={w}:{h}:{x}:{y},scale=1920:1080:flags=lanczos,setsar=1[zz{k}]")
            fc.append(f"[{cur}][zz{k}]overlay=0:0:enable='between(t,{t0},{t1})'[zo{k}]")
            cur = f"zo{k}"
        vcur = cur
    if cams:
        cw, ch, cx, cy = CAM
        expr = "+".join(f"between(t,{a},{b})" for a, b in cams)
        fc.append(f"[{vcur}]split[cb][cc]")
        fc.append(f"[cc]crop={cw}:{ch}:{cx}:{cy},scale=600:446:flags=lanczos,pad=616:462:8:8:white[camp]")
        fc.append(f"[cb][camp]overlay=26:300:enable='{expr}'[vcam]")
        vcur = "vcam"
    post = [f"trim=duration={dur:.3f}", "setpts=PTS-STARTPTS", f"ass={d}/subs.ass"]
    if c["dip_in"]:
        post.append("fade=t=in:st=0:d=0.3")
    if c["dip_out"]:
        post.append(f"fade=t=out:st={dur-0.3:.3f}:d=0.3")
    post.append("format=yuv420p")
    fc.append(f"[{vcur}]" + ",".join(post) + "[vout]")
    # --- audio: main + sfx
    fc.append(f"[{acur}]atrim=duration={dur:.3f},loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
              f"aformat=sample_fmts=fltp:channel_layouts=stereo[am]")
    mix = ["[am]"]
    for k, (t, name, vol, trim) in enumerate(c["fx"]["sfx"]):
        inputs += ["-i", f"{assets}/sfx_{name}.wav"]
        chain = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
        if trim:
            chain += f",atrim=duration={trim},afade=t=out:st={max(trim-0.35,0):.2f}:d=0.35"
        ms = int(t * 1000)
        chain += f",volume={vol},adelay={ms}|{ms}"
        fc.append(f"[{n_in}:a]{chain}[s{k}]")
        mix.append(f"[s{k}]")
        n_in += 1
    afx = f"amix=inputs={len(mix)}:duration=first:normalize=0,alimiter=limit=0.95"
    if c["dip_in"]:
        afx += ",afade=t=in:d=0.15"
    if c["dip_out"]:
        afx += f",afade=t=out:st={dur-0.2:.3f}:d=0.2"
    fc.append("".join(mix) + afx + f",atrim=duration={dur:.3f}[aout]")
    out = f"{work}/v2_chapter_{c['id']}.mp4"
    open(f"{d}/graph.txt", "w").write(";\n".join(fc))
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", *inputs, "-filter_complex_script", f"{d}/graph.txt",
         "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-profile:v", "high", "-r", "60", "-g", "120", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", out])
    print(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
                                   "-of", "compact", out]).decode().strip(), "expected", dur)

elif mode == "final":
    out = sys.argv[6]; lst = f"{work}/v2_chapters.txt"
    open(lst, "w").write("".join(f"file '{work}/v2_chapter_{c['id']}.mp4'\n" for c in E["chapters"]))
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-c", "copy", "-movflags", "+faststart", out])
    print(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
                                   "-of", "compact", out]).decode())
