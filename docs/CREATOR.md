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
| `handle` | Nombre del canal en una pastilla durante todo el clip v04 (`""` = ninguno) | `""` |
| `handle_color`, `accent_color` | Colores del v04 (RGB): la pastilla; palabras clave y tarjetas de chat | morado / amarillo |
| `key_words` | Palabras que siempre salen en el color de acento en los subtítulos v04 | `[]` |

```bash
streamcut creator                                  # muéstralo (y lo que todavía falta)
streamcut creator --set language=es "folder_pattern={date} {theme}" 'hashtags=["#shorts"]'
```

Con el servidor MCP lo hace el agente: `creator_profile()` le dice qué falta, te lo pregunta en un
mensaje y guarda las respuestas con `save_creator_profile`. Ejemplos:
`examples/creators/streamer-es.json`, `examples/creators/streamer-en.json`.

`tests/test_generic.py` se encarga de que streamcut siga siendo de uso general: falla si los datos
personales de un creador (nombres, carpetas, frases, juegos, cifras del canal) aparecen en el paquete,
la skill o la documentación que se distribuye con ellos.
