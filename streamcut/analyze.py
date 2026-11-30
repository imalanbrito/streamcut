"""Find candidate highlight moments from microphone loudness and the transcript."""
from __future__ import annotations

import json

import numpy as np

from .media import levels_db, read_wav


def candidates(mic_wav: str, words_json: str | None = None, top: int = 25, min_sep: float = 45.0,
               context: float = 12.0) -> list[dict]:
    """Rank moments where the streamer reacts loudly (shouting, laughing).

    Score = smoothed mic level (z-score) + share of very loud windows nearby. Returns the top
    moments, at least `min_sep` seconds apart, with the transcript around each one so a human
    (or an LLM) can decide which ones are actually funny.
    """
    audio, sr = read_wav(mic_wav)
    step = 0.25
    x = np.maximum(levels_db(audio, sr, step), -90)
    smooth = np.convolve(x, np.ones(12) / 12, "same")
    talk = x[x > -90]
    loud = (x > (np.percentile(talk, 95) if len(talk) else -20)).astype(float)
    loud_frac = np.convolve(loud, np.ones(24) / 24, "same")
    score = (smooth - np.median(smooth)) / (np.std(smooth) + 1e-9) + 3 * loud_frac
    picks: list[int] = []
    for i in np.argsort(score)[::-1]:
        if all(abs(i - j) * step > min_sep for j in picks):
            picks.append(int(i))
        if len(picks) >= top:
            break
    words = json.load(open(words_json)) if words_json else []
    out = []
    for i in sorted(picks):
        t = i * step
        text = " ".join(w["w"] for w in words if t - context <= w["s"] <= t + context)
        out.append({"t": round(t, 2), "score": round(float(score[i]), 2), "text": text})
    return out


def voiced_span(levels, step: float, floor: float = -48.0, rel: float = 30.0, gap: int = 1):
    """(start, end) offsets in seconds of the longest stretch of voice in `levels` (dB per window of
    `step` s): windows above max(floor, peak - rel); runs separated by up to `gap` quiet windows are
    joined. None if `levels` is empty."""
    if len(levels) == 0:
        return None
    thr = max(floor, float(max(levels)) - rel)
    on = [i for i, v in enumerate(levels) if v > thr]
    if not on:
        return None
    runs = [[on[0], on[0]]]
    for i in on[1:]:
        if i - runs[-1][1] <= gap + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    s, e = max(runs, key=lambda r: r[1] - r[0])
    return (s * step, (e + 1) * step)


def refine_long_words(words: list, mic_wav: str | None, max_len: float = 1.2, step: float = 0.05,
                      pad: float = 0.08, ranges=None) -> list:
    """Whisper sometimes stretches a word over a pause ("no" 7311.57-7313.55 with 0.2 s of voice), so
    `tighten` can't cut there and the clip keeps a silence. Words longer than `max_len` are shrunk to the
    longest stretch of voice the mic track has inside them (+`pad`). Only words in `ranges` (VOD time),
    if given. Without a mic track the words are returned as they are."""
    import os
    import wave
    if not mic_wav or not os.path.exists(mic_wav):
        return words
    w = wave.open(mic_wav)
    sr, total = w.getframerate(), w.getnframes()
    k = max(int(step * sr), 1)
    out = []
    for x in words:
        if x["e"] - x["s"] <= max_len or (ranges and not any(a - 1 <= x["s"] <= b + 1 for a, b in ranges)):
            out.append(x)
            continue
        w.setpos(min(int(x["s"] * sr), total))
        a = np.frombuffer(w.readframes(int((x["e"] - x["s"]) * sr)), np.int16).astype(np.float32) / 32768
        n = len(a) // k
        lv = 20 * np.log10(np.sqrt((a[: n * k].reshape(n, k) ** 2).mean(1)) + 1e-9) if n else np.array([])
        span = voiced_span(list(lv), step)
        if span is None:
            out.append(dict(x, e=round(x["s"] + 0.3, 3)))           # no voice at all: keep it short
            continue
        s0, e0 = span
        out.append(dict(x, s=round(max(x["s"], x["s"] + s0 - pad), 3), e=round(min(x["e"], x["s"] + e0 + pad), 3)))
    return out
