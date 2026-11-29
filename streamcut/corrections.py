"""Transcript corrections, kept in `_trabajo/corrections.json` and applied to the original words.

    {"map":     {"Veltacón": "ve al tacón", "botado": "votado", "Lady's night": "Ladies Night"},
     "patches": [[1215.8, "la", ""], [6154.5, "llegamos", "lleguemos"]],
     "delete":  [[2400.0, 2405.5]],
     "insert":  [[3010.0, 3016.5, "Alex dice: ve al tacón por favor"]]}

* map: word or phrase (case-insensitive, punctuation ignored) -> replacement; "" deletes it. The
  replacement may have several words (times are spread over the original ones). Punctuation around
  the original (¿ ¡ at the start, . , ? ! at the end) is kept.
* patches: [time, word, replacement] for one occurrence (the word starting within 0.06 s of time).
* delete: [start, end] — words starting in that range are removed.
* insert: [start, end, text] — whatever was said in that range is replaced by `text` (e.g. the
  streamer reading the chat), times spread evenly.

The original transcript is saved once as `words (sin correcciones).json`; every apply starts from it,
so applying the same corrections twice gives the same result.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata

ORIGINAL = "words (sin correcciones).json"
FILE = "corrections.json"
_LEAD = "¿¡\"'«("
_TRAIL = ".,;:!?…\"'»)"


def _key(w: str) -> str:
    t = unicodedata.normalize("NFC", w.strip(_LEAD + _TRAIL + " ")).lower()
    return t


def join_numbers(words: list) -> list:
    """Whisper splits thousands: "5" ".000" -> "5000" (also "1" ",500", and chains of them)."""
    out: list = []
    for w in words:
        prev = out[-1] if out else None
        m = re.fullmatch(r"[.,](\d{3})([.,;:!?…]*)", w["w"])
        if prev and m and re.fullmatch(r"\d+", prev["w"]):
            prev = dict(prev, w=prev["w"] + m.group(1) + m.group(2), e=w["e"])
            out[-1] = prev
            continue
        out.append(dict(w))
    return out


def _spread(text: str, s: float, e: float) -> list:
    toks = text.split()
    if not toks:
        return []
    step = max(e - s, 0.01 * len(toks)) / len(toks)
    return [{"w": t, "s": round(s + k * step, 3), "e": round(s + (k + 1) * step, 3)} for k, t in enumerate(toks)]


def _replace(group: list, text: str) -> list:
    """Words of `group` -> words of `text` over the same time, keeping the outer punctuation."""
    first, last = group[0]["w"], group[-1]["w"]
    lead = first[: len(first) - len(first.lstrip(_LEAD))]
    trail = last[len(last.rstrip(_TRAIL)):]
    new = _spread(text, group[0]["s"], group[-1]["e"])
    if new:
        new[0]["w"] = lead + new[0]["w"]
        new[-1]["w"] = new[-1]["w"] + trail
    return new


def apply(words: list, corr: dict) -> list:
    words = join_numbers(words)
    for t0, t1 in corr.get("delete", []):
        words = [w for w in words if not t0 <= w["s"] < t1]
    for t, old, new in corr.get("patches", []):
        for i, w in enumerate(words):
            if abs(w["s"] - t) < 0.06 and _key(w["w"]) == _key(old):
                words[i:i + 1] = _replace([w], new)
                break
    phrases = sorted(((k.split(), v) for k, v in corr.get("map", {}).items()), key=lambda kv: -len(kv[0]))
    if phrases:
        out, i = [], 0
        while i < len(words):
            for toks, new in phrases:
                n = len(toks)
                if [_key(w["w"]) for w in words[i:i + n]] == [_key(t) for t in toks]:
                    out += _replace(words[i:i + n], new)
                    i += n
                    break
            else:
                out.append(words[i])
                i += 1
        words = out
    for t0, t1, text in corr.get("insert", []):
        words = [w for w in words if not t0 <= w["s"] < t1] + _spread(text, t0, t1)
        words.sort(key=lambda w: w["s"])
    return [w for w in words if w["w"].strip()]


def merge(old: dict, new: dict) -> dict:
    """Add `new` corrections to `old` (map entries replace, lists append without duplicates)."""
    out = {"map": dict(old.get("map", {})), "patches": list(old.get("patches", [])),
           "delete": list(old.get("delete", [])), "insert": list(old.get("insert", []))}
    out["map"].update(new.get("map") or {})
    for k in ("patches", "delete", "insert"):
        for item in new.get(k) or []:
            item = list(item)
            if item not in out[k]:
                out[k].append(item)
    return out


def load(work: str) -> dict:
    try:
        return json.load(open(os.path.join(work, FILE)))
    except (OSError, ValueError):
        return {}


def original_path(work: str) -> str:
    return os.path.join(work, ORIGINAL)


def fix(work: str, new: dict | None = None) -> dict:
    """Add corrections (if any) and rewrite words.json from the original. Returns a summary."""
    words_path = os.path.join(work, "words.json")
    orig = original_path(work)
    if not os.path.exists(orig):
        if not os.path.exists(words_path):
            raise FileNotFoundError("no transcript yet: run transcribe first")
        _copy(words_path, orig)
    corr = merge(load(work), new or {})
    _dump(corr, os.path.join(work, FILE))
    before = json.load(open(orig))
    after = apply(before, corr)
    _dump(after, words_path)
    changed = _diff(before, after)
    return {"words": len(after), "changed": len(changed), "examples": changed[:12],
            "corrections": {k: len(v) for k, v in corr.items()}}


def _diff(before: list, after: list) -> list:
    a = {round(w["s"], 2): w["w"] for w in before}
    out = []
    for w in after:
        old = a.get(round(w["s"], 2))
        if old != w["w"]:
            out.append({"t": round(w["s"], 2), "before": old, "after": w["w"]})
    return out


def _copy(src: str, dst: str) -> None:
    with open(src, "rb") as f, open(dst, "wb") as g:
        g.write(f.read())


def _dump(obj, path: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1 if path.endswith(FILE) else None)
    os.replace(tmp, path)
