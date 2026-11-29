"""Post-render checks (a render is not done until it passes these):

  * video and audio durations match within one frame;
  * no silence (`silencedetect=n=-45dB:d=0.6`);
  * the whole file decodes without errors (`ffmpeg -v error -f null -`).
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from fractions import Fraction

SILENCE_NOISE = "-45dB"
SILENCE_MIN = 0.6


@dataclass
class Report:
    path: str
    video: float = 0.0
    audio: float = 0.0
    fps: float = 60.0
    silences: list = field(default_factory=list)
    audio_container: float | None = None        # duration the container claims (audio = decoded)
    decode_errors: str = ""

    @property
    def problems(self) -> list[str]:
        out = []
        if self.video <= 0:
            out.append("no video stream")
        if self.audio <= 0:
            out.append("no audio stream")
        if self.video > 0 and self.audio > 0 and not durations_match(self.video, self.audio, self.fps):
            out.append(f"video {self.video:.3f}s != audio {self.audio:.3f}s (more than 1 frame)")
        for s, e in self.silences:
            out.append(f"silence {s:.2f}-{e:.2f}s ({e - s:.2f}s)")
        if self.decode_errors:
            out.append("decode errors: " + self.decode_errors.strip().splitlines()[0][:200])
        return out

    @property
    def ok(self) -> bool:
        return not self.problems

    def summary(self) -> str:
        head = f"{'OK  ' if self.ok else 'FAIL'} {self.path}  (video {self.video:.2f}s / audio {self.audio:.2f}s)"
        return "\n".join([head] + [f"     - {p}" for p in self.problems])


def durations_match(video: float, audio: float, fps: float = 60.0) -> bool:
    """True if |video - audio| <= one frame (plus a hair for container rounding)."""
    return abs(video - audio) <= 1.0 / fps + 1e-3


def parse_silences(stderr: str, total: float | None = None) -> list:
    """[[start, end], ...] from silencedetect log lines. An unterminated silence runs to `total`."""
    out, start = [], None
    for line in stderr.splitlines():
        m = re.search(r"silence_start:\s*(-?[\d.]+)", line)
        if m:
            start = max(float(m.group(1)), 0.0)
            continue
        m = re.search(r"silence_end:\s*([\d.]+)", line)
        if m and start is not None:
            out.append([round(start, 3), round(float(m.group(1)), 3)])
            start = None
    if start is not None and total is not None and total - start >= SILENCE_MIN:
        out.append([round(start, 3), round(total, 3)])
    return out


def parse_samples(log: str) -> int | None:
    """Decoded audio samples per channel from astats' overall "Number of samples" (last one wins)."""
    hits = re.findall(r"Number of samples:\s*(\d+)", log)
    return int(hits[-1]) if hits else None


def parse_fps(rate: str) -> float:
    try:
        f = float(Fraction(rate))
        return f if f > 0 else 60.0
    except (ValueError, ZeroDivisionError):
        return 60.0


def _probe(path: str, stream: str, entry: str) -> str:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", f"stream={entry}",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().splitlines()
    return out[0].strip().rstrip(",") if out else ""


def _float(x: str) -> float:
    try:
        return float(x)
    except ValueError:
        return 0.0


def outside(silences, allowed, tol: float = 0.15) -> list:
    """Silences not fully inside one of the `allowed` spans (output time)."""
    return [[s, e] for s, e in silences if not any(a - tol <= s and e <= b + tol for a, b in allowed)]


def verify(path: str, check_silence: bool = True, allow_silence=None) -> Report:
    """`allow_silence`: output-time spans where silence is intended (game muted for copyright)."""
    r = Report(path)
    r.video = _float(_probe(path, "v:0", "duration"))
    r.audio = _float(_probe(path, "a:0", "duration"))
    r.fps = parse_fps(_probe(path, "v:0", "avg_frame_rate"))
    # one pass: full decode of every stream + silencedetect on the audio
    # `level` prefixes every log line with its severity, so errors are told apart from the info
    # lines that silencedetect prints
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "level+info", "-i", path]
    if r.audio > 0:
        # count the decoded samples too: the container's duration can be off by an AAC frame
        # (encoder delay), the decoded audio is what plays
        af = [f"silencedetect=n={SILENCE_NOISE}:d={SILENCE_MIN}"] if check_silence else []
        cmd += ["-af", ",".join(af + ["astats=metadata=0"])]
    cmd += ["-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    log = p.stderr
    rate = _float(_probe(path, "a:0", "sample_rate"))
    samples = parse_samples(log)
    if samples and rate:
        r.audio_container, r.audio = r.audio, samples / rate
    if check_silence:
        r.silences = outside(parse_silences(log, r.audio or None), allow_silence or [])
    errs = [ln for ln in log.splitlines() if _is_error(ln)]
    if p.returncode != 0 and not errs:
        errs = [f"ffmpeg exited with {p.returncode}"]
    r.decode_errors = "\n".join(errs)
    return r


def _is_error(line: str) -> bool:
    return any(tag in line for tag in ("[error]", "[fatal]", "[panic]"))


VERIFY_FILE = "verify.json"


def record(work: str, rep: Report) -> None:
    """Remember the last verification of each file in <work>/verify.json (read by the web UI)."""
    import json
    import os
    import time
    path = os.path.join(work, VERIFY_FILE)
    try:
        data = json.load(open(path))
    except (OSError, ValueError):
        data = {}
    key = os.path.relpath(os.path.abspath(rep.path), os.path.dirname(os.path.abspath(work)))
    data[key] = {"ok": rep.ok, "video": round(rep.video, 3), "audio": round(rep.audio, 3),
                                       "problems": rep.problems, "checked": time.time()}
    tmp = path + ".tmp"
    json.dump(data, open(tmp, "w"), ensure_ascii=False, indent=1)
    os.replace(tmp, path)
