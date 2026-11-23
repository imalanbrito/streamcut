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
