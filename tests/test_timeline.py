from streamcut.timeline import tighten, map_time, chunk
from streamcut.summary.plan import build


W = [{"w": "hola", "s": 10.0, "e": 10.4}, {"w": "gente", "s": 10.5, "e": 10.9},
     {"w": "bonita.", "s": 13.0, "e": 13.5}, {"w": "faaa", "s": 13.6, "e": 14.2}]


def test_tighten_cuts_pauses():
    segs = tighten([[9, 16]], W, max_gap=0.9)
    assert len(segs) == 2                 # pause between 10.9 and 13.0 is removed
    assert segs[0][0] >= 9 and segs[1][1] <= 16


def test_tighten_keep():
    assert tighten([[9, 16]], W, keep=[0]) == [[9, 16]]


def test_map_time():
    segs = [[10, 11], [13, 14]]
    assert map_time(10.5, segs) == 0.5
    assert map_time(13.5, segs) == 1.5
    assert map_time(12, segs) is None


def test_chunk_breaks_on_punctuation():
    lines = chunk(W, max_words=6, max_chars=80, max_gap=5)
    assert [w["w"] for w in lines[0]] == ["hola", "gente", "bonita."]
    assert [w["w"] for w in lines[1]] == ["faaa"]


def test_plan_transition_and_effects():
    spec = {"chapters": [{"title": "A", "ranges": [[9, 11, "keep"], [100, 102, "keep"]]}],
            "effects": [{"kind": "sfx", "t": 10.2, "name": "coin"}, {"kind": "cam", "t0": 100.1, "t1": 101.5}]}
    plan = build(spec, W)
    ch = plan["chapters"][0]
    assert ch["items"][1]["trans"]                      # scenes 89 s apart -> transition
    assert abs(ch["dur"] - (2 + 2 - plan["T"])) < 1e-6  # transition overlaps T seconds
    assert ch["fx"]["sfx"][0][1] == "coin"
    assert ch["fx"]["cam"][0][0] >= ch["items"][1]["out_start"] + plan["T"]   # no camera pop during the xfade


def test_tighten_merges_touching_segments():
    segs = tighten([[9, 10.5], [10.55, 16]], W, keep=[0, 1])
    assert segs == [[9, 16]]


def test_tighten_non_chronological_segments_not_merged():
    # A clip that jumps back in the VOD: the second segment starts before the first one ends.
    # The old check (a - prev_end < 0.15) swallowed it and a 60 s clip came out 4.5 s long.
    segs = tighten([[100, 160], [9, 16]], W, keep=[0])
    assert segs[0] == [100, 160]
    assert len(segs) == 3                     # [100,160] + two speech pieces of [9,16]
    assert all(a < 20 and b <= 16 for a, b in segs[1:])
    total = sum(b - a for a, b in segs)
    assert total > 60


def test_tighten_keeps_order_of_segments():
    segs = tighten([[50, 55], [20, 25], [9, 16]], W, keep=[0, 1])
    assert segs[0] == [50, 55] and segs[1] == [20, 25]
    assert all(s[0] >= 9 for s in segs[2:])
