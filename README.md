<p align="center">
  <img src="docs/assets/logo.svg" width="140" alt="streamcut logo">
</p>

<h1 align="center">streamcut</h1>

<p align="center">
  <b>Turn a long stream recording into vertical clips, a supercut summary and an editable project — with an AI agent as your editor.</b>
</p>

<p align="center">
  <a href="https://github.com/imalanbrito/streamcut/releases/latest"><img alt="release" src="https://img.shields.io/github/v/release/imalanbrito/streamcut"></a>
  <a href="https://github.com/imalanbrito/streamcut/actions/workflows/tests.yml"><img alt="tests" src="https://github.com/imalanbrito/streamcut/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-green"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/AGENT-GUIDE.md">Use it with an AI agent</a> ·
  <a href="docs/ARCHITECTURE.md">How it works</a> ·
  <a href="#español">Español</a>
</p>

---

You stream for three hours. streamcut transcribes it, finds the moments, and renders them as
**1080×1920 clips for TikTok / Reels / Shorts**. Each clip gets word-by-word subtitles, cuts between
the facecam and the game, and dead air trimmed out. streamcut also builds a **1920×1080 supercut
summary** of the stream and an **editable project** for Final Cut Pro, Premiere Pro or DaVinci
Resolve, so you can finish the edit by hand.

streamcut does the mechanical work. The editorial work (which moments, how to shape them into a
story, what to call them) is done by **you or by an AI agent**. streamcut ships an
[MCP server](docs/MCP.md) and an [editorial skill](skills/streamcut-editor/SKILL.md) for that.

```
"Today's stream is ~/Videos/VODs/2026-12-03 21-40-08.mp4.
 Transcribe it and propose 5 clips; render the ones I approve."
```

## What you get

| Output | Details |
|---|---|
| **Vertical clips** `NN - Title.mp4` | 1080×1920/60. Silences trimmed to the voice and long pauses split. Two styles: **classic** (split / face punch-in / game, switched by mic level, karaoke subtitles) and **v04** (game full screen with the facecam as a card, or the tracked face on top, one word at a time with a pop, chat messages drawn as cards, your channel name on a pill). Optional blur for nudity or names, and copyrighted music removed while the voice is kept. |
| **Compilations** | Many moments of one topic, in order, as one vertical video. |
| **Supercut summary** | 1920×1080/60 chapters with J-cuts, transitions, stickers, sound effects, camera pop-ups, zooms and a recurring meme. |
| **Editable project** | Final Cut Pro (FCPXML 1.10), or Premiere Pro / DaVinci Resolve (FCP7 XML + `.srt`), with markers for the censored parts. |
| **A text to post** | `NN - Title.txt` next to each clip: a hook, a question for the comments and hashtags. |
| **Verification** | Every render is checked: audio and video within one frame, no unexpected silence, and a full decode with no errors. |

Nothing is burned into the video as a title: **the title is the file name**.

## How you use it

```mermaid
flowchart LR
    VOD[OBS recording] --> T[transcribe]
    T --> E{editor}
    E -->|AI agent + skill, via MCP| C[clips.json / summary spec]
    E -->|you, with the CLI| C
    C --> R[render + verify]
    R --> O[clips · summary · editable project]
    O --> UI[streamcut ui: follow it in the browser]
```

1. **With an AI agent (recommended).** Connect the MCP server to Claude Desktop, Claude Code or any
   MCP client and install the skill. The agent then transcribes the stream, maps it, proposes clips
   with titles, waits for your OK, renders and verifies. → **[docs/AGENT-GUIDE.md](docs/AGENT-GUIDE.md)**
2. **From the command line.** Write the clips JSON yourself and run `streamcut clips`.
   → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
3. **To watch it work.** Run `streamcut ui <clips folder>`, a local page with each stream's clips (with a
   player), running jobs, a timeline of the VOD and the transcript.

## Quick start

### 1. Install

You need Python 3.10+ and **ffmpeg with libass and libx264**.

<details open>
<summary><b>macOS</b> (tested on Apple Silicon)</summary>

```bash
brew install ffmpeg-full
brew install --cask font-poppins
echo 'export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

The plain `ffmpeg` formula has no libass (no subtitles); `ffmpeg-full` does, but it is keg-only, so
it goes first in `PATH`. Details: [docs/INSTALL-macOS.md](docs/INSTALL-macOS.md).
</details>

<details>
<summary><b>Linux</b> (Debian / Ubuntu)</summary>

```bash
sudo apt install ffmpeg python3-venv
```

Install the [Poppins](https://fonts.google.com/specimen/Poppins) font in `~/.local/share/fonts`, or
set another font in your OBS profile.
</details>

<details>
<summary><b>Windows</b> (not tested yet)</summary>

Use WSL2 with the Linux steps above. Native Windows should work with an ffmpeg build that has libass
(e.g. the "full" builds from gyan.dev), but nobody has tried it yet. Reports are welcome.
</details>

Then install streamcut:

```bash
git clone https://github.com/imalanbrito/streamcut.git
cd streamcut
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp]"
streamcut doctor          # should end with "all good"
```

Extras: `faces` installs OpenCV + Pillow, needed for face tracking and the v04 style. `mcp` installs
the server for AI agents. `dev` installs pytest.

### 2. Tell streamcut who you are (once)

Your creator profile, `~/.streamcut/creator.json`, holds your settings: the language you stream in,
where clips go, how stream folders are named, your title style, and words the transcriber gets wrong.
An agent asks you these the first time. By hand:

```bash
streamcut creator --set language=en clips_root=~/Videos/Clips "folder_pattern={date} {theme}"
```

See [docs/CREATOR.md](docs/CREATOR.md) and [`examples/creators/`](examples/creators).

### 3. Teach it your OBS scene (once per scene)

```bash
streamcut profile "$HOME/Videos/VODs/2026-12-03 21-40-08.mp4" --name my-scene
# -> ~/.streamcut/profiles/my-scene.json + my-scene.jpg (open the preview and check it)
streamcut creator --set obs_profile=my-scene
```

Commands without `--layout` use this profile from then on. It finds where the facecam sits and which audio track is the mix, the game and the **mic alone**.
**Record your mic on its own OBS audio track**: streamcut transcribes it and uses it to detect
reactions. Without it, Whisper hallucinates over the game music.

### 4. Edit a stream

With an agent, ask in plain words: *"Edit yesterday's stream, it's at …"*.
[docs/AGENT-GUIDE.md](docs/AGENT-GUIDE.md) covers it step by step.

With the CLI:

```bash
SRC="$HOME/Videos/VODs/2026-12-03 21-40-08.mp4"
OUT="$HOME/Videos/Clips/2026-12-03 first stream"

streamcut transcribe "$SRC" --work "$OUT/_trabajo"            # ~10 min for a 3 h stream
streamcut candidates --work "$OUT/_trabajo" --top 30          # loud reactions + what was said
# write $OUT/_trabajo/clips.json (see examples/clips.example.json), then:
streamcut clips "$OUT/_trabajo/clips.json" --out "$OUT"       # renders and verifies every clip
```

The supercut summary and the editable project:

```bash
streamcut summary plan   summary.json --words "$OUT/_trabajo/words.json" --out plan.json
streamcut summary render plan.json --src "$SRC" --assets assets --work work --out summary.mp4
streamcut summary export plan.json --format fcpxml --spec summary.json --words "$OUT/_trabajo/words.json" \
          --src "$SRC" --assets assets --out "Final Cut/summary.fcpxml"      # or --format xmeml
```

**No media is included in this repository.** Bring your own sound effects and inserts (`assets/`),
and mind the copyright of anything you publish.

## Commands

| Command | What it does |
|---|---|
| `streamcut doctor` | Check ffmpeg (libass, libx264), OpenCV, the face model and the font |
| `streamcut creator` | Show or edit your creator profile |
| `streamcut profile` | Detect your OBS scene from one recording |
| `streamcut transcribe` | Mic track → word timestamps (faster-whisper, 15-min blocks, resumable) |
| `streamcut fix` | Correct the transcript (names, slang); re-applied every time |
| `streamcut candidates` | Rank the loudest reactions with the transcript around them |
| `streamcut faces` | Face tracking for camera-only clips |
| `streamcut clips` | Render (and verify) vertical clips and compilations |
| `streamcut verify` | Check any rendered file |
| `streamcut summary plan / render / export` | Supercut summary and editable project |
| `streamcut mcp` | MCP server for AI agents ([docs/MCP.md](docs/MCP.md)) |
| `streamcut ui` | Local page to follow each stream (http://127.0.0.1:8765) |

## Documentation

| | |
|---|---|
| [docs/AGENT-GUIDE.md](docs/AGENT-GUIDE.md) | Edit a stream with an AI agent: setup, first session, prompts that work, reviewing |
| [skills/streamcut-editor/SKILL.md](skills/streamcut-editor/SKILL.md) | The editorial skill the agent follows |
| [docs/MCP.md](docs/MCP.md) | MCP server: connecting it, every tool |
| [docs/CREATOR.md](docs/CREATOR.md) | Creator profile fields |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Pipeline, `clips.json`, summary spec, OBS profile, rendering notes |
| [docs/INSTALL-macOS.md](docs/INSTALL-macOS.md) | Step-by-step macOS install (Spanish) |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Where this is going |
| [AGENTS.md](AGENTS.md) | For AI agents working in this repository |
| [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) | Contributing, release notes |

## Good to know

- **Tested on real streams.** Every feature was used on real 2–3 h Twitch streams recorded with OBS,
  on macOS with ffmpeg 9. Linux should work the same way. Windows is untested.
- **The facecam is enlarged in the v04 face framing.** A small facecam (~280×210 px in a 1080p scene)
  is blown up ~5x, so a bigger camera in the scene, or a separate camera recording, looks much sharper.
- **Speed** on an M-series Mac: a 3-hour stream transcribes in ~10 min, and a 1-minute v04 clip renders
  in ~2.5 min (the v04 frames are composed in Python).
- **Privacy:** everything runs on your machine. The only downloads are the Whisper model (Hugging Face)
  and the face detection model (OpenCV Zoo), each fetched once.

## Status

**v0.4**: clips (classic and v04 styles), compilations, supercut summary, Final Cut / Premiere / Resolve
export, MCP server, editorial skill and a read-only web UI. Streams are the first content mode; vlogs,
podcasts and tutorials are planned on the same engine. See [docs/ROADMAP.md](docs/ROADMAP.md) and
[CHANGELOG.md](CHANGELOG.md).

## Español

streamcut convierte la grabación de un stream (OBS) en **clips verticales** para TikTok / Reels / Shorts
con subtítulos palabra por palabra, en un **resumen horizontal** estilo *supercut* y en un **proyecto
editable** de Final Cut Pro, Premiere Pro o DaVinci Resolve. Un **agente de IA** (Claude Desktop,
Claude Code o cualquier cliente MCP) hace de editor: transcribe, encuentra los momentos, propone
clips con título, espera tu visto bueno y los renderiza.

- Instalación paso a paso en Mac: [docs/INSTALL-macOS.md](docs/INSTALL-macOS.md)
- Usarlo con un agente de IA (Claude Desktop / Claude Code): [docs/AGENT-GUIDE.md](docs/AGENT-GUIDE.md)
- Tu perfil de creador (idioma, carpetas, estilo de títulos): [docs/CREATOR.md](docs/CREATOR.md)

Todo corre en tu computadora y el repositorio no incluye media: trae tus propios efectos y cuida los
derechos de lo que publiques.

## License

[MIT](LICENSE)
