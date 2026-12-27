# Perfil de creador

**Español** · [English](CREATOR.en.md)

streamcut, su servidor MCP y la skill editorial son iguales para todos. Lo que es de cada creador vive
en `~/.streamcut/creator.json` (o en el archivo que indique `$STREAMCUT_CREATOR`), nunca en el código:

| Campo | Qué es | Por defecto |
|---|---|---|
| `language` | Idioma en que hablas en el stream (código de Whisper: `es`, `en`, ...) | se detecta solo |
| `ui_language` | Idioma de los textos que escribe streamcut (marcadores, nombres de trabajos) y de la página web: `en` / `es` | `en` |
| `audience`, `platforms` | Quién te ve, dónde publicas los clips | — / TikTok, Reels, Shorts |
| `clips_root` | Carpeta con una subcarpeta por stream | `~/Videos/streamcut` |
| `folder_pattern` | Nombre de la carpeta de cada stream: `{date}`, `{game}`, `{n}`, `{theme}` | `{date} {theme}` |
| `summary_file`, `editable_name` | Nombres del video resumen / del proyecto editable (`{date}`) | `Summary {date}.mp4` / `Summary {date} (editable)` |
| `obs_profile` | Perfil de escena de OBS por defecto (`streamcut profile`) | — |
| `clip_length` | Duración buscada de los clips, en segundos | `[40, 65]` |
| `title_style`, `title_examples` | Cómo deben sonar los títulos, con ejemplos | — |
| `description_style`, `hashtags` | Texto que se publica con cada clip | — |
| `editorial_notes` | Qué funcionó o no en tu canal; el agente lo sigue por encima de los consejos generales | — |
| `corrections_map` | Palabras que la transcripción escribe mal → bien; se aplica después de cada transcripción | `{}` |
| `style` | Estilo de los clips verticales: `classic` o `v04` (tarjeta / cara, una palabra a la vez) | `classic` |
| `handle` | Nombre del canal junto a la cámara en los clips v04 (`""` = ninguno) | `""` |
| `handle_mode` | `tag`: gafete que aparece en el primer corte a la cara y al final; `fixed`: pastilla todo el clip (como en v0.4); `off` | `tag` |
| `handle_seconds`, `handle_outro` | Cuánto se queda el gafete al aparecer; si vuelve a salir los últimos 2 s | `3.5` / `true` |
| `handle_color`, `accent_color` | Colores del v04 (RGB): la pastilla; palabras clave y tarjetas de chat | morado / amarillo |
| `key_words` | Palabras que siempre salen en el color de acento en los subtítulos v04 / v05 | `[]` |
| `summary_style` | Estilo del resumen horizontal: `classic` (subtítulos karaoke, stickers) o `v05` (tarjeta de cámara con las palabras, tarjetas de chat, títulos de capítulo; sin stickers) | `classic` |
| `summary_titles` | Resumen v05: número y título al inicio de cada capítulo (el spec puede cambiarlo con `chapter_titles`) | `true` |
| `caption_mode` | Clips v04: `face` (la palabra en el pecho, siguiendo la cabeza, dentro de la tarjeta o del área de la cara) o `fixed` (posición fija, como v0.4) | `face` |
| `game_view` | Clips v04: `crop` (recortes 9:16 del juego) o `fit` (el cuadro completo del stream debajo de la cara, para reacciones); cada clip puede cambiarlo | `crop` |
| `framing` | Clips v04: `stream` (caja de la facecam + juego) o `vlog` (videos sin facecam: vlogs, podcasts con una cámara; recorte 9:16 que sigue la cara en todo el cuadro); cada clip puede cambiarlo | `stream` |
| `handles` | Otros nombres de canal que un clip puede usar con `"handle": "<clave>"`, p. ej. para un clip que va a otra plataforma: `{"youtube": {"text": "@tucanal", "color": [255, 0, 0], "icon": "~/ruta/logo.png", "border": null}}` (`border`: color del borde, `null` = sin borde; por defecto blanco). `icon`: un PNG tuyo (p. ej. el logo oficial de la plataforma), `"none"` (solo texto) o nada (el globo de siempre) | `{}` |
| `sfx_dir` | Carpeta con tus efectos de sonido (los clips y el resumen los buscan ahí por las palabras del nombre: `vine boom` → "Vine boom sound effect.mp3") | — |
| `handle_sfx` / `handle_sfx_vol` | Efecto cuando aparece el gafete del canal (p. ej. `pop`) y su volumen | — / `0.5` |
| `vods_root` | Carpeta con tus grabaciones (si no, la de los VODs de tus proyectos) | — |
| `archive_root` | Carpeta en tu disco de archivo donde van los streams terminados, por mes (`streamcut archive`) | — |
| `archive_month_pattern` | Nombre de la carpeta de cada mes en el archivo: `{yyyy}`, `{mm}`, `{month_name}` (en el idioma de `ui_language`) | `{yyyy}-{mm}` |
| `month_names` | Otros nombres de mes para `{month_name}` (12) | — |
| `storage_warn_gb` | `streamcut storage` avisa cuando el disco de los streams tiene menos espacio libre que esto (GB) | `60` |

```bash
streamcut creator                                  # muéstralo (y lo que todavía falta)
streamcut creator --set language=es "folder_pattern={date} {theme}" 'hashtags=["#shorts"]'
```

`STREAMCUT_HOME=/otra/carpeta` cambia dónde vive todo lo de `~/.streamcut/` (perfil de creador, perfiles de OBS,
modelos); `STREAMCUT_CREATOR=/ruta/perfil.json` cambia solo el perfil de creador.

Con el servidor MCP lo hace el agente: `creator_profile()` le dice qué falta, te lo pregunta en un
mensaje y guarda las respuestas con `save_creator_profile`. Ejemplos:
`examples/creators/streamer-es.json`, `examples/creators/streamer-en.json`.

`tests/test_generic.py` se encarga de que streamcut siga siendo de uso general: falla si los datos
personales de un creador (nombres, carpetas, frases, juegos, cifras del canal) aparecen en el paquete,
la skill o la documentación que se distribuye con ellos.
