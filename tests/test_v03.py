"""v0.3: bugs found on the first real stream made with v0.2 (day 7)."""
import os
import shutil
import subprocess

import pytest

from streamcut.audio import exact_length, loudnorm
from streamcut.timeline import n_frames, quantize, split_frames
from streamcut.verify import parse_samples


# --- 1. pieces of whole frames ---------------------------------------------------------------------

def test_quantize_makes_whole_frames_and_drops_slivers():
    q = quantize([[10.0, 13.017], [20.123, 20.1301], [30.5, 35.3]])
    assert len(q) == 2
    for a, b in q:
        assert abs((b - a) * 60 - round((b - a) * 60)) < 1e-3
    assert q[0][0] == 10.0 and n_frames(q[0][1] - q[0][0]) == 181 and n_frames(q[1][1] - q[1][0]) == 288


def test_split_frames_keeps_whole_frames():
    parts = split_frames(100.0, 100.0 + 211 / 60, 3)
    frames = [n_frames(b - a) for a, b in parts]
    assert sum(frames) == 211 and max(frames) - min(frames) <= 1
    assert parts[0][0] == 100.0 and parts[-1][1] == round(100.0 + 211 / 60, 6)


def test_summary_plan_segments_are_whole_frames():
    from streamcut.summary.plan import build
    words = [{"w": "hola", "s": 10.03, "e": 10.41}, {"w": "gente", "s": 10.52, "e": 10.97}]
    plan = build({"chapters": [{"title": "A", "ranges": [[9.0, 12.0], [100.013, 102.507, "keep"]]}]}, words)
    for it in plan["chapters"][0]["items"]:
        for a, b in it["segs"]:
            assert abs((b - a) * 60 - round((b - a) * 60)) < 1e-3


# --- 3 / 4. audio chains ------------------------------------------------------------------------------

def test_loudnorm_chain_order_works_in_ffmpeg_44():
    c = loudnorm("s16", lra=None)
    assert c.index("aresample=48000") < c.index("aformat=sample_fmts=s16") < c.index("asetpts=N/SR/TB")
    assert "LRA" not in c and "LRA=11" in loudnorm()
    assert exact_length(12.5) == "apad,atrim=duration=12.500000"


def test_parse_samples_takes_the_overall_count():
    log = ("[Parsed_astats_1 @ 0x1] [info] Channel: 1\n[Parsed_astats_1 @ 0x1] [info] Number of samples: 10\n"
           "[Parsed_astats_1 @ 0x1] [info] Overall\n[Parsed_astats_1 @ 0x1] [info] Number of samples: 2867200\n")
    assert parse_samples(log) == 2867200 and parse_samples("") is None


# --- 5. real insert length ------------------------------------------------------------------------------

def test_insert_duration_comes_from_the_file(monkeypatch):
    from streamcut.summary import plan as P
    fake = {"v:0": 125 / 60, "a:0": 2.159}
    monkeypatch.setattr("streamcut.media.duration", lambda path, stream=None: fake[stream])
    durs, warns = P.insert_durations({"meme": {"file": "meme.mp4", "dur": 2.159}}, "/assets")
    assert durs == {"meme": 125 / 60} and "2.159" in warns[0]
    plan = P.build({"inserts": {"meme": {"file": "meme.mp4", "dur": 2.159}},
                    "chapters": [{"title": "A", "ranges": [{"insert": "meme"}]}]}, [], insert_durs=durs)
    assert plan["chapters"][0]["dur"] == round(125 / 60, 3) and plan["inserts"]["meme"]["dur"] == 125 / 60


# --- integration: synthetic media (skipped without ffmpeg / libass) -------------------------------

def _ffmpeg_ok():
    from streamcut.doctor import has_filter
    if not shutil.which("ffmpeg"):
        return False
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return has_filter(out, "ass")


needs_ffmpeg = pytest.mark.skipif(not _ffmpeg_ok(), reason="ffmpeg with libass not available")


def _frames(path):
    return int(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                                        "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path]).decode())


@pytest.fixture(scope="module")
def vod(tmp_path_factory):
    d = tmp_path_factory.mktemp("media")
    src = str(d / "vod.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=60:duration=12",
                    "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=12",
                    "-map", "0:v", "-map", "1:a", "-map", "1:a", "-map", "1:a", "-map", "1:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-g", "60", "-c:a", "aac", "-ac", "2", src], check=True)
    return src


@needs_ffmpeg
def test_clip_with_many_odd_pieces_and_blur_stays_in_sync(vod, tmp_path):
    from streamcut.config import Layout
    from streamcut.verify import verify
    from streamcut.vertical import render_clip
    segs = [[0.321, 0.838], [1.517, 2.25], [3.003, 3.611], [4.9, 5.433], [6.07, 6.75], [8.111, 8.69], [9.5, 10.123]]
    clip = {"id": "t", "title": "t", "segs": segs, "keep": list(range(len(segs))),
            "layout": [[0, 99, "G"]], "blur_ranges": [[1.6, 2.0], [6.1, 6.7]]}
    out = render_clip(vod, clip, [], "", str(tmp_path / "t.mp4"), Layout(), work=str(tmp_path / "w"))
    want = sum(n_frames(b - a) for a, b in quantize(segs))
    rep = verify(out, check_silence=False)
    assert _frames(out) == want
    assert abs(rep.audio - want / 60) <= 1 / 60, (rep.audio, want / 60)
    assert rep.ok, rep.problems
    assert not os.listdir(tmp_path / "w")                   # temporary pieces removed


@needs_ffmpeg
def test_summary_insert_piece_has_exact_frames(vod, tmp_path):
    from streamcut.config import Layout
    from streamcut.summary.render import cut
    plan = {"LEAD": 0.35, "T": 0.4, "blur": [[2.0, 2.5]], "inserts": {"meme": {"file": vod, "dur": 125 / 60}},
            "chapters": [{"id": "01", "items": [
                {"kind": "insert", "name": "meme", "segs": [[0, 125 / 60]], "trans": None, "lead": False},
                {"kind": "vod", "segs": quantize([[1.913, 4.917]]), "trans": None, "lead": False}]}]}
    cut(plan, vod, str(tmp_path), "01", Layout())
    d = tmp_path / "ch01"
    assert _frames(str(d / "i00_insert.mkv")) == 125
    assert _frames(str(d / "i01_000.mkv")) == n_frames(quantize([[1.913, 4.917]])[0][1] - 1.913)


# --- 6. censorship and music in the editable projects ---------------------------------------------

def test_editable_project_marks_censor_and_music():
    import xml.etree.ElementTree as ET
    from streamcut.summary import timeline_model as tm
    from streamcut.summary.fcpxml import to_fcpxml
    from streamcut.summary.xmeml import to_xmeml
    plan = {"inserts": {}, "blur": [[10.5, 101.0]], "music": [[200.2, 300]], "chapters": [{"id": "01", "items": [
        {"kind": "vod", "segs": [[9.0, 11.0]], "trans": None, "lead": False},
        {"kind": "vod", "segs": [[100.0, 102.0]], "trans": None, "lead": False},
        {"kind": "vod", "segs": [[200.0, 201.0]], "trans": None, "lead": False}]}]}
    from streamcut.creator import LABELS
    L = LABELS["es"]
    tl = tm.build(plan, {"effects": []}, [], lambda n: (_ for _ in ()).throw(FileNotFoundError(n)), 60, lang="es")
    marks = [(m.offset, m.dur, m.text) for m in tl.markers if m.kind == "todo"]
    assert (90, 30, L["censor"]) in marks and (120, 60, L["censor"]) in marks   # one per clip
    assert (252, 48, L["music"]) in marks
    fcp = to_fcpxml(tl, "/v.mp4", "/m.m4a", 1000.0, (1920, 1080), {}, "/a", "P", "E")
    assert fcp.count("CENSURAR") == 2                    # one marker per clip it touches (FCPXML hangs them on clips)
    seq = ET.fromstring(to_xmeml(tl, "/v.mp4", "/m.m4a", 60000, (1920, 1080), {}, "P")).find("sequence")
    assert any("CENSURAR" in m.findtext("name") for m in seq.findall("marker"))


# --- 7. transcript corrections ---------------------------------------------------------------------------

def _w(*items):
    return [{"w": w, "s": s, "e": s + 0.3} for w, s in items]


def test_corrections_map_phrases_patches_delete_insert():
    from streamcut.corrections import apply
    words = _w(("¡Veltacón!", 1.0), ("fue", 2.0), ("botado", 2.4), ("en", 3.0), ("Lady's", 3.3), ("night.", 3.6),
               ("la", 5.0), ("la", 6.0), ("eh", 7.0), ("eh", 7.4), ("leo", 9.0), ("mal", 9.3))
    corr = {"map": {"veltacón": "ve al tacón", "botado": "votado", "Lady's night": "Ladies Night", "eh": ""},
            "patches": [[6.02, "la", "el"]], "delete": [[0, 0.5]], "insert": [[8.9, 9.7, "Alex dice: hola"]]}
    out = apply(words, corr)
    text = " ".join(w["w"] for w in out)
    assert text == "¡ve al tacón! fue votado en Ladies Night. la el Alex dice: hola"
    assert out[0]["s"] == 1.0 and out[2]["e"] == 1.3                    # spread over the original time
    assert all(a["s"] <= b["s"] for a, b in zip(out, out[1:]))


def test_join_numbers():
    from streamcut.corrections import join_numbers
    out = join_numbers(_w(("tengo", 1), ("5", 2), (".000", 2.3), ("pesos", 3), ("1", 4), (",000", 4.2), (".000.", 4.4)))
    assert [w["w"] for w in out] == ["tengo", "5000", "pesos", "1000000."]
    assert abs(out[1]["e"] - 2.6) < 1e-9


def test_fix_is_idempotent_and_keeps_the_original(tmp_path):
    import json
    from streamcut.corrections import ORIGINAL, fix
    json.dump(_w(("Beltacón", 1.0), ("visión", 2.0)), open(tmp_path / "words.json", "w"))
    r1 = fix(str(tmp_path), {"map": {"Beltacón": "ve al tacón"}})
    r2 = fix(str(tmp_path), {"map": {"visión": "misión"}})
    r3 = fix(str(tmp_path))
    words = [w["w"] for w in json.load(open(tmp_path / "words.json"))]
    assert words == ["ve", "al", "tacón", "misión"] and r3["changed"] == r2["changed"] == 4
    assert [w["w"] for w in json.load(open(tmp_path / ORIGINAL))] == ["Beltacón", "visión"]
    assert json.load(open(tmp_path / "corrections.json"))["map"] == {"Beltacón": "ve al tacón", "visión": "misión"}
    assert r1["examples"][0] == {"t": 1.0, "before": "Beltacón", "after": "ve"}


# --- 8. relative paths, rename, relink --------------------------------------------------------------------

def test_rename_and_relink_keep_the_project_working(tmp_path):
    import json
    from streamcut import project as P
    vods = tmp_path / "VODs"
    vods.mkdir()
    (vods / "2026-11-26 21-40-08.mp4").write_bytes(b"")
    clips = tmp_path / "Clips"
    p = P.Project.open(str(clips / "2026-11-26 21-40-08"), str(vods / "2026-11-26 21-40-08.mp4"))
    json.dump([{"w": "hola", "s": 1.0, "e": 1.3}], open(p.words_path, "w"))
    cfg = p.clips()
    P.add_clip(cfg, "Uno", [[1, 2]])
    p.save_clips(cfg)
    raw = json.load(open(p.clips_path))
    assert raw["words"] == "words.json" and raw["src"] == "../../../VODs/2026-11-26 21-40-08.mp4"
    fc = clips / "2026-11-26 21-40-08" / "Final Cut"
    fc.mkdir()
    (fc / "r.fcpxml").write_text(f'<media-rep src="file://{(clips / "2026-11-26 21-40-08").as_posix()}'
                                 f'/Final%20Cut/media/a.m4a"/>'.replace(" ", "%20"))
    q = p.rename("2026-11-26 GTA VI dia 7 (ya fuimos al tacon)")
    assert q.src == str(vods / "2026-11-26 21-40-08.mp4") and q.words()[0]["w"] == "hola"
    assert q.clips()["words"] == q.words_path
    assert "dia%207" in (q.out + "/Final Cut/r.fcpxml" and open(os.path.join(q.out, "Final Cut", "r.fcpxml")).read())
    moved = tmp_path / "otro disco"
    moved.mkdir()
    os.rename(vods / "2026-11-26 21-40-08.mp4", moved / "vod.mp4")
    q.relink(str(moved / "vod.mp4"))
    assert q.src == str(moved / "vod.mp4") and q.clips()["src"] == str(moved / "vod.mp4")
    with pytest.raises(ValueError):
        q.rename("a/b")


def test_old_absolute_projects_still_open(tmp_path):
    import json
    from streamcut import project as P
    (tmp_path / "vod.mp4").write_bytes(b"")
    work = tmp_path / "S" / "_trabajo"
    work.mkdir(parents=True)
    json.dump({"src": str(tmp_path / "vod.mp4")}, open(work / "project.json", "w"))
    json.dump({"src": str(tmp_path / "vod.mp4"), "words": str(work / "words.json"), "clips": []},
              open(work / "clips.json", "w"))
    p = P.Project.open(str(tmp_path / "S"))
    assert json.load(open(work / "project.json"))["src"] == "../../vod.mp4"
    assert json.load(open(work / "clips.json"))["words"] == "words.json" and p.src == str(tmp_path / "vod.mp4")


# --- v0.3.1 / 1. joining the summary chapters ------------------------------------------------------

@needs_ffmpeg
def test_joined_chapters_keep_audio_and_video_together(tmp_path):
    """Chapters encoded on their own each carry AAC priming/padding; joining them must not let it pile up."""
    from streamcut.summary.render import join_files
    from streamcut.verify import verify
    paths, frames = [], [143, 211, 97, 180]
    for k, nf in enumerate(frames):
        p = str(tmp_path / f"chapter_{k}.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=60",
                        "-f", "lavfi", "-i", f"sine=frequency={300 + 50 * k}:sample_rate=48000",
                        "-filter_complex", f"[0:v]trim=end_frame={nf}[v];[1:a]atrim=duration={nf / 60:.6f}[a]",
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", p],
                       check=True)
        paths.append(p)
    out = join_files(paths, frames, str(tmp_path / "list.txt"), str(tmp_path / "joined.mp4"))
    rep = verify(out, check_silence=False)
    assert _frames(out) == sum(frames)
    assert abs(rep.audio - sum(frames) / 60) <= 1 / 60, (rep.audio, sum(frames) / 60)


# --- v0.3.1 / 2. silences hidden inside long words -----------------------------------------------------

def test_voiced_span_finds_the_voice_inside_a_long_word():
    from streamcut.analyze import voiced_span
    no = [-52, -59, -63, -61, -61, -64, -66, -65, -68, -69, -66, -65, -62, -64, -66, -65, -46, -39, -56]   # day 8 "no"
    s, e = voiced_span(no, 0.1)
    assert (round(s, 2), round(e, 2)) == (1.6, 1.8)
    como = [-18, -21, -23, -27, -32, -54, -56, -57, -58, -58, -57, -58, -59, -59, -28]                    # day 8 "como"
    assert voiced_span(como, 0.1) == (0.0, 0.5)
    assert voiced_span([-90, -90], 0.1) is None and voiced_span([], 0.1) is None          # silence


def test_long_words_are_shrunk_so_tighten_cuts_the_pause(tmp_path):
    import wave
    import numpy as np
    from streamcut.analyze import refine_long_words
    from streamcut.timeline import tighten
    sr = 16000
    x = np.zeros(sr * 10, np.int16)
    x[int(2.0 * sr):int(2.4 * sr)] = (8000 * np.sin(np.arange(int(0.4 * sr)) / 3)).astype(np.int16)    # "como"
    x[int(4.5 * sr):int(4.9 * sr)] = (8000 * np.sin(np.arange(int(0.4 * sr)) / 3)).astype(np.int16)    # "no"
    p = tmp_path / "mic.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(x.tobytes())
    words = [{"w": "como", "s": 2.0, "e": 4.0}, {"w": "no", "s": 4.0, "e": 4.95}]
    fixed = refine_long_words(words, str(p))
    assert fixed[0]["e"] < 2.6 and fixed[1] == words[1]                                # short word untouched
    assert len(tighten([[1.5, 5.5]], words)) == 1 and len(tighten([[1.5, 5.5]], fixed)) == 2
    assert refine_long_words(words, None) == words


# --- v0.3.1 / 3. Twitch viewer counter -------------------------------------------------------------------

def test_viewer_counter_geometry_matches_the_approved_clip():
    from streamcut.vertical import viewer_overlay
    o = viewer_overlay((342, 138, 85, 976), 1.75)            # day 9 scene, 1080p 256x104
    assert (o["w"], o["h"]) == (448, 182)                     # x1.75 of 256x104
    bw, bh, bx, by = o["box"]
    assert bx + bw == 1080 - 28 and by == 28                  # top right, 28 px in
    assert (o["x"], o["y"]) == (bx + 8, by + 8)


@needs_ffmpeg
def test_clip_with_viewer_counter_renders_and_warns_without_it(vod, tmp_path, capsys):
    from streamcut.config import Layout
    from streamcut.verify import verify
    from streamcut.vertical import render_clip
    clip = {"id": "v", "title": "v", "segs": [[1.0, 3.0]], "keep": [0], "layout": [[0, 99, "S"]],
            "viewer_count": True, "blur_ranges": [[1.5, 2.0]]}
    out = render_clip(vod, clip, [], "", str(tmp_path / "v.mp4"), Layout(viewer_count=(342, 138, 85, 976)),
                      work=str(tmp_path / "w"))
    assert verify(out, check_silence=False).ok and _frames(out) == 120
    render_clip(vod, clip, [], "", str(tmp_path / "v2.mp4"), Layout(), work=str(tmp_path / "w"))
    assert "no viewer_count box" in capsys.readouterr().err
