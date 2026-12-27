"""Command line interface: `streamcut <command> ...` (run `streamcut -h`)."""
from __future__ import annotations

import argparse
import json
import os

from .config import Layout
from .files import read_json, write_json
from .media import FFmpegError


def _default_layout() -> str | None:
    """Without --layout, the creator profile's OBS profile (if it exists), like the MCP server does."""
    from . import creator
    from .config import resolve_layout
    name = creator.load().get("obs_profile")
    path = resolve_layout(name) if name else None
    return path if path and os.path.exists(path) else None


def _project_name(a) -> str:
    """--name, or the creator's editable_name for the date at the start of the output file name."""
    import re
    from . import creator
    if a.name:
        return a.name
    m = re.match(r"\d{4}-\d{2}-\d{2}", os.path.basename(a.out))
    return creator.editable_name(creator.load(), m.group(0) if m else creator.today())


# ------------------------------------------------------------------------------- arguments

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="streamcut", description="Turn stream recordings into clips and summaries.")
    from . import __version__
    p.add_argument("--version", action="version", version=f"streamcut {__version__}")
    p.add_argument("--layout", help="OBS profile: a layout JSON path or a saved profile name (see `streamcut profile`)")
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("transcribe", help="transcribe the mic track (faster-whisper, word timestamps)")
    t.add_argument("src")
    t.add_argument("--work", required=True, help="working folder (mic.wav, words.json, segments.txt)")
    t.add_argument("--model", default="small", help="whisper size or local model folder")
    t.add_argument("--lang", default=None, help="language code (default: the creator profile's, else detected)")
    t.add_argument("--corrections", help="JSON {wrong: right} applied to the words")
    t.add_argument("--force", action="store_true", help="start over (by default an interrupted run resumes)")

    c = sub.add_parser("candidates", help="rank loud reactions and print them with the transcript around")
    c.add_argument("--work", required=True)
    c.add_argument("--top", type=int, default=25)
    c.add_argument("--out", help="also write the list as JSON")

    f = sub.add_parser("faces", help="track the face for camera-only clips (needs the [faces] extra)")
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
    fx = sub.add_parser("fix", help="correct the transcript (saved in _trabajo/corrections.json, re-applied "
                                    "to the original words every time)")
    fx.add_argument("--work", required=True, help="the stream's _trabajo folder")
    fx.add_argument("--map", nargs="*", default=[], metavar="WRONG=RIGHT",
                    help='word or phrase -> replacement, e.g. "Minecrat=Minecraft" ("x=" deletes x)')
    fx.add_argument("--patch", nargs="*", default=[], metavar="TIME:WORD:NEW", help="one occurrence, e.g. 1215.8:la:")
    fx.add_argument("--delete", nargs="*", default=[], metavar="START-END", help="remove the words in a range")
    fx.add_argument("--insert", nargs="*", default=[], metavar="START-END:TEXT",
                    help="replace what is said in a range, e.g. '3010-3016.5:chat says: go to the castle'")
    pr = sub.add_parser("profile", help="detect the OBS scene (facecam box, audio tracks) of a recording and "
                                        "save it as a profile, with a preview image to check")
    pr.add_argument("src", help="a recording made with that OBS scene")
    pr.add_argument("--name", required=True, help="profile name (saved to ~/.streamcut/profiles/<name>.json) or a .json path")
    pr.add_argument("--candidate", type=int, default=1, help="use the Nth detected box instead of the best one")
    pr.add_argument("--cam", help="facecam box w,h,x,y on the 2560x1440 canvas (overrides the detection)")
    pr.add_argument("--viewer-count", help="Twitch viewer counter box w,h,x,y on the 2560x1440 canvas, if the scene has one")
    sub.add_parser("mcp", help="run the MCP server on stdio so an AI agent can edit (needs the [mcp] extra)")
    cr = sub.add_parser("creator", help="show or edit the creator profile (~/.streamcut/creator.json): language, "
                                        "folders, title style, usual transcription fixes...")
    cr.add_argument("--set", nargs="*", default=[], metavar="FIELD=VALUE",
                    help='e.g. language=es clips_root=~/Videos/clips "folder_pattern={date} {game} ({theme})" '
                         '(lists and objects as JSON)')
    u = sub.add_parser("ui", help="local web page to follow each stream: clips, renders, jobs, timeline")
    u.add_argument("root", nargs="?", default=".", help="folder with the stream folders (or one stream folder)")
    u.add_argument("--port", type=int, default=8765)
    u.add_argument("--no-open", action="store_true", help="don't open the browser")

    sub.add_parser("storage", help="free space, what each stream takes (by month) and the archive disk")
    ar = sub.add_parser("archive", help="copy finished streams and their VODs to the archive disk (archive_root), "
                                        "checking every file; a dry run unless --go")
    ar.add_argument("names", nargs="*", help="stream folder names (default: every stream untouched for 48 h)")
    ar.add_argument("--month", help="YYYY-MM: every stream of that month")
    ar.add_argument("--go", action="store_true", help="copy (without it: only list what would be copied)")
    ar.add_argument("--delete", action="store_true", help="after every file checks out, delete the local copies")
    rs = sub.add_parser("restore", help="bring an archived stream (and its VOD) back to the clips folder")
    rs.add_argument("name", help="stream folder name")
    rs.add_argument("--no-vod", action="store_true", help="only the stream folder")

    s = sub.add_parser("summary", help="horizontal summary: plan / render / fcpxml")
    ss = s.add_subparsers(dest="step", required=True)
    sp = ss.add_parser("plan")
    sp.add_argument("spec")
    sp.add_argument("--words", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--assets", help="folder with the inserts (memes): their real length replaces the spec's dur")
    sp.add_argument("--src", help="the VOD: short pauses where its mix is silent are cut (verify rejects them)")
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
    sx.add_argument("--name", default=None, help="project name (default: the creator profile's editable_name)")
    se = ss.add_parser("export", help="editable project for an editor: fcpxml (Final Cut Pro, DaVinci Resolve) "
                                      "or xmeml (Premiere Pro, DaVinci Resolve; captions as .srt)")
    se.add_argument("plan")
    se.add_argument("--format", choices=["fcpxml", "xmeml"], required=True)
    se.add_argument("--spec", required=True)
    se.add_argument("--words", required=True)
    se.add_argument("--src", required=True)
    se.add_argument("--assets", required=True)
    se.add_argument("--out", required=True)
    se.add_argument("--name", default=None, help="project name (default: the creator profile's editable_name)")
    return p


# ------------------------------------------------------------------------------- commands
# One function per command, (a: parsed arguments, layout: the OBS profile). To add one: its arguments in _parser
# and its function in COMMANDS.

def _transcribe(a, layout: Layout) -> None:
    from . import creator
    from .corrections import fix
    from .transcribe import transcribe
    prof = creator.load()
    corr = read_json(a.corrections) if a.corrections else None
    print(transcribe(a.src, a.work, layout.audio_mic_track, a.model, a.lang or prof.get("language"), corr,
                     force=a.force))
    if prof.get("corrections_map"):
        fix(a.work, {"map": prof["corrections_map"]})


def _candidates(a, layout: Layout) -> None:
    from .analyze import candidates
    res = candidates(os.path.join(a.work, "mic.wav"), os.path.join(a.work, "words.json"), a.top)
    for r in res:
        t = int(r["t"])
        print(f"[{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}] score {r['score']:5.2f}  {r['text'][:160]}")
    if a.out:
        write_json(a.out, res)


def _faces(a, layout: Layout) -> None:
    from .faces import detect
    cfg = read_json(a.clips_json)
    segs = [s for c in cfg["clips"] if c.get("mode") == "cam" for s in c["segs"]]
    write_json(a.out, detect(cfg["src"], segs), indent=None)
    print("faces ->", a.out)


def _clips(a, layout: Layout) -> None:
    from .vertical import render_all
    render_all(a.clips_json, a.out, layout, a.only, check=not a.no_verify)


def _verify(a, layout: Layout) -> None:
    from .verify import record, verify
    reps = [verify(f, check_silence=not a.no_silence) for f in a.files]
    for r in reps:
        print(r.summary())
        d = os.path.dirname(os.path.abspath(r.path))
        for work in (os.path.join(d, "_trabajo"), os.path.join(os.path.dirname(d), "_trabajo")):
            if os.path.isdir(work):                  # file inside a stream folder: remember the result
                record(work, r)
                break
    if any(not r.ok for r in reps):
        raise SystemExit(f"verification FAILED for {sum(not r.ok for r in reps)} file(s)")


def _concat(a, layout: Layout) -> None:
    from .vertical import concat_clips
    from .verify import verify
    r = verify(concat_clips(a.files, a.out))
    print(r.summary())
    if not r.ok:
        raise SystemExit("verification FAILED")


def _storage(a, layout: Layout) -> None:
    from . import storage
    st = storage.status()
    print(f"{st['clips_root']}: {st['free_gb']} GB free of {st['total_gb']} GB ({st['used_pct']} % used); "
          f"streams {st['streams_gb']} GB")
    for m in st["by_month"]:
        print(f"  {m['month']}: {m['streams']} streams, {m['gb']} GB")
    for s_ in st["streams"]:
        arch = f"  [archived: {s_['archived']}]" if "archived" in s_ else ""
        print(f"    {s_['name']}  {s_['gb']} GB{arch}")
    a_ = st["archive"]
    print(f"archive: {a_['root'] or '(no archive_root in the creator profile)'}"
          + (f" — {a_['free_gb']} GB free" if a_.get("connected") else " — not connected" if a_["root"] else ""))
    if st.get("warning"):
        print("warning:", st["warning"])


def _archive(a, layout: Layout) -> None:
    from . import storage
    last = [0]

    def show(d):
        if d["pct"] >= last[0] + 5 or d["pct"] == 100:
            last[0] = d["pct"]
            print(f"  {d['pct']} % ({d['done_gb']} of {d['total_gb']} GB)", flush=True)
    r = storage.archive(month=a.month, names=a.names or None, dry_run=not a.go, delete_source=a.delete,
                        progress=show)
    for it in r["items"]:
        print(f"{it['name']} ({it['gb']} GB): {it['archived']} -> {it['dest']}"
              + (f"\n    VOD -> {it['vod_dest']}" if it.get("vod_dest") else ""))
        if it.get("warning"):
            print("    warning:", it["warning"])
    print(f"to copy: {r['copy_gb']} GB; archive free: {r.get('archive_free_gb', '?')} GB")
    if r["dry_run"]:
        print("dry run: nothing copied (use --go)")
    else:
        print("OK" if r["ok"] else "PROBLEMS:\n  " + "\n  ".join(r["problems"]))
        for d in r.get("deleted", []):
            print("deleted", d)
        if r.get("not_deleted"):
            print(r["not_deleted"])
        if not r["ok"]:
            raise SystemExit(1)


def _restore(a, layout: Layout) -> None:
    from . import storage
    r = storage.restore(a.name, with_vod=not a.no_vod)
    print(("OK " if r["ok"] else "PROBLEMS ") + r["to"] + (f"\n  VOD: {r['vod']}" if r["vod"] else ""))
    if not r["ok"]:
        raise SystemExit("\n".join(r["problems"]))


def _ui(a, layout: Layout) -> None:
    from .webui.server import serve
    serve(a.root, a.port, not a.no_open)


def _creator(a, layout: Layout) -> None:
    from . import creator
    if a.set:
        fields = {}
        for kv in a.set:
            k, v = kv.split("=", 1)
            try:
                fields[k] = json.loads(v)
            except ValueError:
                fields[k] = v
        creator.save(fields)
    prof = creator.load()
    print(f"creator profile: {creator.path()}" + ("" if prof["_exists"] else "  (not created yet: defaults)"))
    print(json.dumps({k: v for k, v in prof.items() if not k.startswith("_")}, ensure_ascii=False, indent=1))
    miss = creator.missing(prof)
    if miss:
        print(f"\nstill to set: {', '.join(miss)}")


def _mcp(a, layout: Layout) -> None:
    from .mcp_server import main as serve
    serve()


def _fix(a, layout: Layout) -> None:
    from .corrections import fix
    from .project import to_seconds

    def rng(x):
        a0, a1 = x.split("-", 1)
        return [to_seconds(a0), to_seconds(a1)]
    new = {"map": dict(m.split("=", 1) for m in a.map),
           "patches": [[to_seconds(p.split(":", 2)[0]), p.split(":", 2)[1], p.split(":", 2)[2]] for p in a.patch],
           "delete": [rng(d) for d in a.delete],
           "insert": [rng(i.split(":", 1)[0]) + [i.split(":", 1)[1]] for i in a.insert]}
    r = fix(a.work, new)
    print(f"{r['changed']} words changed, {r['words']} words; corrections: {r['corrections']}")
    for ex in r["examples"]:
        print(f"  {ex['t']:>9}: {ex['before']!r} -> {ex['after']!r}")


def _profile(a, layout: Layout) -> None:
    from .profile import detect
    cam = tuple(int(v) for v in a.cam.split(",")) if a.cam else None
    vc = tuple(int(v) for v in a.viewer_count.split(",")) if a.viewer_count else None
    r = detect(a.src, a.name, a.candidate, cam, layout if a.layout else None, viewer_count=vc)
    print(f"facecam (w, h, x, y on 2560x1440): {tuple(r['cam'])}")
    for c in r["candidates"]:
        print(f"  candidate {c['n']}: {tuple(c['cam'])}  score {c['score']}")
    t = r["tracks"]
    print(f"audio: mix = track {t['mix']}, game = track {t['game']}, mic = track {t['mic']}, empty = {t['empty']}")
    for note in t["notes"]:
        print("  " + note)
    print(f"profile: {r['profile']}\npreview: {r['preview']}  <- check it before using the profile")


def _doctor(a, layout: Layout) -> None:
    from .doctor import main as doctor
    raise SystemExit(doctor(layout.font))


def _summary(a, layout: Layout) -> None:
    if a.step == "plan":
        from .summary.plan import build_file
        build_file(a.spec, a.words, a.out, layout.font, a.assets, src=a.src, mix_track=layout.audio_mix_track,
                   layout=layout)
    elif a.step == "render":
        from .summary.render import render
        render(a.plan, a.src, a.work, a.out, layout, a.assets, a.chapters, check=not a.no_verify)
    elif a.step == "fcpxml" or (a.step == "export" and a.format == "fcpxml"):
        from .summary.fcpxml import export
        export(a.plan, a.spec, a.words, a.src, a.assets, a.out, layout.audio_mix_track, _project_name(a))
    elif a.step == "export":
        from .summary.xmeml import export
        export(a.plan, a.spec, a.words, a.src, a.assets, a.out, layout.audio_mix_track, _project_name(a))


COMMANDS = {
    "transcribe": _transcribe, "candidates": _candidates, "faces": _faces, "clips": _clips, "verify": _verify,
    "concat": _concat, "storage": _storage, "archive": _archive, "restore": _restore, "ui": _ui,
    "creator": _creator, "mcp": _mcp, "fix": _fix, "profile": _profile, "doctor": _doctor,
    "summary": _summary,
}


def main(argv=None):
    a = _parser().parse_args(argv)
    if not a.layout and a.cmd != "profile":
        a.layout = _default_layout()
    try:
        COMMANDS[a.cmd](a, Layout.load(a.layout))
    except (ValueError, FileNotFoundError, FFmpegError) as e:          # bad input, not a bug: no traceback
        raise SystemExit(f"streamcut {a.cmd}: {e}") from None


if __name__ == "__main__":
    main()
