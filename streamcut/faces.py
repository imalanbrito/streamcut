"""Face tracking for camera-only scenes (OpenCV Haar cascade, OpenCV 4.x)."""
from __future__ import annotations

import glob
import os
import tempfile

import numpy as np

from .media import ffmpeg


def detect(src: str, segs: list, fps: float = 3.0) -> dict:
    """Return {time: face_center_x} in canvas pixels (2560 wide) for frames sampled in `segs`."""
    import cv2  # opencv-python-headless < 5 (Haar cascades)

    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    out: dict = {}
    for a, b in segs:
        with tempfile.TemporaryDirectory() as d:
            ffmpeg("-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, "-vf", f"fps={fps},scale=640:360",
                   "-q:v", "5", os.path.join(d, "%04d.jpg"))
            for fn in sorted(glob.glob(os.path.join(d, "*.jpg"))):
                n = int(os.path.basename(fn)[:4])
                g = cv2.cvtColor(cv2.imread(fn), cv2.COLOR_BGR2GRAY)
                faces = casc.detectMultiScale(g, 1.1, 5, minSize=(50, 50))
                if len(faces):
                    x, y, w, h = max(faces, key=lambda r: r[2] * r[3])
                    out[round(a + (n - 0.5) / fps, 2)] = round(float(x + w / 2) * 4, 1)
    return out


def crop_x(faces: dict, a: float, b: float, crop_w: int, default: int, canvas_w: int = 2560) -> int:
    """Left edge of a crop_w-wide crop centred on the median face position inside [a, b]."""
    xs = [v for t, v in faces.items() if a - 0.3 <= float(t) <= b + 0.3]
    if not xs:
        return default
    cx = float(np.median(xs))
    return int(min(max(cx - crop_w / 2, 0), canvas_w - crop_w)) // 2 * 2
