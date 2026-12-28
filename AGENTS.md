# AGENTS.md

Instructions for AI agents (Claude, Codex, Cursor, Copilot, …) working with this repository.

## If you were asked to edit a stream

You are using streamcut, not changing it. Read
[`docs/AGENT-GUIDE.en.md`](docs/AGENT-GUIDE.en.md) §5 (Spanish: [`docs/AGENT-GUIDE.md`](docs/AGENT-GUIDE.md)) and follow
[`skills/streamcut-editor/SKILL.md`](skills/streamcut-editor/SKILL.md). Prefer the MCP server
(`streamcut mcp`); without it, use the CLI with the same files.

## If you were asked to change the code

**Setup**

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp,dev]"
pytest -q -n auto         # ~40 s, no media needed; ffmpeg-based tests skip without ffmpeg
ruff check .              # real mistakes only (CI runs it)
streamcut doctor
```

**Map**

| Path | What |
|---|---|
| `streamcut/timeline.py` | Time math: `tighten` (trim to speech), `quantize` (whole frames), `map_time` (VOD → output) |
| `streamcut/vertical.py` | Vertical clips, classic style (two ffmpeg stages) |
| `streamcut/style_v04.py` | Vertical clips, v04 style (stage 1 of `vertical.py` + a Python frame compositor) |
| `streamcut/summary/` | Supercut: `plan` (EDL), `render`, `timeline_model` → `fcpxml` / `xmeml` |
| `streamcut/mcp_server.py`, `project.py` | MCP tools; project files under `<stream folder>/_trabajo/` |
| `streamcut/creator.py`, `config.py` | Creator profile (`~/.streamcut/creator.json`), OBS profile (`Layout`) |
| `streamcut/cli.py` | One function per command, listed in `COMMANDS` |
| `streamcut/files.py`, `media.py` | State files (atomic JSON, locks) and ffmpeg (errors, path quoting) |
| `streamcut/scenes.py`, `faces.py`, `profile.py` | Scene changes, face tracking, OBS scene detection |
| `streamcut/storage.py` | Free space, archive to another disk, restore |
| `streamcut/verify.py` | Post-render checks; every render must pass them |
| `streamcut/webui/` | `streamcut ui`, read-only, standard library only |
| `skills/streamcut-editor/` | The editorial skill; keep it in sync with the MCP tools |
| `legacy/` | Old production scripts, reference only, never imported |

**Rules** (the "hard-won rules" in [`CLAUDE.md`](CLAUDE.md) explain why)

- Two times: everything is defined in **VOD seconds** and mapped to output time. Segments are
  quantized to whole frames at 60 fps **after** `tighten`, and the same segments drive video, audio,
  subtitles and effects.
- Cut each segment as its own piece; never use several `-ss` in one filtergraph. Keep audio and video
  the same length per piece. Support ffmpeg 4.4–9.x (`media.filter_script_args`, `audio.loudnorm()`).
- Every render ends with `verify`; a change that breaks A/V sync is a bug even if it looks fine.
- MCP tools and jobs run in **threads, at the same time**. Read and write state files with `files.read_json` /
  `write_json`; change clips inside `with p.edit_clips() as cfg:` and project.json with `p.update_meta()`.
  A file the user may edit by hand is read with `read_user_json` before writing it back.
- Outputs go through `files.replacing(out)`, so a failed render never destroys the previous one. Paths go into
  concat lists with `media.write_concat` and into filtergraphs with `media.filter_path`: folders are named by
  people and have quotes, commas and brackets.
- **streamcut is for any creator.** Nothing personal (names, folders, games, catchphrases, channel
  numbers, scene names) goes in the package, the skill or the docs: it belongs in the creator
  profile or the OBS profile. `tests/test_generic.py` enforces this.
- Stream-dependent constants (boxes, tracks, fonts) live in the OBS profile, never in code.
- Tests use no real media: JSON fixtures or 2–8 s synthetic clips made with ffmpeg `lavfi`.
- Python 3.10 is supported (CI runs 3.10 and 3.12): no syntax newer than 3.10, e.g. no f-string with the same
  quotes nested inside (`f"{d["k"]}"` only works from 3.12). Run the tests on 3.10 before pushing, e.g.
  `uv venv --python 3.10 /tmp/v310 && uv pip install --python /tmp/v310/bin/python -e ".[faces,mcp,dev]"`.
- Code, comments and commit messages in English. Never commit media, VODs, `words.json` or models.
- When you add or change an MCP tool or a clip field, update `docs/MCP.md` and `docs/MCP.en.md`,
  `docs/ARCHITECTURE.md` and the skill.
- User docs are in Spanish (`*.md`, the main version) and English (`*.en.md`): change both. The skill,
  `AGENTS.md`, `docs/ARCHITECTURE.md` and `docs/ROADMAP.md` are English only.
