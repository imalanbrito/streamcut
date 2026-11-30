import os
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

from streamcut.summary import timeline_model as tm
from streamcut.summary.fcpxml import to_fcpxml
from streamcut.summary.xmeml import srt_time, to_srt, to_xmeml

FPS = 60
WORDS = [{"w": "hola", "s": 10.0, "e": 10.4}, {"w": "gente", "s": 10.5, "e": 10.9},
         {"w": "otra", "s": 100.2, "e": 100.6}, {"w": "escena.", "s": 100.7, "e": 101.2}]
PLAN = {"inserts": {}, "chapters": [
    {"id": "01", "title": "Intro", "items": [
        {"kind": "vod", "segs": [[9.0, 11.0]], "trans": None, "lead": False},
        {"kind": "vod", "segs": [[100.0, 102.0]], "trans": "slideleft", "lead": True}]},
    {"id": "02", "items": [{"kind": "vod", "segs": [[200.0, 201.5]], "trans": None, "lead": False}]}]}
SPEC = {"effects": [{"kind": "sfx", "t": 10.2, "name": "coin", "vol": 0.5},
                    {"kind": "sfx", "t": 10.3, "name": "coin", "vol": 1.0},
                    {"kind": "sticker", "t0": 100.5, "t1": 101.5, "text": "¡WOW & <ya>!"},
                    {"kind": "cam", "t0": 200.2, "t1": 201.0}]}


def resolver(name):
    if name not in ("coin", "whoosh"):
        raise FileNotFoundError(name)
    return f"/media/sfx_{name}.wav", 1.0


@pytest.fixture
def tl():
    return tm.build(PLAN, SPEC, WORDS, resolver, FPS, lang="es")


def test_model_main_track_and_effects(tl):
    assert [(p.src_in, p.dur, p.offset) for p in tl.pieces] == [(540, 120, 0), (6000, 120, 120), (12000, 90, 240)]
    assert tl.total == 330 and tl.transitions == [120]
    coins = [s for s in tl.sfx if s.name == "coin"]
    assert [(s.offset, s.lane, s.db) for s in coins] == [(72, 1, -6.0), (78, 2, 0.0)]   # overlap -> 2nd lane
    whoosh = [s for s in tl.sfx if s.name == "whoosh"]
    assert len(whoosh) == 1 and whoosh[0].offset == 120 - 9 and whoosh[0].lane == 3   # both coins still playing
    assert [(t.offset, t.dur, t.style) for t in tl.titles] == [(150, 60, "sticker")]
    assert {m.kind for m in tl.markers} == {"chapter", "todo", "note"}
    assert [m.text for m in tl.markers if m.kind == "chapter"] == ["Intro", "Capítulo 2"]
    assert [c.text for c in tl.captions] == ["hola gente", "otra escena."]


def test_model_without_whoosh_sound():
    t = tm.build(PLAN, {"effects": []}, WORDS, lambda n: (_ for _ in ()).throw(FileNotFoundError(n)), FPS)
    assert t.sfx == [] and any(m.kind == "note" for m in t.markers)


def test_xmeml_structure(tl):
    root = ET.fromstring(to_xmeml(tl, "/v/vod.mp4", "/v/mix.m4a", 600000, (1920, 1080), {}, "Prueba"))
    seq = root.find("sequence")
    assert root.get("version") == "5" and seq.findtext("duration") == "330"
    vt = seq.findall("media/video/track")
    at = seq.findall("media/audio/track")
    assert len(vt) == 2 and len(at) == 4                       # V1 + titles; mix + 3 sfx lanes
    v1 = list(vt[0])
    assert [e.tag for e in v1] == ["clipitem", "transitionitem", "clipitem", "clipitem"]
    assert v1[0].findtext("end") == "-1" and v1[2].findtext("start") == "-1"   # edges owned by the transition
    assert (v1[1].findtext("start"), v1[1].findtext("end")) == ("108", "132")
    assert v1[0].find("file/pathurl").text == "file://localhost/v/vod.mp4"
    assert v1[2].find("file").attrib == {"id": "file-vod"} and len(v1[2].find("file")) == 0   # reference only
    assert [c.findtext("in") for c in at[0]] == ["540", "6000", "12000"]
    gen = vt[1].find("generatoritem")
    assert gen.find("effect/parameter/value").text == "¡WOW & <ya>!"
    assert float(at[1].find("clipitem/filter/effect/parameter/value").text) == pytest.approx(0.5, abs=0.01)
    assert {m.findtext("name") for m in seq.findall("marker")} >= {"Intro", "Capítulo 2", "CÁMARA EN GRANDE (reacción)"}


def test_srt(tl):
    assert srt_time(3725 * 60 + 30, 60) == "01:02:05,500"
    srt = to_srt(tl)
    assert srt.startswith("1\n00:00:01,") and "otra escena." in srt


def test_fcpxml_from_model_is_dtd_valid(tl, tmp_path):
    xml = to_fcpxml(tl, "/v/vod.mp4", "/v/mix.m4a", 10000.0, (1920, 1080), {}, "/a", "Prueba", "streamcut")
    root = ET.fromstring(xml.split("<!DOCTYPE fcpxml>")[1])
    spine = root.find("library/event/project/sequence/spine")
    assert [e.tag for e in spine] == ["video", "transition", "video", "video"]
    assert spine[0].find("asset-clip").get("lane") == "-2"
    if not shutil.which("xmllint"):
        pytest.skip("xmllint not installed")
    path = tmp_path / "p.fcpxml"
    path.write_text(xml)
    dtd = os.path.join(os.path.dirname(__file__), "..", "legacy", "fcpxml_subset_1_10.dtd")
    r = subprocess.run(["xmllint", "--noout", "--dtdvalid", dtd, str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_captions_split_at_scene_changes_only():
    plan = {"inserts": {}, "chapters": [{"id": "01", "items": [
        {"kind": "vod", "segs": [[9.0, 10.45]], "trans": None, "lead": False},
        {"kind": "vod", "segs": [[10.45, 11.0]], "trans": None, "lead": False},      # same scene, next take
        {"kind": "vod", "segs": [[100.0, 102.0]], "trans": "slideleft", "lead": True}]}]}
    t = tm.build(plan, {"effects": []}, WORDS, resolver, FPS)
    assert [c.text for c in t.captions] == ["hola gente", "otra escena."]
    assert [p.scene for p in t.pieces] == [1, 1, 2]


def test_plan_subtitles_do_not_mix_takes_in_a_transition():
    from streamcut.summary.plan import build
    words = [{"w": "uno", "s": 10.0, "e": 10.3}, {"w": "dos", "s": 10.5, "e": 10.8},
             {"w": "tres", "s": 100.0, "e": 100.2}, {"w": "cuatro", "s": 100.3, "e": 100.6}]
    spec = {"chapters": [{"title": "A", "ranges": [[9.0, 10.9, "keep"], [100.0, 101.0, "keep"]]}]}
    ass = build(spec, words)["chapters"][0]["ass"]
    lines = [l for l in ass.splitlines() if l.startswith("Dialogue") and ",Sub," in l]
    texts = {__import__("re").sub(r"\{[^}]*\}", "", l.split(",", 9)[9]) for l in lines}
    assert not any(("dos" in t or "uno" in t) and ("tres" in t or "cuatro" in t) for t in texts)
