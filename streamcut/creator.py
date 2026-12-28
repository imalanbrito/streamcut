"""The creator profile: everything about *who* is editing, kept out of the code and the skill.

streamcut, its MCP server and the editorial skill are generic. What belongs to one creator — language,
audience, where their clips go and how folders are named, their title style, what worked on their
channel, words the transcriber keeps getting wrong, which OBS profile they use — lives in
`~/.streamcut/creator.json` (or the file in $STREAMCUT_CREATOR). Without one, neutral defaults apply and
the agent asks the creator a few questions to write it (see `missing()`).

Examples: examples/creators/*.json.
"""
from __future__ import annotations

import copy
import os
import re
import sys
import time

from .config import HOME
from .files import lock, read_user_json, write_json

PATH = os.path.join(HOME, "creator.json")

DEFAULTS: dict = {
    "name": "",
    "language": None,               # Whisper language code ("es", "en", ...); None = detect automatically
    "ui_language": "en",            # labels written into videos/projects and the web UI: "en" or "es"
    "audience": "",                 # who watches, e.g. "Spanish-speaking, 18-30, open-world games"
    "platforms": ["TikTok", "Instagram Reels", "YouTube Shorts"],
    "clips_root": "~/Videos/streamcut",
    "folder_pattern": "{date} {theme}",          # fields: date, game, n (stream number), theme
    "summary_file": "Summary {date}.mp4",
    "editable_name": "Summary {date} (editable)",
    "obs_profile": None,            # name of the OBS profile (streamcut profile / detect_layout)
    "clip_length": [40, 65],        # seconds
    "title_style": "",              # how titles should sound
    "title_examples": [],
    "description_style": "",
    "hashtags": [],
    "editorial_notes": "",          # what worked or not on this channel (metrics, audience habits)
    "corrections_map": {},          # words the transcriber keeps getting wrong -> right (applied on transcribe)
    "style": "classic",             # vertical clip style: "classic" (split/zoom/game) or "v04" (card/face, word captions)
    "handle": "",                   # style v04: channel name shown next to the facecam ("" = none)
    "handle_mode": "tag",           # "tag": pops in on the first cut to the face and at the end; "fixed": whole clip; "off"
    "handle_seconds": 3.5,          # how long the tag stays when it pops in
    "handle_outro": True,           # show the tag again in the last 2 s (a call to follow)
    "handle_color": [145, 70, 255], # style v04: pill colour (RGB)
    "handles": {},                  # other channel names a clip can pick with "handle": "<key>":
                                    # {"<key>": {"text": "@name", "color": [r, g, b], "icon": "<png path>"|"none",
                                    #            "border": [r, g, b] | None (no border)}}
    "framing": "stream",            # v04 vertical clips: "stream" (facecam box + game) or "vlog" (no facecam)
    "accent_color": [255, 214, 0],  # style v04: key words, chat card border
    "key_words": [],                # style v04: words always shown in the accent colour
    "summary_style": "classic",     # horizontal summary: "classic" (karaoke subtitles, stickers) or "v05" (camera card, words on it)
    "summary_titles": True,         # v05 summary: number + title at the start of each chapter
    "caption_mode": "face",         # v04 vertical clips: "face" (word on the chest, following the head) or "fixed"
    "game_view": "crop",            # v04 vertical clips: "crop" (9:16 crops of the game) or "fit" (the whole stream
                                    # frame under the face: reactions to trailers and shows)
    "sfx_dir": None,                # folder with the creator's sound effects (clip `sfx`, summary effects)
    "handle_sfx": None,             # sound effect when the channel-name tag pops in, e.g. "pop"
    "handle_sfx_vol": 0.5,
    "vods_root": None,              # folder with the VODs (default: the one the local projects' VODs are in)
    "archive_root": None,           # folder on the archive disk where finished streams go, month by month
    "archive_month_pattern": "{yyyy}-{mm}",     # month folders in the archive; fields: yyyy, mm, month_name
    "month_names": None,            # override the month names of the ui_language (12 names)
    "storage_warn_gb": 60,          # storage_status warns when the clips disk has less free space than this
}

REQUIRED = ("language", "clips_root", "folder_pattern", "obs_profile")


def path() -> str:
    return os.path.expanduser(os.environ.get("STREAMCUT_CREATOR") or PATH)


def load(p: str | None = None) -> dict:
    """The creator profile merged over the defaults (defaults alone if there is none)."""
    out = copy.deepcopy(DEFAULTS)
    try:
        data = read_user_json(p or path())
    except (OSError, ValueError) as e:
        print(f"warning: creator profile ignored, using the defaults: {e}", file=sys.stderr)
        data = {}
    out.update({k: v for k, v in data.items() if not k.startswith("_")})
    out["_exists"] = bool(data)
    return out


def save(fields: dict, p: str | None = None) -> dict:
    """Merge `fields` into the creator profile file and return the result."""
    p = p or path()
    unknown = set(fields) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown creator fields: {sorted(unknown)} (known: {sorted(DEFAULTS)})")
    with lock(p):
        write_json(p, {**read_user_json(p), **fields})
    return load(p)


def missing(profile: dict) -> list:
    """Fields an agent should ask the creator about before editing (onboarding)."""
    if not profile.get("_exists"):
        return list(REQUIRED)
    return [k for k in REQUIRED if profile.get(k) in (None, "", [])]


# ------------------------------------------------------------------------------- names

def project_folder(profile: dict, date: str, theme: str = "", game: str = "", n: int | str = "") -> str:
    """Folder name for a stream from the creator's `folder_pattern` (empty fields and brackets dropped)."""
    name = profile.get("folder_pattern") or DEFAULTS["folder_pattern"]
    name = name.format(date=date, theme=theme, game=game, n=n)
    name = re.sub(r"\(\s*\)", "", name)
    return re.sub(r"\s+", " ", name).strip(" -")


def clips_root(profile: dict) -> str:
    return os.path.expanduser(profile.get("clips_root") or DEFAULTS["clips_root"])


def resolve_out_dir(profile: dict, out_dir: str) -> str:
    """A bare folder name is placed under the creator's clips root; paths are kept."""
    out_dir = os.path.expanduser(out_dir)
    if os.path.isabs(out_dir) or os.sep in out_dir:
        return os.path.abspath(out_dir)
    return os.path.join(clips_root(profile), out_dir)


def summary_file(profile: dict, date: str) -> str:
    return (profile.get("summary_file") or DEFAULTS["summary_file"]).format(date=date)


def editable_name(profile: dict, date: str) -> str:
    return (profile.get("editable_name") or DEFAULTS["editable_name"]).format(date=date)


def today() -> str:
    return time.strftime("%Y-%m-%d")


# ------------------------------------------------------------------------------- labels

LABELS = {
    "en": {"chapter": "Chapter {n}", "censor": "CENSOR: blur the game (keep the facecam sharp)",
           "music": "REMOVE MUSIC: turn the game audio down (keep the voice)",
           "cam": "CAMERA BIG (reaction)", "zoom": "ZOOM", "transition": "TRANSITION + whoosh",
           "chat": "BLUR CHAT: chat users' names are on screen (whole chapter)",
           "chat_card": "CHAT CARD: {text}", "bw": "BLACK AND WHITE",
           "summary_job": "Summary", "chapters": "chapters", "transcription": "Transcription",
           "render": "Render", "archive_job": "Archive", "restore_job": "Restore", "readme": "README",
           "index_title": "Contents (kept up to date by streamcut, {date})",
           "months": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                      "October", "November", "December"]},
    "es": {"chapter": "Capítulo {n}", "censor": "CENSURAR: desenfocar el juego (la cámara queda nítida)",
           "music": "QUITAR MÚSICA: bajar el audio del juego (dejar la voz)",
           "cam": "CÁMARA EN GRANDE (reacción)", "zoom": "ZOOM", "transition": "TRANSICIÓN + whoosh",
           "chat": "DIFUMINAR CHAT: se ven nombres del chat (todo el capítulo)",
           "chat_card": "TARJETA DE CHAT: {text}", "bw": "BLANCO Y NEGRO",
           "summary_job": "Resumen", "chapters": "capítulos", "transcription": "Transcripción",
           "render": "Render", "archive_job": "Archivar", "restore_job": "Traer de vuelta", "readme": "LEEME",
           "index_title": "Contenido (streamcut lo mantiene al día, {date})",
           "months": ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre",
                      "Octubre", "Noviembre", "Diciembre"]},
}


def labels(lang: str | None = None) -> dict:
    """Texts streamcut writes into projects (markers, job names) in the creator's UI language."""
    lang = lang or load().get("ui_language") or "en"
    return LABELS.get(lang, LABELS["en"])
