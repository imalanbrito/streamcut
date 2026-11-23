"""Small ffmpeg / ffprobe helpers."""
from __future__ import annotations

import subprocess
import wave

import numpy as np


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def ffmpeg(*args: str) -> None:
    run(["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *args])


def duration(path: str, stream: str | None = None) -> float:
    cmd = ["ffprobe", "-v", "error"]
    if stream:
        cmd += ["-select_streams", stream, "-show_entries", "stream=duration"]
    else:
        cmd += ["-show_entries", "format=duration"]
    out = subprocess.check_output(cmd + ["-of", "csv=p=0", path]).decode().strip().splitlines()
    return float(out[0]) if out and out[0] not in ("", "N/A") else 0.0


def extract_track(src: str, track: int, out_wav: str, rate: int = 16000) -> None:
    """Extract one audio track (OBS multitrack recording) as mono WAV."""
    ffmpeg("-i", src, "-vn", "-map", f"0:a:{track}", "-ac", "1", "-ar", str(rate), out_wav)


def read_wav(path: str) -> tuple[np.ndarray, int]:
    w = wave.open(path)
    a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    return a, w.getframerate()


def levels_db(samples: np.ndarray, rate: int, step: float = 0.25) -> np.ndarray:
    """RMS level in dBFS for consecutive windows of `step` seconds."""
    k = int(step * rate)
    n = len(samples) // k
    if n == 0:
        return np.array([])
    x = samples[: n * k].reshape(n, k)
    return 20 * np.log10(np.sqrt((x ** 2).mean(1)) + 1e-9)


def wav_levels(path: str, segs: list, step: float = 0.25) -> np.ndarray:
    """dB levels of the given [a, b] segments of a WAV, concatenated."""
    w = wave.open(path)
    sr = w.getframerate()
    out: list = []
    for a, b in segs:
        w.setpos(min(int(a * sr), w.getnframes()))
        x = np.frombuffer(w.readframes(int((b - a) * sr)), np.int16).astype(np.float32) / 32768
        out += list(levels_db(x, sr, step))
    return np.array(out)
