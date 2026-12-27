"""Render a summary EDL to a 1920x1080 / 60 fps video, chapter by chapter.

Each chapter is rendered on its own (cut -> encode), then chapters are joined with a stream
copy. Lessons learned and baked in here:
  * every cut is first written as its own exact-length piece (audio == video duration);
  * video and audio of each item come from separate demuxer instances, otherwise xfade makes
    ffmpeg buffer the next scene in RAM;
  * the final timeline is trimmed to the planned duration.
"""
from __future__ import annotations

import os
import shutil
import sys

from ..audio import exact_length, loudnorm, piece_audio
from ..timeline import FPS, n_frames
from ..censor import blur_filter, intersect, pad_box, piece_windows, subtract
from ..config import CANVAS_W, Layout
from ..files import read_json, replacing, write_text
from ..media import duration, ffmpeg, filter_path, filter_script_args, write_concat
from ..verify import verify


def _sfx_path(assets: str, name: str) -> str:
    """The project's assets folder first, then the creator's `sfx_dir` (see audio.find_sfx)."""
    from .. import creator
    from ..audio import find_sfx
    try:
        sfx_dir = creator.load().get("sfx_dir")
    except Exception:
        sfx_dir = None
    return find_sfx(name, [assets, sfx_dir])


def chat_blur_filter(layout: Layout, strength: str, width: int = 1920, windows=None, box=None, tag: str = "ch") -> str:
    """Filter chain that blurs the scene's chat overlay (layout.chat, or `box`; canvas boxes) in a `width`-wide
    frame: for the whole piece, or only during `windows` (piece-local time) when given. Chat users' names stay
    readable in a 1080p summary otherwise. `tag` keeps the labels apart when two chains follow each other."""
    box = box or layout.chat
    if not box:
        return ""
    k = width / CANVAS_W
    w, h, x, y = (int(round(v * k)) for v in box)
    w, h = w // 2 * 2, h // 2 * 2
    enable = (":enable='" + "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in windows) + "'") if windows else ""
    return (f"split[{tag}m][{tag}b];[{tag}b]crop={w}:{h}:{x}:{y},boxblur={strength}[{tag}c];"
            f"[{tag}m][{tag}c]overlay={x}:{y}{enable}")


def cut(plan: dict, src: str, work: str, cid: str, layout: Layout, assets: str = ".") -> None:
    c = next(x for x in plan["chapters"] if x["id"] == cid)
    d = os.path.join(work, f"ch{cid}")
    shutil.rmtree(d, ignore_errors=True)        # pieces of an interrupted render (maybe in another style)
    os.makedirs(d)
    LEAD = plan["LEAD"]
    blur = plan.get("blur", [])
    chat_blur = chat_blur_filter(layout, layout.blur_summary) if plan.get("blur_chat") else ""
    chat_ranges = plan.get("chat_blur_ranges", [])          # VOD time; only used without blur_chat
    # in a camera-only scene the profile's chat box is not the chat (it may be the camera): never blur it there
    cam_only = [sp[:2] for sp in (plan.get("scenes") or {}).get("spans", []) if sp[2] == "cam_only"]
    if (plan.get("blur_chat") or chat_ranges) and not layout.chat:
        print("warning: chat blur requested but this OBS profile has no `chat` box; chat stays visible",
              file=sys.stderr)
    music = plan.get("music", [])

    def audio_args(a, b, plain_af, first=True, last=True):
        """Plain mix, or mic + ducked game where copyrighted music plays (see streamcut/audio.py)."""
        win = piece_windows(a, b, music)
        if not win:
            return ["-map", f"0:a:{layout.audio_mix_track}", "-af", plain_af]
        return piece_audio(win, b - a, layout.audio_mix_track, layout.audio_game_track, layout.audio_mic_track,
                           layout.music_duck_db, first, last)
    keep_box = [pad_box(layout.cam_at(1920, 1080), round(layout.blur_pad * 1920 / CANVAS_W), 1920, 1080)]
    if layout.viewer_count:                     # the viewer counter stays readable under the blur
        k = 1920 / CANVAS_W
        vw, vh, vx, vy = layout.viewer_count
        keep_box.append(pad_box((int(vw * k) // 2 * 2, int(vh * k) // 2 * 2, int(vx * k), int(vy * k)), 4, 1920, 1080))
    for i, it in enumerate(c["items"]):
        lst = []
        if it["kind"] == "insert":
            ins = plan["inserts"][it["name"]]
            path = ins["file"] if os.path.isabs(ins["file"]) else os.path.join(assets, ins["file"])
            nf = n_frames(it["segs"][0][1] - it["segs"][0][0])
            d_ins = nf / FPS
            f = os.path.join(d, f"i{i:02d}_insert.mkv")
            ffmpeg("-i", path, "-vf", f"setpts=PTS-STARTPTS,scale=1920:1080:force_original_aspect_ratio=decrease,"
                   f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps={FPS},trim=end_frame={nf},format=yuv420p",
                   "-af", "asetpts=PTS-STARTPTS,aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo,"
                          f"{loudnorm('s16', lra=None)},{exact_length(d_ins)}",
                   "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-c:a", "pcm_s16le",
                   "-t", f"{d_ins:.6f}", f)
            lst.append(f)
        else:
            for j, (a, b) in enumerate(it["segs"]):
                f = os.path.join(d, f"i{i:02d}_{j:03d}.mkv")
                nf = n_frames(b - a)                     # whole frames: video and audio end together
                pd = f"{nf / FPS:.6f}"
                censor = blur_filter(piece_windows(a, b, blur), b - a, keep_box, layout.blur_summary)
                cb = chat_blur
                if cb and intersect(a, b, cam_only):
                    cwin = [[round(s - a, 3), round(e - a, 3)] for s, e in subtract(a, b, [[a, b]], cam_only)]
                    cb = chat_blur_filter(layout, layout.blur_summary, windows=cwin) if cwin else ""
                if not chat_blur and chat_ranges:
                    cwin = [[round(s - a, 3), round(e - a, 3)] for s, e in subtract(a, b, chat_ranges, cam_only)]
                    cb = chat_blur_filter(layout, layout.blur_summary, windows=cwin) if cwin else ""
                if layout.cam_only_chat and (chat_blur or chat_ranges):     # the camera-only scene's own chat
                    want = [[a, b]] if chat_blur else intersect(a, b, chat_ranges)
                    cwin = [[round(s - a, 3), round(e - a, 3)] for r0, r1 in want for s, e in intersect(r0, r1, cam_only)]
                    if cwin:
                        co = chat_blur_filter(layout, layout.blur_summary, windows=cwin, box=layout.cam_only_chat,
                                              tag="co")
                        cb = cb + "," + co if cb else co
                vf = (f"setpts=PTS-STARTPTS,scale=1920:1080:flags=lanczos,fps={FPS},trim=end_frame={nf}"
                      + ("," + censor if censor else "") + ("," + cb if cb else ""))
                af = (f"aformat=sample_fmts=s16:sample_rates=48000:channel_layouts=stereo,"
                      f"afade=t=in:d=0.02,afade=t=out:st={max(nf / FPS - 0.03, 0):.3f}:d=0.03")
                ffmpeg("-ss", f"{a:.6f}", "-t", pd, "-i", src, "-map", "0:v:0",
                       *audio_args(a, b, af), "-vf", vf,
                       "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14",
                       "-c:a", "pcm_s16le", "-t", pd, f)
                lst.append(f)
            if it["lead"]:
                a0 = it["segs"][0][0]
                l0 = max(a0 - LEAD, 0)
                ffmpeg("-ss", f"{l0:.3f}", "-t", f"{LEAD:.3f}", "-i", src,
                       *audio_args(l0, l0 + LEAD, "aformat=sample_fmts=s16:sample_rates=48000:channel_layouts=stereo",
                                   first=False, last=False),
                       "-c:a", "pcm_s16le", "-t", f"{LEAD:.3f}", os.path.join(d, f"i{i:02d}_lead.wav"))
        write_concat(os.path.join(d, f"i{i:02d}.txt"), lst)


def encode(plan: dict, work: str, cid: str, layout: Layout, assets: str) -> str:
    c = next(x for x in plan["chapters"] if x["id"] == cid)
    d = os.path.join(work, f"ch{cid}")
    T, LEAD, dur = plan["T"], plan["LEAD"], c["dur"]
    write_text(os.path.join(d, "subs.ass"), c["ass"])
    inputs, fc, n_in, lens = [], [], 0, []
    for i, it in enumerate(c["items"]):
        lst = os.path.join(d, f"i{i:02d}.txt")
        composed = os.path.join(d, f"i{i:02d}_v05.mkv")          # summary style v05: the item's composed video
        inputs += ["-i", composed] if os.path.exists(composed) else ["-f", "concat", "-safe", "0", "-i", lst]
        fc.append(f"[{n_in}:v]settb=AVTB,setpts=N/({FPS}*TB),format=yuv420p,setsar=1[v{i}]")
        n_in += 1
        inputs += ["-f", "concat", "-safe", "0", "-i", lst]
        fc.append(f"[{n_in}:a]asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp:sample_rates=48000:"
                  f"channel_layouts=stereo[a{i}]")
        n_in += 1
        lens.append(sum(b - a for a, b in it["segs"]))
        if it["lead"]:
            inputs += ["-i", os.path.join(d, f"i{i:02d}_lead.wav")]
            fc.append(f"[{n_in}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[l{i}]")
            fc.append(f"[l{i}][a{i}]concat=n=2:v=0:a=1[al{i}]")
            n_in += 1
    vcur, acur, L = "v0", "a0", lens[0]
    for i in range(1, len(c["items"])):
        it = c["items"][i]
        if it["trans"]:
            fc.append(f"[{vcur}][v{i}]xfade=transition={it['trans']}:duration={T}:offset={L - T:.3f}[vx{i}]")
            fc.append(f"[{acur}][al{i}]acrossfade=d={T + LEAD:.3f}:c1=tri:c2=tri[ax{i}]")
            L += lens[i] - T
        else:
            fc.append(f"[{vcur}][v{i}]concat=n=2:v=1:a=0[vx{i}]")
            fc.append(f"[{acur}][a{i}]concat=n=2:v=0:a=1[ax{i}]")
            L += lens[i]
        vcur, acur = f"vx{i}", f"ax{i}"
    zooms, cams = c["fx"]["zoom"], c["fx"]["cam"]
    if zooms:
        fc.append(f"[{vcur}]split={len(zooms) + 1}[zb0]" + "".join(f"[zs{k}]" for k in range(len(zooms))))
        cur = "zb0"
        for k, (t0, t1, x, y, w, h) in enumerate(zooms):
            fc.append(f"[zs{k}]crop={w}:{h}:{x}:{y},scale=1920:1080:flags=lanczos,setsar=1[zz{k}]")
            fc.append(f"[{cur}][zz{k}]overlay=0:0:enable='between(t,{t0},{t1})'[zo{k}]")
            cur = f"zo{k}"
        vcur = cur
    if cams:
        cw, ch, cx, cy = layout.cam_at(1920, 1080)
        expr = "+".join(f"between(t,{a},{b})" for a, b in cams)
        fc.append(f"[{vcur}]split[cb][cc]")
        px, py, pw = layout.cam_popup
        ph = round(pw * ch / cw / 2) * 2
        fc.append(f"[cc]crop={cw}:{ch}:{cx}:{cy},scale={pw}:{ph}:flags=lanczos,pad={pw + 16}:{ph + 16}:8:8:white[camp]")
        fc.append(f"[cb][camp]overlay={px}:{py}:enable='{expr}'[vcam]")
        vcur = "vcam"
    post = [f"trim=end_frame={n_frames(dur)}", "setpts=PTS-STARTPTS"]
    if plan.get("style") != "v05":                                # v05 draws its words in style_v05
        post.append(f"ass={filter_path(os.path.join(d, 'subs.ass'))}")
    if c["dip_in"]:
        post.append("fade=t=in:st=0:d=0.3")
    if c["dip_out"]:
        post.append(f"fade=t=out:st={dur - 0.3:.3f}:d=0.3")
    post.append("format=yuv420p")
    fc.append(f"[{vcur}]" + ",".join(post) + "[vout]")
    fc.append(f"[{acur}]atrim=duration={dur:.6f},{loudnorm()}[am]")
    mix = ["[am]"]
    for k, (t, name, vol, trim) in enumerate(c["fx"]["sfx"]):
        inputs += ["-i", _sfx_path(assets, name)]
        chain = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
        if trim:
            chain += f",atrim=duration={trim},afade=t=out:st={max(trim - 0.35, 0):.2f}:d=0.35"
        ms = int(t * 1000)
        chain += f",volume={vol},adelay={ms}|{ms}"
        fc.append(f"[{n_in}:a]{chain}[s{k}]")
        mix.append(f"[s{k}]")
        n_in += 1
    afx = f"amix=inputs={len(mix)}:duration=first:normalize=0,alimiter=limit=0.95"
    if c["dip_in"]:
        afx += ",afade=t=in:d=0.15"
    if c["dip_out"]:
        afx += f",afade=t=out:st={dur - 0.2:.3f}:d=0.2"
    fc.append("".join(mix) + afx + f",{exact_length(dur)}[aout]")
    graph = os.path.join(d, "graph.txt")
    write_text(graph, ";\n".join(fc))
    out = os.path.join(work, f"chapter_{cid}.mp4")
    with replacing(out) as tmp:
        ffmpeg(*inputs, *filter_script_args(graph), "-map", "[vout]", "-map", "[aout]",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high", "-r", "60", "-g", "120",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", tmp)
    shutil.rmtree(d, ignore_errors=True)
    return out


def music_silences(plan: dict, cid: str | None = None) -> list:
    """Output-time spans where the game is turned down (plan["music"]), for one chapter or for the
    joined video: a pause there is an intended silence."""
    from ..censor import intersect
    music = plan.get("music", [])
    if not music:
        return []
    out, base = [], 0.0
    for c in plan["chapters"]:
        if cid is None or c["id"] == cid:
            for it in c["items"]:
                t = it.get("out_start", 0.0)
                for a, b in it["segs"]:
                    if it["kind"] == "vod":
                        out += [[round(base + t + s - a, 3), round(base + t + e - a, 3)] for s, e in intersect(a, b, music)]
                    t += b - a
        if cid is None:
            base += c["dur"]
    return out


def join(plan: dict, work: str, out: str) -> str:
    """Join the chapters. Video: stream copy (every chapter has whole frames). Audio: NOT stream copy —
    each chapter's AAC carries encoder priming/padding, and copying them made the joined audio 0.2 s
    longer than the video by the end. Each chapter's audio is decoded, cut to its video length,
    concatenated, cut to the total and encoded once."""
    paths = [os.path.abspath(os.path.join(work, f"chapter_{c['id']}.mp4")) for c in plan["chapters"]]
    frames = [n_frames(c["dur"]) for c in plan["chapters"]]
    return join_files(paths, frames, os.path.join(work, "chapters.txt"), out)


def join_files(paths: list, frames: list, list_path: str, out: str) -> str:
    """Concatenate videos of `frames` whole frames each (see join)."""
    write_concat(list_path, paths)
    args = ["-f", "concat", "-safe", "0", "-i", list_path]
    fc = []
    for k, (p, nf) in enumerate(zip(paths, frames)):
        args += ["-i", p]
        fc.append(f"[{k + 1}:a]atrim=duration={nf / FPS:.6f},asetpts=PTS-STARTPTS,"
                  f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a{k}]")
    total = sum(frames) / FPS
    fc.append("".join(f"[a{k}]" for k in range(len(paths))) +
              f"concat=n={len(paths)}:v=0:a=1,{exact_length(total)}[aout]")
    with replacing(out) as tmp:
        ffmpeg(*args, "-filter_complex", ";".join(fc), "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", tmp)
    return out


def render(plan_path: str, src: str, work: str, out: str, layout: Layout, assets: str,
           chapters: list | None = None, check: bool = True) -> str:
    plan = read_json(plan_path)
    unknown = set(chapters or []) - {c["id"] for c in plan["chapters"]}
    if unknown:
        raise ValueError(f"no chapter {sorted(unknown)} in the plan (have: {[c['id'] for c in plan['chapters']]})")
    os.makedirs(work, exist_ok=True)
    rendered = []
    for c in plan["chapters"]:
        if chapters and c["id"] not in chapters:
            continue
        try:
            cut(plan, src, work, c["id"], layout, assets)
            if plan.get("style") == "v05":
                from .style_v05 import compose_chapter
                compose_chapter(plan, work, c["id"], layout)
            path = encode(plan, work, c["id"], layout, assets)
        finally:                                  # near-lossless pieces: GBs, also when something fails
            shutil.rmtree(os.path.join(work, f"ch{c['id']}"), ignore_errors=True)
        rendered.append((path, music_silences(plan, c["id"])))
        print(f"chapter {c['id']}: video {duration(path, 'v:0'):.2f}s / audio {duration(path, 'a:0'):.2f}s "
              f"(planned {c['dur']:.2f}s)")
    targets = rendered
    if not chapters:
        join(plan, work, out)
        print("done:", out)
        targets = [(out, music_silences(plan))]
    if check:
        reps = [verify(p, allow_silence=allow) for p, allow in targets]
        for r in reps:
            print(r.summary(), flush=True)
        bad = [r for r in reps if not r.ok]
        if bad:
            raise SystemExit("verification FAILED:\n" + "\n".join(r.summary() for r in bad))
    return out
