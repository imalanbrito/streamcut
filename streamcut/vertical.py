"""Vertical (9:16) clips for TikTok / Reels / Shorts.

Layouts, switched automatically from the microphone level ("dynamic cuts"):
  S  split: facecam on top, game below
  Z  split with a punch-in on the face (loud reactions)
  G  game full screen
  C  camera-only scenes (mode="cam"): face-tracked crop over a blurred copy of itself

Censorship (`blur_ranges`, VOD time): the game is blurred and the facecam box kept sharp; while
a range is on screen the `G` layout becomes `S` so the face is always visible.

Rendering is two-stage on purpose: every segment is first cut into its own intermediate file
with *both* video and audio forced to the exact same length (single-input seek), then the
pieces are concatenated. Cutting many segments in one ffmpeg graph drifts audio vs. video.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile

import numpy as np

from .audio import exact_length, loudnorm, piece_audio
from .censor import blur_filter, force_split, output_ranges, pad_box, piece_windows
from .config import CANVAS_H, CANVAS_W, Layout
from .analyze import mix_quiet, refine_long_words
from .faces import crop_x
from .media import ffmpeg, filter_script_args, wav_levels
from .subtitles import vertical_ass
from .timeline import FPS, map_time, n_frames, quantize, split_frames, tighten
from .verify import record as record_verify, verify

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


VIEWER_MARGIN = 28            # px from the top and right edges of the 1080x1920 clip
VIEWER_PAD = 8                # dark frame around the counter


def viewer_overlay(box, scale: float, width: int = 1080, src_h: int = 1080) -> dict:
    """Where the viewer counter goes in a vertical clip: `box` (w, h, x, y) on the 2560x1440 canvas,
    shown `scale` times its size in a `src_h`p stream, top right, on a black@0.55 frame."""
    w, h, _x, _y = box
    k = src_h / CANVAS_H * scale
    cw, ch = int(round(w * k / 2)) * 2, int(round(h * k / 2)) * 2
    bw, bh = cw + 2 * VIEWER_PAD, ch + 2 * VIEWER_PAD
    bx, by = width - VIEWER_MARGIN - bw, VIEWER_MARGIN
    return {"w": cw, "h": ch, "x": bx + VIEWER_PAD, "y": by + VIEWER_PAD, "box": (bw, bh, bx, by)}


def viewer_filters(layout: Layout, src: str, dst: str, label: str = "vcnt") -> tuple[str, str]:
    """(branch, compose): `branch` makes the scaled counter from the `src` stream, `compose` draws it on
    the `dst` stream (both parts of a filtergraph; `compose` is a filter chain without labels)."""
    w, h, x, y = layout.viewer_count
    o = viewer_overlay(layout.viewer_count, layout.viewer_count_scale)
    bw, bh, bx, by = o["box"]
    branch = f"[{src}]crop={w}:{h}:{x}:{y},scale={o['w']}:{o['h']}:flags=lanczos,setsar=1[{label}];"
    compose = (f"[{dst}]drawbox=x={bx}:y={by}:w={bw}:h={bh}:color=black@0.55:t=fill[{dst}b];"
               f"[{dst}b][{label}]overlay={o['x']}:{o['y']}")
    return branch, compose


def _enable(blocks, names):
    p = [f"between(t,{a:.3f},{b:.3f})" for a, b, lay in blocks if lay in names]
    return "+".join(p) if p else "0"


_BAD_CHARS = re.compile(r'[/\\?¿*"<>|]')


def safe_title(title: str) -> str:
    """Title -> file-name-safe text: ':' becomes ' - '; / \\ ? * " < > | are dropped, and so is the
    Spanish opening '¿' (without its '?' it would be left unmatched: "¿Y los mil, bro")."""
    t = _BAD_CHARS.sub("", title.replace(":", " - "))
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"(\s*-\s*){2,}", " - ", t)
    return t.strip(" .-") or "Clip"


def clip_title(clip: dict) -> str:
    return clip.get("title") or clip.get("name") or str(clip.get("id", "Clip"))


def is_compilation(clip: dict) -> bool:
    return clip.get("kind") == "compilado"


def output_names(clips: list) -> list:
    """Relative output path of every clip, in order: `NN - Title.mp4` for clips (NN = position
    among the clips, two digits) and `Compilados/Compilado N - Title.mp4` for compilations.
    An explicit `"n"` in a clip overrides its number."""
    names, k_clip, k_comp = [], 0, 0
    for c in clips:
        if is_compilation(c):
            k_comp += 1
            n = c.get("n", k_comp)
            names.append(os.path.join("Compilados", f"Compilado {n} - {safe_title(clip_title(c))}.mp4"))
        else:
            k_clip += 1
            n = c.get("n", k_clip)
            names.append(f"{int(n):02d} - {safe_title(clip_title(c))}.mp4")
    return names


def chronology_problems(segs) -> list[str]:
    """Human-readable warnings for segments that are not in chronological order."""
    out = []
    for i in range(1, len(segs)):
        (a0, b0), (a1, b1) = segs[i - 1], segs[i]
        if a1 < a0:
            out.append(f"seg {i} [{a1}, {b1}] starts before seg {i - 1} [{a0}, {b0}] (goes back in time)")
        elif a1 < b0:
            out.append(f"seg {i} [{a1}, {b1}] overlaps seg {i - 1} [{a0}, {b0}]")
    return out


def clip_cut(clip: dict, words: list, mic_wav: str | None = None, src: str | None = None,
             mix_track: int = 0) -> tuple:
    """(words, segs): the words with long ones trimmed to their voice (mic track) and the clip's cut in VOD
    time (trimmed to the speech, split at long pauses and at pauses where the mix is silent, whole frames).
    Rendering and verification must both use this one."""
    words = refine_long_words(words, mic_wav, ranges=clip["segs"])     # pauses hidden inside long words
    keep = clip.get("keep", [])
    quiet = mix_quiet(src, mix_track, clip["segs"], words, keep)       # pauses the game doesn't cover
    return words, quantize(tighten(clip["segs"], words, keep, clip.get("sub_from", 0), quiet=quiet))


def render_clip(src: str, clip: dict, words: list, mic_wav: str, out: str, layout: Layout,
                faces: dict | None = None, work: str | None = None) -> str:
    """Render one clip to the file `out`.

    clip = {"id", "title", "segs": [[a, b], ...], "keep": [idx], "sub_from": t, "mode": "cam"|None,
            "layout": [[t0, t1, "S"|"Z"|"G"], ...], "blur_ranges": [[a, b], ...], "kind": "compilado"|None,
            "music_ranges": [[a, b], ...], "viewer_count": bool, "style": "classic"|"v04",
            "chat_cards": [[text, a, b], ...], "bw_ranges": [[a, b], ...], "key_words": [...]}
    (music_ranges: copyrighted music -> mic + game turned down; viewer_count: the scene's viewer counter;
    style v04 and its fields: see style_v04.py; the style defaults to the creator profile's)
    """
    words, segs = clip_cut(clip, words, mic_wav, src, layout.audio_mix_track)
    dur = n_frames(sum(b - a for a, b in segs)) / FPS
    cam_mode = clip.get("mode") == "cam"
    from . import creator
    prof = creator.load()
    style = clip.get("style") or prof.get("style") or "classic"
    if style not in ("classic", "v04"):
        raise ValueError(f"clip {clip.get('id')}: unknown style {style!r} (classic, v04)")
    if style == "v04" and cam_mode:
        print(f"warning: clip {clip.get('id')}: style v04 is not used in camera mode", file=sys.stderr)
        style = "classic"
    blur = clip.get("blur_ranges") or []
    music = clip.get("music_ranges") or []
    if clip.get("viewer_count") and cam_mode:
        print(f"warning: clip {clip.get('id')}: viewer_count is ignored in camera mode", file=sys.stderr)
    if blur and cam_mode:
        print(f"warning: clip {clip.get('id')}: blur_ranges are ignored in camera mode", file=sys.stderr)
        blur = []
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if work:
        os.makedirs(work, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=f"streamcut_{clip.get('id', 'clip')}_", dir=work)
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

        has_mic = bool(mic_wav) and os.path.exists(mic_wav)
        if not clip.get("layout") and not has_mic and style == "classic":
            print(f"warning: clip {clip.get('id')}: no mic track to choose the framing; using split", file=sys.stderr)
        blocks = clip.get("layout") or (auto_layout(wav_levels(mic_wav, segs), 0.25, dur) if has_mic
                                         else [[0, dur, "S"]])
        if blur:
            blocks = force_split(blocks, output_ranges(segs, blur))
        keep_box = [pad_box(layout.cam, layout.blur_pad, CANVAS_W, CANVAS_H)]
        if clip.get("viewer_count") and layout.viewer_count:    # the counter stays readable under the blur
            keep_box.append(pad_box(layout.viewer_count, 6, CANVAS_W, CANVAS_H))

        # stage 1: exact-length pieces (camera mode: <=3.5 s pieces, each centred on the face)
        pieces = []
        for a, b in segs:
            n = max(1, int(np.ceil((b - a) / 3.5))) if cam_mode else 1
            parts = split_frames(a, b, n)
            for j, (pa, pb) in enumerate(parts):
                pieces.append((pa, pb, j == 0, j == len(parts) - 1))
        lst = []
        for i, (a, b, first, last) in enumerate(pieces):
            f = os.path.join(tmp, f"{i:03d}.mkv")
            # timestamps reset, then cut by frame count: exact frames whatever the seek point
            nf = n_frames(b - a)
            d = f"{nf / FPS:.6f}"
            vf = f"setpts=PTS-STARTPTS,scale=2560:1440:flags=lanczos,"
            if cam_mode:
                x = crop_x(faces or {}, a, b, layout.cam_crop_w, clip.get("cam_x", 800))
                vf += f"crop={layout.cam_crop_w}:1440:{x}:0,"
            vf += f"fps={FPS},trim=end_frame={nf}"
            censor = blur_filter(piece_windows(a, b, blur), b - a, keep_box, layout.blur_clip)
            if censor:
                vf += "," + censor
            audio = piece_audio(piece_windows(a, b, music), b - a, layout.audio_mix_track, layout.audio_game_track,
                                layout.audio_mic_track, layout.music_duck_db, first, last)
            ffmpeg("-ss", f"{a:.6f}", "-t", d, "-i", src, "-map", "0:v:0", *audio,
                   "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12",
                   "-c:a", "pcm_s16le", "-t", d, f)
            lst.append(f"file '{f}'")
        open(os.path.join(tmp, "list.txt"), "w").write("\n".join(lst) + "\n")

        if style == "v04":                # card/face framing, word captions: composed frame by frame
            from . import style_v04
            mic_blocks = (None if clip.get("layout") or not (mic_wav and os.path.exists(mic_wav))
                          else auto_layout(wav_levels(mic_wav, segs), 0.25, dur))
            sc = None
            if clip.get("scene_check", True):        # camera-only scenes, camera off (cached per segment)
                from . import scenes
                sc = scenes.analyze(src, clip["segs"], layout, work)
                for w in ([sc["skipped"]] if sc.get("skipped") else []) + scenes.segment_warnings(clip["segs"], sc["spans"]):
                    print(f"warning: clip {clip.get('id')}: {w}", file=sys.stderr)
            return style_v04.render(os.path.join(tmp, "list.txt"), segs, wout, clip, layout, prof, mic_blocks,
                                    out, tmp, sc)

        # stage 2: layout, subtitles, loudness
        # every piece has whole frames: number them instead of trusting the source's timestamps (a VOD's
        # irregular ones made the 60 fps output repeat a frame -> video one frame longer than the audio)
        fc = f"[0:v]setpts=N/({FPS}*TB)[vc];[0:a]asetpts=PTS-STARTPTS[ac];"
        audio = (f"[ac]{loudnorm()},afade=t=out:st={max(dur - 0.25, 0):.3f}:d=0.25,{exact_length(dur)}[aout]")
        tail = f"trim=end_frame={n_frames(dur)},setpts=PTS-STARTPTS,ass={ass},format=yuv420p[vout];"
        if cam_mode:
            fc += ("[vc]split=2[ca][cb];[ca]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                   "boxblur=40:4,eq=brightness=-0.12[bg];[cb]scale=1080:1296:flags=lanczos[fg];"
                   "[bg][fg]overlay=0:312,setsar=1," + tail + audio)
        else:
            cw, ch, cx, cy = layout.cam
            gw, gh, gx, gy = layout.game_full
            sw, sh, sx, sy = layout.game_split
            zw, zh = int(cw * 0.74) // 2 * 2, int(ch * 0.74) // 2 * 2
            zx, zy = cx + (cw - zw) // 2, cy + int((ch - zh) * layout.zoom_y)
            counter = bool(clip.get("viewer_count"))
            if counter and layout.viewer_count is None:
                print(f"warning: clip {clip.get('id')}: viewer_count asked but this OBS profile has no "
                      f"viewer_count box; ignored", file=sys.stderr)
                counter = False
            fc += (f"[vc]split={5 if counter else 4}[x1][x2][x3][x4]{'[x5]' if counter else ''};"
                   f"[x1]crop={gw}:{gh}:{gx}:{gy},scale=1080:1920:flags=lanczos,setsar=1[G];"
                   f"[x2]crop={cw}:{ch}:{cx}:{cy},scale=1080:{CAM_H}:flags=lanczos[cam];"
                   f"[x3]crop={sw}:{sh}:{sx}:{sy},scale=1080:{GAME_H}:flags=lanczos[gs];"
                   f"[cam][gs]vstack,setsar=1,split=2[S][S2];"
                   f"[x4]crop={zw}:{zh}:{zx}:{zy},scale=1080:{CAM_H}:flags=lanczos[zc];"
                   f"[S2][zc]overlay=0:0[Z];"
                   f"[G][S]overlay=0:0:enable='{_enable(blocks, 'S')}'[GS];"
                   f"[GS][Z]overlay=0:0:enable='{_enable(blocks, 'Z')}'[L];"
                   f"[L]drawbox=x=0:y={CAM_H - 3}:w=1080:h=6:color=white@0.9:t=fill:"
                   f"enable='{_enable(blocks, 'SZ')}'")
            if counter:          # Twitch viewers, from the same pieces: the number changes as it is said
                branch, compose = viewer_filters(layout, "x5", "LV")
                fc += "[LV];" + branch + compose
            fc += "," + tail + audio
        script = os.path.join(tmp, "graph.txt")
        open(script, "w").write(fc)
        ffmpeg("-f", "concat", "-safe", "0", "-i", os.path.join(tmp, "list.txt"), *filter_script_args(script),
               "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-profile:v", "high", "-r", "60", "-g", "120", "-c:a", "aac", "-b:a", "192k",
               "-movflags", "+faststart", out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def write_description(clip: dict, video: str) -> str | None:
    """Save the clip's `description` (text to post: hook, a question to comment, hashtags) next to
    the video as "<same name>.txt". Returns its path, or None if the clip has no description."""
    text = (clip.get("description") or "").strip()
    if not text:
        return None
    path = os.path.splitext(video)[0] + ".txt"
    with open(path, "w") as f:
        f.write(text + "\n")
    return path


def music_silences(clip: dict, words: list, mic_wav: str | None = None, src: str | None = None,
                   mix_track: int = 0) -> list:
    """Output-time spans where the game is turned down: a pause there is a real silence, on purpose.
    Same arguments as the render (clip_cut), so the spans line up with the rendered cut."""
    if not clip.get("music_ranges"):
        return []
    _, segs = clip_cut(clip, words, mic_wav, src, mix_track)
    return output_ranges(segs, clip["music_ranges"])


def render_all(clips_json: str, out_dir: str, layout: Layout, only: list | None = None,
               check: bool = True) -> list:
    """clips.json: {"src","mic_wav","words","faces"(optional),"clips":[...]}

    Clips go to `out_dir/NN - Title.mp4`, compilations to `out_dir/Compilados/`, temporary
    files to `out_dir/_trabajo/` (removed after each clip). Every render is verified; if any
    fails, SystemExit is raised after the batch with the list of problems."""
    from .project import PATH_KEYS, absolute
    cfg = json.load(open(clips_json))
    base = os.path.dirname(os.path.abspath(clips_json))
    for k in PATH_KEYS:                        # paths may be relative to the clips.json folder
        if cfg.get(k):
            cfg[k] = absolute(cfg[k], base)
    words = json.load(open(cfg["words"]))
    faces = json.load(open(cfg["faces"])) if cfg.get("faces") and os.path.exists(cfg["faces"]) else {}
    faces = {float(k): v for k, v in faces.items()}
    names = output_names(cfg["clips"])
    work = os.path.join(out_dir, "_trabajo")
    done, failed = [], []
    for clip, name in zip(cfg["clips"], names):
        if only and clip["id"] not in only:
            continue
        if is_compilation(clip):
            for p in chronology_problems(clip["segs"]):
                print(f"warning: compilation {clip['id']}: {p}", file=sys.stderr)
        path = render_clip(cfg["src"], clip, words, cfg["mic_wav"], os.path.join(out_dir, name), layout, faces, work)
        write_description(clip, path)
        done.append(path)
        if check:
            rep = verify(path, allow_silence=music_silences(clip, words, cfg["mic_wav"], cfg["src"],
                                                            layout.audio_mix_track))
            record_verify(work, rep)
            print(rep.summary(), flush=True)
            if not rep.ok:
                failed.append(rep)
        else:
            print("ok", path)
    if failed:
        raise SystemExit("verification FAILED for %d clip(s):\n%s" % (len(failed), "\n".join(r.summary() for r in failed)))
    return done


def concat_clips(files: list, out: str) -> str:
    """Fallback for compilations: join already rendered clips (re-encodes, keeps A/V in sync)."""
    args, fc = [], ""
    for i, f in enumerate(files):
        args += ["-i", f]
        fc += (f"[{i}:v]setsar=1,fps=60,setpts=PTS-STARTPTS[v{i}];[{i}:a]aresample=48000,"
               f"aformat=sample_rates=48000:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}];")
    fc += "".join(f"[v{i}][a{i}]" for i in range(len(files))) + f"concat=n={len(files)}:v=1:a=1[v][a]"
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    ffmpeg(*args, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-profile:v", "high", "-r", "60", "-g", "120", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", out)
    return out
