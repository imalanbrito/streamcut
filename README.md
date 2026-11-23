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
| Face tracking for camera-only scenes | `streamcut faces` | `faces.json` |
| Vertical clips 1080×1920 (split / game / face punch-in, auto-switched by mic level; word-highlight subtitles) | `streamcut clips` | `NN - name.mp4` |
| Summary: resolve a spec (chapters + effects in stream time) into an edit decision list | `streamcut summary plan` | `plan.json` |
| Summary: render 1920×1080/60 chapter by chapter and join | `streamcut summary render` | `summary.mp4` |
| Summary: export as Final Cut Pro project (FCPXML 1.10) | `streamcut summary fcpxml` | `.fcpxml` + `media/` |

## Requirements

* Python 3.10+
* **ffmpeg** with libass and libx264 (`brew install ffmpeg` on macOS)
* Optional: `opencv-python-headless<5` for face tracking (`pip install -e ".[faces]"`)
* Recommended: the **Poppins** font installed (subtitles and stickers use it; any font name works via the layout file)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,dev]"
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
streamcut --layout $L clips  clips.json --out output/clips

# 3. horizontal summary: write a spec (see examples/summary.example.json), then
streamcut --layout $L summary plan   summary.json --words work/words.json --out work/plan.json
streamcut --layout $L summary render work/plan.json --src "$SRC" --assets assets --work work/summary --out output/summary.mp4
streamcut --layout $L summary fcpxml work/plan.json --spec summary.json --words work/words.json \
          --src "$SRC" --assets assets --out "output/Final Cut/summary.fcpxml"
```

`assets/` holds your sound effects (`whoosh.wav`, `coin.wav`, … referenced by name in the spec)
and inserts (memes, intros). **No media is included in this repository** — bring your own and
mind the copyright of anything you publish.

## The layout file

All boxes are `(w, h, x, y)` on a **2560×1440 canvas**; recordings of any resolution are scaled
to it first, so one layout works for 1080p and 1440p versions of the same OBS scene.

```json
{ "cam": [352, 272, 2, 1166], "game_full": [810, 1440, 875, 0], "game_split": [1432, 1440, 564, 0],
  "cam_crop_w": 1200, "audio_mix_track": 0, "audio_mic_track": 3, "font": "Poppins" }
```

* `cam`: the facecam box in your scene.
* `game_full` / `game_split`: what part of the game is shown in the vertical "game" and "split" views.
* `audio_mic_track`: OBS track that only has your microphone (used for transcription and to detect reactions).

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

Early, but used end to end on real streams. See [docs/ROADMAP.md](docs/ROADMAP.md) for the
plan: an MCP server so AI agents can drive it, a web GUI, and a DaVinci Resolve adapter.

## License

MIT
