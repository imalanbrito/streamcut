# Installing on macOS (tested on Apple Silicon)

[Español](INSTALL-macOS.md) · **English**

The command blocks have no comments so they can be copied and pasted as is: interactive zsh does not
treat `#` as a comment and tries to run the text.

## 1. System requirements (Homebrew)

`ffmpeg-full` is ffmpeg **with libass** (the `ass` filter used for subtitles) and libx264;
`font-poppins` is the font for subtitles and stickers.

```bash
brew install ffmpeg-full
brew install --cask font-poppins
```

> **Note:** Homebrew's plain `ffmpeg` (`brew install ffmpeg`) **has no libass** (checked with 9.0.2):
> without the `ass` filter there are no subtitles. `ffmpeg-full` is *keg-only* (it is not linked into
> `/opt/homebrew/bin`), so it has to go first in `PATH`:

```bash
echo 'export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
which ffmpeg
```

`which ffmpeg` should print `/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg`.

## 2. Package (venv)

```bash
git clone https://github.com/imalanbrito/streamcut.git
cd streamcut
```

From the repo folder. The `faces` extra installs OpenCV and Pillow (face tracking: camera-only clips
and the v04 style; the YuNet model downloads once to `~/.streamcut/models/`); `mcp` installs the server
for AI agents; `pytest` runs the fast tests, no video needed; `streamcut doctor` checks ffmpeg, the
filters, libx264 and the font.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp,dev]"
pytest -q -n auto
streamcut doctor
```

`streamcut doctor` should end with `all good`. If it says `MISSING filter ass`, `PATH` still points to
another ffmpeg (open a new terminal or check `~/.zshrc`).

## 3. Whisper model

`transcribe` downloads `small` from Hugging Face the first time. To use a local model, pass `--model`
with a folder that has `model.bin`, `config.json`, `tokenizer.json` and `vocabulary.txt` **together**
(if `tokenizer.json` is missing, faster-whisper tries to download it). If the tokenizer and the
vocabulary ended up in another folder, copy them next to `model.bin`.

With `small` in int8 (CPU, M-series) a 2 h 45 min VOD takes ~10 min, in 15-minute blocks. If it is
interrupted (Claude Desktop restarted, Ctrl+C), running `transcribe` again resumes from the missing
block; a complete transcription is not repeated (`--force` starts over).

## 4. A new stream

First, once: your creator profile (`streamcut creator --set language=en clips_root=~/Videos/Clips`,
see `docs/CREATOR.en.md`) and the profile of your OBS scene (`streamcut profile <a recording> --name my-scene`).
`L` is that OBS profile (if you saved it as `obs_profile` in your creator profile, you can leave out
`--layout`). Between `candidates` and `clips` you write `$OUT/_trabajo/clips.json` (format in
`docs/ARCHITECTURE.md`).

```bash
SRC=~/Videos/VODs/2026-11-22\ 14-55-53.mp4
OUT=~/Videos/Clips/2026-11-22\ my-theme
L=my-scene

streamcut --layout $L transcribe "$SRC" --work "$OUT/_trabajo"
streamcut --layout $L candidates --work "$OUT/_trabajo" --top 30
streamcut --layout $L clips "$OUT/_trabajo/clips.json" --out "$OUT"
```

`clips` writes `NN - Title.mp4` (and `Compilados/Compilado N - Title.mp4`), uses `$OUT/_trabajo/` for
temporary files (deleted after each clip) and **verifies every render**: if one fails (audio/video
lengths differ, silences, decoding errors) it says so and exits with an error. To check single files:
`streamcut verify file.mp4 ...`.

## 5. With an AI agent (Claude Desktop, Claude Code or another MCP client)

Connecting the MCP server and installing the skill takes a few minutes; then you ask the agent, in your
own words, to edit the stream. Step by step: [AGENT-GUIDE.en.md](AGENT-GUIDE.en.md).
