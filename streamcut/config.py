"""Layout configuration: where the facecam and the game sit in the stream recording.

All boxes are expressed in a fixed *canvas* of 2560x1440. Every source is scaled to that
canvas before cropping, so the same layout works for 1080p and 1440p recordings that share
the same OBS scene. Boxes use ffmpeg crop order: (w, h, x, y).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, asdict

from .files import read_json

CANVAS_W, CANVAS_H = 2560, 1440
# profiles, models and the creator profile live here; $STREAMCUT_HOME moves it (a fork, a second setup, tests)
HOME = os.path.abspath(os.path.expanduser(os.environ.get("STREAMCUT_HOME") or "~/.streamcut"))
PROFILES_DIR = os.path.join(HOME, "profiles")                  # `streamcut profile` saves here


def resolve_layout(path_or_name: str | None) -> str | None:
    """A layout JSON path, or the name of a saved profile ("gta6" -> ~/.streamcut/profiles/gta6.json)."""
    if not path_or_name or os.path.exists(path_or_name):
        return path_or_name
    if os.sep not in path_or_name and not path_or_name.endswith(".json"):
        cand = os.path.join(PROFILES_DIR, path_or_name + ".json")
        if os.path.exists(cand):
            return cand
    return path_or_name


@dataclass
class Layout:
    cam: tuple = (352, 272, 2, 1166)          # facecam box
    game_full: tuple = (810, 1440, 875, 0)    # 9:16 crop of the game (vertical "game" view)
    game_split: tuple = (1432, 1440, 564, 0)  # ~1:1 crop of the game (bottom half of "split")
    zoom_y: float = 0.3                       # vertical position of the face punch-in (Z) inside the cam box: 0 top, 1 bottom
    viewer_count: tuple | None = None         # Twitch viewer counter box in the scene (w, h, x, y), if any
    viewer_count_scale: float = 1.75          # its size in a clip, relative to the 1080p stream
    game_strip: tuple = (1333, 913, 667, 267) # style v04, face layout: game band under the face (w, h, x, y)
    chat: tuple | None = None                 # the scene's chat overlay box, blurred in summaries with blur_chat
    cam_only_chat: tuple | None = None        # the chat overlay box of the camera-only scene (scenes.py): always
                                              # blurred in v04's full-screen camera; in summaries like `chat`
    cam_popup: tuple = (26, 570, 600)         # summary camera pop-up: x, y, width on the 1920x1080 frame
    summary_card: tuple | None = None         # summary style v05: camera card (w, h, x, y) on the 1920x1080 frame;
                                              # default: a 4:3 card covering the facecam (and viewer counter) box
    cam_crop_w: int = 1200                    # width of the crop used for camera-only scenes
    audio_mix_track: int = 0                  # OBS track with the full mix
    audio_mic_track: int = 3                  # OBS track with only the microphone
    audio_game_track: int = 1                 # OBS track with only the game (mix = game + mic)
    music_duck_db: float = -30.0              # game level inside music_ranges (copyrighted music)
    font: str = "Poppins"
    blur_pad: int = 12                        # px (canvas) kept sharp around the facecam when censoring
    blur_clip: str = "40:4"                   # boxblur strength on the 2560x1440 canvas (vertical clips)
    blur_summary: str = "30:3"                # boxblur strength on the 1920x1080 frame (summary)
    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | None) -> "Layout":
        if not path:
            return cls()
        data = read_json(resolve_layout(path))
        known = {k: (tuple(v) if isinstance(v, list) else v) for k, v in data.items() if k in cls.__annotations__}
        extra = {k: v for k, v in data.items() if k not in cls.__annotations__}
        return cls(**known, extra=extra)

    def dump(self) -> dict:
        d = asdict(self)
        d.pop("extra")
        return d

    def cam_at(self, width: int, height: int) -> tuple:
        """facecam box scaled to an output frame of width x height (same aspect as the canvas)"""
        sx, sy = width / CANVAS_W, height / CANVAS_H
        w, h, x, y = self.cam
        return (int(w * sx) // 2 * 2, int(h * sy) // 2 * 2, int(x * sx), int(y * sy))
