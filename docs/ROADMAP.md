# Roadmap

Goal: an open-source app where you describe the edit you want in a GUI ("faster here", "zoom on
the boss", "drop this clip") and an AI agent edits the stream using this engine.

## 1. Engine (this repo, v0.1) ✅
Transcription, candidate moments, vertical clips, summary plan/render, FCPXML export.

## 1.5 First working version (v0.2) ✅
Clips and compilations run end to end from the CLI on a real VOD and match the legacy output.
Still untested on real media: `summary render` / `fcpxml` and `transcribe`.
* Fix `tighten` merge for non-chronological segments (`0 <= a - prev_end < 0.15`) + test
* Port `blur_ranges` (clips) and `BLUR` (summary)
* Final file names `NN - Title.mp4`, `Compilados/`; title never burned into the video by default
* Compilations from the CLI; `verify` command (A/V durations, silences, full decode)
* End-to-end run on a real VOD, compared with the legacy output; install docs tested on macOS

## 2. MCP server — first version ✅ (`streamcut mcp`, see `docs/MCP.md`)
Expose the engine as tools so any MCP client (Claude Desktop, Claude Code, other agents) can drive it.
Done: project, transcribe (job), candidates, search/read transcript, get_frame, preview_range (contact
sheet), add/update/remove/get clip, render_clip (job, verified). Still to add: summary tools
(`plan_summary`, `render_chapter`, `export_fcpxml`), a low-res video `preview`, transcript corrections.
Original list:
* `transcribe(src)`, `candidates(top)`, `search_transcript(query)`
* `get_frame(t)` → image, so the agent can look before deciding zooms and crops
* `add_clip / update_clip / render_clip(id)`
* `plan_summary(spec)`, `render_chapter(id)`, `export_fcpxml()`
* `preview(t0, t1)` → low-res render for fast feedback

## 3. Web GUI
* Timeline with transcript, mic loudness and candidate markers
* Chat panel for instructions to the agent; every change is a diff on `clips.json` / the summary spec
* Previews of each clip and chapter, approve/reject

## 4. More outputs: editable projects outside Final Cut
Final Cut Pro is macOS only; the editable project must also work for people on Windows/Linux.
Status: FCPXML 1.10 export verified on the 2026-11-22 VOD (DTD-valid, same structure as the
legacy project: 68 VOD pieces, 19 transitions with whoosh, captions, titles, SFX lanes, markers).

1. **Neutral timeline model** (`summary/timeline_model.py`): one object built from the plan + spec,
   in output frames — VOD pieces, inserts, transitions, mix audio, SFX (lane, volume, trim),
   captions, titles (sticker / card), chapter and to-do markers. `summary/fcpxml.py` becomes an
   exporter of that model instead of reading the plan directly. Tests on the model, no media.
2. **FCP7 XML (`xmeml`) exporter**: Premiere Pro (Windows and macOS) imports it, and so does
   DaVinci Resolve. Highest value next format.
3. **DaVinci Resolve**: check that the existing FCPXML imports as is (Resolve reads FCPXML on every
   platform); otherwise use `xmeml`. Later, optionally, the Resolve scripting API for things XML
   can't carry.
4. **OpenTimelineIO** (`.otio`): evaluate the `opentimelineio` package as an optional dependency —
   its adapters cover FCPXML, `xmeml`, EDL and more, but titles/effects support varies per adapter.
5. CLI: `streamcut summary export --format fcpxml|xmeml|otio`.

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

Work items:
* `Profile` = sources + signals + reframer + assembly template, loaded from JSON; `stream` becomes a preset.
* Multi-file input with audio-based sync (cross-correlation), so a vlog can be many phone clips.
* Subject/speaker tracking that does not assume a fixed facecam box.
* B-roll and music tracks in the summary plan (with ducking under speech).
* Keep the 9:16 clip and FCPXML outputs identical across modes.

## Known limitations
* Zoom rectangles are static (no smooth Ken Burns).
* `xfade` transition names depend on the ffmpeg version (`zoomin` needs ffmpeg ≥ 5).
* Face tracking uses Haar cascades: fine for a webcam facing forward, weak in profile.
