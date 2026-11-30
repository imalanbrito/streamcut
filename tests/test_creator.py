"""The creator profile, onboarding, and a second creator end to end (not the author: English, another
OBS scene, other folders) — so streamcut is proven to work for someone else."""
import json
import os
import shutil
import subprocess

import pytest

from streamcut import creator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_defaults_without_a_profile():
    p = creator.load()
    assert p["_exists"] is False and p["language"] is None and p["ui_language"] == "en"
    assert creator.missing(p) == list(creator.REQUIRED)
    assert creator.labels()["chapter"] == "Chapter {n}"


def test_save_merge_and_missing(tmp_path):
    p = creator.save({"language": "en", "clips_root": str(tmp_path)})
    assert p["_exists"] and creator.missing(p) == ["obs_profile"]          # folder_pattern has a default
    p = creator.save({"obs_profile": "my-scene", "ui_language": "es"})
    assert p["language"] == "en" and creator.missing(p) == [] and creator.labels()["chapter"] == "Capítulo {n}"
    with pytest.raises(ValueError):
        creator.save({"favourite_colour": "red"})


def test_folder_names_follow_the_pattern(tmp_path):
    prof = {"folder_pattern": "{date} {game} dia {n} ({theme})", "clips_root": str(tmp_path)}
    assert creator.project_folder(prof, "2026-11-30", "el castillo", "Zelda", 3) == "2026-11-30 Zelda dia 3 (el castillo)"
    assert creator.project_folder(prof, "2026-11-30", game="Zelda", n=3) == "2026-11-30 Zelda dia 3"   # no theme yet
    assert creator.project_folder({}, "2026-11-30", "first try") == "2026-11-30 first try"
    assert creator.resolve_out_dir(prof, "2026-11-30 x") == os.path.join(str(tmp_path), "2026-11-30 x")
    assert creator.resolve_out_dir(prof, "/abs/path") == "/abs/path"
    assert creator.summary_file({"summary_file": "Highlights {date}.mp4"}, "2026-11-30") == "Highlights 2026-11-30.mp4"


def test_example_profiles_are_valid():
    for f in ("streamer-es.json", "streamer-en.json"):
        data = json.load(open(os.path.join(ROOT, "examples", "creators", f)))
        assert set(k for k in data if not k.startswith("_")) <= set(creator.DEFAULTS), f
        assert not creator.missing({**creator.DEFAULTS, **data, "_exists": True}), f


def test_onboarding_through_the_mcp_tools(tmp_path):
    pytest.importorskip("mcp")
    from streamcut import mcp_server as M
    first = M.creator_profile()
    assert first["exists"] is False and "language" in first["missing"]
    saved = M.save_creator_profile({"language": "en", "clips_root": str(tmp_path), "obs_profile": "scene"})
    assert saved["missing"] == []
    (tmp_path / "2026-11-29 old stream").mkdir()
    assert M.creator_profile()["existing_projects"] == ["2026-11-29 old stream"]
    assert "creator_profile()" in M.INSTRUCTIONS


# --- a second creator, end to end ------------------------------------------------------------------------

def _ffmpeg_ok():
    from streamcut.doctor import has_filter
    if not shutil.which("ffmpeg"):
        return False
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return all(has_filter(out, f) for f in ("ass", "gradients", "life"))


@pytest.mark.skipif(not _ffmpeg_ok(), reason="ffmpeg with libass, gradients and life not available")
def test_second_creator_end_to_end(tmp_path, monkeypatch):
    """English creator, facecam top right in a white frame, mic on track 2: detect the scene, name the
    project with their pattern, render and verify a clip, and name the summary their way."""
    from streamcut import project as P
    from streamcut.config import Layout
    from streamcut.profile import detect
    from streamcut.summary import timeline_model as tm
    from streamcut.verify import verify

    vod = str(tmp_path / "2026-11-30 20-00-00.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "gradients=s=1280x720:rate=60:speed=0.03:d=30:seed=7",
                    "-f", "lavfi", "-i", "life=s=312x172:rate=60:mold=10:ratio=0.3:death_color=#202a33:life_color=#e0b090",
                    "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=30",
                    "-f", "lavfi", "-i", "sine=frequency=640:sample_rate=48000:duration=30",
                    "-filter_complex", "[1:v]pad=320:180:4:4:color=white[cam];[0:v][cam]overlay=936:24:shortest=1,"
                    "format=yuv420p[v];[2:a]volume=0.05,asplit[g1][g2];[3:a]volume='if(lt(mod(t,1),0.55),0.5,0)':"
                    "eval=frame,asplit[m1][m2];[g1][m1]amix=inputs=2:normalize=0[mix]",
                    "-map", "[v]", "-map", "[mix]", "-map", "[g2]", "-map", "[m2]", "-t", "30",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-ac", "2", vod], check=True)

    # the creator: copied from the English example, pointed at this test's folders
    prof_path = tmp_path / "creator.json"
    data = json.load(open(os.path.join(ROOT, "examples", "creators", "streamer-en.json")))
    data.update(clips_root=str(tmp_path / "Clips"), obs_profile=str(tmp_path / "scene.json"))
    json.dump(data, open(prof_path, "w"))
    monkeypatch.setenv("STREAMCUT_CREATOR", str(prof_path))
    prof = creator.load()

    # their OBS scene, detected
    r = detect(vod, prof["obs_profile"], frames=20)
    w, h, x, y = r["cam"]
    assert abs(x - 1880) <= 24 and abs(y - 56) <= 24 and abs(w - 624) <= 40 and abs(h - 344) <= 40, r["cam"]
    assert (r["tracks"]["mix"], r["tracks"]["game"], r["tracks"]["mic"]) == (0, 1, 2)

    # their project folder and file names
    name = creator.project_folder(prof, "2026-11-30", theme="first try")
    p = P.Project.open(creator.resolve_out_dir(prof, name), vod, prof["obs_profile"])
    assert os.path.basename(p.out) == "2026-11-30 first try" and p.out.startswith(str(tmp_path / "Clips"))
    assert os.path.basename(p.summary_out) == "Highlights 2026-11-30.mp4"
    assert p.layout.audio_mic_track == 2

    # a clip, rendered from their scene, verified
    json.dump([{"w": "hello", "s": 2.1, "e": 2.4}, {"w": "chat", "s": 2.5, "e": 2.9}], open(p.words_path, "w"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vod, "-map", "0:a:2", "-ac", "1", "-ar", "16000", p.mic_wav],
                   check=True)
    cfg = p.clips()
    P.add_clip(cfg, "chat chose the worst door", [[2.0, 4.5], [10.0, 12.0]], keep=[0, 1], layout=[[0, 99, "S"]])
    p.save_clips(cfg)
    res = p.render("01")
    assert res["ok"], res["problems"]
    assert os.path.basename(res["file"]) == "01 - chat chose the worst door.mp4"

    # markers in their language
    plan = {"inserts": {}, "chapters": [{"id": "01", "items": [{"kind": "vod", "segs": [[2.0, 4.5]], "trans": None}]}]}
    tl = tm.build(plan, {"effects": []}, [], lambda n: (_ for _ in ()).throw(FileNotFoundError(n)))
    assert [m.text for m in tl.markers if m.kind == "chapter"] == ["Chapter 1"]
    assert Layout.load(prof["obs_profile"]).cam == tuple(r["cam"])
