#!/usr/bin/env python3
"""Chunked faster-whisper transcription (low memory). args: wav outdir model [chunk_sec]"""
import json, sys, time, wave, os, numpy as np
from faster_whisper import WhisperModel
wav, outdir, mname = sys.argv[1:4]; CH = int(sys.argv[4]) if len(sys.argv) > 4 else 1200
w = wave.open(wav); sr = w.getframerate(); N = w.getnframes(); dur = N / sr
model = WhisperModel(mname, device="cpu", compute_type="int8", cpu_threads=2)
words = []; t0 = time.time()
ft = open(f"{outdir}/segments.txt", "w")
off = 0.0
while off < dur:
    a = max(0.0, off - 2.0)  # small overlap
    w.setpos(int(a * sr)); n = int(min(CH + 2.0, dur - a) * sr)
    x = np.frombuffer(w.readframes(n), np.int16).astype(np.float32) / 32768
    segs, info = model.transcribe(x, language="es", word_timestamps=True, vad_filter=True,
                                  beam_size=1, condition_on_previous_text=False)
    for s in segs:
        st = s.start + a
        if st < off - 0.2 and off > 0: continue
        if st >= off + CH: continue
        h, r = divmod(int(st), 3600); m, sec = divmod(r, 60)
        ft.write(f"[{h}:{m:02d}:{sec:02d}] {s.text.strip()}\n"); ft.flush()
        for wd in (s.words or []):
            words.append({"w": wd.word.strip(), "s": round(wd.start + a, 3), "e": round(wd.end + a, 3)})
    off += CH
    json.dump(words, open(f"{outdir}/words.json", "w"), ensure_ascii=False)
    open(f"{outdir}/progress.txt", "w").write(f"{min(off,dur):.0f}/{dur:.0f}s audio, {time.time()-t0:.0f}s elapsed\n")
open(f"{outdir}/DONE", "w").write("ok")
