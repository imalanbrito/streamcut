import json

import numpy as np

from streamcut import config
from streamcut.profile import border_insets, classify_tracks, find_boxes, to_canvas

H, W = 360, 640


def fake_stream(box, frame_px=3, n=24, seed=1):
    """Game = noise that changes every frame; facecam = a slowly changing face-ish blob with a static
    `frame_px` border of a fixed colour around it."""
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = box
    out = []
    for i in range(n):
        yy, xx = np.mgrid[0:H, 0:W]
        f = (128 + 90 * np.sin(xx / 41 + i * 0.9 + rng.random()) * np.cos(yy / 29 - i * 0.7)).astype(np.float32)  # moving game
        f[y0:y1, x0:x1] = 120 + 10 * np.sin(i / 3)                           # camera interior (calm)
        f[y0 + 20:y0 + 50, x0 + 30:x0 + 60] = 200                            # a "face" with edges
        if frame_px:
            f[y0:y0 + frame_px, x0:x1] = f[y1 - frame_px:y1, x0:x1] = 250    # static frame
            f[y0:y1, x0:x0 + frame_px] = f[y0:y1, x1 - frame_px:x1] = 250
        out.append(f)
    return np.stack(out)


def test_finds_framed_facecam_and_its_border():
    box = (12, 163, 108, 235)
    fr = fake_stream(box)
    best = find_boxes(fr)[0]["box"]
    assert all(abs(a - b) <= 2 for a, b in zip(best, box)), best
    ins = border_insets(fr, best)
    assert all(2 <= v <= 4 for v in ins), ins


def test_finds_facecam_in_the_corner_without_frame():
    box = (0, 290, 88, H)
    fr = fake_stream(box, frame_px=0)
    best = find_boxes(fr)[0]["box"]
    assert best[0] == 0 and best[3] >= H - 2 and abs(best[1] - 290) <= 2 and abs(best[2] - 88) <= 2, best
    assert border_insets(fr, best)[0] == 0 and border_insets(fr, best)[3] == 0     # picture edges: no frame


def test_to_canvas_scales_and_keeps_picture_edges():
    assert to_canvas((12, 163, 108, 234), inset=(3, 3, 3, 0)) == (360, 272, 60, 664)
    w, h, x, y = to_canvas((0, 290, 88, H - 1))
    assert x == 0 and y + h == 1440 and w % 2 == 0 and h % 2 == 0


def test_classify_tracks_mix_game_mic():
    rng = np.random.default_rng(0)
    n = 8000 * 20
    game = 0.03 * rng.standard_normal(n)
    talk = (np.arange(n) // 8000) % 2 == 0                                    # talks every other second
    mic = np.where(talk, 0.1 * rng.standard_normal(n), 0.0005 * rng.standard_normal(n))
    sig = {0: game + mic, 1: game, 2: np.zeros(n), 3: mic}
    r = classify_tracks(sig)
    assert (r["mix"], r["game"], r["mic"], r["empty"]) == (0, 1, 3, [2])
    one = classify_tracks({0: game + mic})
    assert one["mix"] == one["mic"] == 0 and "only one audio track" in one["notes"][0]


def test_layout_accepts_a_profile_name(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROFILES_DIR", str(tmp_path))
    json.dump({"cam": [356, 272, 64, 664], "audio_mic_track": 2}, open(tmp_path / "gta6.json", "w"))
    lay = config.Layout.load("gta6")
    assert lay.cam == (356, 272, 64, 664) and lay.audio_mic_track == 2
    assert config.resolve_layout("nope") == "nope"


def test_textured_picture_does_not_blow_up_the_search():
    import time
    rng = np.random.default_rng(3)
    fr = rng.integers(0, 255, (12, H, W)).astype(np.float32)          # every pixel an edge
    t = time.time()
    find_boxes(fr)
    assert time.time() - t < 10
