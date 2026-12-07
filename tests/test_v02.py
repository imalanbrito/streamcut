import os

from streamcut.censor import blur_filter, force_split, intersect, output_ranges, pad_box, piece_windows
from streamcut.media import filter_script_args
from streamcut.summary.plan import build
from streamcut.verify import Report, durations_match, parse_fps, parse_silences
from streamcut.vertical import chronology_problems, output_names, safe_title


# --- censorship -------------------------------------------------------------------------------

def test_intersect_clips_and_merges():
    assert intersect(10, 20, [[5, 12], [11, 13], [18, 30]]) == [[10, 13], [18, 20]]
    assert intersect(10, 20, [[0, 10], [20, 25]]) == []          # touching is not overlapping
    assert intersect(10, 20, []) == []


def test_piece_windows_are_local():
    assert piece_windows(100, 110, [[103, 105]]) == [[3, 5]]
    assert piece_windows(100, 110, [[90, 200]]) == [[0, 10]]
    assert piece_windows(100, 110, [[50, 60]]) == []


def test_output_ranges_follow_the_cut_order():
    # non-chronological clip: second segment comes from earlier in the VOD
    segs = [[100, 110], [50, 54]]
    assert output_ranges(segs, [[52, 53]]) == [[12, 13]]
    assert output_ranges(segs, [[108, 120], [40, 51]]) == [[8, 10], [10, 11]]


def test_force_split_only_touches_g_in_blurred_spans():
    blocks = [[0, 2, "G"], [2, 4, "S"], [4, 6, "G"], [6, 8, "Z"], [8, 10, "G"]]
    out = force_split(blocks, [[5, 7]])
    assert [b[2] for b in out] == ["G", "S", "S", "Z", "G"]
    assert force_split(blocks, []) == blocks


def test_pad_box_clamps_and_keeps_even():
    assert pad_box((358, 276, 60, 662), 12, 2560, 1440) == (382, 300, 48, 650)
    w, h, x, y = pad_box((352, 272, 2, 1166), 12, 2560, 1440)
    assert x == 0 and y + h <= 1440 and w % 2 == 0 and h % 2 == 0


def test_blur_filter_full_and_partial():
    assert blur_filter([], 5, (10, 10, 0, 0), "40:4") == ""
    full = blur_filter([[0, 5]], 5, (382, 300, 48, 650), "40:4")
    assert "boxblur=40:4" in full and "crop=382:300:48:650" in full and "enable" not in full
    part = blur_filter([[1, 2], [3.5, 4]], 5, (382, 300, 48, 650), "40:4")
    assert "enable='between(t,1.000,2.000)+between(t,3.500,4.000)'" in part
    assert part.startswith("setpts=PTS-STARTPTS,split=3")
    two = blur_filter([[1, 2]], 5, [(382, 300, 48, 650), (120, 60, 30, 980)], "40:4")
    assert two.startswith("setpts=PTS-STARTPTS,split=4[bo][bm][bk0][bk1]")
    assert "crop=120:60:30:980" in two and "overlay=30:980[bb]" in two


def test_summary_plan_carries_blur():
    W = [{"w": "hola", "s": 10.0, "e": 10.4}]
    spec = {"chapters": [{"title": "A", "ranges": [[9, 11, "keep"]]}], "BLUR": [[9.5, 10.5]]}
    assert build(spec, W)["blur"] == [[9.5, 10.5]]
    assert build({"chapters": spec["chapters"]}, W)["blur"] == []


# --- output names -------------------------------------------------------------------------------

def test_safe_title():
    assert safe_title("GTA VI: el tacón") == "GTA VI - el tacón"
    assert safe_title('¿Qué? / "no" <sé> | *ya*\\') == "Qué no sé ya"
    assert safe_title("¿Y los mil espectadores, bro?") == "Y los mil espectadores, bro"
    assert safe_title("¡Encesté!") == "¡Encesté!"
    assert safe_title("Caballero, podría ir al tacón por favor") == "Caballero, podría ir al tacón por favor"
    assert safe_title("Fin:") == "Fin"
    assert safe_title("???") == "Clip"


def test_output_names_number_clips_and_compilations_separately():
    clips = [{"id": "a", "title": "Llegamos a 1000 seguidores"},
             {"id": "k", "kind": "compilado", "title": "Lo mejor del día 6"},
             {"id": "b", "name": "Viejo campo name"},
             {"id": "c", "title": "Parte 2: el tacón", "n": 7}]
    assert output_names(clips) == [
        "01 - Llegamos a 1000 seguidores.mp4",
        os.path.join("Compilados", "Compilado 1 - Lo mejor del día 6.mp4"),
        "02 - Viejo campo name.mp4",
        "07 - Parte 2 - el tacón.mp4",
    ]


def test_chronology_problems():
    assert chronology_problems([[1, 2], [3, 4], [4, 5]]) == []
    probs = chronology_problems([[10, 20], [5, 6], [6, 8], [7, 9]])
    assert len(probs) == 2
    assert "back in time" in probs[0] and "overlaps" in probs[1]


# --- verify ---------------------------------------------------------------------------------------

SILENCE_LOG = """[info] [silencedetect @ 0x1] silence_start: 12.5
[info] [silencedetect @ 0x1] silence_end: 13.4 | silence_duration: 0.9
[info] [silencedetect @ 0x1] silence_start: -0.01
[info] [silencedetect @ 0x1] silence_end: 0.8 | silence_duration: 0.81
[info] [silencedetect @ 0x1] silence_start: 40.1
"""


def test_parse_silences():
    assert parse_silences(SILENCE_LOG, 41.0) == [[12.5, 13.4], [0.0, 0.8], [40.1, 41.0]]
    assert parse_silences(SILENCE_LOG, 40.3) == [[12.5, 13.4], [0.0, 0.8]]   # tail shorter than d
    assert parse_silences("") == []


def test_durations_match_one_frame():
    assert durations_match(45.000, 45.016, 60)
    assert not durations_match(45.0, 45.05, 60)
    assert durations_match(45.0, 45.04, 25)


def test_parse_fps():
    assert parse_fps("60/1") == 60 and parse_fps("30000/1001") > 29.9
    assert parse_fps("0/0") == 60 and parse_fps("") == 60


def test_report_problems():
    r = Report("x.mp4", video=45.0, audio=45.0)
    assert r.ok and r.summary().startswith("OK")
    r = Report("x.mp4", video=45.0, audio=44.0, silences=[[3, 4]], decode_errors="[error] bad\n")
    assert len(r.problems) == 3 and r.summary().startswith("FAIL")
    assert not Report("x.mp4", video=10).ok          # no audio stream


def test_filter_script_args():
    assert filter_script_args("g.txt", major=4) == ["-filter_complex_script", "g.txt"]
    assert filter_script_args("g.txt", major=9) == ["-/filter_complex", "g.txt"]


# --- mic levels -----------------------------------------------------------------------------------

def test_wav_levels_do_not_drift_across_cuts(tmp_path):
    import wave
    import numpy as np
    from streamcut.media import wav_levels
    sr = 1000
    x = np.zeros(20 * sr, np.int16)
    x[10 * sr:11 * sr] = 16000                       # loud second at 10-11 s of the source
    p = tmp_path / "mic.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(x.tobytes())
    segs = [[0, 0.1]] * 10 + [[10, 11]]              # ten 0.1 s cuts, then the loud second at out 1.0-2.0
    lv = wav_levels(str(p), segs, 0.25)
    assert len(lv) == 8                              # ceil(2.0 / 0.25)
    loud = [i for i, v in enumerate(lv) if v > -20]
    assert loud == [4, 5, 6, 7]                      # output 1.0-2.0 s, no drift


# --- transcription blocks ---------------------------------------------------------------------------

def test_transcription_chunks_cover_the_audio_with_overlap():
    from streamcut.transcribe import chunks
    c = chunks(2000, 900, 2)
    assert c == [(0.0, 902.0, 0.0, 900.0), (898.0, 1802.0, 900.0, 1800.0), (1798.0, 2000, 1800.0, 2000)]
    assert chunks(0) == []


def test_keep_word_assigns_each_word_to_one_block():
    from streamcut.transcribe import chunks, keep_word
    for t in (0, 899.99, 900, 1799.5, 1800, 1999):
        owners = [c for c in chunks(2000, 900, 2) if keep_word(t, c[2], c[3])]
        assert len(owners) == 1 and owners[0][0] <= t < owners[0][1]


def test_drop_overlap_between_blocks():
    from streamcut.transcribe import drop_overlap
    kept = [{"w": "hola", "s": 899.5, "e": 899.95}]
    new = [{"w": "hola", "s": 899.52, "e": 899.96}, {"w": "gente", "s": 900.1, "e": 900.4}]
    assert [w["w"] for w in drop_overlap(kept, new)] == ["gente"]
    assert drop_overlap([], new) == new


def test_transcription_resume_point(tmp_path):
    import json
    from streamcut.transcribe import _stamp_seconds, chunks, read_state, resume_from
    assert read_state(str(tmp_path)) is None and resume_from(None, 9917, 900) == 0.0
    (tmp_path / "progress.txt").write_text("8100/9917 s of audio, 527 s elapsed, 14686 words\n")  # old runs
    st = read_state(str(tmp_path))
    assert st == {"done": 8100.0, "total": 9917.0, "chunk": None}
    assert resume_from(st, 9917.2, 900) == 8100.0
    json.dump({"done": 9917.246, "total": 9917.246, "chunk": 900}, open(tmp_path / "transcribe_state.json", "w"))
    assert resume_from(read_state(str(tmp_path)), 9917.246, 900) is None          # complete
    assert resume_from({"done": 1800, "total": 9917, "chunk": 600}, 9917, 900) == 0.0   # other block size
    assert resume_from({"done": 1800, "total": 5000, "chunk": 900}, 9917, 900) == 0.0   # other audio
    assert resume_from({"done": 1234, "total": 9917, "chunk": 900}, 9917, 900) == 0.0   # not a boundary
    assert chunks(2000, 900, 2, start=900)[0] == (898.0, 1802.0, 900.0, 1800.0)
    assert _stamp_seconds("[1:02:05] hola") == 3725 and _stamp_seconds("hola") is None
