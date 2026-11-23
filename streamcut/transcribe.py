"""Transcription with faster-whisper (word timestamps) from the microphone-only track."""
from __future__ import annotations

import json
import os

from .media import extract_track, read_wav


def transcribe(src: str, workdir: str, mic_track: int = 3, model: str = "small", language: str = "es",
               corrections: dict | None = None, threads: int = 0) -> str:
    """Writes mic.wav, words.json and segments.txt into `workdir`. Returns the words.json path.

    `model` can be a faster-whisper size ("small", "medium"...) or a local model folder.
    Using the mic-only OBS track avoids transcribing game music and dialogue.
    """
    from faster_whisper import WhisperModel

    os.makedirs(workdir, exist_ok=True)
    wav = os.path.join(workdir, "mic.wav")
    if not os.path.exists(wav):
        extract_track(src, mic_track, wav)
    audio, _ = read_wav(wav)
    m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
    segs, _info = m.transcribe(audio, language=language, word_timestamps=True, vad_filter=True,
                               beam_size=1, condition_on_previous_text=False)
    words = []
    with open(os.path.join(workdir, "segments.txt"), "w") as f:
        for s in segs:
            t = int(s.start)
            f.write(f"[{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}] {s.text.strip()}\n")
            words += [{"w": x.word.strip(), "s": round(x.start, 3), "e": round(x.end, 3)} for x in (s.words or [])]
    if corrections:
        words = apply_corrections(words, corrections)
    out = os.path.join(workdir, "words.json")
    json.dump(words, open(out, "w"), ensure_ascii=False)
    return out


def apply_corrections(words: list, corrections: dict) -> list:
    """Replace mis-heard words (slang, names) while keeping punctuation. Case sensitive."""
    for w in words:
        core = w["w"].strip(".,!?¿¡")
        if core in corrections:
            w["w"] = w["w"].replace(core, corrections[core])
    return words
