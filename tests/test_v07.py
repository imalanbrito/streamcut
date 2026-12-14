"""v0.7 fixes: short pauses where the mix is silent are cut (verify rejects them)."""
import subprocess

import numpy as np
import pytest

from streamcut.analyze import has_short_pause, mix_quiet, quiet_runs
from streamcut.config import Layout
from streamcut.timeline import quiet_split, tighten

from test_v03 import needs_ffmpeg


def W(w, s, e):
    return {"w": w, "s": s, "e": e}


# the day-15 case: "a ver ... según" with a 0.66 s pause, under max_gap, and no game audio that night
PAUSE = [W("todo", 3911.02, 3911.34), W("a", 3911.82, 3911.86), W("ver", 3911.86, 3912.10),
         W("según", 3912.76, 3913.42), W("yo", 3913.42, 3913.60)]
SILENT = [[3912.15, 3913.05]]           # measured on the VOD's mix track


# --- 1. pauses that tighten leaves and verify rejects -----------------------------------------------

def test_short_pause_on_a_silent_mix_is_cut():
    segs = tighten([[3910.9, 3913.8]], PAUSE, quiet=SILENT)
    assert len(segs) == 2
    (a0, b0), (a1, b1) = segs
    assert b0 == pytest.approx(3912.15 + 0.15)            # QUIET_KEEP of silence after "ver"
    assert a1 == pytest.approx(3913.05 - 0.15)            # into "según", whose start is silent
    assert (b0 - 3912.15) + (3913.05 - a1) < 0.6           # what is left is under verify's 0.6 s


def test_same_pause_with_sound_in_the_mix_is_kept():
    assert len(tighten([[3910.9, 3913.8]], PAUSE)) == 1
    assert len(tighten([[3910.9, 3913.8]], PAUSE, quiet=[[3912.2, 3912.5]])) == 1     # too short to matter


def test_keep_segments_are_never_split():
    assert tighten([[3910.9, 3913.8]], PAUSE, keep=[0], quiet=SILENT) == [[3910.9, 3913.8]]


def test_cut_does_not_eat_the_words():
    # the silent stretch runs well into both words: each side keeps at least 0.1 s of its word
    ws = [W("uno", 10.0, 10.5), W("dos", 11.0, 11.4)]
    (a0, b0), (a1, b1) = tighten([[9.8, 11.8]], ws, quiet=[[10.0, 11.4]])
    assert b0 >= 10.1 and a1 <= 11.3


def test_quiet_split_needs_a_pause_and_a_long_silence():
    a, b = W("a", 1.0, 1.5), W("b", 1.8, 2.2)                       # 0.3 s pause: not checked
    assert quiet_split(a, b, [[1.4, 2.2]]) is None
    b = W("b", 2.0, 2.4)
    assert quiet_split(a, b, [[1.6, 1.9]]) is None                 # 0.3 s of silence
    assert quiet_split(a, b, [[3.0, 4.0]]) is None                 # elsewhere
    assert quiet_split(a, b, [[1.5, 2.1]]) == (1.5, 2.1)


def test_quiet_runs_uses_peaks():
    rate = 1000
    t = np.arange(3 * rate) / rate
    x = 0.5 * np.sin(2 * np.pi * 50 * t)
    x[1000:1800] = 0.001                                           # -60 dB for 0.8 s
    x[2200:2400] = 0.0                                             # 0.2 s: too short
    assert quiet_runs(x, rate, t0=100.0) == [[101.0, 101.8]]
    x[1400] = 0.05                                                 # one loud sample (-26 dB) splits it
    assert quiet_runs(x, rate, t0=100.0) == []


def test_has_short_pause():
    assert has_short_pause(PAUSE, 0.45, 0.9)
    assert not has_short_pause(PAUSE[3:], 0.45, 0.9)


def test_summary_plan_cuts_the_pause_too():
    from streamcut.summary.plan import build
    spec = {"chapters": [{"id": "01", "title": "t", "ranges": [[3910.9, 3913.8]]}]}
    plain = build(spec, PAUSE)["chapters"][0]["items"][0]["segs"]
    cut = build(spec, PAUSE, quiet=SILENT)["chapters"][0]["items"][0]["segs"]
    assert len(plain) == 1 and len(cut) == 2


@pytest.fixture(scope="module")
def silent_vod(tmp_path_factory):
    """6 s: a tone with a 0.9 s hole (2.0-2.9 s) in every audio track, like a stream without game audio."""
    src = str(tmp_path_factory.mktemp("media") / "vod.mp4")
    tone = "aevalsrc='if(between(t\\,2\\,2.9)\\,0\\,0.4*sin(2*PI*300*t))':s=48000:d=6"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=60:duration=6",
                    "-f", "lavfi", "-i", tone, "-map", "0:v", "-map", "1:a", "-map", "1:a", "-map", "1:a", "-map", "1:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-g", "60", "-c:a", "pcm_s16le", "-ac", "2",
                    src.replace(".mp4", ".mkv")], check=True)
    return src.replace(".mp4", ".mkv")


# words as Whisper would give them: "tres" starts at 2.6 s although the voice comes back at 2.9 s
SYNTH = [W("uno", 0.3, 1.0), W("dos", 1.0, 1.95), W("tres", 2.6, 3.4), W("cuatro", 3.4, 4.5)]


@needs_ffmpeg
def test_mix_quiet_reads_the_mix(silent_vod):
    q = mix_quiet(silent_vod, 0, [[0.0, 5.0]], SYNTH)
    assert len(q) == 1 and q[0][0] == pytest.approx(2.0, abs=0.06) and q[0][1] == pytest.approx(2.9, abs=0.06)
    assert mix_quiet(silent_vod, 0, [[0.0, 5.0]], SYNTH, keep=[0]) == []          # keep: not measured
    assert mix_quiet(silent_vod, 9, [[0.0, 5.0]], SYNTH) == []                     # no such track
    assert mix_quiet(None, 0, [[0.0, 5.0]], SYNTH) == []


@needs_ffmpeg
def test_clip_over_a_silent_pause_passes_verify(silent_vod, tmp_path):
    from streamcut.config import Layout
    from streamcut.verify import verify
    from streamcut.vertical import clip_cut, render_clip
    clip = {"id": "t", "title": "t", "segs": [[0.0, 5.0]], "layout": [[0, 99, "S"]]}
    _, segs = clip_cut(clip, SYNTH, None, silent_vod, 0)
    assert len(segs) == 2
    out = render_clip(silent_vod, clip, SYNTH, "", str(tmp_path / "t.mp4"), Layout(), work=str(tmp_path / "w"))
    rep = verify(out)
    assert rep.ok, rep.problems


# --- 2. scene changes inside a stream (camera-only scene, camera off) -------------------------------------

from streamcut import scenes as SC                                       # noqa: E402

CAM = (276, 207, 45, 497)                         # facecam box on the 1920x1080 frame (w, h, x, y)
BIG = (1600, 300, 180, 220)                       # a big face elsewhere (cx, cy, w, h)


def test_classify_a_sample():
    assert SC.classify((100, 80, 40, 50), None, CAM) == "normal"                 # face in the box
    assert SC.classify(None, BIG, CAM, cam_like=True) == "normal"                # looking down: the box is the camera
    assert SC.classify(None, BIG, CAM) == "cam_only"                             # camera-only scene
    assert SC.classify(None, (180, 600, 60, 70), CAM) == "normal"                # the face is in the box after all
    assert SC.classify(None, (1600, 300, 50, 60), CAM) == "no_cam"               # a small face: a game character
    assert SC.classify(None, None, CAM) == "no_cam"


def test_short_runs_are_absorbed():
    t = [k / 2 for k in range(20)]
    lab = ["normal"] * 8 + ["no_cam"] * 4 + ["normal"] * 8                        # 2 s without a face: not a change
    assert SC.smooth(t, lab) == ["normal"] * 20
    lab = ["normal"] * 4 + ["no_cam"] * 12 + ["normal"] * 4                       # 6 s: the camera is off
    assert SC.smooth(t, lab) == lab
    lab = ["normal"] * 6 + ["cam_only"] * 6 + ["normal"] * 8                      # 3 s camera-only: no (a lean-in)
    assert SC.smooth(t, lab) == ["normal"] * 20
    assert SC.smooth(t[:4], ["no_cam"] * 4) == ["no_cam"] * 4                     # a short segment all off stays


def test_spans_warnings_and_frame_labels():
    t = [10.0, 10.5, 11.0, 11.5]
    spans = SC.to_spans(10.0, 12.0, t, ["normal", "normal", "cam_only", "cam_only"])
    assert spans == [[10.0, 10.75, "normal"], [10.75, 12.0, "cam_only"]]
    w = SC.segment_warnings([[5.0, 6.0], [10.0, 12.0]], spans)
    assert len(w) == 1 and w[0].startswith("segment 2 (0:00:10-0:00:12): camera-only scene for 1.2 s")
    labels, contents = SC.per_frame(120, [[10.0, 12.0]], [[10.0, 10.75, "normal"], [10.75, 12.0, "cam_only", [864, 480, 0, 0]]])
    assert labels[44] == "normal" and labels[46] == "cam_only" and contents[46] == (864, 480, 0, 0)
    assert contents[44] is None
    resized = [10.75, 12.0, "cam_only", [[11.0, [864, 480, 0, 0]], [11.5, [1920, 1080, 0, 0]]]]   # resized live
    _l, contents = SC.per_frame(120, [[10.0, 12.0]], [resized])
    assert contents[60] == (864, 480, 0, 0) and contents[100] == (1920, 1080, 0, 0)


def test_camera_likeness_and_lit_area():
    rng = np.random.default_rng(1)
    room = rng.integers(0, 255, SC.THUMB[::-1]).astype(np.uint8)
    looking_down = room.copy()
    looking_down[10:30, 15:35] = 40                                              # the person moved, the room did not
    assert SC.looks_like_cam(looking_down, [room])
    assert not SC.looks_like_cam(rng.integers(0, 255, SC.THUMB[::-1]).astype(np.uint8), [room])
    assert SC.correlation(np.zeros(SC.THUMB[::-1]), room) == 0.0                  # a black box
    frame = np.zeros((1080, 1920, 3), np.uint8)
    frame[0:480, 0:864] = 120                                                     # the camera, top left
    frame[900:1000, 1500:1800] = 255                                              # chat text, elsewhere
    w, h, x, y = SC.content_box(frame, (430, 200))
    assert x == 0 and y == 0 and abs(w - 864) < 12 and abs(h - 480) < 12


def test_v04_framings_for_scene_changes():
    from streamcut import style_v04 as V
    modes = ["Z"] * 4 + ["S"] * 4
    labels = ["normal", "cam_only", "cam_only", "normal", "no_cam", "no_cam", "normal", "normal"]
    assert V.apply_scenes(modes, labels) == ["Z", "C", "C", "Z", "N", "N", "S", "S"]
    assert V.apply_scenes(modes, None) == modes
    # framing C: the output's aspect, inside the lit area, on the face
    x0, y0, w, h = V.c_window(400, 200, (864, 480, 0, 0))
    assert h == 480 and abs(w / h - 1080 / 1920) < 1e-6
    assert 0 <= x0 and x0 + w <= 864 and abs(x0 + w / 2 - 400) < 1e-6
    x0, _y, w, _h = V.c_window(10, 200, (864, 480, 0, 0))                       # face at the edge: clamped
    assert x0 == 0


def test_scene_check_skips_when_the_box_never_has_a_face(silent_vod, tmp_path):
    pytest.importorskip("cv2")
    from streamcut import faces
    if not __import__("os").path.exists(faces.model_path(download=False)):
        pytest.skip("YuNet model not downloaded")
    from streamcut.config import Layout
    r = SC.analyze(silent_vod, [[0.0, 5.0]], Layout(), str(tmp_path))
    assert r["spans"] == [[0.0, 5.0, "normal"]] and "skipped" in r              # can't tell: change nothing
    assert SC.cached([[0.0, 5.0]], Layout(), str(tmp_path), silent_vod)["skipped"]


def _faces_ok():
    try:
        import cv2  # noqa: F401
        import PIL  # noqa: F401
        from streamcut import faces
        return __import__("os").path.exists(faces.model_path(download=False))
    except ImportError:
        return False


@needs_ffmpeg
@pytest.mark.skipif(not _faces_ok(), reason="needs OpenCV, Pillow and the YuNet model")
def test_v04_clip_with_camera_only_and_no_camera_stretches(silent_vod, tmp_path, monkeypatch):
    import json
    from streamcut import scenes, style_v04
    from streamcut.config import Layout
    from streamcut.verify import verify
    from streamcut.vertical import render_clip
    prof = tmp_path / "creator.json"
    json.dump({"style": "v04", "handle": "somebody"}, open(prof, "w"))
    monkeypatch.setenv("STREAMCUT_CREATOR", str(prof))
    monkeypatch.setattr(scenes, "analyze", lambda *a, **k: {
        "spans": [[0.0, 1.5, "normal"], [1.5, 3.0, "cam_only", [960, 540, 0, 0]], [3.0, 5.0, "no_cam"]]})
    seen = {}
    real = style_v04.apply_scenes
    monkeypatch.setattr(style_v04, "apply_scenes", lambda m, lab: seen.setdefault("modes", real(m, lab)))
    clip = {"id": "v", "title": "v", "segs": [[0.0, 5.0]], "keep": [0]}
    out = render_clip(silent_vod, clip, SYNTH, "", str(tmp_path / "v.mp4"), Layout(viewer_count=(342, 138, 85, 976)),
                      work=str(tmp_path / "w"))
    modes = seen["modes"]
    assert modes[60] in "SZ" and modes[120] == "C" and modes[240] == "N"
    rep = verify(out, check_silence=False)
    assert rep.ok, rep.problems
    assert abs(rep.video - 5.0) < 1 / 60


@needs_ffmpeg
@pytest.mark.skipif(not _faces_ok(), reason="needs OpenCV, Pillow and the YuNet model")
def test_v05_chapter_with_camera_only_and_no_camera_stretches(silent_vod, tmp_path):
    import json
    from streamcut.summary.plan import build
    from streamcut.summary.render import render
    from streamcut.timeline import n_frames
    from streamcut.verify import verify
    spec = {"style": "v05", "chapters": [{"title": "Uno", "ranges": [[0.0, 4.0, "keep"]]}]}
    plan = build(spec, SYNTH)
    plan["scenes"] = {"spans": [[0.0, 1.5, "normal"], [1.5, 3.0, "cam_only", [960, 540, 0, 0]], [3.0, 4.0, "no_cam"]]}
    pp = tmp_path / "plan.json"
    json.dump(plan, open(pp, "w"))
    out = str(tmp_path / "s.mp4")
    render(str(pp), silent_vod, str(tmp_path / "work"), out, Layout(), str(tmp_path), check=False)
    rep = verify(out, check_silence=False)
    assert rep.ok, rep.problems
    assert abs(rep.video - n_frames(plan["chapters"][0]["dur"]) / 60) < 1 / 60


def test_chat_blur_skips_camera_only_stretches():
    from streamcut.censor import subtract
    assert subtract(0, 10, [[0, 10]], [[3, 5], [8, 12]]) == [[0, 3], [5, 8]]
    assert subtract(0, 10, [[2, 4]], [[3, 9]]) == [[2, 3]]
    assert subtract(0, 10, [[2, 4]], []) == [[2, 4]]
    assert subtract(0, 10, [[2, 4]], [[0, 10]]) == []


@needs_ffmpeg
def test_summary_cut_does_not_blur_the_chat_box_in_a_camera_only_scene(silent_vod, tmp_path, monkeypatch):
    from streamcut.summary import render as R
    calls = []
    real = R.chat_blur_filter
    monkeypatch.setattr(R, "chat_blur_filter", lambda *a, **k: calls.append(k.get("windows")) or real(*a, **k))
    plan = {"LEAD": 0.35, "T": 0.4, "blur": [], "blur_chat": True, "inserts": {},
            "scenes": {"spans": [[0.0, 2.0, "normal"], [2.0, 4.0, "cam_only", None]]},
            "chapters": [{"id": "01", "items": [
                {"kind": "vod", "segs": [[0.5, 1.5]], "trans": None, "lead": False},
                {"kind": "vod", "segs": [[1.5, 3.0]], "trans": None, "lead": False},
                {"kind": "vod", "segs": [[2.5, 3.5]], "trans": None, "lead": False}]}]}
    R.cut(plan, silent_vod, str(tmp_path), "01", Layout(chat=(693, 651, 0, 0)))
    assert calls[0] is None                                 # blur_chat: the whole summary...
    assert calls[1] == [[0.0, 0.5]]                         # ...but not where the camera fills the frame
    assert len(calls) == 2                                  # the third piece is all camera-only: no blur


def test_camera_only_chat_box_is_blurred_there():
    from streamcut.summary.render import chat_blur_filter
    f = chat_blur_filter(Layout(chat=(693, 651, 0, 0), cam_only_chat=(780, 200, 1500, 1200)), "30:3",
                         windows=[[0.0, 1.0]], box=(780, 200, 1500, 1200), tag="co")
    assert f.startswith("split[com][cob]") and "crop=584:150:1125:900" in f and "between(t,0.000,1.000)" in f
