"""v0.7 fixes: short pauses where the mix is silent are cut (verify rejects them)."""
import subprocess

import numpy as np
import pytest

from streamcut.analyze import has_short_pause, mix_quiet, quiet_runs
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
