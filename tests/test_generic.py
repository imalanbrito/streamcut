"""streamcut must stay usable by any creator: no creator's personal data in what ships.

Personal data (a creator's name, folders, catchphrases, games, channel numbers, scene names) belongs in
their creator profile (~/.streamcut/creator.json) — never in the package, the skill or the user docs.
Add a pattern here whenever a new creator-specific word could leak.
"""
import glob
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SHIPPED = (glob.glob(os.path.join(ROOT, "streamcut", "**", "*.py"), recursive=True)
           + glob.glob(os.path.join(ROOT, "streamcut", "**", "*.html"), recursive=True)
           + glob.glob(os.path.join(ROOT, "skills", "**", "*.md"), recursive=True)
           + [os.path.join(ROOT, f) for f in ("README.md", "docs/MCP.md", "docs/CREATOR.md", "docs/INSTALL-macOS.md",
                                               "docs/ARCHITECTURE.md", "docs/AGENT-GUIDE.md", "docs/ROADMAP.md",
                                               "AGENTS.md", "CHANGELOG.md", "CONTRIBUTING.md")]
           + glob.glob(os.path.join(ROOT, "examples", "creators", "*.json")))

REPO_URL = "imalanbrito/streamcut"   # owner/repo in the repository links and badges

PERSONAL = [r"tac[oó]n", r"taconcito", r"[vbm]eltac[oó]n|meltakon", r"desktop/streams", r"\bgta\b", r"\blucía\b",
            r"\balan\b", r"imalanbrito", r"ladies night", r"1000 seguidores", r"escena-2026", r"streamermexicano",
            r"\bm[eé]xic", r"caballero, podr[ií]a", r"_herramientas"]


@pytest.mark.parametrize("path", sorted(p for p in SHIPPED if os.path.exists(p)), ids=lambda p: os.path.relpath(p, ROOT))
def test_no_creator_specific_data_ships(path):
    text = open(path, encoding="utf-8").read().lower()
    text = text.replace(REPO_URL, "")                           # the repository's own address is fine
    hits = sorted({m.group(0) for pat in PERSONAL for m in re.finditer(pat, text)})
    assert not hits, f"{os.path.relpath(path, ROOT)} contains creator-specific data {hits}: move it to a creator profile"


def test_defaults_are_neutral():
    from streamcut.creator import DEFAULTS
    from streamcut.transcribe import transcribe
    import inspect
    assert DEFAULTS["language"] is None                         # detected, not assumed
    assert inspect.signature(transcribe).parameters["language"].default is None
    assert DEFAULTS["clips_root"] and "{" in DEFAULTS["folder_pattern"]
