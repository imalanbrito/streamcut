"""v0.4: the card/face vertical style, YuNet face detection (OpenCV 5), blur_chat in summaries."""
import shutil
import subprocess

import numpy as np
import pytest

from streamcut import style_v04 as V


# --- pure helpers ----------------------------------------------------------------------------------------

def test_piece_bounds_and_chat_cards_in_output_time():
    segs = [[10.0, 12.0], [50.0, 51.5]]
    assert V.piece_bounds(segs) == [(0, 120), (120, 210)]
    cards = V.card_spans(segs, [["hola chat", 11.0, 50.5], ["en una pausa", 30, 31]])
    assert cards == [("hola chat", 1.0, 2.5)]                # the second falls in a removed pause


def test_frame_modes_forced_auto_keep_and_cards():
    bounds = [(0, 120), (120, 240)]
    forced = V.frame_modes(240, bounds, [], None, [], [[0, 1, "Z"], [1, 4, "G"]])
    assert forced[0] == "Z" and forced[59] == "Z" and forced[60] == "S"
    auto = V.frame_modes(240, bounds, [1], [[0, 1.0, "S"], [1.0, 2.0, "G"]], [("x", 0.5, 0.8)], None)
    assert auto[0] == "Z" and auto[30] == "S" and auto[59] == "Z"     # card -> S
    assert auto[60] == "S" and auto[130] == "S"                       # quiet -> S, keep piece -> S


def test_face_ranges_force_the_framing():
    forced = [[0, 3.0, "S"]] + [[s, e, "Z"] for s, e in V.spans_out([[10.0, 13.0]], [[11.0, 12.0]])]
    modes = V.frame_modes(180, [(0, 180)], [], [[0, 3, "S"]], [], forced)
    assert modes[30] == "S" and modes[90] == "Z" and modes[150] == "S"


def test_punch_in_after_each_change_of_framing():
    modes = ["Z"] * 20 + ["S"] * 20
    assert V.punch_scale(modes, 10) == 1.0
    assert V.punch_scale(modes, 20) == pytest.approx(1.06)
    assert V.punch_scale(modes, 24) == pytest.approx(1 + 0.06 * (1 - 4 / 9))
    assert V.punch_scale(modes, 29) == 1.0


def test_one_word_captions():
    words = [{"w": "¿Ya", "s": 0.0, "e": 0.2}, {"w": "vieron,", "s": 0.3, "e": 0.6}, {"w": "...", "s": 0.7, "e": 0.8},
             {"w": "tacos!", "s": 3.0, "e": 3.4}]
    caps = V.captions(words)
    assert [c[2] for c in caps] == ["Ya", "vieron", "tacos"]
    assert caps[0][:2] == (0.0, 0.3) and caps[1][1] == pytest.approx(0.7)
    assert caps[-1][1] == pytest.approx(3.0 + V.LAST_WORD)
    assert V.captions([{"w": "largo", "s": 1.0, "e": 1.1}, {"w": "x", "s": 5.0, "e": 5.1}])[0][1] == pytest.approx(1.9)
    assert V.is_key("Tacón!", {"tacón"}) and not V.is_key("taco", {"tacón"})


def test_pop_and_wrap():
    assert V.pop_scale(0.0, 0.0) == 0.55 and V.pop_scale(1.0, 0.0) == 1.0
    assert V.pop_scale(1.95, 0.0, 2.0) == pytest.approx(0.05 / 0.12)
    assert V.wrap("uno dos tres cuatro", len, 9) == ["uno dos", "tres", "cuatro"]


def test_face_and_card_windows_stay_inside_the_cam_box():
    x0, y0, w, h = V.face_window(10, 100, 279, 207, 1080, 1180)
    assert x0 == 0 and w == pytest.approx(207 * 0.99 * 1080 / 1180) and y0 + h <= 207
    x0, y0, w, h = V.face_window(270, 100, 279, 207, 1080, 1180)
    assert x0 + w == pytest.approx(279)
    _, y0, w, h = V.card_window(200, 279, 207, 1000 / 640)
    assert w == 279 and h == pytest.approx(279 / 1.5625) and y0 + h <= 207 + 1e-9


def test_face_track_is_smoothed_inside_each_cut_only():
    from streamcut.faces import smooth_track
    ts = [0.0, 0.5, 0.9, 1.1, 1.5, 1.9]
    xs = [10, 10, 10, 90, 90, 90]
    tr = smooth_track(ts, xs, 120, [(0, 60), (60, 120)])
    assert tr[59] == pytest.approx(10, abs=0.01) and tr[60] == pytest.approx(90, abs=0.01)   # no blend across the cut
    assert len(smooth_track([], [], 10, [(0, 10)], default=5.0)) == 10


def test_faces_module_no_longer_needs_haar_cascades():
    cv2 = pytest.importorskip("cv2")
    import inspect
    from streamcut import faces
    assert "CascadeClassifier(" not in inspect.getsource(faces.detect)
    if not hasattr(cv2, "FaceDetectorYN"):
        pytest.skip("OpenCV without FaceDetectorYN")
    if not __import__("os").path.exists(faces.model_path(download=False)):
        pytest.skip("YuNet model not downloaded")
    det = faces.FaceDetector()
    assert det.detect(np.zeros((240, 320, 3), np.uint8)) is None


# --- integration -------------------------------------------------------------------------------------------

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
def test_render_a_clip_in_style_v04(tmp_path, monkeypatch):
    import json
    from streamcut.config import Layout
    from streamcut.verify import verify
    from streamcut.vertical import render_clip
    vod = str(tmp_path / "vod.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=60:duration=8",
                    "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=8",
                    "-map", "0:v", "-map", "1:a", "-map", "1:a", "-map", "1:a", "-map", "1:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-ac", "2", vod], check=True)
    prof = tmp_path / "creator.json"
    json.dump({"style": "v04", "handle": "somebody", "key_words": ["dos"]}, open(prof, "w"))
    monkeypatch.setenv("STREAMCUT_CREATOR", str(prof))
    words = [{"w": "uno", "s": 1.1, "e": 1.4}, {"w": "dos", "s": 1.5, "e": 1.8}, {"w": "tres", "s": 4.2, "e": 4.6}]
    clip = {"id": "v", "title": "v", "segs": [[1.0, 2.517], [4.0, 5.013]], "keep": [1],
            "chat_cards": [["hola desde el chat", 1.2, 2.2]], "bw_ranges": [[4.3, 4.6]], "blur_ranges": [[4.0, 4.2]],
            "viewer_count": True}
    out = render_clip(vod, clip, words, "", str(tmp_path / "v.mp4"), Layout(viewer_count=(342, 138, 85, 976)),
                      work=str(tmp_path / "w"))
    rep = verify(out, check_silence=False)
    frames = int(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                                          "-show_entries", "stream=nb_read_frames,width,height", "-of", "csv=p=0",
                                          out]).decode().strip().split(",")[-1])
    assert rep.ok, rep.problems
    from streamcut.timeline import n_frames, quantize, tighten
    want = sum(n_frames(b - a) for a, b in quantize(tighten(clip["segs"], words, clip["keep"])))
    assert frames == want                                              # the classic cut, whole frames
    assert abs(rep.audio - frames / 60) <= 1 / 60


# --- blur_chat in the summary ---------------------------------------------------------------------------

def test_blur_chat_filter_plan_and_marker():
    from streamcut.config import Layout
    from streamcut.summary import timeline_model as tm
    from streamcut.summary.plan import build
    from streamcut.summary.render import chat_blur_filter
    assert chat_blur_filter(Layout(), "30:3") == ""
    f = chat_blur_filter(Layout(chat=(693, 651, 0, 0)), "30:3")
    assert "crop=520:488:0:0" in f and "boxblur=30:3" in f and f.endswith("overlay=0:0")
    plan = build({"blur_chat": True, "chapters": [{"title": "A", "ranges": [[1, 3, "keep"]]}]}, [])
    assert plan["blur_chat"] is True
    tl = tm.build(plan, {"effects": []}, [], lambda n: (_ for _ in ()).throw(FileNotFoundError(n)), lang="en")
    assert any(m.text.startswith("BLUR CHAT") for m in tl.markers)
    assert build({"chapters": [{"title": "A", "ranges": [[1, 3, "keep"]]}]}, [])["blur_chat"] is False
    timed = build({"chat_blur_ranges": [[1.5, 2]], "chapters": [{"title": "A", "ranges": [[1, 3, "keep"]]}]}, [])
    tl = tm.build(timed, {}, [], lambda n: (_ for _ in ()).throw(FileNotFoundError(n)), lang="en")
    assert [(m.offset, m.dur) for m in tl.markers if m.text.startswith("BLUR CHAT")] == [(30, 30)]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("blur_chat", [True, False])
def test_summary_piece_with_blurred_chat_keeps_its_frames(tmp_path, blur_chat):
    from streamcut.config import Layout
    from streamcut.summary.render import cut
    from streamcut.timeline import n_frames, quantize
    vod = str(tmp_path / "vod.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=60:duration=5",
                    "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=5", "-map", "0:v",
                    "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", vod], check=True)
    segs = quantize([[1.013, 3.4]])
    plan = {"LEAD": 0.35, "T": 0.4, "blur": [[2.0, 2.5]], "blur_chat": blur_chat, "inserts": {},
            "chat_blur_ranges": [[1.5, 2.2]],
            "chapters": [{"id": "01", "items": [{"kind": "vod", "segs": segs, "trans": None, "lead": False}]}]}
    cut(plan, vod, str(tmp_path), "01", Layout(chat=(693, 651, 0, 0), viewer_count=(160, 80, 2000, 100)))
    n = int(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                                     "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0",
                                     str(tmp_path / "ch01" / "i00_000.mkv")]).decode())
    assert n == n_frames(segs[0][1] - segs[0][0])


def test_caption_follows_the_face():
    import streamcut.style_v04 as V
    # card (S): the word goes under the face and stays inside the card, clear of the tag at the bottom
    face, box = V.face_on_screen("S", 500, 200, 120, 560, 420)
    assert box == (V.CARD[0], V.CARD[1], V.CARD[2], V.CARD[3])
    x, y = V.word_on_face(box, face, (300, 120), bottom=40)
    assert V.CARD[2] + 20 <= x and x + 300 <= V.CARD[2] + V.CARD[0] - 20
    assert y + 120 <= V.CARD[3] + V.CARD[1] - 40 and y + 60 > face[1]
    # the word moves with the head
    face2, _ = V.face_on_screen("S", 200, 200, 120, 560, 420)
    assert V.word_on_face(box, face2, (300, 120))[0] < x
    # face (Z): inside the face area; punch-in scales around the centre
    face, box = V.face_on_screen("Z", 280, 180, 140, 560, 420)
    assert box == (V.WO, V.FACE_H, 0, 0)
    x1, y1 = V.word_on_face(box, face, (300, 120))
    x2, y2 = V.word_on_face(box, face, (300, 120), punch=1.06)
    assert y1 + 120 <= V.FACE_H and (x2, y2) != (x1, y1)
    x, _ = V.word_on_face(box, (0, 180, 140), (300, 120), punch=1.06)
    assert x >= 0


def test_sfx_events_and_lookup(tmp_path):
    from streamcut.audio import find_sfx
    from streamcut.style_v04 import sfx_events
    for f in ("Vine boom sound effect.mp3", "Pop sound effect _ No copyright.mp3", "sfx_coin.wav"):
        (tmp_path / f).write_bytes(b"")
    assert find_sfx("vine boom", [tmp_path]).endswith("Vine boom sound effect.mp3")
    assert find_sfx("coin", [tmp_path]).endswith("sfx_coin.wav")
    segs = [[100, 110], [200, 205]]
    clip = {"sfx": [{"t": 105, "name": "bonk"}, {"t": 199.6, "name": "vine boom", "vol": 0.3},
                    {"t": 300, "name": "gone"}]}
    ev = sfx_events(segs, clip, {"handle": "me", "handle_sfx": "pop"}, [(0.3, 3.8), (13, 15)])
    assert ev == [(0.3, "pop", 0.5, None), (5.0, "bonk", 0.4, None), (10.0, "vine boom", 0.3, None),
                  (13, "pop", 0.5, None)]
    assert sfx_events(segs, {}, {"handle": "me", "handle_sfx": "pop", "handle_mode": "fixed"}, [(0, 15)]) == []


def test_game_view_fit_geometry():
    from streamcut import style_v04 as v
    w, h, x, y = v.fit_cam_box(408.0, 297.0)
    assert w == v.WO and 0 < h <= v.FIT_TOP and y == (v.FIT_TOP - h) // 2
    assert v.FIT_GAME_Y + v.FIT_GAME_H <= v.HO and v.FIT_GAME_H == round(v.WO * 9 / 16)
    (fx, fy, fh), box = v.face_on_screen("Z", 200.0, 120.0, 60.0, 408.0, 297.0, fit=True)
    assert box == (v.WO, v.FIT_TOP, 0, 0) and 0 <= fx <= v.WO and 0 <= fy <= v.FIT_TOP
    (_x, sy, _h), sbox = v.face_on_screen("S", 200.0, 120.0, 60.0, 408.0, 297.0, fit=True)
    assert sbox[3] <= sy <= sbox[3] + sbox[1]


def test_vlog_framing_modes():
    from streamcut import style_v04 as v
    segs = [[10.0, 12.0], [20.0, 22.0]]                     # 2 s + 2 s -> 240 frames
    modes, contents = v.vlog_modes(240, segs, [[20.5, 21.5]])
    assert modes[:120] == ["C"] * 120
    assert modes[150] == "W" and modes[205] == "W" and modes[125] == "C" and modes[215] == "C"
    assert set(contents) == {(v.SRC_W, v.SRC_H, 0, 0)}
    assert v.WIDE_Y + v.WIDE_H <= v.HO and v.WIDE_H == round(v.WO * 9 / 16)


def test_handle_profile_picks_another_channel(tmp_path):
    from streamcut import style_v04 as v
    prof = {"handle": "main", "handle_color": [1, 2, 3],
            "handles": {"yt": {"text": "@me", "color": [255, 0, 0], "icon": "none"},
                        "logo": {"text": "@me", "icon": str(tmp_path / "missing.png")}}}
    same, icon = v.handle_profile(prof, {"handle": True})
    assert same is prof and icon is None
    yt, icon = v.handle_profile(prof, {"handle": "yt"})
    assert yt["handle"] == "@me" and yt["handle_color"] == [255, 0, 0] and icon == "none"
    _p, icon = v.handle_profile(prof, {"handle": "logo"})
    assert icon == "none"                                   # a missing icon file falls back to text only
    with pytest.raises(ValueError):
        v.handle_profile(prof, {"handle": "nope"})


def test_vlog_content_box():
    from streamcut import style_v04 as v
    _m, contents = v.vlog_modes(60, [[0.0, 1.0]], [], [2560, 1320, 0, 0])
    assert contents[0] == (v.SRC_W, 1320 * v.K, 0, 0)
    x0, y0, w, h = v.c_window(960, 400, contents[0])
    assert y0 + h <= 1320 * v.K + 1e-6 and abs(w / h - v.WO / v.HO) < 1e-6


def test_vlog_fields_through_the_project():
    from streamcut import project as P
    cfg = {"clips": []}
    clip = P.add_clip(cfg, "Vlog", [[0, 5]], 100, **P.parse_times(
        {"framing": "vlog", "wide_ranges": [["0:00:01", "0:00:02"]], "content_box": [2560, 1320, 0, 0]}))
    assert clip["wide_ranges"] == [[1.0, 2.0]]
    for bad in ({"framing": "podcast"}, {"content_box": [10, 10]}):
        with pytest.raises(ValueError):
            P.update_clip(cfg, clip["id"], 100, **bad)
