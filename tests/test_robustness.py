"""State files, paths and renders under real conditions: tools called at the same time, folders named by people,
files edited by hand, interrupted runs."""
import os
import shutil
import subprocess
import sys
import threading
import types
import wave

import pytest

from streamcut import corrections, creator, files, media, project as P
from streamcut.config import Layout
from streamcut.verify import Report, record

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def together(n, fn):
    """Run fn(0..n-1) in n threads that start at once; returns the exceptions."""
    errors, gate = [], threading.Barrier(n)

    def go(i):
        gate.wait()
        try:
            fn(i)
        except Exception as e:
            errors.append(e)
    ts = [threading.Thread(target=go, args=(i,)) for i in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return errors


@pytest.fixture
def stream(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "duration", lambda p, *a: 100.0)
    (tmp_path / "vod.mp4").write_bytes(b"x")
    return P.Project.open(str(tmp_path / "stream"), str(tmp_path / "vod.mp4"))


# ---------------------------------------------------------------- state files

def test_clips_added_at_the_same_time_are_all_kept(stream):
    def add(i):
        with stream.edit_clips() as cfg:
            P.add_clip(cfg, f"clip {i}", [[i, i + 1]])
    assert not together(12, add)
    clips = stream.clips()["clips"]
    assert sorted(c["id"] for c in clips) == [f"{i:02d}" for i in range(1, 13)]


def test_a_failed_edit_changes_nothing(stream):
    with pytest.raises(ValueError), stream.edit_clips() as cfg:
        P.add_clip(cfg, "good", [[1, 2]])
        P.add_clip(cfg, "bad", [[2, 1]])
    assert stream.clips()["clips"] == []


def test_verifications_and_jobs_recorded_at_the_same_time(tmp_path):
    work = str(tmp_path)
    assert not together(12, lambda i: record(work, Report(f"{work}/{i}.mp4", 1, 1)))
    assert not together(12, lambda i: P.write_job(work, {"id": str(i)}))
    assert len(files.read_json(f"{work}/verify.json")) == 12
    assert len(files.read_json(f"{work}/jobs.json")) == 12


def test_the_same_job_does_not_run_twice(tmp_path):
    jobs, gate = P.Jobs(), threading.Event()
    jobs.start("render_01", gate.wait, label="a")
    with pytest.raises(ValueError, match="already running"):
        jobs.start("render_01", gate.wait, label="a")
    jobs.start("render_02", gate.wait, label="b")
    gate.set()


def test_replacing_keeps_the_old_file_on_failure_and_follows_links(tmp_path):
    real, link = tmp_path / "real.json", tmp_path / "link.json"
    real.write_text("old")
    link.symlink_to(real)
    with pytest.raises(RuntimeError), files.replacing(str(link)) as tmp:
        with open(tmp, "w") as f:
            f.write("half")
        raise RuntimeError
    assert real.read_text() == "old" and len(list(tmp_path.iterdir())) == 2
    files.write_text(str(link), "new")
    assert link.is_symlink() and real.read_text() == "new"


@pytest.mark.parametrize("save", [
    lambda d: creator.save({"language": "en"}, str(d / "creator.json")),
    lambda d: corrections.fix(str(d), {"map": {"a": "b"}})], ids=["creator", "corrections"])
def test_a_broken_hand_edited_file_is_never_overwritten(tmp_path, save):
    (tmp_path / "words.json").write_text("[]")
    broken = '{"clips_root": "/x",}'
    for name in ("creator.json", "corrections.json"):
        (tmp_path / name).write_text(broken)
    with pytest.raises(ValueError, match="not valid JSON"):
        save(tmp_path)
    assert (tmp_path / "creator.json").read_text() == (tmp_path / "corrections.json").read_text() == broken


def test_times_as_text_in_every_clip_field():
    got = P.parse_times({"segs": [["0:01", "1:02:05.5"]], "sub_from": "1:00", "chat_cards": [["hi", "0:01", 2]],
                         "sfx": [{"t": "0:02", "name": "pop"}], "blur_ranges": None, "title": "x"})
    assert got == {"segs": [[1.0, 3725.5]], "sub_from": 60.0, "chat_cards": [["hi", 1.0, 2.0]],
                   "sfx": [{"t": 2.0, "name": "pop", "vol": 0.4}], "blur_ranges": None, "title": "x"}


def test_mcp_transcribes_in_the_creators_language():
    pytest.importorskip("mcp")
    import inspect
    from streamcut import mcp_server
    assert inspect.signature(mcp_server.transcribe).parameters["language"].default is None


def test_streamcut_home_moves_everything(tmp_path):
    code = ("from streamcut import config, creator, faces, storage; "
            "print(config.PROFILES_DIR, creator.PATH, faces.MODELS_DIR, storage.protected({})[0])")
    out = subprocess.run([sys.executable, "-c", code], env={**os.environ, "STREAMCUT_HOME": str(tmp_path)},
                         capture_output=True, text=True, check=True).stdout.split()
    assert len(out) == 4 and all(p.startswith(str(tmp_path)) for p in out)


# ---------------------------------------------------------------- transcription

def test_transcription_interrupted_twice_after_corrections_keeps_every_block(tmp_path, monkeypatch):
    work = str(tmp_path)
    with wave.open(f"{work}/mic.wav", "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(b"\0\0" * 16000 * 40)
    allowed = [1]                                            # blocks before the next "crash"

    class Model:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, x, **k):
            if not allowed[0]:
                raise KeyboardInterrupt
            allowed[0] -= 1
            words = [types.SimpleNamespace(word="helo", start=t, end=t + 0.5) for t in (3.0, 6.0)]
            return [types.SimpleNamespace(words=words)], None
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    from streamcut.transcribe import transcribe

    def run(blocks):
        allowed[0] = blocks
        return transcribe("vod", work, chunk=10.0)
    with pytest.raises(KeyboardInterrupt):
        run(1)
    corrections.fix(work, {"map": {"helo": "hello"}})
    with pytest.raises(KeyboardInterrupt):
        run(1)
    words = files.read_json(run(2))
    assert [w["w"] for w in words] == ["hello"] * 8
    assert [int(w["s"] // 10) for w in words] == [0, 0, 1, 1, 2, 2, 3, 3]


# ---------------------------------------------------------------- ffmpeg

@needs_ffmpeg
def test_ffmpeg_error_says_what_ffmpeg_said(tmp_path):
    with pytest.raises(media.FFmpegError, match="No such file"):
        media.ffmpeg("-i", str(tmp_path / "nope.mp4"), str(tmp_path / "o.mp4"))


@needs_ffmpeg
def test_render_in_a_folder_named_by_a_person(tmp_path):
    """Quotes, commas, brackets, colons: they mean something in concat lists and filtergraphs."""
    from streamcut.vertical import render_clip
    vod = str(tmp_path / "vod.mkv")
    media.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=60:d=2", "-f", "lavfi", "-i", "sine=440:d=2",
                 "-c:v", "libx264", "-preset", "ultrafast", vod)
    folder = tmp_path / "it's over, [part 1]; a: b"
    out = folder / "01 - x.mp4"
    clip = {"id": "01", "title": "x", "segs": [[0, 1]], "keep": [0], "style": "classic", "layout": [[0, 1, "S"]]}
    render_clip(vod, clip, [{"w": "hi", "s": 0.2, "e": 0.6}], "", str(out), Layout(), work=str(folder / "_trabajo"))
    good = out.read_bytes()
    assert good
    # a render that fails leaves the video that was there
    with pytest.raises(media.FFmpegError):
        render_clip(vod, clip, [], "", str(out), Layout(game_full=(9999, 9999, 0, 0)), work=str(folder / "_trabajo"))
    assert out.read_bytes() == good
    assert sorted(os.listdir(folder)) == ["01 - x.mp4", "_trabajo"] and not os.listdir(folder / "_trabajo")


# ---------------------------------------------------------------- editable projects

def test_exports_with_quotes_and_spaces_are_valid_xml(tmp_path):
    from xml.dom import minidom
    from streamcut.summary import fcpxml, timeline_model, xmeml
    plan = {"chapters": [{"id": "01", "title": 'The "boss" & me',
                          "items": [{"kind": "vod", "trans": None, "segs": [[1, 3]]}]}]}
    spec = {"effects": [{"kind": "sfx", "t": 1.5, "name": "vine boom"}]}
    tl = timeline_model.build(plan, spec, [{"w": "hi", "s": 1.2, "e": 1.8}], lambda n: ("/x/v.mp3", 1.0), lang="en")
    xml = fcpxml.to_fcpxml(tl, "/v.mp4", "/m.m4a", 8, (640, 360), {}, "", "p", "e", "pt")
    doc = minidom.parseString(xml)
    assert doc.getElementsByTagName("chapter-marker")[0].getAttribute("value") == 'The "boss" & me'
    assert "ITT.pt" in xml
    minidom.parseString(xmeml.to_xmeml(tl, "/v.mp4", "/m.m4a", 480, (640, 360), {}))
    if shutil.which("xmllint"):
        f = tmp_path / "t.fcpxml"
        f.write_text(xml)
        dtd = os.path.join(os.path.dirname(__file__), "..", "legacy", "fcpxml_subset_1_10.dtd")
        r = subprocess.run(["xmllint", "--noout", "--dtdvalid", dtd, str(f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


# ---------------------------------------------------------------- web page

def test_the_web_page_only_answers_to_this_machine():
    from streamcut.webui.server import local_host
    assert all(local_host(h) for h in ("127.0.0.1:8765", "localhost:8765", "LOCALHOST", "[::1]:8765"))
    assert not any(local_host(h) for h in ("evil.example:8765", "127.0.0.1.evil.example", "", None))


def test_fix_does_not_report_changes_for_words_starting_together():
    from streamcut.corrections import _diff
    before = [{"w": "si", "s": 1.0, "e": 1.0}, {"w": "anda", "s": 1.0, "e": 1.4}, {"w": "ui", "s": 2.0, "e": 2.2}]
    after = [*before[:2], {"w": "uy", "s": 2.0, "e": 2.2}]
    assert _diff(before, after) == [{"t": 2.0, "before": "ui", "after": "uy"}]
