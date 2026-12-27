"""Face detection: YuNet (`cv2.FaceDetectorYN`, OpenCV >= 4.5.4, including OpenCV 5).

OpenCV 5 dropped the Haar cascades (`cv2.CascadeClassifier`) this module used before, so `streamcut faces`
and camera-only clips failed with "module 'cv2' has no attribute 'CascadeClassifier'". YuNet is a small
ONNX model (opencv_zoo, MIT licence) kept in ~/.streamcut/models/ — downloaded once, never in the repo.
The Haar cascade is still used as a fallback when YuNet is not available (old OpenCV 4.x).
"""
from __future__ import annotations

import glob
import os
import tempfile
import urllib.request

import numpy as np

from .config import HOME
from .media import ffmpeg

MODEL_NAME = "face_detection_yunet_2023mar.onnx"
MODEL_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/" + MODEL_NAME)
MODELS_DIR = os.path.join(HOME, "models")


def model_path(download: bool = True) -> str:
    """Path of the YuNet model, downloading it to ~/.streamcut/models the first time."""
    path = os.path.join(MODELS_DIR, MODEL_NAME)
    if os.path.exists(path) or not download:
        return path
    os.makedirs(MODELS_DIR, exist_ok=True)
    tmp = path + ".part"
    try:
        urllib.request.urlretrieve(MODEL_URL, tmp)
        os.replace(tmp, path)
    except OSError as e:
        raise RuntimeError(f"could not download the face model ({e}). Download {MODEL_URL} by hand and put it "
                           f"in {MODELS_DIR}/") from None
    return path


class FaceDetector:
    """Biggest face in a BGR image: `detect(img) -> (cx, cy, w, h)` in that image's pixels, or None."""

    def __init__(self, score: float = 0.6):
        import cv2
        try:                                   # OpenCV 5's DNN engine warns about targets on every model
            cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        except AttributeError:
            pass
        self.cv2 = cv2
        self.score = score
        self.size = None
        self.yn = None
        self.casc = None
        if hasattr(cv2, "FaceDetectorYN"):
            self.yn = cv2.FaceDetectorYN.create(model_path(), "", (320, 320), score)
        elif hasattr(cv2, "CascadeClassifier"):
            self.casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        else:
            raise RuntimeError("this OpenCV has neither FaceDetectorYN nor CascadeClassifier")

    def detect(self, img: np.ndarray):
        h, w = img.shape[:2]
        if self.yn is not None:
            if self.size != (w, h):
                self.yn.setInputSize((w, h))
                self.size = (w, h)
            _, faces = self.yn.detect(img)
            if faces is None or not len(faces):
                return None
            x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])[:4]
            return (float(x + fw / 2), float(y + fh / 2), float(fw), float(fh))
        g = self.cv2.cvtColor(img, self.cv2.COLOR_BGR2GRAY)
        faces = self.casc.detectMultiScale(g, 1.1, 5, minSize=(max(20, w // 16), max(20, h // 16)))
        if not len(faces):
            return None
        x, y, fw, fh = max(faces, key=lambda r: r[2] * r[3])
        return (float(x + fw / 2), float(y + fh / 2), float(fw), float(fh))


def detect(src: str, segs: list, fps: float = 3.0) -> dict:
    """Return {time: face_center_x} in canvas pixels (2560 wide) for frames sampled in `segs`."""
    import cv2

    det = FaceDetector()
    out: dict = {}
    for a, b in segs:
        with tempfile.TemporaryDirectory() as d:
            ffmpeg("-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, "-vf", f"fps={fps},scale=640:360",
                   "-q:v", "5", os.path.join(d, "%04d.jpg"))
            for fn in sorted(glob.glob(os.path.join(d, "*.jpg"))):
                n = int(os.path.basename(fn)[:4])
                f = det.detect(cv2.imread(fn))
                if f:
                    out[round(a + (n - 0.5) / fps, 2)] = round(f[0] * 4, 1)
    return out


def crop_x(faces: dict, a: float, b: float, crop_w: int, default: int, canvas_w: int = 2560) -> int:
    """Left edge of a crop_w-wide crop centred on the median face position inside [a, b]."""
    xs = [v for t, v in faces.items() if a - 0.3 <= float(t) <= b + 0.3]
    if not xs:
        return default
    cx = float(np.median(xs))
    return int(min(max(cx - crop_w / 2, 0), canvas_w - crop_w)) // 2 * 2


def smooth_track(times, values, n_frames: int, bounds: list, fps: int = 60, sigma_s: float = 0.23,
                 default: float = 0.0) -> np.ndarray:
    """Per-frame track from sparse detections: `times` (output seconds) -> `values`, interpolated to every
    frame and smoothed with a gaussian of `sigma_s` **inside each piece** (`bounds` = [(f0, f1), ...] frame
    ranges of the cuts), so the framing never drifts across a cut. Pieces without detections get the
    nearest detection, or `default`."""
    out = np.full(n_frames, float(default))
    if not len(times):
        return out
    times, values = np.asarray(times, float), np.asarray(values, float)
    sig = sigma_s * fps
    rad = int(3 * sig)
    k = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sig) ** 2)
    k /= k.sum()
    for f0, f1 in bounds:
        if f1 <= f0:
            continue
        t = np.arange(f0, f1) / fps
        inside = (times >= f0 / fps - 0.05) & (times < f1 / fps + 0.05)
        if inside.any():
            raw = np.interp(t, times[inside], values[inside])
        else:
            raw = np.full(len(t), values[np.argmin(np.abs(times - t.mean()))])
        out[f0:f1] = np.convolve(np.pad(raw, rad, mode="edge"), k, "valid")
    return out
