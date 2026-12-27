"""MCP server: lets an AI agent (Claude Desktop, Claude Code, any MCP client) edit a stream.

Run with `streamcut mcp` (stdio). The agent opens a project (the output folder of one stream),
transcribes it, searches the transcript, looks at frames, writes clips and renders them. Long
operations run as background jobs; poll them with `job_status`.

Times can be given as seconds (3725.5) or as "h:mm:ss" ("1:02:05.5"); they are VOD times.
"""
from __future__ import annotations

import functools
import os

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import project as P

INSTRUCTIONS = """streamcut turns a long stream recording (VOD) into vertical clips for TikTok/Reels/Shorts,
compilations and a horizontal supercut summary.

Start with creator_profile(): who the creator is (language, audience, where clips go and how folders are
named, title style, what worked on their channel, usual transcription fixes, OBS profile). If it is
missing or incomplete, ask the creator the missing fields in one short message and save them with
save_creator_profile — then follow that profile in everything below.

A new OBS scene (or none saved yet): detect_layout on one recording, check the preview with the creator,
then use the profile name as `layout` in open_project (or save it as the creator's obs_profile).

Project folder: one per stream, named with the creator's folder_pattern under their clips_root (ask the
fields you can't infer, e.g. the theme; a bare folder name in open_project goes under clips_root). Never
name it after the VOD file; rename later with rename_project.

Workflow: open_project -> transcribe (job, ~10 min for 3 h) -> fix_words for misheard names ->
candidates / search_transcript / read_transcript to find moments -> get_frame / preview_range to look ->
propose to the creator -> add_clip -> render_clip (job) -> job_status until done -> fix and re-render if
verification fails. When a stream is finished: storage_status, and if space is short propose
archive_streams (dry run first; deleting the local copies only when the creator says so).

All times are VOD seconds (or "h:mm:ss"). A clip is a list of segments [[start, end], ...] played in
order; silences inside are trimmed automatically, so give generous ranges around the speech.
Segment indices listed in `keep` are not trimmed (gameplay with no talking). `kind: "compilado"`
makes a compilation (segments in chronological order).

Editorial basics (the creator profile adds their own): a goal or question in the first second; a
complete mini story (goal -> attempts -> punchline); cuts every few seconds, no dead air; the creator's
clip_length; end on a punchline or a call to action; chronological order. Always blur nudity
(blur_ranges), never show full names of chat users, avoid copyrighted music (music_ranges). Titles are
short hooks in the creator's language and style; they become the file name, never burned in."""

mcp = MCPServer("streamcut", instructions=INSTRUCTIONS)


def _code_mtime() -> float:
    """Newest modification time of the package's .py files."""
    root = os.path.dirname(os.path.abspath(__file__))
    newest = 0.0
    for d, _dirs, files in os.walk(root):
        for f in files:
            if f.endswith(".py"):
                newest = max(newest, os.path.getmtime(os.path.join(d, f)))
    return newest


# Renders run in threads of this process, so a fix to the package only applies after the client
# restarts the server (Claude Desktop: quit and open it again). project_status reports it.
_STARTED_CODE = _code_mtime()


def tool(fn):
    """Register a tool; expected errors (bad input, missing project/transcript/clip) reach the agent
    as a plain message instead of a generic "Error executing tool"."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (ValueError, KeyError, FileNotFoundError, RuntimeError) as e:
            raise ToolError(str(e.args[0]) if isinstance(e, KeyError) and e.args else str(e)) from None
    return mcp.tool()(wrapper)

_jobs = P.Jobs()
_state: dict = {"project": None}


def _label(key: str) -> str:
    from .creator import labels
    return labels()[key]


def _project() -> P.Project:
    if _state["project"] is None:
        raise ValueError("no project open: call open_project first")
    return _state["project"]


def _status(p: P.Project) -> dict:
    meta = p.meta()
    has_words = os.path.exists(p.words_path)
    return {"out_dir": p.out, "src": meta.get("src"), "layout": meta.get("layout") or "default",
            "vod_duration": P.hms(p.vod_duration()), "transcript": has_words,
            "n_words": len(p.words()) if has_words else 0, "clips": p.clip_summary(),
            "jobs": [j for j in _jobs.all() if j["state"] == "running"],
            **({"layout_warning": w} if (w := p.layout_warning()) else {}),
            **({"server_outdated": "streamcut's code changed after this server started: restart the MCP client "
                                   "(e.g. quit and reopen Claude Desktop) to use it — not while a job is running"}
               if _code_mtime() > _STARTED_CODE + 1 else {})}


# ------------------------------------------------------------------------------- creator

@tool
def creator_profile() -> dict:
    """Who is editing: language, audience, clips_root and folder_pattern, summary/editable names, OBS
    profile, clip length, title and description style with examples, hashtags, editorial notes (what
    worked on their channel), usual transcription fixes. `missing` lists what to ask the creator first;
    `exists` false means there is no profile yet (defaults shown)."""
    from . import creator
    prof = creator.load()
    out = {k: v for k, v in prof.items() if not k.startswith("_")}
    return {**out, "exists": prof["_exists"], "missing": creator.missing(prof), "file": creator.path(),
            "existing_projects": _existing(creator.clips_root(prof))}


@tool
def save_creator_profile(fields: dict) -> dict:
    """Save (merge) creator profile fields after asking the creator, e.g. {"language": "es", "clips_root":
    "~/Videos/clips", "folder_pattern": "{date} {game} day {n} ({theme})", "obs_profile": "my-scene",
    "title_style": "...", "corrections_map": {"Minecrat": "Minecraft"}}. folder_pattern fields: {date},
    {game}, {n}, {theme}. summary_file / editable_name may use {date}."""
    from . import creator
    prof = creator.save(fields)
    return {k: v for k, v in prof.items() if not k.startswith("_")} | {"missing": creator.missing(prof)}


def _existing(root: str, limit: int = 12) -> list:
    """Most recent stream folders under the clips root (to suggest the next name/number)."""
    try:
        names = [n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)) and not n.startswith((".", "_"))]
    except OSError:
        return []
    return sorted(names)[-limit:]


# ------------------------------------------------------------------------------- project

@tool
def open_project(out_dir: str, src: str | None = None, layout: str | None = None) -> dict:
    """Open (or create) the project of one stream. `out_dir` is the stream's output folder (clips are
    written there, working files in out_dir/_trabajo): a path, or just a folder name — then it goes under
    the creator's clips_root. Name it with the creator's folder_pattern (see creator_profile). For a new
    project pass `src`, the VOD path; `layout` is the OBS profile (name or JSON path), by default the
    creator's obs_profile. A new project (or a new layout) is checked against the VOD (~5 s): if the profile's
    facecam box does not fit this recording, `layout_warning` says so and how to fix it (set_layout) — do
    that before rendering anything."""
    from . import creator
    prof = creator.load()
    out = creator.resolve_out_dir(prof, out_dir)
    if src and not layout and not os.path.exists(os.path.join(out, "_trabajo", "project.json")):
        layout = prof.get("obs_profile")
    _state["project"] = P.Project.open(out, src, layout, check_layout=True)
    return _status(_state["project"])


@tool
def set_layout(name: str) -> dict:
    """Use another OBS profile for the open project (a saved profile name, or a JSON path) — when
    `layout_warning` says the current one does not fit the VOD, or the stream used another scene. Clips
    already rendered stay as they are: render them again to use it. Checks the new profile against the VOD."""
    p = _project()
    p.set_layout(name)
    return _status(p)


@tool
def project_status() -> dict:
    """VOD, transcript, clips (with estimated duration after trimming silences and whether they are
    rendered) and running jobs."""
    return _status(_project())


@tool
def job_status(job_id: str | None = None) -> dict | list:
    """State of a background job (running / done / failed, elapsed seconds, result or error).
    Without job_id: all jobs of this session."""
    return _jobs.status(job_id) if job_id else _jobs.all()


@tool
def detect_layout(src: str, name: str, candidate: int = 1, cam: list[int] | None = None,
                  viewer_count: list[int] | None = None) -> list:
    """Detect the OBS scene of a recording — where the facecam is and which audio track is the mix, the
    game and the mic alone — and save it as a profile `name` (use it as `layout` in open_project).
    Returns the result and a preview image: the facecam box (yellow) and game crops (violet) on the
    stream, plus the vertical split / punch-in / full-game views. Check that the split view shows the
    whole face with no overlay border or game; if not, call again with candidate=2, 3 or with
    cam=[w, h, x, y] on the 2560x1440 canvas. `viewer_count`: [w, h, x, y] of the scene's Twitch viewer
    counter on the same canvas, if it has one. Takes ~30 s. Use it once per OBS scene, not per stream."""
    from .profile import detect
    src = os.path.abspath(os.path.expanduser(src))
    if not os.path.exists(src):
        raise FileNotFoundError(src)
    r = detect(src, name, candidate, tuple(cam) if cam else None,
               viewer_count=tuple(viewer_count) if viewer_count else None)
    info = {k: r[k] for k in ("profile", "cam", "candidates", "tracks")}
    return [info, Image(path=r["preview"])]


# ------------------------------------------------------------------------------- transcript

@tool
def transcribe(model: str = "small", language: str | None = None, force: bool = False) -> dict:
    """Start transcribing the microphone track (background job, ~10 min for a 3 h VOD on a Mac).
    An interrupted transcription (app restarted) resumes where it stopped; a complete one is not
    repeated unless force=true. `language`: Whisper code ("en", "es"...), only to override the creator
    profile's (detected automatically if it has none). `model` is a faster-whisper size or a local model folder. Progress:
    job_status."""
    p = _project()
    jid = _jobs.start("transcribe", p.transcribe, model, language, force, log_dir=p.work, label=_label("transcription"))
    return {"job_id": jid, "progress_file": os.path.join(p.work, "progress.txt")}


@tool
def fix_words(map: dict | None = None, patches: list | None = None, delete: list | None = None,
              insert: list | None = None) -> dict:
    """Correct the transcript (subtitles come from it). Corrections are kept in _trabajo/corrections.json
    and always re-applied to the original transcript, so calling this again only adds to them.
    `map`: {"wrong word or phrase": "right"} for every occurrence (case and punctuation ignored; "" deletes),
    e.g. {"Minecrat": "Minecraft", "for night": "Fortnite"}; recurring ones belong in the creator profile's
    corrections_map (applied to every new transcription). `patches`: [[time, "word",
    "new"], ...] for one occurrence. `delete`: [[start, end], ...] removes the words said in a range.
    `insert`: [[start, end, "text"], ...] replaces what is said in a range (e.g. the streamer reading
    the chat). Times are VOD seconds or "h:mm:ss". Re-render clips afterwards to update their subtitles."""
    from .corrections import fix
    p = _project()
    new = {"map": map or {},
           "patches": [[P.to_seconds(t), w, n] for t, w, n in (patches or [])],
           "delete": [[P.to_seconds(a), P.to_seconds(b)] for a, b in (delete or [])],
           "insert": [[P.to_seconds(a), P.to_seconds(b), txt] for a, b, txt in (insert or [])]}
    return fix(p.work, new)


@tool
def candidates(top: int = 25) -> list:
    """Loudest reactions in the stream with the transcript around each one: a starting list of moments."""
    from .analyze import candidates as find
    p = _project()
    res = find(p.mic_wav, p.words_path, top)
    return [{"t": round(r["t"], 1), "time": P.hms(r["t"]), "score": round(r["score"], 2), "text": r["text"]}
            for r in res]


@tool
def search_transcript(query: str, limit: int = 30) -> list:
    """Find where a word or phrase is said (ignores accents, case and punctuation; the last word may
    be a prefix). Hits closer than 20 s are merged. Returns time and the words around each hit."""
    return P.search_words(_project().words(), query, limit=limit)


@tool
def read_transcript(start: float | str, end: float | str) -> list:
    """Transcript between two VOD times, one line per phrase with start/end seconds (max 15 minutes)."""
    t0, t1 = P.to_seconds(start), P.to_seconds(end)
    if t1 - t0 > 900:
        raise ValueError("range too long: ask for 15 minutes or less")
    return P.transcript_lines(_project().words(), t0, t1)


# ------------------------------------------------------------------------------- looking

@tool
def get_frame(t: float | str) -> Image:
    """A still of the VOD at time t, to check what is on screen (facecam, game, chat, nudity...)."""
    return Image(path=_project().frame(P.to_seconds(t)))


@tool
def preview_range(start: float | str, end: float | str, n: int = 6) -> list:
    """n stills (2-12) evenly spaced between start and end, tiled into one image: a quick look at a range.
    Ranges up to 10 min are also checked for scene changes (a camera-only scene, the camera off): a text
    warning follows the image when there is one."""
    p = _project()
    t0, t1 = P.to_seconds(start), P.to_seconds(end)
    out = [Image(path=p.contact_sheet(t0, t1, n))]
    if t1 - t0 <= 600:
        out += [f"warning: {w}" for w in p.scene_warnings([[t0, t1]])]
    return out


# ------------------------------------------------------------------------------- clips

@tool
def list_clips() -> list:
    """Clips of the project: id, title, output file name, estimated duration, rendered or not."""
    return _project().clip_summary()


@tool
def get_clip(clip_id: str) -> dict:
    """Full definition of one clip (segments, keep, blur_ranges, ...) plus its transcript."""
    p = _project()
    c = P.find_clip(p.clips(), clip_id)
    words = p.words() if os.path.exists(p.words_path) else []
    text = [{"seg": [a, b], "text": " ".join(w["w"] for w in words if a <= w["s"] < b)} for a, b in c["segs"]]
    return {**c, "transcript": text}


@tool
def add_clip(title: str, segs: list, keep: list[int] | None = None, sub_from: float | None = None,
             kind: str | None = None, blur_ranges: list | None = None, music_ranges: list | None = None,
             mode: str | None = None, description: str | None = None, viewer_count: bool | None = None,
             style: str | None = None, face_ranges: list | None = None, chat_cards: list | None = None,
             bw_ranges: list | None = None, key_words: list[str] | None = None,
             handle: bool | str | None = None, caption_mode: str | None = None, sfx: list | None = None,
             game_view: str | None = None, scene_check: bool | None = None, framing: str | None = None,
             wide_ranges: list | None = None) -> dict:
    """Add a clip. `segs`: [[start, end], ...] in VOD time, played in this order. `keep`: indices of
    segments not to trim (silent gameplay). `sub_from`: hide subtitles before this VOD time.
    `kind`: "compilado" for a compilation. `blur_ranges`: [[start, end], ...] VOD time to blur the game
    (facecam stays sharp). `music_ranges`: [[start, end], ...] VOD time where copyrighted music plays
    (in-game radio, YouTube): there the game audio is turned down and the voice kept, so the platform
    does not mute the clip. `mode`: "cam" for camera-only scenes. `description`: text to post with the
    clip (hook + a question to comment + hashtags), saved next to the video as "NN - Title.txt".
    `viewer_count`: true ONLY when the clip is about how many viewers the stream has ("tenemos 4 en
    Twitch", a record): shows the scene's Twitch viewer counter top right (needs it in the OBS profile).
    Style "v04" (default: the creator's `style`): `face_ranges` [[start, end], ...] VOD time shown as the
    face framing (card over the game elsewhere; without it the framing follows who is talking);
    `chat_cards` [["message", start, end], ...] VOD time, drawn chat messages (no user names) when the
    streamer reads the chat and it is part of the joke; `bw_ranges` black and white stretches (sad or
    humiliating punchlines); `key_words` shown in the accent colour; `handle`: false hides the creator's
    channel name in this clip; `caption_mode`: "face" follows the tracked face, "fixed" uses fixed placement
    (default: the creator's `caption_mode`); `sfx` [{"t": VOD time, "name": "vine boom", "vol": 0.4}, ...]:
    sound effects on punchlines (files in the creator's `sfx_dir`, matched by the words of the name; one every
    10-15 s at most); `game_view`: "fit" shows the whole stream frame at full width under the face (reactions
    to trailers, shows, anything where cropping the game loses the content; the scene's small facecam, viewer
    counter and chat are smeared in that panel), "crop" the usual crops (default: the creator's `game_view`).
    Not for normal gameplay: the fit panel is small.
    `handle`: also the name of one of the creator profile's `handles` (another channel name with its own colour
    and icon, e.g. for a video posted on another platform). `framing`: "vlog" for videos without a facecam (vlogs,
    one-camera podcasts): a 9:16 crop that follows the face over the whole frame, and `wide_ranges` [[start, end],
    ...] VOD time shown as the whole 16:9 frame (landscapes, a stage, group shots); use scene_check false with it.
    With framing "vlog", `content_box` [w, h, x, y] (2560x1440 canvas, set with update_clip) limits the crop, e.g.
    to leave out captions already burned into the video.
    Returns the clip with its id, plus `scene_warnings` when a segment shows only the camera (a camera-only
    scene: rendered full screen following the face) or no camera (off, frozen, empty box: rendered without the
    card): look at them with preview_range before rendering. `scene_check`: false turns that detection off
    for this clip (when a warning is wrong)."""
    p = _project()
    opts = {"keep": keep, "sub_from": sub_from, "kind": kind, "blur_ranges": blur_ranges or None,
            "music_ranges": music_ranges or None, "mode": mode,
            "description": description, "viewer_count": viewer_count, "style": style,
            "face_ranges": face_ranges or None, "chat_cards": chat_cards or None,
            "bw_ranges": bw_ranges or None, "key_words": key_words,
            "handle": handle if handle is False or isinstance(handle, str) else None,
            "framing": framing, "wide_ranges": wide_ranges or None, "caption_mode": caption_mode,
            "game_view": game_view, "scene_check": False if scene_check is False else None,
            "sfx": sfx or None}
    opts = P.parse_times({**opts, "segs": segs})
    dur = p.vod_duration()
    with p.edit_clips() as cfg:
        clip = P.add_clip(cfg, title, opts.pop("segs"), dur, **opts)
    return _with_scene_warnings(p, clip)


def _with_scene_warnings(p: P.Project, clip: dict) -> dict:
    """The clip plus `scene_warnings`: segments where the stream shows only the camera or no camera (they
    render full screen / without the camera card in style v04). Check them with preview_range; drop or move
    the segment, or set `scene_check: false` if the warning is wrong."""
    warns = p.scene_warnings(clip["segs"]) if clip.get("scene_check", True) else []
    return {**clip, "scene_warnings": warns} if warns else clip


@tool
def update_clip(clip_id: str, changes: dict) -> dict:
    """Change fields of a clip, e.g. {"title": "...", "segs": [[a, b], ...], "keep": [2],
    "blur_ranges": [[a, b]], "music_ranges": [[a, b]], "description": "...", "game_view": "fit"} — any field
    add_clip takes. A null value removes an optional field (e.g. {"game_view": null}: back to the creator's
    default). Changing `segs` returns `scene_warnings` like add_clip."""
    p = _project()
    changes, dur = P.parse_times(changes), p.vod_duration()
    with p.edit_clips() as cfg:
        clip = P.update_clip(cfg, clip_id, dur, **changes)
    return _with_scene_warnings(p, clip) if "segs" in changes else clip


@tool
def remove_clip(clip_id: str) -> dict:
    """Delete a clip from the project (an already rendered video file is left on disk)."""
    p = _project()
    with p.edit_clips() as cfg:
        c = P.remove_clip(cfg, clip_id)
    return {"removed": c["id"], "title": c.get("title")}


@tool
def render_clip(clip_id: str) -> dict:
    """Render one clip to "NN - Title.mp4" in the project folder (background job, ~30-90 s). The
    result includes the verification (A/V durations, silences, decode errors); a clip is only
    finished if ok is true."""
    p = _project()
    p.words()
    title = P.find_clip(p.clips(), clip_id).get("title") or clip_id
    return {"job_id": _jobs.start(f"render_{clip_id}", p.render, clip_id, log_dir=p.work, label=f"{_label('render')}: {title}")}


# ------------------------------------------------------------------------------- moving things

@tool
def rename_project(new_name: str) -> dict:
    """Rename the stream folder, e.g. once the theme is decided (follow the creator's folder_pattern).
    Clips, transcript and editable projects keep working (paths inside are relative; the absolute ones
    in .fcpxml/.xml are rewritten). Not while a job is running."""
    _state["project"] = _project().rename(new_name)
    return _status(_state["project"])


@tool
def relink_vod(src: str) -> dict:
    """The VOD was moved: point the project (and its editable projects) to its new path."""
    changed = _project().relink(src)
    return {"src": _project().src, "rewritten": changed}


# ------------------------------------------------------------------------------- summary

@tool
def plan_summary(spec: dict, assets: str | None = None) -> dict:
    """Plan the horizontal supercut summary from a spec (chapters of VOD ranges + effects in VOD time;
    format in docs/ARCHITECTURE.md, example examples/summary.example.json): saved as
    _trabajo/summary_spec.json, plan in _trabajo/summary_plan.json. `assets`: folder with the sound
    effects and inserts (memes), remembered for this project. Returns chapters with their durations,
    the total and warnings (e.g. an insert whose real length differs from the spec).
    Style "v05" (spec `style`, default: the creator's `summary_style`): the facecam as a card with the words
    on it, no text stickers; spec fields `face_ranges` [[start, end], ...] (VOD time: the card grows for
    reactions and punchlines), `chat_cards` [["message", start, end], ...], `bw_ranges`, `key_words`, and
    per chapter `"viewer_count": true` (chapters about the viewer count). `chapter_titles` overrides the
    creator's v05 title setting. For either style, `chat_blur_ranges` lists VOD ranges to blur the OBS chat
    overlay, and `blur_chat: true` blurs it throughout. Ranges where the stream shows only the camera or no
    camera come back as warnings (v05 shows them full screen / without the card); `"scene_check": false` in
    the spec turns that off."""
    p = _project()
    if assets:
        p.set_assets(assets)
    return p.plan_summary(spec)


@tool
def render_summary(chapters: list[str] | None = None) -> dict:
    """Render the summary (background job, a few minutes). Without `chapters`: every chapter, joined into
    the creator's summary_file name and verified. With chapters (e.g. ["03"]): only
    those, to check them; the joined video is not rebuilt."""
    p = _project()
    label = _label("summary_job") + (f" ({_label('chapters')} {', '.join(chapters)})" if chapters else "")
    return {"job_id": _jobs.start("summary", p.render_summary, chapters, log_dir=p.work, label=label)}


@tool
def export_project(format: str = "fcpxml") -> dict:
    """Editable project of the summary: "fcpxml" -> Final Cut/ (Final Cut Pro, also DaVinci Resolve), "xmeml"
    -> Premiere-Resolve/ (Premiere Pro, DaVinci Resolve; captions as .srt). Censored and music ranges are
    marked on the timeline (the editor shows the original VOD)."""
    return _project().export_project(format)


# ------------------------------------------------------------------------------- storage

@tool
def storage_status() -> dict:
    """Free space on the disk with the streams, what each stream takes (by month, and whether it is already
    in the archive), and the archive disk (the creator's archive_root: connected, free space). `warning` when
    free space is under the creator's storage_warn_gb. Call it when a stream is finished."""
    from . import storage
    return storage.status()


@tool
def archive_streams(month: str | None = None, names: list[str] | None = None, dry_run: bool = True,
                    delete_source: bool = False) -> dict:
    """Copy finished streams (project folder + its VOD; also plain folders and loose VODs) to the archive disk,
    in <archive_root>/<month>/..., and check every file (size and count). `month`: "YYYY-MM"; `names`: stream
    folder names; neither: every stream untouched for 48 h. dry_run (default) only lists what would be copied
    (new / update / already archived) and the space: show it to the creator first. With dry_run false it runs
    as a background job (job_status shows progress); resumable. `delete_source`: delete the local copies after
    every file checks out — ONLY when the creator explicitly asked to delete; the creator's tools (sound
    effects, ~/.streamcut) are never deleted. Projects in the archive open from there (their VOD sits in the
    month's VOD folder)."""
    from . import storage
    if dry_run:
        return storage.archive(month=month, names=names, dry_run=True)
    label = _label("archive_job") + (f" {month}" if month else "") + (f": {', '.join(names)}" if names else "")
    return {"job_id": _jobs.start("archive", storage.archive, month=month, names=names, dry_run=False,
                                  delete_source=delete_source, progress=True, label=label)}


@tool
def restore_stream(name: str, with_vod: bool = True) -> dict:
    """Bring an archived stream (folder name) and its VOD back from the archive disk to the clips folder, to
    edit or re-render it (background job). The archive copy is kept; open it with open_project afterwards."""
    from . import storage
    return {"job_id": _jobs.start("restore", storage.restore, name, with_vod=with_vod, progress=True,
                                  label=f"{_label('restore_job')}: {name}")}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
