"""Word-highlight subtitles (ASS) for vertical clips and horizontal videos."""
from __future__ import annotations

import re

from .timeline import ass_time, chunk

YELLOW = r"{\c&H00E5FF&}"
WHITE = r"{\c&HFFFFFF&}"

STYLE_FMT = ("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
             "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
             "Alignment, MarginL, MarginR, MarginV, Encoding")


def header(width: int, height: int, styles: list[str]) -> str:
    return (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 2\n"
            f"ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n{STYLE_FMT}\n" + "\n".join(styles) +
            "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")


def caption_events(words_out, x, y, upper=True, pop=True, **chunk_kw):
    """words_out: [{"w","s","e"}] already in output time. Returns non-overlapping [start, end, text]."""
    pos = rf"{{\an5\pos({x},{y})}}"
    pop_tag = r"{\fscx80\fscy80\t(0,100,\fscx100\fscy100)}" if pop else ""
    events = []
    for c in chunk(sorted(words_out, key=lambda w: w["s"]), **chunk_kw):
        toks = [re.sub(r"[.,;:]+$", "", w["w"]) for w in c]
        if upper:
            toks = [t.upper() for t in toks]
        for i, w in enumerate(c):
            s = w["s"]
            e = c[i + 1]["s"] if i + 1 < len(c) else max(w["e"], s + 0.3)
            if e <= s:
                continue
            txt = " ".join((YELLOW + t + WHITE) if j == i else t for j, t in enumerate(toks))
            events.append([s, e, pos + (pop_tag if i == 0 else "") + txt])
    events.sort(key=lambda ev: ev[0])
    clean = []
    for k, ev in enumerate(events):            # never two captions on screen at once
        if k + 1 < len(events):
            ev[1] = min(ev[1], events[k + 1][0])
        if ev[1] - ev[0] >= 0.02:
            clean.append(ev)
    return clean


def dialogue(start, end, style, text, layer=0):
    return f"Dialogue: {layer},{ass_time(start)},{ass_time(end)},{style},,0,0,0,,{text}"


def vertical_ass(words_out, font: str, y: int) -> str:
    style = (f"Style: Cap,{font},88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,1,0,0,0,100,100,1,0,1,8,4,5,40,40,0,1")
    out = [header(1080, 1920, [style])]
    out += [dialogue(s, e, "Cap", t) for s, e, t in caption_events(words_out, 540, y)]
    return "\n".join(out) + "\n"
