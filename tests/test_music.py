import math

from streamcut.audio import db_to_gain, duck_expr, piece_audio
from streamcut.summary.render import music_silences as summary_silences
from streamcut.verify import outside
from streamcut.vertical import music_silences


def _eval(expr, t):
    """Evaluate the ffmpeg volume expression in Python for a given t."""
    py = expr.replace("\\,", ",").replace("clip(", "_clip(")
    return eval(py, {"_clip": lambda x, lo, hi: max(lo, min(hi, x)), "min": min, "max": max, "t": t})


def test_duck_expression_ramps_and_windows():
    g = db_to_gain(-30)
    e = duck_expr([[1.0, 3.0], [5.0, 6.0]], g, ramp=0.2)
    assert _eval(e, 0.5) == 1.0 and _eval(e, 4.0) == 1.0 and _eval(e, 7.0) == 1.0
    assert math.isclose(_eval(e, 2.0), g, rel_tol=1e-3) and math.isclose(_eval(e, 5.5), g, rel_tol=1e-3)
    assert 0.4 < _eval(e, 1.1) < 0.6                     # halfway through the ramp
    assert "\\," in e and ",," not in e


def test_piece_audio_plain_mix_or_mic_plus_game():
    plain = piece_audio([], 4.0, 0, 1, 3, first=True, last=False)
    assert plain[:2] == ["-map", "0:a:0"] and "afade=t=in" in plain[3] and "afade=t=out" not in plain[3]
    duck = piece_audio([[1, 2]], 4.0, 0, 1, 3, -30)
    graph = duck[1]
    assert duck[0] == "-filter_complex" and duck[-2:] == ["-map", "[aout]"]
    assert graph.startswith("[0:a:1]") and "[0:a:3]" in graph and "amix=inputs=2:normalize=0" in graph
    assert "0:a:0" not in graph                          # the mix (with the music) is not used


def test_verify_allows_intended_silences_only():
    sil = [[2.0, 3.0], [10.0, 11.0]]
    assert outside(sil, [[1.9, 3.5]]) == [[10.0, 11.0]]
    assert outside(sil, []) == sil
    assert outside([[2.0, 4.0]], [[2.5, 3.5]]) == [[2.0, 4.0]]       # only partly inside: still a problem


def test_clip_music_silences_in_output_time():
    clip = {"segs": [[100, 110], [50, 54]], "keep": [0, 1], "music_ranges": [[108, 120], [52, 60]]}
    assert music_silences(clip, []) == [[8, 10], [12, 14]]
    assert music_silences({"segs": [[1, 2]]}, []) == []


def test_summary_music_silences_per_chapter_and_joined():
    plan = {"music": [[101, 102]], "chapters": [
        {"id": "01", "dur": 5.0, "items": [{"kind": "vod", "segs": [[10, 15]], "out_start": 0.0}]},
        {"id": "02", "dur": 4.0, "items": [{"kind": "insert", "segs": [[0, 2]], "out_start": 0.0},
                                            {"kind": "vod", "segs": [[100, 102]], "out_start": 2.0}]}]}
    assert summary_silences(plan, "02") == [[3.0, 4.0]]
    assert summary_silences(plan) == [[8.0, 9.0]]
    assert summary_silences({"chapters": plan["chapters"]}) == []


def test_write_description(tmp_path):
    from streamcut.vertical import write_description
    video = str(tmp_path / "05 - Qué tal está GTA VI.mp4")
    assert write_description({"title": "x"}, video) is None
    path = write_description({"description": "  ¿Ustedes qué harían? #gta6 \n"}, video)
    assert path.endswith("05 - Qué tal está GTA VI.txt")
    assert open(path).read() == "¿Ustedes qué harían? #gta6\n"
