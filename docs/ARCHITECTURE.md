# Architecture

```
recording.mp4 (OBS, multitrack audio)
   │
   ├─ transcribe ──► mic.wav, words.json (word timestamps), segments.txt
   │
   ├─ candidates ──► loud reactions + surrounding transcript  ──► a human or an LLM picks moments
   │
   ├─ clips.json ──► vertical.render_clip ──► 1080×1920 clips
   │                   tighten (cut pauses) → exact-length pieces → layout graph + ASS subtitles
                   (vertical.clip_cut: the one cut both the render and verify use)
   │
   └─ summary spec ─► summary.plan (EDL in output time)
                        ├─► summary.render  ──► 1920×1080 video (chapters → join)
                        └─► summary.fcpxml  ──► Final Cut Pro project
```

## Data formats

### words.json
`[{"w": "hola", "s": 12.31, "e": 12.58}, ...]` — times in seconds of the recording.

### corrections.json (in `_trabajo/`)
```json
{"map": {"Minecrat": "Minecraft", "for night": "Fortnite", "uh": ""},
 "patches": [[1215.8, "there", "their"]], "delete": [[2400.0, 2405.5]],
 "insert": [[3010.0, 3016.5, "chat says: go to the castle"]]}
```
Applied by `streamcut fix` / MCP `fix_words` to `words (sin correcciones).json` (the original, saved
once) to produce `words.json`, so it is idempotent. `transcribe` also joins split thousands ("5"
".000" → "5000") and re-applies existing corrections after a new transcription.

### Paths
`project.json` and `clips.json` store paths relative to `_trabajo/` (older absolute paths still load
and are rewritten), so a stream folder can be renamed (`rename_project`) and a moved VOD relinked
(`relink_vod`). Editable projects (.fcpxml/.xml) need absolute URLs; those two tools rewrite them.

### clips.json
```json
{"src": "...mp4", "mic_wav": "work/mic.wav", "words": "work/words.json", "faces": "work/faces.json",
 "clips": [{"id": "01", "title": "Part 2: the castle", "segs": [[a, b], ...], "keep": [0], "sub_from": 2836.0,
            "mode": "cam", "layout": [[0, 2.6, "S"], [2.6, 5.1, "Z"]], "blur_ranges": [[2515.0, 2526.0]]},
           {"id": "K1", "kind": "compilado", "title": "Lo mejor del día", "segs": [[a, b], ...]}]}
```
* `title` names the output file (`name` is accepted as an older alias); `id` is only an internal key
  (`--only`). Clips are written as `NN - Title.mp4`, NN = position among the clips (two digits,
  override with `"n"`); `:` becomes ` - ` and `/ \ ? ¿ * " < > |` are dropped (an unmatched `¿` would look odd). Nothing is burned into
  the video.
* `kind: "compilado"`: many `segs` that should be in chronological order (a warning is printed if
  not). Written to `Compilados/Compilado N - Title.mp4`.
* `blur_ranges` (VOD time): the game is blurred and the facecam (+`blur_pad`) stays sharp, only
  during the overlap with each cut; while blurred, `G` blocks become `S` so the face is visible.
  Ignored in camera mode.
* `music_ranges` (VOD time): copyrighted music (in-game radio, YouTube). There the cut's audio is
  rebuilt from the OBS mic track + the game track at `music_duck_db` (-30 dB) instead of the mix, so
  the voice stays and the music is gone; verification accepts pauses there. Summary spec: `music`.
* `description`: text to post with the clip; written next to it as `NN - Title.txt`.
* `style`: `"classic"` (split / punch-in / game) or `"v04"` (card over the game / tracked face, one word at a
  time, see `streamcut/style_v04.py`); default: the creator profile's `style`. The optional clip field
  `caption_mode` overrides the creator profile with `"face"` (tracked placement) or `"fixed"`. `game_view: "fit"`
  (clip or creator profile; default `"crop"`) lays the clip out as the face on top (1080x1060: the tracked face
  window, or the whole cam box centred in card moments), a white line, and the whole 16:9 stream frame at full
  width (1080x608 at y = 1064) over a blurred, darkened copy of itself; in that panel the profile's `cam`,
  `viewer_count` and `chat` boxes are smeared (`cover_boxes`) so the small facecam and viewers' names don't show.
  For reactions to trailers and shows, where a 9:16 crop loses the content.
  `framing: "vlog"` (clip or creator profile; default `"stream"`) is for videos without a facecam: every frame
  is `C` (a 9:16 crop of the whole frame, or of `content_box` on the canvas, following the face) except
  `wide_ranges` (VOD time), shown `W`: the whole 16:9 frame (1080x608, centred) over a blurred, darkened copy.
  `handle` may name one of the creator profile's `handles` (`style_v04.handle_profile`): its text, colour and
  icon (a PNG, or `"none"`) replace the default tag for that clip. Other v04-only fields:
  `face_ranges` (VOD ranges in face framing), `chat_cards` (`[["message", a, b], ...]`, drawn, no user names),
  `bw_ranges` (black and white), `key_words` (accent colour). Faces are tracked with YuNet (OpenCV
  `FaceDetectorYN`, model in `~/.streamcut/models/`) at 10 fps and smoothed inside each cut. The face framing
  enlarges the facecam box ~5x when it is ~280x210 px of a 1080p stream: a bigger camera in the OBS scene (or
  a separate camera recording) looks much sharper. The creator's `handle` is a small tag on the card's bottom
  edge (card) or on the face/game split (face): it pops in on the first cut to the face for `handle_seconds`,
  again in the last 2 s (`handle_outro`), and gives way to chat cards; `handle_mode: "fixed"` keeps the v0.4
  pill all through the clip, `"off"` hides it; a clip's `"handle": false` hides it in that clip.
* `viewer_count: true`: overlay the scene's Twitch viewer counter (profile field `viewer_count`, a box on the
  2560x1440 canvas) top right, x`viewer_count_scale` (1.75) of its 1080p size on a black@0.55 frame. It is
  cropped from the same cut pieces, so the number changes in sync, and it is blurred with the game.
* `sfx`: `[{"t": VOD time, "name": "vine boom", "vol": 0.4, "trim": 1.5}, ...]`: sound effects mixed over the
  clip's audio (style v04), looked up in the creator's `sfx_dir` (see `audio.find_sfx`); the creator's `handle_sfx`
  plays each time the channel-name tag pops in.
* `segs` are trimmed to speech automatically; indices in `keep` are left as they are (gameplay).
* `sub_from` hides subtitles before that time (e.g. game music picked up by the mic).
* `mode: "cam"` is for scenes where the whole frame is the camera.
* Scene changes (`streamcut/scenes.py`, styles v04 and v05): each segment is sampled at 2 fps; a sample is
  `normal` when YuNet finds a face in the facecam box or the box still correlates (≥ 0.5) with thumbnails of
  the box taken where a face was found (24 frames spread over the VOD, plus the segment's own) — a streamer
  looking down is still there; otherwise `cam_only` if there is a face ≥ 10 % of the frame height elsewhere,
  else `no_cam`. Runs shorter than 4 s take their neighbours' label (a streamer leaning into the camera over a game close-up looks camera-only for a moment). Results
  are cached per segment in `_trabajo/scenes.json`. v04 draws `cam_only` frames with framing `C` (a 9:16 crop
  of the camera's lit area — the connected not-black region around the face — following the face tracked in
  the whole frame, words on the chest, no viewer counter) and `no_cam` frames with `N` (the card framing
  without the card). If the box never shows a face in the reference frames the check is skipped (everything
  `normal`). `scene_check: false` on a clip (or in a summary spec) turns it off. The camera-only scene usually
  has its own chat overlay: OBS profile `cam_only_chat` (canvas box) is always blurred in framing `C`, and in
  summaries under the same rules as `chat` (`blur_chat`, `chat_blur_ranges`) where the camera fills the frame
  (there the normal `chat` box is not blurred: it is not the chat in that scene).
* `layout` overrides the automatic S/Z/G switching.

### summary spec
```json
{"xfade": 0.4, "lead": 0.35, "max_gap": 0.7, "scene_gap": 45, "subtitle_y": 118, "whoosh": "whoosh",
 "inserts": {"meme": {"file": "meme.mp4", "dur": 2.08}},
 "chapters": [{"title": "Intro", "ranges": [[a, b], [a, b, "keep"], {"insert": "meme"}, {"segs": [[a, b], ...]}]}],
 "effects": [{"kind": "sfx", "t": 403.2, "name": "coin", "vol": 0.5, "trim": 2.0},
             {"kind": "zoom", "t0": 4432, "t1": 4436, "rect": [x, y, w, h], "label": "ZOOM to the boss"},
             {"kind": "cam", "t0": 4435.4, "t1": 4437},
             {"kind": "sticker", "t0": 403, "t1": 405, "text": "$ $ $"},
             {"kind": "card", "t0": 4634.6, "t1": 4637.6, "text": "(editor's note)"}],
 "todo_markers": [{"t": 4437, "text": "VO: voice-over goes here"}]}
```
* Times are in the **recording**; `plan` maps them to the output timeline and snaps effects that
  fall in a removed pause to the nearest cut.
* Consecutive ranges more than `scene_gap` seconds apart get an `xfade` transition, a whoosh and a
  J-cut (the next scene's audio starts `lead` seconds early).
* Zoom `rect` is in 1920×1080 output pixels.
* `blur` (or `BLUR`): `[[a, b], ...]` in VOD time; the game is blurred, the facecam stays sharp.
* `blur_chat: true`: blur the scene's chat overlay (OBS profile field `chat`) in the whole summary, where
  viewers' names would otherwise be readable; the editable projects get a marker per chapter.
* `chat_blur_ranges`: `[[a, b], ...]` in VOD time: blur the chat overlay only there (e.g. where a minor's name
  is on screen), when the chat is otherwise left visible. Under `blur`, the facecam and the viewer counter stay
  sharp.
* `style`: `"classic"` or `"v05"` (default: the creator profile's `summary_style`). v05
  (`streamcut/summary/style_v05.py`) composes every item before the transitions: the facecam as a rounded 4:3
  card with a white border and a soft shadow over the scene's camera (OBS profile `summary_card`, default: a
  card covering the camera and viewer counter boxes), cropped around the tracked face; one word at a time on
  the chest, inside the card; a chapter title (number + title) at the start of each chapter, controlled by
  the spec's `chapter_titles` or the creator profile's `summary_titles`. No text
  stickers and no camera pop-ups (`sticker`, `card`, `cam` effects are ignored with a warning); sound
  effects, zooms, blur and music work as in classic. v05 fields (VOD time): `face_ranges` (the card grows to
  900 px for reactions and punchlines), `chat_cards` (`[["message", a, b], ...]`, top right of the card),
  `bw_ranges`, `key_words`; per chapter `"viewer_count": true` (the scene's counter top right, x1.5).
  The editable projects mark the face ranges, chat cards and black and white stretches. With the VOD and the
  OBS profile, `summary plan` checks every range for scene changes (see the clips' notes) and stores them in
  the plan as `scenes`; v05 then shows camera-only stretches full screen (a 16:9 crop of the camera's lit area
  following the face, words on the chest) and camera-off stretches without the card (words at the bottom).

### plan.json (EDL)
Per chapter: `items` (pieces in order, transition type, J-cut flag, output start), `dur`, `fx`
(`zoom`, `cam`, `sfx` in output time) and the full `ass` subtitle/sticker file.

## Does the OBS profile fit the VOD? (`profile.check_fit`)
A stream may use another OBS scene than the creator's usual one (a reaction stream with a bigger camera). The
profile's facecam box is checked against 12 frames spread over the VOD: OBS overlay borders are edges present in
almost every frame (`persistence`, the same maps `detect_layout` uses), so each side of a right box lies on them
(≥ 0.45 of its length, allowing 5 analysis px of offset for the inset); a box from another scene does not. Faces
alone don't tell: a box cut out of a bigger camera still frames the face. Every saved profile is scored on the same
maps, so the warning can name one that fits. `open_project` runs it for a new project or layout (`layout_check` in
project.json, `layout_warning` in the status); `set_layout` switches profile and checks again.

## Storage (`streamcut/storage.py`)
* `status()`: free space of the disk with `clips_root`, each stream folder's size (+ its VOD) grouped by month
  (the date in the folder name, else the dates of the files inside, else the modification time), whether it is
  in the archive (`yes` / `outdated` / `no`), and the archive disk (creator profile `archive_root`).
* `archive()`: projects go to `<archive_root>/<month>/<clips folder>/<stream>`; a project's VOD goes where its
  relative path points from there (`../../../VODs/x.mp4` → `<month>/VODs/x.mp4`), so the archived project opens
  its VOD; if that would leave the month folder, it goes to `<month>/<VOD folder>/` and the archived project is
  re-linked. Plain folders and loose VODs (`vods_root`) go by their own month. Files are copied without macOS
  extended attributes (no `._*` on exFAT), keeping their date, as `.part` then renamed; files already there with
  the same size and date are skipped (resumable; a changed local file is copied again). Then every file is
  checked (size, count; `.DS_Store` and `._*` ignored), the editable projects' absolute paths are pointed at the
  archive, and the archive's LEEME/README gets an index between `=== streamcut ===` markers (the rest of the
  file is kept). Deleting the local copies needs `delete_source` and a clean check, and never touches
  `sfx_dir`, `~/.streamcut`, or a VOD another local project still uses. Without a month or names, streams
  untouched for 48 h with no running job are taken.
* `restore()`: the reverse, for one stream (and its VOD), with the editable projects pointed back.

## Rendering notes
* Every render is verified (`streamcut/verify.py`): video and audio durations within one frame (the
  audio measured as decoded samples, not the container's duration), no `silencedetect=n=-45dB:d=0.6`
  silence, and a full error-free decode.
* `tighten` keeps each segment's speech and splits it at pauses longer than `max_gap` (0.9 s in clips,
  the spec's 0.7 s in the summary). Shorter pauses (≥ 0.45 s) are split too when the published mix is
  silent there (`analyze.mix_quiet`: peak under -42 dB for ≥ 0.5 s, read from `audio_mix_track` of the
  VOD), leaving 0.15 s of silence on each side; the game's sound usually fills those pauses, but on a
  stream with the game muted they are silences `verify` rejects. `keep` segments are never split. The
  summary plan needs the VOD for this (`summary plan --src`; `plan_summary` passes it).
* Segments are quantized to whole frames after `tighten` (`timeline.quantize`); each piece is cut by
  frame count (`setpts=PTS-STARTPTS,fps=60,trim=end_frame=N`) with its audio cut to N/60 s, and the
  joined video is renumbered (`setpts=N/(60*TB)`), so cuts never add up to an A/V offset.
* Vertical clips: stage 1 writes every segment as an exact-length intermediate (ultrafast x264 +
  PCM); stage 2 concatenates and builds the layout with overlays switched by `enable=between(t,…)`.
* Summary: chapters are rendered independently, so a failure or a change only re-renders one
  chapter; the final join is a stream copy.
* FCPXML: the primary storyline uses only the video of the recording and a separate extracted
  mix (`media/audio_mix.m4a`) because OBS files carry several audio tracks that would otherwise
  all play. Zooms and camera pop-ups are exported as to-do markers.
