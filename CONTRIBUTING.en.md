# Contributing

[Español](CONTRIBUTING.md) · **English**

Thanks for helping. streamcut is used on real streams, so the bar is "the clip still comes out in sync".

## Setup

```bash
git clone https://github.com/imalanbrito/streamcut.git && cd streamcut
python -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp,dev]"
pytest -q -n auto
ruff check .
streamcut doctor
```

Tests need no media: they use JSON fixtures and a few seconds of synthetic video generated with
ffmpeg (`lavfi`). Tests that need ffmpeg, OpenCV or the face model skip themselves without them.

## Before opening a pull request

- `pytest -q -n auto` and `ruff check .` pass.
- New behaviour has a test, especially anything that touches time math (`timeline.py`), cutting or
  audio. A/V sync bugs show up as one frame off after twenty cuts. Assert frame and sample counts,
  not "looks right".
- Nothing creator-specific in code, skill or docs (`tests/test_generic.py`): personal settings go in
  the creator profile, scene geometry in the OBS profile.
- If you change an MCP tool or a clip field, update `docs/MCP.md` and `docs/MCP.en.md`,
  `docs/ARCHITECTURE.md` and `skills/streamcut-editor/SKILL.md`.
- No media, VODs, transcripts or models in the repository.
- Code, comments and commit messages in English; user-facing strings can be localized.
  User docs come in Spanish (`.md`) and English (`.en.md`): update both.

[AGENTS.md](AGENTS.md) has a map of the code and the rules behind it. The background for each rule is
the "hard-won rules" section of [CLAUDE.md](CLAUDE.md).

## Forking

Fork it for whatever you like (MIT licence: keep `LICENSE`). To make it yours:

1. **Your settings are not in the code.** Language, folders, titles and scene live in `~/.streamcut/`. Set
   `STREAMCUT_HOME=/another/folder` to keep your fork's profiles, models and settings apart from another install.
2. **Repository address**: `[project.urls]` in `pyproject.toml`, the links in `README*.md`, `CHANGELOG*.md` and
   this file, and `REPO_URL` in `tests/test_generic.py`.
3. **`CLAUDE.md`** is the original author's development log, with their paths and preferences. Replace it with
   yours, or delete it: `AGENTS.md` has the map and the rules an AI agent needs.
4. **Version**: only in `streamcut/__init__.py`.

Where to add things:

| To add | Where |
|---|---|
| A CLI command | its arguments in `_parser()` and its function in `COMMANDS` (`cli.py`) |
| An MCP tool | a function with `@tool` in `mcp_server.py`; the logic, without MCP, in `project.py` or its own module |
| A clip field | `CLIP_FIELDS` (`project.py`; if it has times, `parse_times` too) and `add_clip` in `mcp_server.py` |
| A creator setting | `DEFAULTS` in `creator.py` |
| Something about the OBS scene | a field of `Layout` in `config.py` |
| A vertical style | a module like `style_v04.py` (receives the cut pieces) and its name in `vertical.render_clip` |
| A summary style | a module like `summary/style_v05.py` and its name in `STYLES` (`summary/plan.py`) |
| Export to another editor | a module like `summary/xmeml.py`: it only translates the `Timeline` of `timeline_model.py` |
| A language for the labels | `LABELS` in `creator.py` and `STRINGS` in `webui/index.html` |

## Reporting a bug

Open an issue with the output of `streamcut doctor`, your OS, the command or agent request, and the
error. If it is about a rendered clip, include the `streamcut verify` output. Please don't attach
stream recordings or anything with other people's personal data.

## Ideas

[docs/ROADMAP.md](docs/ROADMAP.md) lists what's planned: Premiere / Resolve import tests, faster v04
rendering, content modes beyond streams (vlogs, podcasts, tutorials). Open an issue before starting
something big.
