"""`streamcut doctor`: check that the system has what rendering needs."""
from __future__ import annotations

import glob
import os
import shutil
import subprocess

FILTERS = ["ass", "boxblur", "xfade", "loudnorm", "silencedetect", "acrossfade", "amix", "alimiter"]
FONT_DIRS = ["~/Library/Fonts", "/Library/Fonts", "/System/Library/Fonts", "~/.local/share/fonts",
             "~/.fonts", "/usr/share/fonts", "/usr/local/share/fonts"]


def _out(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout
    except FileNotFoundError:
        return ""


def has_filter(listing: str, name: str) -> bool:
    return any(ln.split()[1:2] == [name] for ln in listing.splitlines() if ln.strip())


def font_installed(font: str) -> bool:
    if shutil.which("fc-list") and font.lower() in _out(["fc-list", ":", "family"]).lower():
        return True
    key = font.lower().replace(" ", "")
    for d in FONT_DIRS:
        for f in glob.glob(os.path.join(os.path.expanduser(d), "**", "*"), recursive=True):
            if key in os.path.basename(f).lower().replace(" ", ""):
                return True
    return False


def check(font: str = "Poppins") -> list[tuple[bool, str]]:
    res = []
    ff = shutil.which("ffmpeg")
    res.append((bool(ff), f"ffmpeg on PATH: {ff or 'not found'}"))
    res.append((bool(shutil.which("ffprobe")), "ffprobe on PATH"))
    if ff:
        ver = _out(["ffmpeg", "-hide_banner", "-version"]).splitlines()
        res.append((True, ver[0] if ver else "ffmpeg version unknown"))
        filters = _out(["ffmpeg", "-hide_banner", "-filters"])
        for f in FILTERS:
            ok = has_filter(filters, f)
            hint = " (needs libass: on macOS `brew install ffmpeg-full`)" if f == "ass" and not ok else ""
            res.append((ok, f"filter {f}{hint}"))
        enc = _out(["ffmpeg", "-hide_banner", "-encoders"])
        res.append(("libx264" in enc, "encoder libx264"))
    ok = font_installed(font)
    hint = " (macOS: `brew install --cask font-poppins`)" if not ok and font == "Poppins" else ""
    res.append((ok, f"font {font}{hint}"))
    return res


def main(font: str = "Poppins") -> int:
    res = check(font)
    for ok, msg in res:
        print(("ok    " if ok else "MISSING ") + msg)
    bad = [m for ok, m in res if not ok]
    print("\nall good" if not bad else f"\n{len(bad)} problem(s)")
    return 1 if bad else 0
