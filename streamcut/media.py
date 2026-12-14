"""Small ffmpeg / ffprobe helpers."""
from __future__ import annotations

import functools
import re
import subprocess
import wave

import numpy as np


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def ffmpeg(*args: str) -> None:
    run(["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *args])


@functools.lru_cache(maxsize=1)
def ffmpeg_major() -> int:
    """Major version of the ffmpeg on PATH (0 if unknown, e.g. a git build)."""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-version"], capture_output=True, text=True).stdout
    except FileNotFoundError:
        return 0
    m = re.search(r"ffmpeg version n?(\d+)\.", out)
    return int(m.group(1)) if m else 0


def filter_script_args(path: str, major: int | None = None) -> list[str]:
    """Arguments that read a filtergraph from a file. `-filter_complex_script` was deprecated in
    ffmpeg 7 and removed later; its replacement `-/filter_complex` does not exist in 4.4."""
    major = ffmpeg_major() if major is None else major
    if major and major < 7:
        return ["-filter_complex_script", path]
    return ["-/filter_complex", path]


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


def read_track(src: str, track: int, a: float, b: float, rate: int = 16000) -> np.ndarray:
    """Mono samples (float, -1..1) of audio track `track` of `src` from `a` to `b` seconds. Empty if the
    file has no such track or ffmpeg fails."""
    p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{max(b - a, 0):.3f}",
                        "-i", src, "-map", f"0:a:{track}", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                       capture_output=True)
    if p.returncode:
        return np.zeros(0, np.float32)
    return np.frombuffer(p.stdout, np.int16).astype(np.float32) / 32768


def read_wav(path: str) -> tuple[np.ndarray, int]:
    w = wave.open(path)
    a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    return a, w.getframerate()


def levels_db(samples: np.ndarray, rate: int, step: float = 0.25, partial: bool = False) -> np.ndarray:
    """RMS level in dBFS for consecutive windows of `step` seconds. With `partial`, a trailing
    window shorter than `step` is measured too (so len(result) == ceil(duration / step))."""
    k = int(step * rate)
    n = len(samples) // k
    out = []
    if n:
        x = samples[: n * k].reshape(n, k)
        out = list(20 * np.log10(np.sqrt((x ** 2).mean(1)) + 1e-9))
    tail = samples[n * k:]
    if partial and len(tail):
        out.append(20 * np.log10(np.sqrt((tail ** 2).mean()) + 1e-9))
    return np.array(out)


def wav_levels(path: str, segs: list, step: float = 0.25) -> np.ndarray:
    """dB levels of the given [a, b] segments of a WAV played back to back, in *output* time:
    window i covers output seconds [i*step, (i+1)*step). The segments are joined before measuring,
    so the index does not drift at every cut."""
    w = wave.open(path)
    sr = w.getframerate()
    parts = []
    for a, b in segs:
        w.setpos(min(int(round(a * sr)), w.getnframes()))
        parts.append(np.frombuffer(w.readframes(int(round((b - a) * sr))), np.int16).astype(np.float32) / 32768)
    x = np.concatenate(parts) if parts else np.zeros(0, np.float32)
    return levels_db(x, sr, step, partial=True)
