# streamcut

Turn long stream recordings (OBS) into **vertical clips** for TikTok / Reels / Shorts and into an
**edited horizontal summary** in a "supercut" style — subtitles, dynamic cuts to the facecam,
zooms, sound effects, transitions with J-cuts — plus an **editable Final Cut Pro project** so a
human can keep polishing the edit.

It started as the pipeline used to edit Zelda: Ocarina of Time streams with an AI assistant, and
is meant to become the engine of an open-source app where you give editing instructions in a
GUI and an AI agent does the edit (see [docs/ROADMAP.md](docs/ROADMAP.md)). Streaming is the first
**content mode**; vlogs, talking-head/podcasts, tutorials and general content are planned as other
modes on the same engine (roadmap §6).

> **Español:** streamcut convierte grabaciones largas de stream en clips verticales con subtítulos y
> cortes dinámicos, y en un video resumen horizontal estilo *supercut* (zooms, efectos de sonido,
> transiciones, stickers), además de exportar un proyecto editable de Final Cut Pro. Los comandos
> están abajo; el flujo completo está en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). El modo
> streamer es el primero; vlogs, podcasts, tutoriales y contenido general están planeados como otros
> modos sobre el mismo motor (roadmap §6).

## What it does

| Step | Command | Output |
|---|---|---|
| Transcribe the mic-only OBS track (faster-whisper, word timestamps) | `streamcut transcribe` | `words.json`, `segments.txt` |
| Rank loud reactions with the transcript around them | `streamcut candidates` | list of moments to pick from |
| Correct the transcript (names, catchphrases, misheard words); re-applied to the original every time | `streamcut fix` | `_trabajo/corrections.json` |
| Face tracking for camera-only scenes | `streamcut faces` | `faces.json` |
| Vertical clips 1080×1920 (split / game / face punch-in, auto-switched by mic level; word-highlight subtitles; optional blur censoring) and compilations, each verified after rendering | `streamcut clips` | `NN - Title.mp4`, `Compilados/Compilado N - Title.mp4` |
| Check rendered files (A/V duration, silences, full decode) | `streamcut verify` | report, non-zero exit on failure |
| Fallback compilation: join already rendered clips | `streamcut concat` | `.mp4` |
| Check ffmpeg (libass, libx264) and the font | `streamcut doctor` | report |
| Let an AI agent drive all of the above (MCP server: transcript search, frames, clips, renders) | `streamcut mcp` | see [docs/MCP.md](docs/MCP.md) |
| Follow each stream in the browser: clips with player and verification, running jobs, VOD timeline, transcript | `streamcut ui <streams folder>` | local page at http://127.0.0.1:8765 |
| Summary: resolve a spec (chapters + effects in stream time) into an edit decision list | `streamcut summary plan` | `plan.json` |
| Summary: render 1920×1080/60 chapter by chapter and join | `streamcut summary render` | `summary.mp4` |
| Summary: editable project — Final Cut Pro (FCPXML 1.10) or Premiere Pro / DaVinci Resolve (FCP7 XML + `.srt`) | `streamcut summary export --format fcpxml\|xmeml` | `.fcpxml` or `.xml` + `.srt`, and `media/` |

## Requirements

* Python 3.10+
* **ffmpeg** with libass and libx264. On macOS use `brew install ffmpeg-full` (the plain `ffmpeg`
  formula has no libass) and put `/opt/homebrew/opt/ffmpeg-full/bin` first in `PATH` — see
  [docs/INSTALL-macOS.md](docs/INSTALL-macOS.md). ffmpeg 4.4 through 9.x is supported.
* Optional: `opencv-python-headless<5` for face tracking (`pip install -e ".[faces]"`)
* Recommended: the **Poppins** font installed (`brew install --cask font-poppins`; any font name works via the layout file)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,dev]"
streamcut doctor                             # should end with "all good"
```

The first `transcribe` downloads the Whisper model (`small` by default) from Hugging Face. You can
also pass a local model folder with `--model /path/to/faster-whisper-small`.

## Quick start

```bash
SRC="recordings/2026-11-09 22-25-50.mp4"
L=examples/layout.json                       # where the facecam / game sit in your OBS scene

# 1. transcript + candidate moments
streamcut --layout $L transcribe "$SRC" --work work --corrections examples/corrections.es.json
streamcut --layout $L candidates --work work --top 25

# 2. vertical clips: write a clips JSON (see examples/clips.example.json), then
streamcut --layout $L faces  clips.json --out work/faces.json      # only if some clips are camera-only
streamcut --layout $L clips  clips.json --out output/clips     # verifies every render

# 3. horizontal summary: write a spec (see examples/summary.example.json), then
streamcut --layout $L summary plan   summary.json --words work/words.json --out work/plan.json
streamcut --layout $L summary render work/plan.json --src "$SRC" --assets assets --work work/summary --out output/summary.mp4
streamcut --layout $L summary fcpxml work/plan.json --spec summary.json --words work/words.json \
          --src "$SRC" --assets assets --out "output/Final Cut/summary.fcpxml"
```

`assets/` holds your sound effects (`whoosh.wav`, `coin.wav`, … referenced by name in the spec)
and inserts (memes, intros). **No media is included in this repository** — bring your own and
mind the copyright of anything you publish.

## Your creator profile

streamcut and its editorial skill are the same for every creator; what is yours — language, where clips
go and how stream folders are named, title style, what worked on your channel, words the transcriber
keeps getting wrong — goes in `~/.streamcut/creator.json` (`streamcut creator --set ...`, or the agent
asks you the first time). See [docs/CREATOR.md](docs/CREATOR.md) and `examples/creators/`.

## The layout file (OBS profile)

Let streamcut find it from one recording of your OBS scene:

```bash
streamcut profile "recordings/2026-11-22 14-55-53.mp4" --name my-scene
# -> ~/.streamcut/profiles/my-scene.json + my-scene.jpg (check the preview), then:
streamcut --layout my-scene clips clips.json --out output/clips
```

It finds the facecam box (overlay edges that stay put while the game moves; the overlay's own frame
is trimmed) and which audio track is the mix, the game and the mic alone (the mix is the sum of the
other two). If the box is wrong, try `--candidate 2` or give it with `--cam w,h,x,y`.


All boxes are `(w, h, x, y)` on a **2560×1440 canvas**; recordings of any resolution are scaled
to it first, so one layout works for 1080p and 1440p versions of the same OBS scene.

```json
{ "cam": [352, 272, 2, 1166], "game_full": [810, 1440, 875, 0], "game_split": [1432, 1440, 564, 0],
  "cam_crop_w": 1200, "audio_mix_track": 0, "audio_mic_track": 3, "font": "Poppins" }
```

* `cam`: the facecam box in your scene.
* `game_full` / `game_split`: what part of the game is shown in the vertical "game" and "split" views.
* `audio_mic_track`: OBS track that only has your microphone (used for transcription and to detect reactions).
* `audio_game_track`, `music_duck_db`: OBS track with only the game, and how far it is turned down where `music_ranges` mark copyrighted music.
* `cam_popup`: `[x, y, width]` of the camera pop-up in the 1920×1080 summary (cover the facecam box).
* `chat` (optional): box of the chat overlay, blurred in summaries with `"blur_chat": true`.
* `game_strip`: game band under the face in style v04.
* `viewer_count` (optional): box of a Twitch viewer counter in the scene; clips with `"viewer_count": true` show it top right.
* `zoom_y`: where the face punch-in (`Z`) sits inside the facecam box (0 = top, 1 = bottom).
* `blur_pad`, `blur_clip`, `blur_summary`: censoring — pixels kept sharp around the facecam and blur strength.
* One file per OBS scene: `examples/layout.2026-11-17.json` is the scene used since 2026-11-17.

## Hard-won details

These are encoded in the code; they are the reason clips stay in sync:

* Each cut is written as its own piece with **video and audio forced to the same length**
  (`-t` on the output + `trim`). Cutting many segments in one ffmpeg graph drifts the voice
  ahead of the lips, a bit more at every cut.
* In the summary, each chapter item is read by **two demuxers** (one for video, one for audio).
  With a single one, `xfade` makes ffmpeg buffer the next scene in RAM until it is killed.
* Zooms are clipped to the shot they start in, and camera pop-ups never overlap a transition.
* Whisper runs on the **mic-only track**: on the mixed track it hallucinates over game music.

## Status

v0.2: clips and compilations run end to end from the CLI on a real VOD (2026-11-22). See [docs/ROADMAP.md](docs/ROADMAP.md) for the
plan: the MCP server (first version in [docs/MCP.md](docs/MCP.md)), a web GUI, and Premiere / DaVinci Resolve export.

## License

MIT
