"""Small ffmpeg / ffprobe helpers."""
from __future__ import annotations

import functools
import os
import re
import subprocess
import sys
import wave

import numpy as np

from .files import replacing, write_text


class FFmpegError(RuntimeError):
    """ffmpeg failed; the message is what it said (the agent sees it as the job's error)."""


def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, stderr=subprocess.PIPE)
    err = p.stderr.decode(errors="replace").strip()
    if p.returncode:
        raise FFmpegError(f"{os.path.basename(cmd[0])} failed (exit {p.returncode}): {err[-1500:] or 'no message'}")
    if err:
        print(err, file=sys.stderr)


def concat_line(path: str) -> str:
    """A line of a concat demuxer list. Quotes in the path are escaped: folders are named by people."""
    return "file '" + os.path.abspath(path).replace("'", "'\\''") + "'"


def write_concat(list_path: str, paths: list) -> str:
    write_text(list_path, "".join(concat_line(p) + "\n" for p in paths))
    return list_path


def filter_path(path: str) -> str:
    """A path as a filter option inside a filtergraph: escaped once for the option and again for the graph
    (ffmpeg's two levels), so a folder may have commas, colons, quotes or brackets."""
    v = re.sub(r"([\\':])", r"\\\1", path)
    return re.sub(r"([\\'\[\],;])", r"\\\1", v)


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
    with replacing(out_wav) as tmp:          # an interrupted extraction must not pass for the whole track
        ffmpeg("-i", src, "-vn", "-map", f"0:a:{track}", "-ac", "1", "-ar", str(rate), tmp)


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
