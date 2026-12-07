"""Audio of one cut: the OBS mix, or — where copyrighted music plays (in-game radio, YouTube) —
the microphone track plus the game track turned down.

OBS records the mix (`audio_mix_track`) and, separately, the game (`audio_game_track`) and the
microphone alone (`audio_mic_track`); the mix is their sum. Inside `music_ranges` (VOD time) the cut
is rebuilt as mic + game at `music_duck_db`, with short ramps, so the voice is untouched and the
music is gone. Outside those ranges the cut keeps the plain mix.
"""
from __future__ import annotations

S16 = "aformat=sample_fmts=s16:sample_rates=48000:channel_layouts=stereo"
FLT = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"


def db_to_gain(db: float) -> float:
    return 10 ** (db / 20)


def duck_expr(windows, gain: float, ramp: float = 0.15) -> str:
    """ffmpeg `volume` expression (piece-local time t): 1 outside the windows, `gain` inside, with
    linear ramps of `ramp` seconds at both edges. Commas are escaped for a filtergraph."""
    def depth(s, e):
        return f"clip(min((t-{s:.3f})/{ramp}\\,({e:.3f}-t)/{ramp})\\,0\\,1)"
    terms = [depth(s, e) for s, e in windows]
    d = terms[0]
    for t in terms[1:]:
        d = f"max({d}\\,{t})"
    return f"1-{1 - gain:.4f}*{d}"


def fades(dur: float, first: bool, last: bool) -> str:
    out = ""
    if first:
        out += ",afade=t=in:d=0.015"
    if last:
        out += f",afade=t=out:st={max(dur - 0.025, 0):.3f}:d=0.025"
    return out


def piece_audio(windows, dur: float, mix: int, game: int, mic: int, duck_db: float = -30.0,
                first: bool = True, last: bool = True) -> list[str]:
    """ffmpeg arguments for the audio of one cut (input 0, already seeked to the cut).

    No windows -> `-map 0:a:<mix> -af ...` (plain mix). With windows -> a filter_complex that mixes
    mic + ducked game and maps its output `[aout]`."""
    if not windows:
        return ["-map", f"0:a:{mix}", "-af", S16 + fades(dur, first, last)]
    g = f"volume='{duck_expr(windows, db_to_gain(duck_db))}':eval=frame"
    graph = (f"[0:a:{game}]{FLT},{g}[g];[0:a:{mic}]{FLT}[m];"
             f"[g][m]amix=inputs=2:normalize=0:duration=first,{S16}{fades(dur, first, last)}[aout]")
    return ["-filter_complex", graph, "-map", "[aout]"]


def loudnorm(fmt: str = "fltp", i: float = -14, tp: float = -1.5, lra: float | None = 11) -> str:
    """Loudness normalisation that keeps timestamps and the channel layout in every ffmpeg version:
    `aformat` right after the second `aresample` (ffmpeg 4.4 otherwise fails to pick a channel layout
    before `asetpts`), and `asetpts=N/SR/TB` (ffmpeg >= 7 shifts loudnorm's timestamps ~0.1 s)."""
    ln = f"loudnorm=I={i}:TP={tp}" + (f":LRA={lra}" if lra is not None else "")
    return (f"{ln},aresample=48000,aformat=sample_fmts={fmt}:sample_rates=48000:channel_layouts=stereo,"
            f"asetpts=N/SR/TB")


def exact_length(dur: float) -> str:
    """Pad with silence then cut, so the audio lasts exactly `dur` (the AAC encoder and loudnorm can
    otherwise end it a frame early). Never `-shortest` (rule 4)."""
    return f"apad,atrim=duration={dur:.6f}"


def _norm(text: str) -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


SFX_EXT = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac")


def find_sfx(name: str, dirs) -> str:
    """Path of the sound effect `name`: `name.*` or `sfx_name.*` in the first folder that has it, else the
    one file whose name contains all the words of `name` (case, accents and punctuation ignored), so a
    creator's folder of downloaded effects ("Vine boom sound effect.mp3") works as it is: "vine boom"."""
    import glob
    import os
    dirs = [os.path.expanduser(d) for d in dirs if d]
    for d in dirs:
        hits = sorted(glob.glob(os.path.join(d, f"{name}.*")) + glob.glob(os.path.join(d, f"sfx_{name}.*")))
        hits = [h for h in hits if h.lower().endswith(SFX_EXT)]
        if hits:
            return hits[0]
    words = _norm(name).split()
    for d in dirs:
        if not os.path.isdir(d):
            continue
        files = [f for f in sorted(os.listdir(d)) if f.lower().endswith(SFX_EXT)]
        hits = [f for f in files if all(w in _norm(os.path.splitext(f)[0]).split() for w in words)]
        if len(hits) == 1:
            return os.path.join(d, hits[0])
        if len(hits) > 1:
            raise ValueError(f"sound effect '{name}' is ambiguous in {d}: {hits}")
    raise FileNotFoundError(f"sound effect '{name}' not found in {dirs}")


def sfx_mix(main: str, events, first_input: int) -> tuple:
    """Filtergraph lines mixing sound effects over the stream labelled `main`.
    `events`: [(t, vol, trim)] in output time, one per extra input starting at `first_input`.
    Returns (lines, label of the mixed stream)."""
    lines, labels = [], [f"[{main}]"]
    for k, (t, vol, trim) in enumerate(events):
        chain = FLT
        if trim:
            chain += f",atrim=duration={trim},afade=t=out:st={max(trim - 0.35, 0):.2f}:d=0.35"
        ms = int(max(t, 0) * 1000)
        chain += f",volume={vol},adelay={ms}|{ms}"
        lines.append(f"[{first_input + k}:a]{chain}[fx{k}]")
        labels.append(f"[fx{k}]")
    if not events:
        return lines, main
    lines.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,alimiter=limit=0.95[mixfx]")
    return lines, "mixfx"
