# Roadmap

Goal: an open-source app where you describe the edit you want in a GUI ("faster here", "zoom on
the boss", "drop this clip") and an AI agent edits the stream using this engine.

## 1. Engine (this repo, v0.1) ✅
Transcription, candidate moments, vertical clips, summary plan/render, FCPXML export.

## 1.5 First working version (v0.2) ✅
Clips and compilations run end to end from the CLI on a real VOD and match the legacy output;
`transcribe`, `summary render` and the FCPXML export were checked on the same VOD.
* Fix `tighten` merge for non-chronological segments (`0 <= a - prev_end < 0.15`) + test
* Port `blur_ranges` (clips) and `BLUR` (summary)
* Final file names `NN - Title.mp4`, `Compilados/`; title never burned into the video by default
* Compilations from the CLI; `verify` command (A/V durations, silences, full decode)
* End-to-end run on a real VOD, compared with the legacy output; install docs tested on macOS

## 2. MCP server — first version ✅ (`streamcut mcp`, see `docs/MCP.md`)
Expose the engine as tools so any MCP client (Claude Desktop, Claude Code, other agents) can drive it.
Done: project, transcribe (job), candidates, search/read transcript, get_frame, preview_range (contact
sheet), add/update/remove/get clip, render_clip (job, verified), transcript corrections (`fix_words`),
summary tools (`plan_summary`, `render_summary`, `export_project`), creator profile, OBS scene detection.
Still to add: a low-res video `preview`.
Original list:
* `transcribe(src)`, `candidates(top)`, `search_transcript(query)`
* `get_frame(t)` → image, so the agent can look before deciding zooms and crops
* `add_clip / update_clip / render_clip(id)`
* `plan_summary(spec)`, `render_chapter(id)`, `export_fcpxml()`
* `preview(t0, t1)` → low-res render for fast feedback

## 2.2 Real streams (v0.3, v0.3.1) ✅
Every bug found editing full streams through the MCP server fixed with a test: frame-exact pieces (no
A/V drift), chapter join without AAC drift, pauses hidden in long words, relative project paths,
transcript corrections. streamcut became general-purpose: creator profile + generic skill, guarded by
`tests/test_generic.py`.

## 2.3 v04 vertical style ✅
Card / face framings with face tracking (YuNet), one-word captions, chat cards, handle pill, black and
white ranges. Next: compose the frames with ffmpeg filters or in blocks (today ~2.5x real time in
Python), and learn the framing rules from approved clips.

## 2.5 Editorial skill ✅
`skills/streamcut-editor/SKILL.md`: workflow with the MCP tools, the channel's editorial criteria,
titles and safety rules. Next: learn from approved/rejected proposals (§5).

## 3. Web GUI — first version ✅ (`streamcut ui`, read-only)
Done: project list, clips with player + verification, jobs with progress (jobs.json written by the MCP
server), VOD timeline with clip segments and loud reactions, transcript of a clicked range. Standard
library only, 127.0.0.1. Next: approve/reject proposals and edit titles from the page, then the chat panel.
Original plan:
* Timeline with transcript, mic loudness and candidate markers
* Chat panel for instructions to the agent; every change is a diff on `clips.json` / the summary spec
* Previews of each clip and chapter, approve/reject

## 4. More outputs: editable projects outside Final Cut
Final Cut Pro is macOS only; the editable project must also work for people on Windows/Linux.
Status: FCPXML 1.10 verified on the 2026-11-22 VOD and opened in Final Cut Pro by the author.

1. ✅ **Neutral timeline model** (`summary/timeline_model.py`): VOD pieces, inserts, transitions, SFX
   (lane, level), captions (never across a scene change), titles, markers — in output frames, no media.
   `summary/fcpxml.py` is now an exporter of it (byte-identical output before the caption fix).
2. ✅ **FCP7 XML (`xmeml` v5) exporter** (`summary/xmeml.py`) + `.srt` captions, for Premiere Pro and
   DaVinci Resolve. Checked with OpenTimelineIO's independent `fcp_xml` reader on the 2026-11-22 VOD
   (same duration, 69 cuts + 19 transitions, 30 titles, 32 SFX, 14 media files found).
   **Pending: import test in Premiere Pro and in DaVinci Resolve** (titles as FCP7 "Text" generators
   may come in unstyled or not at all; the markers keep their text either way).
3. **DaVinci Resolve**: check whether the FCPXML also imports as is.
4. **OpenTimelineIO** (`.otio`): optional; note that `opentimelineio` 0.18.1 does not load on
   Python 3.14 ("bad any cast"), so it cannot be a hard dependency yet.
5. ✅ CLI: `streamcut summary export --format fcpxml|xmeml` (`summary fcpxml` kept as an alias).

What does not travel well between editors: styled titles/stickers (export plain text titles, or a
pre-rendered overlay track), zooms and the camera pop-up (markers today; per-editor transforms or a
pre-rendered layer later). Each exporter needs an import test in the real application.

Also: voice-over and drawings — insert user-provided `vo_*.wav` / `dib_*.png` at to-do markers.

## 5. Smarter editing
* Vision model to place zooms on faces/characters (today zoom rectangles are manual)
* Chat log import (Twitch) as another signal for highlights
* Learn the creator's style from approved edits

## 6. Beyond streams: content modes
Streaming is the first mode, not the only one. The core (transcribe → find moments → cut silences →
subtitles → reframe → assemble → export to an NLE) is the same for any spoken video; what changes per
kind of content is *where the picture and sound come from* and *what counts as a good moment*.

Plan: replace the stream-specific `Layout` with a **profile** made of pluggable parts.

| Part | `stream` (today) | `vlog` | `talking-head` / podcast | `tutorial` / screen | `general` |
|---|---|---|---|---|---|
| Sources | OBS multitrack: game + facecam box + mic track | one or many camera files (phone, action cam), separate mic optional | 1–3 cameras + mics, synced by audio | screen recording + webcam | any mix |
| Moment signals | mic loudness, reactions, chat log | speech, laughs, scene/motion changes, location changes | topic changes, quotable sentences | steps ("now we…"), UI changes | weighted mix |
| Reframe to 9:16 | facecam crop / game crop / split | track the main subject | follow the active speaker | zoom on cursor / changed region | auto |
| Assembly | supercut with zooms, SFX, J-cuts | day-in-order story, B-roll over talking, music bed | jump cuts + speaker switches | chapters per step | template |

Done so far (0.8.0): `framing: "vlog"` for clips from one camera file (a 9:16 crop following the face, `wide_ranges`).

Work items:
* `Profile` = sources + signals + reframer + assembly template, loaded from JSON; `stream` becomes a preset.
* Multi-file input with audio-based sync (cross-correlation), so a vlog can be many phone clips.
* Subject/speaker tracking that does not assume a fixed facecam box.
* B-roll and music tracks in the summary plan (with ducking under speech).
* Keep the 9:16 clip and FCPXML outputs identical across modes.

## Known limitations
* Zoom rectangles are static (no smooth Ken Burns).
* `xfade` transition names depend on the ffmpeg version (`zoomin` needs ffmpeg ≥ 5).
* Face tracking (YuNet) works on the facecam box of the recording: a small facecam is enlarged a lot in
  the v04 face framing; a separate camera recording is not supported yet.
* v04 frames are composed in Python (~2.5 min per minute of clip on an M-series Mac).
* Premiere Pro / DaVinci Resolve imports are validated with OpenTimelineIO, not yet in the apps.
