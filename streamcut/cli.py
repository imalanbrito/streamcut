"""Command line interface: `streamcut <command> ...` (run `streamcut -h`)."""
from __future__ import annotations

import argparse
import json
import os

from .config import Layout


def main(argv=None):
    p = argparse.ArgumentParser(prog="streamcut", description="Turn stream recordings into clips and summaries.")
    p.add_argument("--layout", help="layout JSON (facecam/game boxes, audio tracks). Default: examples layout")
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("transcribe", help="transcribe the mic track (faster-whisper, word timestamps)")
    t.add_argument("src")
    t.add_argument("--work", required=True, help="working folder (mic.wav, words.json, segments.txt)")
    t.add_argument("--model", default="small", help="whisper size or local model folder")
    t.add_argument("--lang", default="es")
    t.add_argument("--corrections", help="JSON {wrong: right} applied to the words")

    c = sub.add_parser("candidates", help="rank loud reactions and print them with the transcript around")
    c.add_argument("--work", required=True)
    c.add_argument("--top", type=int, default=25)
    c.add_argument("--out", help="also write the list as JSON")

    f = sub.add_parser("faces", help="track the face for camera-only clips (needs opencv-python-headless<5)")
    f.add_argument("clips_json")
    f.add_argument("--out", required=True)

    k = sub.add_parser("clips", help="render vertical clips from a clips JSON")
    k.add_argument("clips_json")
    k.add_argument("--out", required=True)
    k.add_argument("--only", nargs="*", help="clip ids to render")
    k.add_argument("--no-verify", action="store_true", help="skip the post-render checks")

    v = sub.add_parser("verify", help="check rendered videos: A/V durations, silences, full decode")
    v.add_argument("files", nargs="+")
    v.add_argument("--no-silence", action="store_true", help="skip silencedetect")

    j = sub.add_parser("concat", help="fallback for compilations: join already rendered clips")
    j.add_argument("out")
    j.add_argument("files", nargs="+")

    sub.add_parser("doctor", help="check ffmpeg (libass, libx264), ffprobe and the subtitle font")
    sub.add_parser("mcp", help="run the MCP server on stdio so an AI agent can edit (needs the [mcp] extra)")

    s = sub.add_parser("summary", help="horizontal summary: plan / render / fcpxml")
    ss = s.add_subparsers(dest="step", required=True)
    sp = ss.add_parser("plan")
    sp.add_argument("spec")
    sp.add_argument("--words", required=True)
    sp.add_argument("--out", required=True)
    sr = ss.add_parser("render")
    sr.add_argument("plan")
    sr.add_argument("--src", required=True)
    sr.add_argument("--assets", required=True, help="folder with sound effects / inserts")
    sr.add_argument("--work", required=True)
    sr.add_argument("--out", required=True)
    sr.add_argument("--chapters", nargs="*")
    sr.add_argument("--no-verify", action="store_true", help="skip the post-render checks")
    sx = ss.add_parser("fcpxml")
    sx.add_argument("plan")
    sx.add_argument("--spec", required=True)
    sx.add_argument("--words", required=True)
    sx.add_argument("--src", required=True)
    sx.add_argument("--assets", required=True)
    sx.add_argument("--out", required=True)
    sx.add_argument("--name", default="Resumen (editable)")
    se = ss.add_parser("export", help="editable project for an editor: fcpxml (Final Cut Pro, DaVinci Resolve) "
                                      "or xmeml (Premiere Pro, DaVinci Resolve; captions as .srt)")
    se.add_argument("plan")
    se.add_argument("--format", choices=["fcpxml", "xmeml"], required=True)
    se.add_argument("--spec", required=True)
    se.add_argument("--words", required=True)
    se.add_argument("--src", required=True)
    se.add_argument("--assets", required=True)
    se.add_argument("--out", required=True)
    se.add_argument("--name", default="Resumen (editable)")

    a = p.parse_args(argv)
    layout = Layout.load(a.layout)

    if a.cmd == "transcribe":
        from .transcribe import transcribe
        corr = json.load(open(a.corrections)) if a.corrections else None
        print(transcribe(a.src, a.work, layout.audio_mic_track, a.model, a.lang, corr))
    elif a.cmd == "candidates":
        from .analyze import candidates
        res = candidates(os.path.join(a.work, "mic.wav"), os.path.join(a.work, "words.json"), a.top)
        for r in res:
            t = int(r["t"])
            print(f"[{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}] score {r['score']:5.2f}  {r['text'][:160]}")
        if a.out:
            json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)
    elif a.cmd == "faces":
        from .faces import detect
        cfg = json.load(open(a.clips_json))
        segs = [s for c in cfg["clips"] if c.get("mode") == "cam" for s in c["segs"]]
        json.dump(detect(cfg["src"], segs), open(a.out, "w"))
        print("faces ->", a.out)
    elif a.cmd == "clips":
        from .vertical import render_all
        render_all(a.clips_json, a.out, layout, a.only, check=not a.no_verify)
    elif a.cmd == "verify":
        from .verify import verify
        reps = [verify(f, check_silence=not a.no_silence) for f in a.files]
        for r in reps:
            print(r.summary())
        if any(not r.ok for r in reps):
            raise SystemExit(f"verification FAILED for {sum(not r.ok for r in reps)} file(s)")
    elif a.cmd == "concat":
        from .vertical import concat_clips
        from .verify import verify
        r = verify(concat_clips(a.files, a.out))
        print(r.summary())
        if not r.ok:
            raise SystemExit("verification FAILED")
    elif a.cmd == "mcp":
        from .mcp_server import main as serve
        serve()
    elif a.cmd == "doctor":
        from .doctor import main as doctor
        raise SystemExit(doctor(layout.font))
    elif a.cmd == "summary":
        if a.step == "plan":
            from .summary.plan import build_file
            build_file(a.spec, a.words, a.out, layout.font)
        elif a.step == "render":
            from .summary.render import render
            render(a.plan, a.src, a.work, a.out, layout, a.assets, a.chapters, check=not a.no_verify)
        elif a.step == "fcpxml" or (a.step == "export" and a.format == "fcpxml"):
            from .summary.fcpxml import export
            export(a.plan, a.spec, a.words, a.src, a.assets, a.out, layout.audio_mix_track, a.name)
        elif a.step == "export":
            from .summary.xmeml import export
            export(a.plan, a.spec, a.words, a.src, a.assets, a.out, layout.audio_mix_track, a.name)


if __name__ == "__main__":
    main()
