# legacy/ — scripts de producción (referencia, no se importan)

Scripts usados para editar los streams del 8 al 19 de noviembre de 2026, después de la v0.1 del
paquete. Tienen funciones que el paquete aún no tiene. Sirven como **especificación ejecutable**
para portar a `streamcut/` (ver `CLAUDE.md`). Tienen rutas y constantes hardcodeadas: no los uses tal cual.

| Archivo | Qué hace | Portar a |
|---|---|---|
| `transcribe_chunks.py` | faster-whisper por bloques de 15 min, audio como numpy | `transcribe.py` |
| `clips_config_and_corrections.py` | define clips (`segs`, `keep`, `hook`, `blur_ranges`) y corrige palabras (mapa global, parches por tiempo, borrados) | `config.py` + `subtitles.py` |
| `vertical_clip_mc8.py` | render vertical: layouts S/Z/G/C, auto-layout por mic, hook, censura, `game_subs`, `mask_band`, `no_full_game`, cam-mode con `faces.json` | `vertical.py` |
| `concat_clips.py` | une clips ya renderizados (respaldo para compilados) | `vertical.py` |
| `summary_build_edl.py` | arma el EDL del resumen: capítulos, tighten, J-cuts, transiciones, stickers, SFX, pop-ups, zoom, meme, censura, ASS | `summary/plan.py` |
| `summary_render_v4.py` | corta / codifica / une capítulos del resumen (con `BLUR`) | `summary/render.py` |
| `summary_fcpxml.py` | exporta el EDL a FCPXML 1.10 (VOD, mezcla, SFX, títulos, marcadores) | `summary/fcpxml.py` |
| `fcpxml_subset_1_10.dtd` | DTD para validar el FCPXML con `xmllint` | `tests/` |

Uso histórico: `summary_build_edl.py WORDS.json OUT_edl.json` (nube) →
`summary_render_v4.py cut|encode EDL SRC ASSETS WORK CH` por capítulo → `final` (Mac).
