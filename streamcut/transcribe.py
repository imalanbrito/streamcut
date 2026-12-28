"""Transcription with faster-whisper (word timestamps) from the microphone-only track.

The audio is transcribed in blocks (15 min by default) with a small overlap on both sides: a whole
2-3 h stream in one call runs out of memory. Each block is read from the WAV as a numpy array (no `av` decode).
"""
from __future__ import annotations

import os
import re
import sys
import time
import wave

import numpy as np

from .files import read_json, write_json, write_text
from .media import extract_track

CHUNK = 900.0      # seconds per block
OVERLAP = 2.0      # seconds of extra audio heard on each side of a block


def chunks(dur: float, chunk: float = CHUNK, overlap: float = OVERLAP, start: float = 0.0) -> list:
    """[(read_from, read_to, own_start, own_end), ...]: each block hears `overlap` seconds of extra
    audio on both sides, but only keeps the words that start in [own_start, own_end). So a sentence
    cut by a block boundary is heard whole by the block that owns each word. `start` (a block
    boundary) skips the blocks already done."""
    out, off = [], float(start)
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


STATE = "transcribe_state.json"


def read_state(workdir: str) -> dict | None:
    """{"done": seconds, "total": seconds, "chunk": seconds} of the last run, from transcribe_state.json
    or, for runs made before it existed, from progress.txt ("8100/9917 s of audio ...")."""
    try:
        return read_json(os.path.join(workdir, STATE))
    except (OSError, ValueError):
        pass
    try:
        m = re.match(r"(\d+)/(\d+) s", open(os.path.join(workdir, "progress.txt"), encoding="utf-8").readline())
    except OSError:
        return None
    return {"done": float(m.group(1)), "total": float(m.group(2)), "chunk": None} if m else None


def resume_from(state: dict | None, dur: float, chunk: float) -> float | None:
    """Where to start: 0 (from scratch), a block boundary (resume) or None (already complete)."""
    if not state or abs(state.get("total", -1) - dur) > 1.0:
        return 0.0
    if state.get("chunk") not in (None, chunk):
        return 0.0
    done = state.get("done", 0.0)
    if done >= dur - 1.0:
        return None
    blocks = round(done / chunk)
    if blocks <= 0 or abs(blocks * chunk - done) > 1.0:
        return 0.0
    return blocks * chunk


def _stamp_seconds(line: str) -> float | None:
    m = re.match(r"\[(\d+):(\d+):(\d+)\]", line)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else None


def _stamp(t: float) -> str:
    t = int(t)
    return f"[{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}]"


def transcribe(src: str, workdir: str, mic_track: int = 3, model: str = "small", language: str | None = None,
               corrections: dict | None = None, threads: int = 0, chunk: float = CHUNK, force: bool = False) -> str:
    """Writes mic.wav, words.json, segments.txt and progress.txt into `workdir`. Returns words.json.

    `model` can be a faster-whisper size ("small", "medium"...) or a local model folder.
    Using the mic-only OBS track avoids transcribing game music and dialogue.

    An interrupted run (app restarted, Ctrl+C) resumes from the first unfinished block; a finished one
    is not repeated. `force` starts over.
    """
    from faster_whisper import WhisperModel

    os.makedirs(workdir, exist_ok=True)
    wav = os.path.join(workdir, "mic.wav")
    if not os.path.exists(wav):
        extract_track(src, mic_track, wav)
    w = wave.open(wav)
    if w.getframerate() != 16000 or w.getnchannels() != 1:
        raise ValueError(f"{wav} must be 16 kHz mono (delete it to extract it again)")
    dur = w.getnframes() / w.getframerate()
    out = os.path.join(workdir, "words.json")
    seg_path = os.path.join(workdir, "segments.txt")
    start = 0.0 if force else resume_from(read_state(workdir), dur, chunk)
    words, kept_lines = [], []
    if start is None and os.path.exists(out):
        print("transcript already complete (use force to start over)", file=sys.stderr)
        return out
    from . import corrections as C
    # with corrections already made, what is heard goes to the original transcript and words.json is made from it:
    # a run interrupted twice then resumes from everything it had, not from the first interruption
    raw_path = C.original_path(workdir) if os.path.exists(C.original_path(workdir)) else out
    if start:
        try:
            words = [x for x in read_json(raw_path) if x["s"] < start]
            kept_lines = [ln for ln in open(seg_path, encoding="utf-8") if (_stamp_seconds(ln) or 0) < start]
            print(f"resuming at {_stamp(start)} ({len(words)} words kept)", file=sys.stderr, flush=True)
        except (OSError, ValueError):
            start, words, kept_lines = 0.0, [], []
    m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
    t0 = time.time()
    with open(seg_path, "w", encoding="utf-8") as ft:
        ft.writelines(kept_lines)
        for read_from, read_to, own_start, own_end in chunks(dur, chunk, start=start or 0.0):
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
            write_json(raw_path, words, indent=None)
            if raw_path != out:
                C.fix(workdir)
            write_json(os.path.join(workdir, STATE), {"done": own_end, "total": dur, "chunk": chunk}, indent=None)
            msg = f"{own_end:.0f}/{dur:.0f} s of audio, {time.time() - t0:.0f} s elapsed, {len(words)} words"
            write_text(os.path.join(workdir, "progress.txt"), msg + "\n")
            print(msg, file=sys.stderr, flush=True)
    words = C.join_numbers(words)
    if corrections:
        words = apply_corrections(words, corrections)
    write_json(raw_path, words, indent=None)
    if raw_path != out or C.load(workdir):    # corrections made earlier: re-apply them
        C.fix(workdir)
    return out


def apply_corrections(words: list, corrections: dict) -> list:
    """Replace mis-heard words (slang, names) while keeping punctuation. Case sensitive."""
    for w in words:
        core = w["w"].strip(".,!?¿¡")
        if core in corrections:
            w["w"] = w["w"].replace(core, corrections[core])
    return words
