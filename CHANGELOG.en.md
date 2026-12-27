# Changelog

[Español](CHANGELOG.md) · **English**

All notable changes. Versions follow the milestones in [docs/ROADMAP.md](docs/ROADMAP.md).

## [Unreleased]

## [0.8.0] — 2026-12-27

Everything since 0.4.0 (stages v0.4.1 to v0.7), videos without a facecam and a general review of the code.

### Added
- **Videos without a facecam** (vlogs, one-camera podcasts): `framing: "vlog"` on a clip or in the creator profile makes
  a 9:16 crop that follows the face over the whole frame; `wide_ranges` shows the whole 16:9 frame in those stretches
  and `content_box` limits the crop (e.g. to leave out captions already burned in).
- **Several channel names** (`handles` in the profile): a clip picks one with `"handle": "<key>"`, with its own colour,
  border and icon, to post it on another platform.
- **Full view in v04 clips** (`game_view: "fit"` per clip or in the creator profile): the face on top and the whole
  16:9 stream frame at full width, for reactions to trailers and shows; the scene's small facecam, viewer counter
  and chat are smeared in that panel.
- **Warning when the OBS profile doesn't fit the VOD**: opening a new project checks that the profile's facecam
  box follows that recording's overlay edges (12 frames, ~5 s); if not, `layout_warning` suggests a saved profile
  that does. New tool `set_layout(name)` switches it without editing files.
- **Storage and archive**: `streamcut storage` / `storage_status` report free space, what each stream takes by
  month and whether it is on the archive disk; `streamcut archive` / `archive_streams` copy finished streams and
  their VODs to `archive_root/<month>/…` (profile: `archive_root`, `archive_month_pattern`, `storage_warn_gb`),
  check every file, and delete the local copies only when asked and everything matches; resumable, and it
  updates what changed. `streamcut restore` / `restore_stream` bring them back.
- **Scene changes inside a stream**: every segment is checked (YuNet, 2 frames per second, saved in
  `_trabajo/scenes.json`). In a **camera-only** scene v04 clips show the camera full screen following the face
  (no black around it) and so does the v05 summary; with the **camera off or empty** the game is shown without the
  camera card. `add_clip`, `list_clips`, `preview_range` and `plan_summary` warn per segment before rendering;
  `scene_check: false` turns it off for a clip or a spec.
- **Summary style v05** (`summary_style: "v05"` in the creator profile or `"style": "v05"` in the spec): the
  facecam as a rounded 4:3 card with a white border and a shadow, covering the scene's camera and following
  the face; it grows on reactions (`face_ranges`); one word at a time on the chest, inside the card; chat cards
  (`chat_cards`); a title per chapter; the viewer counter per chapter (`"viewer_count": true`); black and white
  (`bw_ranges`). No text stickers. Every item is composed before the transitions. The editable projects mark
  it with markers.
- `STREAMCUT_HOME` moves the `~/.streamcut` folder, and a guide to forking in `CONTRIBUTING.en.md`.
- OBS profile: `summary_card`, the box of the summary's camera card.

### Changed
- **The channel name in v04 clips is now a tag** next to the facecam (smaller) that pops in on the first cut
  to the face for 3.5 s and again in the last 2 s, and gives way to chat cards. Profile: `handle_mode`
  (`tag` / `fixed` / `off`), `handle_seconds`, `handle_outro`; per clip, `"handle": false`.
- Documentation in Spanish first (`*.md`), with English versions (`*.en.md`).

### Fixed
- **Short pauses that `verify` rejected**: on a stream without game audio, a ~0.7 s pause between two words
  stayed silent and the clip or the summary failed verification. Now, outside `keep` segments, every pause of
  0.45 s or more is checked against the VOD's mix and cut if nothing sounds there. `streamcut summary plan`
  takes `--src` (the VOD) to do this in the summary too.
- **Clips that got lost** when the agent called several tools at once (12 simultaneous `add_clip` calls left one).
  Same for `verify.json`, `jobs.json`, `scenes.json` and `project.json`. The same job can no longer be started
  twice at once.
- Renders that failed in folders with apostrophes, commas, brackets, colons or semicolons in the name.
- A failed render no longer destroys the previous video, and its temporary files are removed in the summary too.
- `creator.json` or `corrections.json` with a syntax error were overwritten on save: now you are told.
- `transcribe` over MCP used Spanish whatever the profile's language.
- A transcription interrupted twice after correcting words lost blocks; an interrupted microphone extraction
  passed for complete.
- `update_clip` did not accept `h:mm:ss` in `sfx` or `sub_from`.
- Invalid FCPXML with quotes in a title or spaces in a sound effect's name; captions carry the creator's language
  (always Spanish before).
- A project made here from a VOD that is only on the archive disk no longer counts that VOD as a local copy: without
  `vods_root` in the profile, `archive --delete` could delete the original on the disk.
- Archiving to an exFAT or NTFS disk: accented names are no longer reported missing, and macOS `._*` files no longer
  stop the rewrite of the editable projects.
- `fix_words` no longer reports a change for two words that start at the same instant.
- `restore` refuses to overwrite local work newer than the archive, and `archive --delete` does not delete a stream
  that changed while it was being copied.
- ffmpeg errors say what failed, not just the exit code.
- Web page: a clip updated while it was playing no longer stays stale, two streams no longer mix when switching
  quickly, and it only answers to `127.0.0.1` / `localhost`.

## [0.4.0] — 2026-12-04

### Added
- **v04 vertical style** (`style: "v04"` in the creator profile or per clip), alongside the classic one:
  - two framings: **card** (the game fills the frame with the facecam on top as a rounded card) and
    **face** (the tracked face on top, a band of game below), with a short punch-in at every change;
  - captions one word at a time with a pop-in, and key words in an accent colour (`key_words` per
    clip and in the profile);
  - **chat cards** (`chat_cards`): chat messages drawn as cards, never with the user name;
  - the creator's `handle` on a pill, black and white ranges (`bw_ranges`), the viewer counter and
    blur in both framings;
  - `face_ranges` to choose the face framing by hand. Without it, the framing follows who is talking.
- Face tracking with **YuNet** (`cv2.FaceDetectorYN`): 10 fps on the facecam box, smoothed inside
  each cut. The model downloads once to `~/.streamcut/models/`.
- Summary: `blur_chat` blurs the scene's chat overlay (OBS profile field `chat`) and adds a marker per
  chapter in the editable projects.
- `streamcut --version`. Without `--layout`, CLI commands now use the creator profile's `obs_profile`.
- Docs: [AI agent guide](docs/AGENT-GUIDE.en.md), `AGENTS.md`, contributing guide, CI.

### Fixed
- Face tracking with **OpenCV 5** (`module 'cv2' has no attribute 'CascadeClassifier'`). Haar cascades
  are now only a fallback for old OpenCV 4, and the `<5` pin is removed.
- Classic render without a mic track no longer crashes: it falls back to the split layout with a warning.

## [0.3.1] — 2026-11-30

### Added
- **General-purpose**: a creator profile (`~/.streamcut/creator.json`, `streamcut creator`, MCP
  `creator_profile` / `save_creator_profile`) holds everything personal, and the skill is now generic.
  `tests/test_generic.py` fails if creator data leaks into what ships. Example profiles are in
  `examples/creators/`.
- Twitch viewer counter in clips about viewers (`viewer_count: true`, OBS profile box `viewer_count`).

### Fixed
- Joining summary chapters no longer drifts the audio (AAC priming/padding). Each chapter's audio is
  now decoded and trimmed to its frames.
- Pauses hidden inside a long word (Whisper stretches words over pauses) are measured on the mic
  and cut.

## [0.3.0] — 2026-11-29

Fixes from the first full stream edited with the MCP server.

### Fixed
- A/V drift in clips with many pieces: segments are quantized to whole frames and each piece is cut by
  frame count.
- Blurred pieces lost a frame. The final audio was one AAC frame short. `verify` now measures the
  decoded audio.
- Inserts failed in ffmpeg 4.4 (channel layout after `loudnorm`), and insert durations are now read
  from the file.
- Paths inside a project are relative, so a stream folder can be renamed (`rename_project`) and a
  moved VOD relinked (`relink_vod`).

### Added
- Transcript corrections: `streamcut fix` / MCP `fix_words`, idempotent and saved in `corrections.json`.
- Censor and music markers in the FCPXML / xmeml projects.
- Summary in the MCP server: `plan_summary`, `render_summary`, `export_project`.
- `project_status` reports `server_outdated` when the code on disk is newer than the server.

## [0.2.0] — 2026-11-23

First working version: a stream can be edited end to end with the CLI.

### Added
- Censoring (`blur_ranges`, summary `blur`), final file names `NN - Title.mp4`, compilations, `verify`
  after every render, `streamcut doctor`, a macOS install guide.
- MCP server (`streamcut mcp`) and the editorial skill.
- Premiere Pro / DaVinci Resolve export (FCP7 XML + `.srt`) from a neutral timeline model.
- `streamcut ui`: a read-only local page to follow each stream.
- `music_ranges` (copyrighted music removed and the voice kept), a description file per clip, and
  assisted OBS profiles (`streamcut profile` / `detect_layout`). Interrupted transcriptions resume.

### Fixed
- `tighten` merged non-chronological segments, so a 60 s clip could come out 4.5 s long.

## [0.1.0] — 2026-11-22

Initial engine: transcription, candidate moments, vertical clips, summary plan / render, FCPXML export.

[0.4.0]: https://github.com/imalanbrito/streamcut/releases/tag/v0.4.0
[0.8.0]: https://github.com/imalanbrito/streamcut/releases/tag/v0.8.0
