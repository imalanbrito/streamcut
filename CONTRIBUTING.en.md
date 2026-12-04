# Contributing

[Español](CONTRIBUTING.md) · **English**

Thanks for helping. streamcut is used on real streams, so the bar is "the clip still comes out in sync".

## Setup

```bash
git clone https://github.com/imalanbrito/streamcut.git && cd streamcut
python -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp,dev]"
pytest -q
streamcut doctor
```

Tests need no media: they use JSON fixtures and a few seconds of synthetic video generated with
ffmpeg (`lavfi`). Tests that need ffmpeg, OpenCV or the face model skip themselves without them.

## Before opening a pull request

- `pytest -q` passes.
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

## Reporting a bug

Open an issue with the output of `streamcut doctor`, your OS, the command or agent request, and the
error. If it is about a rendered clip, include the `streamcut verify` output. Please don't attach
stream recordings or anything with other people's personal data.

## Ideas

[docs/ROADMAP.md](docs/ROADMAP.md) lists what's planned: Premiere / Resolve import tests, faster v04
rendering, content modes beyond streams (vlogs, podcasts, tutorials). Open an issue before starting
something big.
