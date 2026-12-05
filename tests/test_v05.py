"""v0.5: the summary in the v04 look — camera card with the words on it, chat cards, chapter titles."""
import shutil
import subprocess

import numpy as np
import pytest

from streamcut.config import Layout
from streamcut.summary import style_v05 as S
from streamcut.summary.plan import build


def test_card_box_covers_the_facecam_and_the_counter():
    assert S.card_box(Layout(summary_card=(507, 380, 24, 466))) == (507, 380, 24, 466)
    lay = Layout(cam=(368, 272, 56, 664), viewer_count=(342, 138, 85, 976))
    w, h, x, y = S.card_box(lay)
    assert w / h == pytest.approx(4 / 3, abs=0.01)
    cw, ch, cx, cy = lay.cam_at(1920, 1080)
    assert x <= cx and y <= cy and x + w >= cx + cw and y + h >= 0.75 * (976 + 138)   # camera and counter hidden


def test_card_grows_anchored_bottom_left():
    base = (507, 380, 24, 466)
    assert S.card_at(base, 0.0) == base
    w, h, x, y = S.card_at(base, 1.0)
    assert (w, x) == (900, 24) and h == 675 and y + h == 1080 - S.EDGE
    p = S.grow_progress([0] * 3 + [1] * 20)
    assert p[2] == 0 and p[3] == pytest.approx(1 / 14) and p[16] == pytest.approx(1.0)
    assert S.grow_progress([1, 1])[0] == 1.0                     # an item that starts in a reaction starts big


def test_crop_follows_the_face_inside_the_cam_box():
    x0, y0, w, h = S.crop_window(140, 100, 276, 204, 4 / 3, 0.0)
    assert h == pytest.approx(204) and w == pytest.approx(272) and 0 <= x0 <= 4
    _, _, _, h1 = S.crop_window(140, 100, 276, 204, 4 / 3, 1.0)
    assert h1 < h                                                # tighter on the big card
    x0, y0, w, h = S.crop_window(0, 0, 276, 204, 4 / 3, 1.0)
    assert x0 == 0 and y0 == 0


def test_word_sits_on_the_chest_inside_the_card():
    card = (507, 380, 24, 466)
    x, y = S.word_place(card, (270, 600, 80), (200, 70))
    assert (x + 100, y + 35) == (270, int(600 + 0.95 * 80))
    x, y = S.word_place(card, (30, 900, 80), (200, 70))         # face near the edge: kept inside
    assert x >= 24 + 20 and y + 70 <= 466 + 380


SPEC = {"style": "v05", "chapters": [{"title": "Uno", "viewer_count": True, "ranges": [[10, 12, "keep"], [100, 102, "keep"]]}],
        "effects": [{"kind": "sticker", "t0": 10.5, "t1": 11.5, "text": "NO"}, {"kind": "sfx", "t": 10.5, "name": "coin"},
                    {"kind": "cam", "t0": 11, "t1": 12}],
        "face_ranges": [[100.5, 101.5]], "chat_cards": [["hola", 10.2, 11.0]], "bw_ranges": [[101, 101.5]],
        "key_words": ["hola"]}
WORDS = [{"w": "hola", "s": 10.2, "e": 10.5}, {"w": "chat,", "s": 10.6, "e": 10.9}, {"w": "adiós", "s": 100.4, "e": 100.8}]


def test_plan_v05_drops_stickers_and_keeps_words_per_item(capsys):
    plan = build(SPEC, WORDS)
    assert "ignores" in capsys.readouterr().err
    c = plan["chapters"][0]
    assert plan["style"] == "v05" and c["viewer_count"] is True
    assert "Dialogue" not in c["ass"]                            # no karaoke line, no sticker
    assert c["fx"]["cam"] == [] and len(c["fx"]["sfx"]) >= 1     # sound effects stay
    a, b = c["items"]
    assert [w["w"] for w in a["words"]] == ["hola", "chat,"] and a["words"][0]["s"] == pytest.approx(0.2)
    assert [w["w"] for w in b["words"]] == ["adiós"] and b["words"][0]["s"] == pytest.approx(0.4)
    assert plan["face_ranges"] == [[100.5, 101.5]] and plan["chat_cards"] == [["hola", 10.2, 11.0]]
    assert build({**SPEC, "style": None}, WORDS)["style"] == "classic"
    assert build({**SPEC, "style": None}, WORDS, style="v05")["style"] == "v05"   # the creator's summary_style


def test_editable_project_marks_the_v05_effects():
    from streamcut.summary import timeline_model as tm
    plan = build(SPEC, WORDS)
    tl = tm.build(plan, SPEC, WORDS, lambda n: (f"/sfx/{n}.wav", 0.3), lang="en")
    texts = [m.text for m in tl.markers]
    assert "CHAT CARD: hola" in texts and "BLACK AND WHITE" in texts and any("CAMERA" in t for t in texts)
    assert not tl.titles                                         # no sticker titles in v05


def _ok():
    if not shutil.which("ffmpeg"):
        return False
    try:
        import cv2  # noqa: F401
        import PIL  # noqa: F401
        from streamcut import faces
        return __import__("os").path.exists(faces.model_path(download=False))
    except ImportError:
        return False


@pytest.mark.skipif(not _ok(), reason="needs ffmpeg, OpenCV, Pillow and the YuNet model")
def test_render_a_v05_chapter_keeps_frames_and_sync(tmp_path, monkeypatch):
    import json
    from streamcut.summary.render import render
    from streamcut.timeline import n_frames
    from streamcut.verify import verify
    monkeypatch.setenv("STREAMCUT_CREATOR", str(tmp_path / "none.json"))
    vod = str(tmp_path / "vod.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=60:duration=104",
                    "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=104", "-map", "0:v", "-map", "1:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", vod], check=True)
    assets = tmp_path / "assets"
    assets.mkdir()
    for name in ("whoosh", "coin"):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=900:duration=0.3",
                        str(assets / f"{name}.wav")], check=True)
    plan = build(SPEC, WORDS)
    pp = tmp_path / "plan.json"
    json.dump(plan, open(pp, "w"))
    out = str(tmp_path / "summary.mp4")
    render(str(pp), vod, str(tmp_path / "work"), out, Layout(viewer_count=(342, 138, 85, 976)), str(assets),
           check=False)
    rep = verify(out, check_silence=False)
    frames = int(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                                          "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", out]).decode())
    assert rep.ok, rep.problems
    assert frames == n_frames(plan["chapters"][0]["dur"])
