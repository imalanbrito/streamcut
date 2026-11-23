"""Transcription with faster-whisper (word timestamps) from the microphone-only track.

The audio is transcribed in blocks (15 min by default) with a small overlap on both sides: a whole
2-3 h stream in one call runs out of memory. Each block is read from the WAV as a numpy array (no `av` decode).
"""
from __future__ import annotations

import json
import os
import sys
import time
import wave

import numpy as np

from .media import extract_track

CHUNK = 900.0      # seconds per block
OVERLAP = 2.0      # seconds of extra audio heard on each side of a block


def chunks(dur: float, chunk: float = CHUNK, overlap: float = OVERLAP) -> list:
    """[(read_from, read_to, own_start, own_end), ...]: each block hears `overlap` seconds of extra
    audio on both sides, but only keeps the words that start in [own_start, own_end). So a sentence
    cut by a block boundary is heard whole by the block that owns each word."""
    out, off = [], 0.0
    while off < dur - 1e-6:
        end = min(off + chunk, dur)
        out.append((max(0.0, off - overlap), min(end + overlap, dur), off, end))
        off += chunk
    return out


def keep_word(start: float, own_start: float, own_end: float) -> bool:
    """A word belongs to the block that owns its start time."""
    return own_start <= start < own_end


def drop_overlap(words: list, new: list, tol: float = 0.05) -> list:
    """Words of `new` that start after the last word already kept (blocks overlap a little)."""
    if not words:
        return new
    last = words[-1]["e"]
    return [w for w in new if w["s"] >= last - tol]


def _read(w: wave.Wave_read, a: float, b: float) -> np.ndarray:
    sr = w.getframerate()
    w.setpos(min(int(a * sr), w.getnframes()))
    return np.frombuffer(w.readframes(int((b - a) * sr)), np.int16).astype(np.float32) / 32768


def _stamp(t: float) -> str:
    t = int(t)
    return f"[{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}]"


def transcribe(src: str, workdir: str, mic_track: int = 3, model: str = "small", language: str = "es",
               corrections: dict | None = None, threads: int = 0, chunk: float = CHUNK) -> str:
    """Writes mic.wav, words.json, segments.txt and progress.txt into `workdir`. Returns words.json.

    `model` can be a faster-whisper size ("small", "medium"...) or a local model folder.
    Using the mic-only OBS track avoids transcribing game music and dialogue.
    """
    from faster_whisper import WhisperModel

    os.makedirs(workdir, exist_ok=True)
    wav = os.path.join(workdir, "mic.wav")
    if not os.path.exists(wav):
        extract_track(src, mic_track, wav)
    m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
    w = wave.open(wav)
    if w.getframerate() != 16000 or w.getnchannels() != 1:
        raise ValueError(f"{wav} must be 16 kHz mono (delete it to extract it again)")
    dur = w.getnframes() / w.getframerate()
    words, t0 = [], time.time()
    out = os.path.join(workdir, "words.json")
    with open(os.path.join(workdir, "segments.txt"), "w") as ft:
        for read_from, read_to, own_start, own_end in chunks(dur, chunk):
            x = _read(w, read_from, read_to)
            segs, _info = m.transcribe(x, language=language, word_timestamps=True, vad_filter=True,
                                       beam_size=1, condition_on_previous_text=False)
            for s in segs:
                new = [{"w": x.word.strip(), "s": round(x.start + read_from, 3), "e": round(x.end + read_from, 3)}
                       for x in (s.words or [])]
                new = drop_overlap(words, [x for x in new if keep_word(x["s"], own_start, own_end)])
                if not new:
                    continue
                ft.write(f"{_stamp(new[0]['s'])} {' '.join(x['w'] for x in new)}\n")
                words += new
            ft.flush()
            json.dump(words, open(out, "w"), ensure_ascii=False)
            msg = f"{own_end:.0f}/{dur:.0f} s of audio, {time.time() - t0:.0f} s elapsed, {len(words)} words"
            open(os.path.join(workdir, "progress.txt"), "w").write(msg + "\n")
            print(msg, file=sys.stderr, flush=True)
    if corrections:
        words = apply_corrections(words, corrections)
    json.dump(words, open(out, "w"), ensure_ascii=False)
    return out


def apply_corrections(words: list, corrections: dict) -> list:
    """Replace mis-heard words (slang, names) while keeping punctuation. Case sensitive."""
    for w in words:
        core = w["w"].strip(".,!?¿¡")
        if core in corrections:
            w["w"] = w["w"].replace(core, corrections[core])
    return words
