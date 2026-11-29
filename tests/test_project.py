import json

import pytest

from streamcut import project as P

W = [{"w": "Avísenme", "s": 10.0, "e": 10.5}, {"w": "si", "s": 10.5, "e": 10.6}, {"w": "ven", "s": 10.6, "e": 10.8},
     {"w": "un", "s": 10.8, "e": 10.9}, {"w": "taconcito.", "s": 10.9, "e": 11.5},
     {"w": "el", "s": 20.0, "e": 20.2}, {"w": "TACÓN", "s": 20.2, "e": 20.6},
     {"w": "otra", "s": 100.0, "e": 100.3}, {"w": "vez", "s": 100.3, "e": 100.5}, {"w": "tacón!", "s": 100.5, "e": 101.0}]


def test_norm_and_times():
    assert P.norm("¡TACÓN!") == "tacon"
    assert P.to_seconds("1:02:05.5") == 3725.5 and P.to_seconds("62:05") == 3725 and P.to_seconds(12) == 12.0
    assert P.to_seconds("90.5") == 90.5
    with pytest.raises(ValueError):
        P.to_seconds("1:2:3:4")
    assert P.hms(3725.9) == "1:02:05"


def test_search_words_phrase_prefix_and_merge():
    hits = P.search_words(W, "tacon")
    assert [h["time"] for h in hits] == ["0:00:10", "0:01:40"]      # 10.9 (prefix) and 20.2 merged, then 100.5
    assert hits[0]["hits"] == 2 and hits[0]["end"] == 20.6
    assert P.search_words(W, "si ven un")[0]["t"] == 10.5
    assert P.search_words(W, "nada") == [] and P.search_words(W, "¿?") == []


def test_transcript_lines_split_on_pauses():
    lines = P.transcript_lines(W, 0, 30)
    assert [l["text"] for l in lines] == ["Avísenme si ven un taconcito.", "el TACÓN"]
    assert lines[0]["s"] == 10.0 and lines[0]["e"] == 11.5


def test_validate_segs():
    assert P.validate_segs([[1, 2.5], ["3", 4]]) == [[1.0, 2.5], [3.0, 4.0]]
    for bad in ([], [[2, 1]], [[-1, 2]], [[1, 2, 3]]):
        with pytest.raises(ValueError):
            P.validate_segs(bad)
    with pytest.raises(ValueError):
        P.validate_segs([[10, 200]], vod_dur=100)


def test_clip_editing():
    cfg = {"clips": []}
    a = P.add_clip(cfg, "Primero", [[1, 2]])
    k = P.add_clip(cfg, "Lo mejor", [[1, 2], [5, 6]], kind="compilado")
    b = P.add_clip(cfg, "Segundo", [[3, 4]], keep=[0], blur_ranges=None)
    assert (a["id"], k["id"], b["id"]) == ("01", "K01", "02") and "blur_ranges" not in b
    P.update_clip(cfg, "02", title="Nuevo", blur_ranges=[[3, 3.5]], keep=None)
    assert P.find_clip(cfg, "02") == {"id": "02", "title": "Nuevo", "segs": [[3.0, 4.0]], "blur_ranges": [[3, 3.5]]}
    with pytest.raises(ValueError):
        P.update_clip(cfg, "02", color="red")
    with pytest.raises(ValueError):
        P.add_clip(cfg, "x", [[1, 2]], hook="nope")
    P.remove_clip(cfg, "01")
    assert P.add_clip(cfg, "Reusa", [[1, 2]])["id"] == "01"
    with pytest.raises(KeyError):
        P.find_clip(cfg, "99")


def test_project_files(tmp_path):
    src = tmp_path / "vod.mp4"
    src.write_bytes(b"")
    p = P.Project.open(str(tmp_path / "out"), str(src))
    assert json.load(open(p.meta_path))["src"] == "../../vod.mp4" and p.src == str(src)   # stored relative
    cfg = p.clips()
    assert cfg["clips"] == [] and cfg["words"].endswith("_trabajo/words.json")
    P.add_clip(cfg, "Uno: dos", [[1, 2]])
    p.save_clips(cfg)
    q = P.Project.open(str(tmp_path / "out"))                 # reopen without src
    assert q.clip_summary()[0]["file"] == "01 - Uno - dos.mp4"
    with pytest.raises(FileNotFoundError):
        q.words()
    with pytest.raises(ValueError):
        P.Project.open(str(tmp_path / "empty"))


def test_jobs_report_success_and_failure():
    import time
    jobs = P.Jobs()
    ok = jobs.start("x", lambda: 42)
    bad = jobs.start("y", lambda: (_ for _ in ()).throw(SystemExit("verification FAILED")))
    for _ in range(100):
        if all(jobs.status(j)["state"] != "running" for j in (ok, bad)):
            break
        time.sleep(0.01)
    assert jobs.status(ok)["result"] == 42 and jobs.status(ok)["state"] == "done"
    assert jobs.status(bad)["state"] == "failed" and "verification FAILED" in jobs.status(bad)["error"]
