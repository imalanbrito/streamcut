# Cambios

**Español** · [English](CHANGELOG.en.md)

Todos los cambios importantes. Las versiones siguen las etapas de [docs/ROADMAP.md](docs/ROADMAP.md).

## [Sin publicar]

## [0.8.0] — 2026-12-27

Reúne todo lo hecho desde la 0.4.0 (etapas v0.4.1 a v0.7), los videos sin facecam y una revisión general del código.

### Agregado
- **Videos sin facecam** (vlogs, podcasts con una cámara): `framing: "vlog"` por clip o en el perfil de creador hace un
  recorte 9:16 que sigue la cara en todo el cuadro; `wide_ranges` muestra el 16:9 completo en esos tramos y
  `content_box` limita el recorte (p. ej. para dejar fuera subtítulos ya quemados).
- **Varios nombres de canal** (`handles` en el perfil): un clip elige el suyo con `"handle": "<clave>"`, con su color,
  borde e ícono, para publicarlo en otra plataforma.
- **Vista completa en los clips v04** (`game_view: "fit"` por clip o en el perfil de creador): la cara arriba y el
  cuadro completo del stream 16:9 a todo lo ancho, para reacciones a tráileres y shows; en ese panel se difuminan
  la cámara chica de la escena, el contador y el chat.
- **Aviso cuando el perfil de OBS no coincide con el VOD**: al abrir un proyecto nuevo se revisa que la caja de la
  facecam del perfil siga los bordes del overlay de esa grabación (12 cuadros, ~5 s); si no, `layout_warning`
  sugiere el perfil guardado que sí coincide. Tool nueva `set_layout(name)` para cambiarlo sin editar archivos.
- **Almacenamiento y archivo**: `streamcut storage` / `storage_status` dicen cuánto espacio queda, cuánto ocupa
  cada stream por mes y si ya está en el disco de archivo; `streamcut archive` / `archive_streams` copian los
  streams terminados y sus VODs a `archive_root/<mes>/…` (perfil: `archive_root`, `archive_month_pattern`,
  `storage_warn_gb`), revisan cada archivo y solo borran lo local si lo pides y todo coincide; se puede retomar y
  actualiza lo que cambió. `streamcut restore` / `restore_stream` lo traen de vuelta.
- **Cambios de escena dentro de un stream**: cada segmento se revisa (YuNet, 2 cuadros por segundo, guardado en
  `_trabajo/scenes.json`). En una escena de **solo cámara** los clips v04 muestran la cámara a pantalla completa
  siguiendo la cara (sin negro alrededor) y el resumen v05 también; con la **cámara apagada o vacía** se muestra el
  juego sin la tarjeta de cámara. `add_clip`, `list_clips`, `preview_range` y `plan_summary` avisan por segmento
  antes de renderizar; `scene_check: false` lo desactiva en un clip o en el spec.
- **Estilo v05 del resumen horizontal** (`summary_style: "v05"` en el perfil de creador o `"style": "v05"` en
  el spec): la cámara como tarjeta 4:3 redondeada con borde blanco y sombra que tapa la cámara de la escena y
  sigue tu cara; crece en las reacciones (`face_ranges`); una palabra a la vez sobre el pecho, dentro de la
  tarjeta; tarjetas de chat (`chat_cards`); título de cada capítulo; contador de espectadores por capítulo
  (`"viewer_count": true`); blanco y negro (`bw_ranges`). Sin stickers de texto. Se compone cada tramo antes
  de las transiciones. Los proyectos editables lo marcan con marcadores.
- `STREAMCUT_HOME` cambia la carpeta `~/.streamcut`, y una guía para hacer forks en `CONTRIBUTING.md`.
- Perfil de OBS: `summary_card`, el recuadro de la tarjeta de cámara del resumen.

### Cambiado
- **El usuario del canal en los clips v04 ahora es un gafete** pegado a la cámara (más chico) que aparece en
  el primer corte a la cara durante 3.5 s y otra vez los últimos 2 s, y le cede el lugar a las tarjetas de
  chat. Perfil: `handle_mode` (`tag` / `fixed` / `off`), `handle_seconds`, `handle_outro`; por clip,
  `"handle": false`.
- La documentación está primero en español (`*.md`), con versiones en inglés (`*.en.md`).

### Corregido
- **Pausas cortas que `verify` rechazaba**: en un stream sin audio del juego, una pausa de ~0.7 s entre dos
  palabras quedaba en silencio y el clip o el resumen no pasaban la verificación. Ahora, fuera de los tramos
  `keep`, cada pausa de 0.45 s o más se compara con la mezcla del VOD y se corta si ahí no suena nada.
  `streamcut summary plan` acepta `--src` (el VOD) para hacerlo también en el resumen.
- **Clips que se perdían** cuando el agente llamaba varias herramientas a la vez (12 `add_clip` simultáneos dejaban
  uno). Lo mismo con `verify.json`, `jobs.json`, `scenes.json` y `project.json`. Un trabajo ya no se puede lanzar
  dos veces a la vez.
- Renders que fallaban en carpetas con apóstrofos, comas, corchetes, dos puntos o punto y coma en el nombre.
- Un render que falla ya no destruye el video anterior, y sus temporales se borran también en el resumen.
- `creator.json` o `corrections.json` con un error de sintaxis se sobrescribían al guardar: ahora se avisa.
- `transcribe` por MCP usaba español aunque el perfil dijera otro idioma.
- Una transcripción interrumpida dos veces después de corregir palabras perdía bloques; una extracción del
  micrófono interrumpida se tomaba por completa.
- `update_clip` no aceptaba `h:mm:ss` en `sfx` ni en `sub_from`.
- FCPXML inválido con comillas en un título o espacios en el nombre de un efecto; los subtítulos llevan el idioma del
  creador (antes siempre español).
- Un proyecto hecho aquí con un VOD que solo está en el disco de archivo ya no cuenta ese VOD como copia local: sin
  `vods_root` en el perfil, `archive --delete` podía borrar el original del disco.
- Archivar en un disco exFAT o NTFS: los nombres con acentos ya no se dan por faltantes, y los archivos `._*` de macOS
  ya no interrumpen la reescritura de los proyectos editables.
- `fix_words` ya no reporta como cambiadas dos palabras que empiezan en el mismo instante.
- `restore` se niega a sobrescribir trabajo local más nuevo que el archivo, y `archive --delete` no borra un stream
  que cambió mientras se copiaba.
- Los errores de ffmpeg dicen qué falló, no solo el código de salida.
- Página web: un clip que cambia mientras se reproduce ya no se queda viejo, no se mezclan dos
  streams al cambiar rápido, y solo responde a `127.0.0.1` / `localhost`.

## [0.4.0] — 2026-12-04

### Agregado
- **Estilo vertical v04** (`style: "v04"` en el perfil de creador o por clip), junto al clásico:
  - dos encuadres: **tarjeta** (el juego llena el cuadro y la cámara va encima como tarjeta
    redondeada) y **cara** (la cara, siguiendo tu rostro, arriba y una franja de juego abajo), con un
    pequeño acercamiento en cada cambio;
  - subtítulos de una palabra a la vez con rebote, y palabras clave en un color de acento
    (`key_words` por clip y en el perfil);
  - **tarjetas de chat** (`chat_cards`): mensajes del chat dibujados como tarjetas, nunca con el
    nombre de usuario;
  - el `handle` del creador en una pastilla, tramos en blanco y negro (`bw_ranges`), el contador de
    espectadores y el desenfoque en ambos encuadres;
  - `face_ranges` para elegir a mano el encuadre de cara. Sin él, el encuadre sigue a quien habla.
- Seguimiento de cara con **YuNet** (`cv2.FaceDetectorYN`): 10 fps sobre el recuadro de la cámara,
  suavizado dentro de cada corte. El modelo se descarga una vez a `~/.streamcut/models/`.
- Resumen: `blur_chat` desenfoca el chat de la escena (campo `chat` del perfil de OBS) y agrega un
  marcador por capítulo en los proyectos editables.
- `streamcut --version`. Sin `--layout`, los comandos usan el `obs_profile` del perfil de creador.
- Documentación: [guía para agentes de IA](docs/AGENT-GUIDE.md), `AGENTS.md`, guía para contribuir y
  tests automáticos en GitHub.

### Corregido
- Seguimiento de cara con **OpenCV 5** (`module 'cv2' has no attribute 'CascadeClassifier'`). Las
  cascadas Haar quedan solo como respaldo para OpenCV 4 viejo, y se quitó el límite `<5`.
- El render clásico sin pista de micrófono ya no truena: usa la pantalla dividida y avisa.

## [0.3.1] — 2026-11-30

### Agregado
- **Uso general**: un perfil de creador (`~/.streamcut/creator.json`, `streamcut creator`, MCP
  `creator_profile` / `save_creator_profile`) guarda todo lo personal, y la skill ahora es genérica.
  `tests/test_generic.py` falla si se cuelan datos de un creador en lo que se distribuye. Hay perfiles
  de ejemplo en `examples/creators/`.
- Contador de espectadores de Twitch en los clips que hablan de espectadores (`viewer_count: true`,
  recuadro `viewer_count` del perfil de OBS).

### Corregido
- Unir los capítulos del resumen ya no desfasa el audio (relleno de AAC). Ahora el audio de cada
  capítulo se decodifica y se recorta a sus cuadros.
- Las pausas escondidas dentro de una palabra larga (Whisper alarga palabras sobre las pausas) se
  miden en el micrófono y se cortan.

## [0.3.0] — 2026-11-29

Arreglos del primer stream completo editado con el servidor MCP.

### Corregido
- Desfase de audio y video en clips con muchas piezas: los tramos se ajustan a cuadros enteros y cada
  pieza se corta por número de cuadros.
- Las piezas desenfocadas perdían un cuadro. Al audio final le faltaba un cuadro AAC. `verify` ahora
  mide el audio decodificado.
- Los inserts fallaban en ffmpeg 4.4 (canales después de `loudnorm`), y su duración ahora se lee del
  archivo.
- Las rutas dentro de un proyecto son relativas, así que la carpeta de un stream se puede renombrar
  (`rename_project`) y un VOD que se movió se puede volver a enlazar (`relink_vod`).

### Agregado
- Correcciones de la transcripción: `streamcut fix` / MCP `fix_words`, idempotentes y guardadas en
  `corrections.json`.
- Marcadores de censura y de música en los proyectos FCPXML / xmeml.
- El resumen en el servidor MCP: `plan_summary`, `render_summary`, `export_project`.
- `project_status` avisa `server_outdated` cuando el código en disco es más nuevo que el servidor.

## [0.2.0] — 2026-11-23

Primera versión funcional: un stream se puede editar de punta a punta con la terminal.

### Agregado
- Censura (`blur_ranges`, `blur` en el resumen), nombres finales `NN - Título.mp4`, compilados,
  `verify` después de cada render, `streamcut doctor` y una guía de instalación para macOS.
- Servidor MCP (`streamcut mcp`) y la skill editorial.
- Exportación a Premiere Pro / DaVinci Resolve (FCP7 XML + `.srt`) desde un modelo de línea de tiempo
  neutral.
- `streamcut ui`: una página local de solo lectura para seguir cada stream.
- `music_ranges` (quita la música con derechos y conserva la voz), un archivo de descripción por clip
  y perfiles de OBS asistidos (`streamcut profile` / `detect_layout`). Las transcripciones
  interrumpidas se retoman.

### Corregido
- `tighten` unía tramos que no estaban en orden cronológico, y un clip de 60 s podía salir de 4.5 s.

## [0.1.0] — 2026-11-22

Motor inicial: transcripción, momentos candidatos, clips verticales, plan / render del resumen y
exportación a FCPXML.

[0.4.0]: https://github.com/imalanbrito/streamcut/releases/tag/v0.4.0
[0.8.0]: https://github.com/imalanbrito/streamcut/releases/tag/v0.8.0
