"""Turn a summary spec (chapters + effects in VOD time) into an edit decision list (EDL).

The EDL is fully resolved in *output* time: pieces per chapter, transitions, zoom/camera
windows, sound effects and the ASS file (subtitles + stickers). Rendering only executes it.
"""
from __future__ import annotations

import json
import re

from ..subtitles import YELLOW, WHITE, header, dialogue
from ..timeline import FPS, chunk, quantize, tighten

DEFAULT_XF = ["slideleft", "circleopen", "smoothleft", "wipeleft", "fadewhite", "radial", "slideright", "circleclose"]


def _styles(font):
    return [
        f"Style: Sub,{font},58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,1,0,0,0,100,100,1,0,1,6,3,5,60,60,0,1",
        f"Style: Stk,{font},110,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,2,0,1,10,0,5,60,60,0,1",
        f"Style: Card,{font},64,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,1,1,0,0,100,100,1,0,3,22,0,5,60,60,0,1",
    ]


def insert_durations(inserts: dict, assets: str | None) -> tuple[dict, list]:
    """Real length of each insert file: the shorter of its video and audio, in whole frames (rounded
    down). Returns ({name: seconds}, [warnings]) — a warning when the spec's `dur` differs by more than
    a frame, or when the file can't be read (then the spec's value is kept)."""
    import os
    from ..media import duration
    durs, warns = {}, []
    for name, ins in inserts.items():
        path = ins["file"] if os.path.isabs(ins["file"]) or not assets else os.path.join(assets, ins["file"])
        try:
            v, a = duration(path, "v:0"), duration(path, "a:0")
        except Exception:
            v = a = 0.0
        real = min(x for x in (v, a) if x > 0) if (v > 0 or a > 0) else 0.0
        if real <= 0:
            warns.append(f"insert {name!r}: can't read {path}; using the spec's dur {ins.get('dur')}")
            continue
        real = int(real * FPS + 1e-6) / FPS
        durs[name] = real
        if ins.get("dur") is not None and abs(ins["dur"] - real) > 1 / FPS:
            warns.append(f"insert {name!r}: spec says {ins['dur']} s but the file lasts {real:.3f} s "
                         f"(video {v:.3f} s, audio {a:.3f} s); using {real:.3f} s")
    return durs, warns


STYLES = ("classic", "v05")


def _vod_list(x) -> list:
    return [[float(a), float(b)] for a, b in (x or [])]


def build(spec: dict, words: list, font: str = "Poppins", insert_durs: dict | None = None,
          style: str | None = None, quiet=()) -> dict:
    """`insert_durs`: real insert lengths (insert_durations); they win over the spec's `dur`.
    `quiet`: silent stretches of the mix in VOD time (analyze.mix_quiet); pauses on them are cut.
    `style`: "classic" (karaoke subtitles, stickers, camera pop-ups) or "v05" (camera card, one word at a
    time inside it, chat cards, chapter titles; no stickers); the spec's `style` wins."""
    import sys
    style = spec.get("style") or style or "classic"
    if style not in STYLES:
        raise ValueError(f"unknown summary style {style!r} ({', '.join(STYLES)})")
    v05 = style == "v05"
    T = spec.get("xfade", 0.40)
    LEAD = spec.get("lead", 0.35)
    max_gap = spec.get("max_gap", 0.7)
    scene_gap = spec.get("scene_gap", 45)
    xf = spec.get("transitions", DEFAULT_XF)
    sub_y = spec.get("subtitle_y", 118)
    inserts = {k: dict(v) for k, v in spec.get("inserts", {}).items()}
    for name, d in (insert_durs or {}).items():
        if name in inserts:
            inserts[name]["dur"] = d
    blur = [[float(a), float(b)] for a, b in spec.get("blur", spec.get("BLUR", []))]   # VOD time
    music = [[float(a), float(b)] for a, b in spec.get("music", [])]                   # VOD time
    plan = {"T": T, "LEAD": LEAD, "inserts": inserts, "blur": blur, "music": music,
            "blur_chat": bool(spec.get("blur_chat")),
            "chat_blur_ranges": _vod_list(spec.get("chat_blur_ranges")),
            "style": style, "chapters": []}
    if v05:
        plan.update({"face_ranges": _vod_list(spec.get("face_ranges")), "bw_ranges": _vod_list(spec.get("bw_ranges")),
                     "chat_cards": [[str(t), float(a), float(b)] for t, a, b in spec.get("chat_cards") or []],
                     "key_words": list(spec.get("key_words") or []),
                     "chapter_titles": spec.get("chapter_titles")})       # None: the creator's summary_titles
        dropped = sorted({e["kind"] for e in spec.get("effects", []) if e["kind"] in ("sticker", "card", "cam")})
        if dropped:
            print(f"warning: summary style v05 ignores {', '.join(dropped)} effects (no text stickers; the camera "
                  f"is a card: use face_ranges for reactions)", file=sys.stderr)
    k_xf = 0
    n_ch = len(spec["chapters"])
    for ci, chap in enumerate(spec["chapters"]):
        items, prev_end = [], None
        for r in chap["ranges"]:
            if isinstance(r, dict) and "insert" in r:
                items.append({"kind": "insert", "name": r["insert"], "segs": [[0, inserts[r["insert"]]["dur"]]],
                              "trans": None, "lead": False})
                prev_end = None
                continue
            if isinstance(r, dict) and "segs" in r:
                segs = r["segs"]
            else:
                a, b = r[0], r[1]
                keep = len(r) > 2 and r[2] == "keep"
                segs = [[a, b]] if keep else tighten([[a, b]], words, pad_in=0.12, pad_out=0.25, max_gap=max_gap,
                                                          quiet=quiet)
            segs = quantize(segs)                      # whole frames: video and audio stay together
            if not segs:
                continue
            trans = None
            if prev_end is not None and segs[0][0] - prev_end > scene_gap:
                trans = xf[k_xf % len(xf)]
                k_xf += 1
            items.append({"kind": "vod", "segs": segs, "trans": trans, "lead": bool(trans)})
            prev_end = segs[-1][1]
        # output timeline (each transition overlaps T seconds)
        t, segmap, seg_item = 0.0, [], []
        for i, it in enumerate(items):
            if it["trans"] and i > 0:
                t -= T
            it["out_start"] = round(t, 3)
            for a, b in it["segs"]:
                if it["kind"] == "vod":
                    segmap.append((a, b, t))
                    seg_item.append(i)
                t += b - a
        dur = round(t, 3)

        def m(x):
            for a, b, o in segmap:
                if a - 1e-6 <= x <= b + 1e-6:
                    return o + (x - a)
            return None

        def snap_start(x):
            r = m(x)
            if r is not None:
                return r
            nxt = [(a, o) for a, b, o in segmap if 0 < a - x <= 1.2]
            return min(nxt)[1] if nxt else None

        def snap_end(x):
            r = m(x)
            if r is not None:
                return r
            prv = [(b, o + (b - a)) for a, b, o in segmap if 0 < x - b <= 1.2]
            return max(prv)[1] if prv else None

        # subtitles: grouped per item (take), so the 0.4 s where two takes overlap in an xfade/J-cut
        # never mixes words of both in one caption
        wout = []
        for w in words:
            s = m(w["s"])
            if s is None:
                continue
            e = m(w["e"])
            k = next(seg_item[j] for j, (a, b, o) in enumerate(segmap) if a - 1e-6 <= w["s"] <= b + 1e-6)
            wout.append({"w": w["w"], "s": s, "e": e if (e is not None and e > s) else s + 0.3, "k": k})
        ass = [header(1920, 1080, _styles(font))]
        events = []
        groups = []
        for k in sorted({x["k"] for x in wout}):
            groups += chunk(sorted((x for x in wout if x["k"] == k), key=lambda x: x["s"]), max_words=4, max_chars=26)
        for c in groups:
            toks = [re.sub(r"[.,;:]+$", "", x["w"]) for x in c]
            for i, x in enumerate(c):
                s = x["s"]
                e = c[i + 1]["s"] if i + 1 < len(c) else max(x["e"], s + 0.3)
                events.append([s, e, rf"{{\an5\pos(960,{sub_y})}}" +
                               " ".join((YELLOW + tk + WHITE) if j == i else tk for j, tk in enumerate(toks))])
        events.sort(key=lambda z: z[0])
        for i, ev in enumerate(events):
            if i + 1 < len(events):
                ev[1] = min(ev[1], events[i + 1][0])
            if ev[1] - ev[0] >= 0.02 and not v05:            # v05 draws one word at a time on the camera card
                ass.append(dialogue(ev[0], ev[1], "Sub", ev[2]))
        if v05:                                              # each item's words in its own output time
            for i, it in enumerate(items):
                it["words"] = [{"w": x["w"], "s": round(x["s"] - it["out_start"], 3),
                                "e": round(x["e"] - it["out_start"], 3)} for x in wout if x["k"] == i]

        fx = {"zoom": [], "cam": [], "sfx": []}
        for e in spec.get("effects", []):
            t0 = e.get("t0", e.get("t"))
            if not any(a - 1.2 <= t0 <= b + 1.2 for a, b, o in segmap):
                continue
            o0 = snap_start(t0)
            if o0 is None:
                continue
            o1 = None
            if "t1" in e:
                o1 = snap_end(e["t1"])
                if o1 is None or o1 <= o0:
                    o1 = o0 + min(e["t1"] - t0, 1.5)
                o1 = min(o1, dur)
            kind = e["kind"]
            if kind == "zoom":
                fx["zoom"].append([round(o0, 3), round(o1, 3), *e["rect"]])
            elif kind in ("sticker", "card", "cam") and v05:
                continue
            elif kind == "cam":
                fx["cam"].append([round(o0, 3), round(o1, 3)])
            elif kind == "sfx":
                fx["sfx"].append([round(o0, 3), e["name"], e.get("vol", 0.5), e.get("trim")])
            elif kind == "sticker":
                ass.append(dialogue(o0, o1, "Stk", r"{\an5\pos(960,540)\frz-6\fscx40\fscy40\t(0,120,\fscx115\fscy115)"
                                    r"\t(120,200,\fscx100\fscy100)\c&H00E5FF&}" + e["text"], layer=1))
            elif kind == "card":
                ass.append(dialogue(o0, o1, "Card", r"{\an5\pos(960,250)\fad(120,150)}" + e["text"], layer=1))

        # keep zooms inside one shot, keep camera pop-ups out of transitions
        shots = [(o, o + (b - a)) for a, b, o in segmap]
        tw = [(it["out_start"] - 0.05, it["out_start"] + T + 0.1) for it in items if it["trans"]]

        def after_trans(x):
            for a, b in tw:
                if a <= x < b:
                    return b
            return x

        zooms = []
        for z in fx["zoom"]:
            t0 = after_trans(z[0])
            shot = next(((a, b) for a, b in shots if a - 1e-3 <= t0 < b), None)
            t1 = min(z[1], shot[1]) if shot else z[1]
            if t1 - t0 >= 0.6:
                zooms.append([round(t0, 3), round(t1, 3), *z[2:]])
        cams = []
        for c in fx["cam"]:
            t0, t1 = after_trans(c[0]), c[1]
            later = [a for a, b in tw if a > t0]
            if later and min(later) < t1:
                t1 = min(later)
            if t1 - t0 >= 0.5:
                cams.append([round(t0, 3), round(t1, 3)])
        fx["zoom"], fx["cam"] = zooms, cams
        for it in items:
            if it["trans"]:
                fx["sfx"].append([round(max(it["out_start"] - 0.15, 0), 3), spec.get("whoosh", "whoosh"), 0.5, None])
        if ci > 0 and spec.get("whoosh"):
            fx["sfx"].append([0.0, spec["whoosh"], 0.5, None])

        plan["chapters"].append({"id": f"{ci + 1:02d}", "title": chap.get("title", ""), "items": items, "dur": dur,
                                 "fx": fx, "ass": "\n".join(ass) + "\n", "dip_in": ci > 0, "dip_out": ci < n_ch - 1,
                                 "viewer_count": bool(chap.get("viewer_count"))})
    return plan


def build_file(spec_path: str, words_path: str, out_path: str, font: str = "Poppins",
               assets: str | None = None, mic_wav: str | None = None, src: str | None = None,
               mix_track: int = 0, layout=None, work: str | None = None) -> dict:
    """`src` (the VOD) lets the plan cut short pauses where the mix is silent (`verify` rejects them);
    without it they stay. With `src` and `layout` (the OBS profile) the ranges are also checked for scene
    changes (camera-only scene, camera off; cached in `work`): saved in the plan as `scenes` (style v05 uses
    them) and reported as warnings. The spec's `"scene_check": false` skips it."""
    import sys
    spec = json.load(open(spec_path))
    import os
    from ..analyze import mix_quiet, refine_long_words
    durs, warns = insert_durations(spec.get("inserts", {}), assets)
    mic = mic_wav or os.path.join(os.path.dirname(os.path.abspath(words_path)), "mic.wav")
    if not os.path.exists(mic):
        warns.append("no mic.wav next to the words: silences hidden inside long words can't be cut")
    if not src:
        warns.append("no source video: short pauses where the mix is silent can't be cut")
    for w in warns:
        print("warning:", w, file=sys.stderr)
    ranges = [r[:2] for ch in spec["chapters"] for r in ch["ranges"] if isinstance(r, list)]
    words = refine_long_words(json.load(open(words_path)), mic, ranges=ranges or None)
    trimmed = [r[:2] for ch in spec["chapters"] for r in ch["ranges"]
               if isinstance(r, list) and not (len(r) > 2 and r[2] == "keep")]
    quiet = mix_quiet(src, mix_track, trimmed, words, max_gap=spec.get("max_gap", 0.7))
    from .. import creator
    plan = build(spec, words, font, durs, style=creator.load().get("summary_style"), quiet=quiet)
    if src and layout is not None and spec.get("scene_check", True):
        from .. import scenes
        vod = [(ci, ri, r[:2]) for ci, ch in enumerate(spec["chapters"]) for ri, r in enumerate(ch["ranges"])
               if isinstance(r, list)]
        segs = [r for _c, _r, r in vod]
        plan["scenes"] = scenes.analyze(src, segs, layout, work or os.path.dirname(os.path.abspath(out_path)))
        names = [f"chapter {ci + 1:02d} range {ri + 1}" for ci, ri, _r in vod]
        for w in ([plan["scenes"]["skipped"]] if plan["scenes"].get("skipped") else []) + \
                scenes.segment_warnings(segs, plan["scenes"]["spans"], names):
            print("warning:", w, file=sys.stderr)
    json.dump(plan, open(out_path, "w"), ensure_ascii=False, indent=1)
    total = sum(c["dur"] for c in plan["chapters"])
    for c in plan["chapters"]:
        print(f"chapter {c['id']} {c['title']!r}: {c['dur']:.1f}s, {sum(len(i['segs']) for i in c['items'])} cuts")
    print(f"total {total / 60:.2f} min")
    return plan
