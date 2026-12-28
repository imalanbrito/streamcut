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


# --- 3. storage: free space, archive to another disk, restore -----------------------------------------------

import json as _json                                                     # noqa: E402
import os as _os                                                         # noqa: E402

from streamcut import storage as ST                                      # noqa: E402

STREAM = "2026-11-20 Juego dia 3 (algo)"
VOD = "2026-11-20 10-00-00.mp4"


def _write(path, data=b"x" * 1000):
    _os.makedirs(_os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(data)


@pytest.fixture
def disks(tmp_path):
    """A Mac with Streams/{Clips,VODs,sfx} and an empty archive disk."""
    streams = tmp_path / "Streams"
    proj = streams / "Clips" / STREAM
    _write(str(streams / "VODs" / VOD), b"v" * 5000)
    _write(str(streams / "VODs" / "2026-11-25 prueba.mp4"), b"t" * 300)                   # a loose test recording
    _write(str(proj / "01 - Un clip.mp4"), b"c" * 2000)
    _write(str(proj / "_trabajo" / "words.json"), b"[]")
    _write(str(proj / ".DS_Store"), b"junk")
    _os.makedirs(proj / "_trabajo", exist_ok=True)
    _json.dump({"src": f"../../../VODs/{VOD}", "layout": "x"}, open(proj / "_trabajo" / "project.json", "w"))
    _json.dump({"src": f"../../../VODs/{VOD}", "clips": []}, open(proj / "_trabajo" / "clips.json", "w"))
    fcp = f'<fcpxml><asset src="file://{proj}/x.mp4"/><asset src="file://{streams}/VODs/{VOD}"/></fcpxml>'
    _write(str(proj / "Final Cut" / "resumen.fcpxml"), fcp.encode())
    _write(str(streams / "Clips" / "Otra cosa" / "2026-12-01 grabacion.mp4"), b"o" * 700)     # not a project
    _write(str(streams / "sfx" / "pop.wav"), b"p" * 10)
    archive = tmp_path / "HDD" / "ARCHIVO"
    archive.mkdir(parents=True)
    (archive / "LEEME - ARCHIVO.txt").write_text("Lo que escribió el creador.\n")
    prof = {"clips_root": str(streams / "Clips"), "archive_root": str(archive), "ui_language": "es",
            "archive_month_pattern": "{yyyy}-{mm} {month_name}", "sfx_dir": str(streams / "sfx"),
            "storage_warn_gb": 0}
    return {"streams": streams, "proj": proj, "archive": archive, "prof": prof,
            "month": archive / "2026-11 Noviembre"}


def test_month_of_and_month_folder(tmp_path):
    assert ST.month_of("2026-12-11 GTA VI dia 15 (algo)") == "2026-12"
    d = tmp_path / "Sin fecha"
    _write(str(d / "2026-10-02 19-00-00.mp4"))
    assert ST.month_of("Sin fecha", str(d)) == "2026-10"                       # from the files inside
    assert ST.month_folder("2026-11", {"archive_month_pattern": "{yyyy}-{mm} {month_name}", "ui_language": "es"}) \
        == "2026-11 Noviembre"
    assert ST.month_folder("2026-11", {}) == "2026-11"


def test_dry_run_lists_what_goes_where_and_writes_nothing(disks):
    r = ST.archive(disks["prof"], month="2026-11")
    rows = {i["name"]: i for i in r["items"]}
    assert set(rows) == {STREAM, "2026-11-25 prueba.mp4"}                      # December's folder is not taken
    p = rows[STREAM]
    assert p["dest"] == str(disks["month"] / "Clips" / STREAM)
    assert p["vod_dest"] == str(disks["month"] / "VODs" / VOD) and not p["relink"]   # same relative layout
    assert p["archived"] == "new" and rows["2026-11-25 prueba.mp4"]["dest"] == str(disks["month"] / "VODs" /
                                                                                     "2026-11-25 prueba.mp4")
    assert r["dry_run"] and not (disks["month"]).exists()


def test_archive_copies_checks_and_the_copy_opens_from_the_archive(disks):
    from streamcut.project import Project
    r = ST.archive(disks["prof"], month="2026-11", dry_run=False)
    assert r["ok"], r["problems"]
    dest = disks["month"] / "Clips" / STREAM
    assert (dest / "01 - Un clip.mp4").read_bytes() == b"c" * 2000
    assert not (dest / ".DS_Store").exists()
    assert _os.path.exists(Project(str(dest)).src)                            # its VOD, found from the archive
    fcp = (dest / "Final Cut" / "resumen.fcpxml").read_text()
    assert str(dest) in fcp and str(disks["month"] / "VODs" / VOD) in fcp     # editable project points here
    readme = (disks["archive"] / "LEEME - ARCHIVO.txt").read_text()
    assert readme.startswith("Lo que escribió el creador.") and STREAM in readme
    assert disks["proj"].exists()                                             # nothing deleted without asking
    again = ST.archive(disks["prof"], month="2026-11", dry_run=False)        # resumable: nothing left to copy
    assert again["copied_gb"] == 0 and again["ok"]
    assert (disks["archive"] / "LEEME - ARCHIVO.txt").read_text().count("=== streamcut ===") == 1
    assert ST.status(disks["prof"])["streams"][0]["archived"] == "yes"


def test_a_truncated_copy_is_caught_and_nothing_is_deleted(disks, monkeypatch):
    real = ST._copy_file

    def flaky(src, dst):
        real(src, dst)
        if dst.endswith(".mp4") and "Un clip" in dst:
            open(dst, "r+b").truncate(100)                                    # the disk was unplugged...
    monkeypatch.setattr(ST, "_copy_file", flaky)
    r = ST.archive(disks["prof"], names=[STREAM], dry_run=False, delete_source=True)
    assert not r["ok"] and any("size differs" in p for p in r["problems"])
    assert r["deleted"] == [] and "nothing was deleted" in r["not_deleted"]
    assert disks["proj"].exists() and (disks["streams"] / "VODs" / VOD).exists()
    assert ST.check(str(disks["proj"]), str(disks["month"] / "Clips" / STREAM))


def test_delete_after_checking_keeps_the_tools(disks):
    r = ST.archive(disks["prof"], month="2026-11", dry_run=False, delete_source=True)
    assert r["ok"]
    assert not disks["proj"].exists() and not (disks["streams"] / "VODs" / VOD).exists()
    assert (disks["streams"] / "sfx" / "pop.wav").exists() and (disks["streams"] / "Clips" / "Otra cosa").exists()
    # the creator's tools are never deleted, even if asked to
    rows = [{"name": "sfx", "path": str(disks["streams"] / "sfx")}]
    assert ST.delete_local(disks["prof"], rows) == [] and (disks["streams"] / "sfx").exists()


def test_local_changes_update_the_archive(disks):
    ST.archive(disks["prof"], names=[STREAM], dry_run=False)
    _write(str(disks["proj"] / "01 - Un clip.mp4"), b"n" * 2500)                # re-rendered
    _os.utime(disks["proj"] / "01 - Un clip.mp4", (2e9, 2e9))
    assert ST.plan(disks["prof"], names=[STREAM])["items"][0]["archived"].startswith("update")
    r = ST.archive(disks["prof"], names=[STREAM], dry_run=False)
    assert r["ok"] and (disks["month"] / "Clips" / STREAM / "01 - Un clip.mp4").read_bytes() == b"n" * 2500


def test_restore_brings_back_a_project_that_opens_its_vod(disks):
    from streamcut.project import Project
    ST.archive(disks["prof"], names=[STREAM], dry_run=False, delete_source=True)
    assert not disks["proj"].exists()
    r = ST.restore(STREAM, disks["prof"])
    assert r["ok"], r["problems"]
    p = Project(str(disks["proj"]))
    assert _os.path.exists(p.src) and p.src == str(disks["streams"] / "VODs" / VOD)
    fcp = (disks["proj"] / "Final Cut" / "resumen.fcpxml").read_text()
    assert str(disks["proj"]) in fcp and str(disks["archive"]) not in fcp


def test_restore_never_overwrites_newer_local_work(disks):
    ST.archive(disks["prof"], names=[STREAM], dry_run=False)
    clip = disks["proj"] / "01 - Un clip.mp4"
    _os.utime(clip, (2e9, 2e9))
    assert ST.restore(STREAM, disks["prof"])["ok"]                            # newer date, same content
    _write(str(clip), b"n" * 2100)                                            # rendered again after archiving
    _os.utime(clip, (2e9, 2e9))
    with pytest.raises(ValueError, match="newer files"):
        ST.restore(STREAM, disks["prof"])
    assert clip.read_bytes() == b"n" * 2100
    for name in ("..", "a/b", ""):
        with pytest.raises(ValueError, match="folder name"):
            ST.restore(name, disks["prof"])


def test_a_stream_changed_while_it_was_copied_is_not_deleted(disks, monkeypatch):
    real = ST.write_index

    def slow_index(prof):                                                     # a clip is rendered meanwhile
        _write(str(disks["proj"] / "02 - Nuevo.mp4"))
        return real(prof)
    monkeypatch.setattr(ST, "write_index", slow_index)
    r = ST.archive(disks["prof"], names=[STREAM], dry_run=False, delete_source=True)
    assert r["ok"] and r["deleted"] == [] and STREAM in r["not_deleted"]
    assert (disks["proj"] / "02 - Nuevo.mp4").exists() and (disks["streams"] / "VODs" / VOD).exists()


def test_status_reports_space_and_warns(disks):
    st = ST.status(disks["prof"])
    assert st["archive"]["connected"] and st["free_gb"] > 0
    assert {m["month"] for m in st["by_month"]} == {"2026-11", "2026-12"}
    assert "warning" not in st
    st = ST.status({**disks["prof"], "storage_warn_gb": 1e9})
    assert "archive finished streams" in st["warning"]
    st = ST.status({**disks["prof"], "archive_root": str(disks["streams"] / "no-such-disk")})
    assert not st["archive"]["connected"]


def test_only_what_changed_counts_as_to_copy(disks):
    ST.archive(disks["prof"], names=[STREAM], dry_run=False)
    _write(str(disks["proj"] / "_trabajo" / "nuevo.json"), b"z" * 4000)
    assert ST.plan(disks["prof"], names=[STREAM])["copy_gb"] == ST.gb(4000)         # not the VOD again
    assert ST.pending(str(disks["proj"]), str(disks["month"] / "Clips" / STREAM)) == 4000


# --- 4. warn when the OBS profile does not fit the VOD ------------------------------------------------------

def _scene_frames(box=(40, 200, 140, 300), n=12, seed=3):
    """Frames (640x360 grey) of a stream: a changing picture, and an overlay frame (white border) around a
    facecam at `box` (x0, y0, x1, y1, analysis pixels) whose inside also changes."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:360, 0:640]
    out = []
    for _ in range(n):
        a, b, c = rng.uniform(40, 120), rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1)
        f = np.clip(a + b * xx + c * yy, 0, 255)                              # the game: smooth, changing
        x0, y0, x1, y1 = box
        f[y0 - 3:y1 + 3, x0 - 3:x1 + 3] = 255                                   # the overlay's frame
        a, b = rng.uniform(20, 200), rng.uniform(-0.3, 0.3)
        f[y0:y1, x0:x1] = np.clip(a + b * (yy[y0:y1, x0:x1] - y0), 0, 255)      # the camera picture
        out.append(f.astype(np.uint8))
    return np.stack(out)


def _canvas(box):
    from streamcut.profile import to_canvas
    return to_canvas(box)


def test_profile_box_on_the_overlay_edges_fits_and_another_does_not():
    from streamcut.profile import box_sides, fits, persistence
    px, py = persistence(_scene_frames())
    assert fits(box_sides(px, py, _canvas((40, 200, 140, 300))))                # the scene's facecam
    assert fits(box_sides(px, py, _canvas((43, 203, 137, 297))))                # a few px inside its frame
    assert not fits(box_sides(px, py, _canvas((60, 215, 125, 290))))            # a box cut out of the camera
    assert not fits(box_sides(px, py, _canvas((400, 50, 520, 150))))            # somewhere else


def test_check_fit_suggests_a_saved_profile_that_fits(tmp_path, monkeypatch):
    from streamcut import profile as PR
    monkeypatch.setattr(PR, "sample_frames", lambda src, n=12: _scene_frames())
    good, bad = _canvas((40, 200, 140, 300)), _canvas((60, 215, 125, 290))
    _json.dump({"cam": list(good)}, open(tmp_path / "reaction-scene.json", "w"))
    _json.dump({"cam": list(bad)}, open(tmp_path / "usual-scene.json", "w"))
    r = PR.check_fit("vod.mp4", Layout(cam=bad), profiles_dir=str(tmp_path))
    assert not r["ok"] and r["matches"] == ["reaction-scene"]
    w = PR.fit_warning("usual-scene", r)
    assert "does not fit" in w and "set_layout('reaction-scene')" in w
    assert PR.fit_warning("reaction-scene", PR.check_fit("vod.mp4", Layout(cam=good), profiles_dir=str(tmp_path))) is None
    w = PR.fit_warning("usual-scene", PR.check_fit("vod.mp4", Layout(cam=bad), profiles_dir=str(tmp_path / "none")))
    assert "detect_layout" in w                                                # nothing saved fits: detect it


def test_set_layout_switches_the_profile_and_checks_it(tmp_path, monkeypatch):
    from streamcut import profile as PR
    from streamcut.project import Project
    monkeypatch.setattr(PR, "sample_frames", lambda src, n=12: _scene_frames())
    vod = tmp_path / "vod.mp4"
    vod.write_bytes(b"0")
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    _json.dump({"cam": list(_canvas((40, 200, 140, 300)))}, open(good, "w"))
    _json.dump({"cam": list(_canvas((60, 215, 125, 290)))}, open(bad, "w"))
    p = Project.open(str(tmp_path / "stream"), str(vod), str(bad), check_layout=True)
    assert "does not fit" in p.layout_warning()
    p.set_layout(str(good))
    assert p.meta()["layout"] == str(good) and p.layout_warning() is None
    assert Project(str(tmp_path / "stream")).layout.cam == tuple(_canvas((40, 200, 140, 300)))
    with pytest.raises(FileNotFoundError):
        p.set_layout("no-such-profile")
    assert Project.open(str(tmp_path / "stream")).layout_warning() is None     # reopening keeps it


# --- 5. game_view "fit": the whole stream under the face -------------------------------------------------

def test_fit_panel_covers_the_scene_facecam_counter_and_chat():
    pytest.importorskip("cv2")
    from streamcut.style_v04 import cover_boxes
    rng = np.random.default_rng(0)
    fr = np.full((1080, 1920, 3), 200, np.uint8)
    fr[400:700, 40:440] = rng.integers(0, 255, (300, 400, 3))            # the small facecam: detailed
    out = cover_boxes(fr, [(400, 300, 40, 400), None])
    assert out[400:700, 40:440].std() < fr[400:700, 40:440].std() / 4     # smeared beyond recognition
    assert (out[:, 600:] == fr[:, 600:]).all()                            # the rest of the stream untouched
    assert (fr[400:700, 40:440] != out[400:700, 40:440]).any()            # a copy: the input is unchanged
    assert fr[400:700, 40:440].std() > 50


def test_game_view_values_are_checked_when_writing_the_clip():
    from streamcut.project import add_clip, update_clip
    cfg = {"clips": []}
    c = add_clip(cfg, "t", [[1, 5]], game_view="fit")
    with pytest.raises(ValueError, match="crop"):
        add_clip(cfg, "t", [[1, 5]], game_view="full")
    update_clip(cfg, c["id"], game_view=None)                             # null: back to the creator's default
    assert "game_view" not in cfg["clips"][0]
    from streamcut import creator
    assert creator.DEFAULTS["game_view"] == "crop"                         # the creator can set the default


@needs_ffmpeg
@pytest.mark.skipif(not _faces_ok(), reason="needs OpenCV, Pillow and the YuNet model")
def test_v04_fit_clip_covers_the_boxes_and_keeps_sync(silent_vod, tmp_path, monkeypatch):
    import json
    from streamcut import style_v04
    from streamcut.verify import verify
    from streamcut.vertical import render_clip
    prof = tmp_path / "creator.json"
    json.dump({"style": "v04", "game_view": "fit"}, open(prof, "w"))
    monkeypatch.setenv("STREAMCUT_CREATOR", str(prof))
    seen = []
    real = style_v04.cover_boxes
    monkeypatch.setattr(style_v04, "cover_boxes", lambda fr, boxes, **k: seen.append(boxes) or real(fr, boxes, **k))
    lay = Layout(viewer_count=(342, 138, 85, 976), chat=(693, 651, 0, 0))
    out = render_clip(silent_vod, {"id": "f", "title": "f", "segs": [[0.0, 2.0]], "keep": [0]}, SYNTH, "",
                      str(tmp_path / "f.mp4"), lay, work=str(tmp_path / "w"))
    assert seen and all(len([b for b in boxes if b]) == 3 for boxes in seen)      # cam, counter, chat
    rep = verify(out, check_silence=False)
    assert rep.ok, rep.problems


def test_a_vod_edited_straight_from_the_archive_disk_is_never_a_local_copy(disks):
    """A project made here from a VOD that is only on the archive disk: the disk holds the original."""
    vod = disks["month"] / "VODs" / VOD
    vod.parent.mkdir(parents=True)
    _os.replace(disks["streams"] / "VODs" / VOD, vod)
    ST._relink(str(disks["proj"]), str(vod))
    prof = {k: v for k, v in disks["prof"].items() if k != "vods_root"}        # guessed from the projects
    it = next(i for i in ST.local_items(prof) if i["name"] == STREAM)
    assert it["vod"] == str(vod) and it["vod_size"] == 0                       # takes no space here
    r = ST.archive(prof, names=[STREAM], dry_run=False, delete_source=True)
    assert r["ok"], r["problems"]
    assert vod.exists() and str(vod) not in r["deleted"]
    assert not disks["proj"].exists()
    from streamcut.project import Project
    assert _os.path.samefile(Project(str(disks["month"] / "Clips" / STREAM)).src, vod)
