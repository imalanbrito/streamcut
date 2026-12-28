# CLAUDE.md — streamcut

Guía para Claude (Claude Code / VS Code) al trabajar en este repo. Léela completa antes de cambiar código.

## Qué es streamcut

Motor open-source que convierte VODs largos de stream (OBS) en:

1. **Clips verticales** 1080×1920 para TikTok / Reels / Shorts, con subtítulos palabra por palabra,
   cortes dinámicos entre la facecam y el juego y censura opcional. **Sin título dentro del video**:
   el título va en el nombre del archivo (ver "Salida" abajo).
2. **Compilados** verticales (varios momentos de un mismo tema, en orden cronológico).
3. **Resumen horizontal** 1920×1080 estilo *supercut*: subtítulos, pop-ups de cámara, zooms, stickers,
   efectos de sonido, transiciones con J-cuts, un meme recurrente.
4. **Proyecto editable de Final Cut Pro** (FCPXML 1.10) del resumen, para terminar la edición a mano.

**Visión:** motor (librería + CLI) → **servidor MCP** para que cualquier agente lo maneje → **GUI** web
donde el usuario da instrucciones y un agente edita → **skill** con el criterio editorial.
Hoy el modo es *streamer*; después vendrán vlog, podcast y tutorial (ver `docs/ROADMAP.md` §6).

## Estado actual (léelo) — actualizado 2026-12-27

- **Revisión general** (2026-12-27, detalle en `CHANGELOG.md`): archivos de estado atómicos y con candado (`files.py`;
  clips con `Project.edit_clips()`, project.json con `update_meta()`), rutas con comas/apóstrofos (`media.write_concat`,
  `media.filter_path`), renders que no pisan el anterior si fallan (`files.replacing`), CLI con una función por comando,
  `STREAMCUT_HOME` y guía de forks en `CONTRIBUTING.md`. Los renders salen bit a bit iguales a los de la v0.7 (VOD
  sintético: clásico, v04, cámara, resumen clásico y v05). Probada con el VOD del día 15 desde el disco externo
  (Whisper interrumpido y reanudado, 3 clips v04 y resumen v05 por MCP).
- **0.8.0** (2026-12-27): une la revisión general con lo que estaba sin commit en la otra copia del repo
  (`~/Desktop/VSCODE/streamcut`): `framing: "vlog"`, `wide_ranges`, `content_box`, `handles`, y acentos NFC/NFD y
  archivos `._*` al archivar en exFAT.
- **v0.7 hecha** (2026-12-13, sección "v0.7" abajo, notas "Hecho" en cada mejora): pausas que `verify` rechazaba,
  cambios de escena (`scenes.py`), almacenamiento y archivo (`storage.py`), aviso de perfil de OBS equivocado
  (`profile.check_fit`, `set_layout`) y la vista completa `game_view: "fit"`. Falta: copiar diciembre al disco externo
  cuando se terminen de grabar los streams del mes (el autor lo pidió así).
- **v0.6 hecha** (commit `fa33572`): efectos de sonido en clips (`sfx`, `handle_sfx`, `sfx_dir` del perfil),
  subtítulos que siguen la cara en los verticales (`caption_mode: "face"`), contador nítido aunque se desenfoque el
  juego, `chat_blur_ranges` y resumen sin títulos de capítulo (`summary_titles: false`).
- v0.4, v0.4.1 y v0.5 hechas (ver abajo). Lo que sigue en esta sección es el estado de la v0.2/v0.3 y se conserva
  como historia.

- `streamcut/` es la **v0.2** (en `main`): clips y compilados corren de punta a punta con el CLI sobre
  el VOD del día 6 y coinciden con lo entregado con legacy (duraciones ±0.02 s, cortes, subtítulos,
  encuadre). Prueba en `~/Desktop/Streams/Clips/2026-11-22 GTA VI dia 6 (1000 seguidores)/_prueba streamcut v0.2/`.
  También probados sobre ese VOD: `summary render` (con el EDL de legacy convertido; 276.02 s, igual
  cuadro por cuadro) y `transcribe` (9 min 40 s, tiempos alineados con legacy). `summary fcpxml` también
  (DTD válido, misma estructura que el de legacy, abierto en Final Cut por el autor). Falta `summary plan`
  con un spec real. Siguiente salida: otros editores (Premiere/Resolve), ver `docs/ROADMAP.md` §4.
- **Servidor MCP** (`streamcut mcp`, `streamcut/mcp_server.py` + lógica en `streamcut/project.py`): primera
  versión probada por stdio sobre el VOD del día 6 (ver `docs/MCP.md`). Hecho también: modelo de timeline neutral
  (`summary/timeline_model.py`) + exportador `xmeml` para Premiere/Resolve (`summary export --format xmeml`;
  validado con OpenTimelineIO, **falta probarlo en Premiere y Resolve**) y la skill editorial
  `skills/streamcut-editor/SKILL.md` (criterio editorial + uso del MCP; instalación en `docs/MCP.md`).
- **UI web** (`streamcut ui ~/Desktop/Streams/Clips`, `streamcut/webui/`): solo lectura; muestra clips con
  reproductor y `verify`, trabajos en curso (`_trabajo/jobs.json`), línea de tiempo y transcripción. En la Mac del autor:
  MCP configurado en Claude Desktop; skill enlazada en `~/.claude/skills` (Claude Code) y en zip para subirla a
  Claude Desktop (`~/Desktop/Streams/_herramientas/streamcut-editor.zip`). Los diálogos del juego (`game_subs`) son
  opcionales: solo se procesan si el clip los trae.
  Los clips de los streams 2026-11-08 a 2026-11-22 se hicieron con los scripts de `legacy/`.
- `legacy/` tiene los **scripts que se usaron en producción** y que tienen más funciones. **No se
  importan**: son la referencia para portar funciones al paquete (ver `legacy/README.md`). Cuando portes
  algo, conserva el comportamiento y agrega tests.
- La tarea principal es la **v0.2 = primera versión funcional** (checklist abajo): que el autor pueda
  procesar un stream nuevo en su Mac solo con el CLI, sin scripts sueltos.

## Uso general (regla, desde 2026-11-30)

streamcut, el servidor MCP y la skill son **para cualquier creador**. Todo lo del autor (idioma, carpetas
`~/Desktop/Streams/...`, formato "dia N (tema)", títulos de ejemplo, métricas del canal, errores típicos de
transcripción, perfil de OBS) vive en **su perfil de creador** `~/.streamcut/creator.json` (fuera del repo;
`streamcut/creator.py`, `docs/CREATOR.md`), nunca en el código, la skill ni la documentación que se distribuye.
`tests/test_generic.py` falla si se cuela algo personal: si agregas una función pensando en el autor, su
configuración va al perfil de creador (o al perfil de OBS) y el texto genérico va en la skill. Ejemplos de otros
creadores: `examples/creators/`; `tests/test_creator.py` prueba de punta a punta un segundo creador (inglés,
otra escena de OBS, otras carpetas). Este CLAUDE.md sí puede tener datos del autor (es su guía de desarrollo).

## v0.7 — mejoras pendientes (2026-12-13) — trabajar en este orden

Salieron de editar los streams del 2026-12-10 (reacción a los Game Awards) y del 2026-12-11 (GTA VI día 15), ya con la
v0.6 por MCP. Todas obligaron a parches a mano. **Cómo trabajarlas desde VS Code (Claude Code):**

- Una mejora por rama/commit (el autor hace los commits; no hagas push sin que lo pida). Antes de empezar: `pytest -q`
  en verde con el `.venv` de la Mac (la VM de Cowork no tiene pytest; ahí se usó un stub, así que **hay que correr el
  pytest real**).
- Cada mejora lleva sus tests sin media (fixtures JSON o clips sintéticos `lavfi`) y actualiza `docs/MCP.md` +
  `docs/MCP.en.md`, `docs/ARCHITECTURE.md`, `docs/CREATOR*.md` si toca el perfil, y la skill
  (`skills/streamcut-editor/SKILL.md`) si cambia una tool o un campo de clip.
- Nada personal en el código (rutas del disco, nombres de carpetas por mes en español): va al perfil de creador.
- Al terminar, **reiniciar Claude Desktop (Cmd+Q)** para que el servidor MCP cargue el código nuevo
  (`project_status` avisa `server_outdated`).
- Proyectos para probar con datos reales (en la Mac): `~/Desktop/Streams/Clips/2026-12-10 The Game Awards 2026 (reaccion)/`
  y `~/Desktop/Streams/Clips/2026-12-11 GTA VI dia 15 (hoy todo me fallo)/` (VODs en `~/Desktop/Streams/VODs/`).

### 1. [x] Pausas que `tighten` deja y `verify` rechaza (bug)

**Qué pasó:** clip 01 del día 15 y su resumen fallaron `verify` con "silence 36.85-37.74s (0.90s)" y
"silence 105.61-106.48s (0.87s)". La frase "hoy me está fallando todo, a ver … según yo" tiene una pausa de 0.66 s entre
"ver" (fin 3912.10) y "según" (inicio 3912.76) — menor que `max_gap`, así que no se parte —, y ese día el stream **no
tenía audio del juego**, así que la mezcla quedó en silencio. Se arregló a mano cortando el segmento en 3911.6.

**Causa:** `timeline.tighten(max_gap=0.9)` en clips y `max_gap` 0.7 del spec en `summary/plan.py` dejan pausas que
`verify` (`silencedetect=n=-45dB:d=0.6`) marca como error en cuanto el juego no suena. Normalmente el audio del juego
tapa la pausa y por eso no había salido antes.

**Arreglo propuesto** (`streamcut/timeline.py`, `streamcut/vertical.py`, `streamcut/summary/plan.py`, quizá
`streamcut/analyze.py`): conservar `max_gap` (el ritmo natural), pero dentro de los segmentos **que no son `keep`** medir
el volumen de la **mezcla** (pista `audio_mix_track`) en cada hueco entre palabras ≥ ~0.45 s; si está bajo -45 dB
durante ≥ 0.5 s, partir ahí (igual que una pausa larga). Reutilizar la medición de `refine_long_words`. Fuera de los
`keep` nunca debe quedar un silencio que `verify` rechace. Aplicarlo igual en clips (`render_clip` y v04) y resumen.

**Tests:** palabras sintéticas con un hueco de 0.66 s y mezcla en silencio → se parte; mismo hueco con mezcla con
sonido → no se parte; en un `keep` → no se parte. **Listo cuando** clip 01 del día 15 con el segmento original
`[3906.2, 3914.4]` pasa `verify`.

**Hecho (2026-12-13), notas:** `analyze.mix_quiet` lee la pista `audio_mix_track` del VOD (ffmpeg, solo los segmentos
no `keep` que tienen una pausa entre 0.45 s y `max_gap`) y busca tramos ≥ 0.5 s con pico bajo -42 dB (`quiet_runs`;
pico y no RMS porque `silencedetect` corta el silencio en la primera muestra fuerte; -42 y no -45 porque `loudnorm`
puede subir un poco un tramo bajo). `timeline.tighten(..., quiet=)` parte ahí y deja 0.15 s de silencio de cada lado;
puede entrar en una palabra si ahí no suena (Whisper puso "según" en 3912.76 y la voz vuelve en 3913.05), dejando
≥ 0.1 s de la palabra. `vertical.clip_cut` es el único corte de clips (render, v04, `music_silences`/`verify`; antes
`music_silences` no pasaba por `refine_long_words`). Resumen: `build_file(src=, mix_track=)`, `plan_summary` lo pasa
solo, CLI `summary plan --src`. Día 15 con el segmento original (en el scratchpad): clip 01 parte en 3912.32 → 3912.90,
52.17 s video = audio, `verify` OK; capítulo 07 del resumen parte en 3912.35 → 3912.9, 21.43 s, `verify` OK. Sin el
arreglo, el test sintético reproduce el error ("silence 1.82-2.73s (0.90s)"). Tests en `tests/test_v07.py`.

### 2. [x] Cambios de escena dentro de un stream (cámara sola, cámara vacía)

**Qué pasó (3 veces):**
- Game Awards, final (VOD ≥ ~13700 s): cambió a la escena "solo cámara"; la tarjeta v04 recortó la caja de la facecam
  de la escena normal y mostró **la cortina**. En esa escena además se leen usuarios del chat abajo.
- Día 15, ~3596–3880 s: la cámara se congeló/apagó; la caja quedó vacía o con el menú del juego detrás, y la tarjeta
  mostró **un cuadro vacío / "Modo foto"**. Luego volvió con la webcam (otro ángulo) dentro de la misma caja.
- Día 15, final (~6540 s en adelante): escena "solo cámara"; en el resumen v05 la tarjeta salió **negra/vacía** con los
  subtítulos encima. Se resolvió quitando esos capítulos a mano.

**Arreglo propuesto** (`streamcut/faces.py`, `style_v04.py`, `summary/style_v05.py`, `mcp_server.py`): un análisis
por segmento (a 2–4 fps, con YuNet, cacheado en `_trabajo/`) que clasifique cada tramo en: `normal` (cara dentro de la
caja `cam`), `cam_only` (no hay cara en la caja pero sí una cara grande en el cuadro completo) y `no_cam` (no hay cara
en ningún lado). Con eso:
- v04: en `cam_only` usar un encuadre nuevo `C` (recorte vertical del cuadro completo siguiendo la cara, como el modo
  `cam` clásico pero dentro del estilo v04, con subtítulos sobre el pecho); en `no_cam` forzar `S` sin tarjeta (solo
  juego) o avisar.
- v05: en `cam_only` el ítem se muestra a pantalla completa sin tarjeta; en `no_cam`, sin tarjeta.
- `preview_range`, `add_clip`/`list_clips` y `plan_summary` devuelven un aviso por segmento ("segmento 4: escena sin
  facecam") para que el agente lo vea **antes** de renderizar.
- Opcional: caja `chat` de la escena "solo cámara" en el perfil de OBS (o detectar la escena por perfil) para poder
  difuminar los usuarios ahí.

**Tests:** la función de clasificación con detecciones sintéticas (listas de caras por cuadro); `frame_modes` con
tramos `cam_only`. **Listo cuando** el capítulo final del día 15 se puede renderizar y se ve la cara a pantalla completa.

**Hecho (2026-12-13), notas:** módulo `streamcut/scenes.py`. Muestras a 2 cps (decodificar 60 s de HEVC 1080p60 tarda
~2.4 s); cada muestra: `normal` si YuNet ve cara en la caja **o** la caja se parece (correlación ≥ 0.5 de miniaturas
48x36 en gris) a la caja cuando sí hay cara (24 cuadros repartidos en el VOD + los del mismo segmento); si no,
`cam_only` si hay una cara ≥ 10 % del alto en otro lado, si no `no_cam`. Solo con caras no alcanza: en los Game
Awards (13602) el autor mira abajo mientras la transmisión muestra caras grandes; con la correlación eso da 0.70–0.84
(cámara presente) contra ≤ 0.15 (caja vacía o escena de solo cámara). Tramos de menos de 4 s toman la etiqueta vecina
(día 15, 2237: el autor tapa la caja con la gorra durante una cinemática con una cara grande → falso `cam_only` de
1.5 s). Si ninguna muestra de referencia tiene cara en la caja (perfil equivocado, VTuber), se salta y avisa. Caché en
`_trabajo/scenes.json` (por segmento, caja y VOD). La zona con imagen de la cámara (`content_box`: región conectada no
negra alrededor de la cara) se guarda **por muestra**: el día 15 (6554–6561) el autor cambiaba el tamaño de la cámara
en vivo (864x480 arriba a la izquierda ↔ cuadro completo). v04: encuadres nuevos `C` (9:16 dentro de esa zona,
siguiendo la cara rastreada en el cuadro completo, palabras sobre el pecho, sin contador, gafete en y = 1800) y `N`
(`S` sin tarjeta). v05: `cam_only` a pantalla completa (16:9 dentro de la zona), `no_cam` sin tarjeta (palabras abajo).
**Bug encontrado al probar:** `blur_chat` difuminaba la caja `chat` del perfil también en la escena de solo cámara, donde
ahí está la cámara (la cara salía borrosa): `render.cut` ya no difumina `chat` en tramos `cam_only`; perfil de OBS
nuevo `cam_only_chat` (el chat de esa escena; se difumina siempre en `C` y en el resumen con las reglas de `chat`).
Avisos por segmento en `add_clip`/`update_clip` (`scene_warnings`), `list_clips` (de la caché), `preview_range`
(texto después de la imagen, tramos ≤ 10 min) y `plan_summary`; `scene_check: false` en clip o spec lo apaga.
Probado (scratchpad): capítulo final del día 15 en v05 (tarjeta → cámara chica a pantalla completa → cámara completa),
34.47 s, `verify` OK; clip v04 con la cámara apagada (3591–3617, `N`) y las dos escenas de solo cámara, 44.77 s,
`verify` OK; final de los Game Awards en v04 (`Z` → `C`), `verify` OK. Para el perfil del autor falta agregar
`cam_only_chat` (día 15: `[860, 267, 1460, 1173]`; en los Game Awards se asoma un texto naranja abajo a la derecha).
Tests en `tests/test_v07.py`.

### 3. [x] Almacenamiento: revisar espacio y archivar al disco externo desde streamcut

**Qué pasó:** la Mac llegó a 94 % (32 GB libres, `Streams` = 209 GB). El autor pidió que en cada stream se revise el
espacio y que lo grabado y editado se mueva a su disco externo, en una carpeta raíz con subcarpetas por mes. Se hizo con
Finder a mano (la VM de Cowork no puede montar el disco): reorganizar por mes, copiar 238 GB, comparar tamaños y número
de elementos, y luego borrar con permiso. Al día siguiente hubo que **traer de vuelta** un VOD y un proyecto para
re-renderizar.

Estructura acordada en el disco (raíz configurable):
```
<archive_root>/
  LEEME - ….txt
  2026-11 Noviembre/  VODs/ (+ Pruebas cortas)  Clips/  Clips estilo nuevo (v0.4)/
  2026-12 Diciembre/  VODs/  Clips/  Clips estilo nuevo (v0.4)/
  Otros/outputs/
```
Las rutas de los proyectos son relativas (`_trabajo/../../../VODs/…`), así que un proyecto sigue encontrando su VOD
si VODs y Clips quedan en la misma carpeta del mes.

**Arreglo propuesto** (módulo nuevo `streamcut/storage.py`, CLI `streamcut storage` / `streamcut archive`, tools MCP):
- `storage_status()`: espacio libre del disco de `clips_root`, tamaño de `Streams` por carpeta y por mes, si el disco
  de archivo está conectado y su espacio libre. Aviso si queda menos de `storage_warn_gb` (perfil, p. ej. 60).
- `archive(month=None, dry_run=True, delete_source=False)`: copia VODs y proyectos del mes (o todos los terminados) a
  `<archive_root>/<archive_month_pattern>/…`, verifica **tamaño de cada archivo y número de archivos** (ignorar `.DS_Store`
  y los `._*` AppleDouble de discos exFAT), escribe/actualiza el `LEEME`, y **solo borra el origen con
  `delete_source=True`** y después de verificar. No borra nunca las herramientas (`sfx_dir`, carpeta de assets, modelos).
  Trabajo en segundo plano (job) con progreso; reanudable.
- `restore(project)`: trae de vuelta un proyecto y su VOD para re-editar (lo que se hizo a mano el 2026-12-11).
- Si un proyecto ya existe en el archivo y el local es más nuevo, reemplazarlo (hoy pasa con los Game Awards: en el disco
  quedó la versión con la vista recortada).
- Perfil de creador: `archive_root` (el del autor: `/Volumes/HDD Externo/STREAMS ALANBRITO`), `archive_month_pattern`
  (el del autor: `"{yyyy}-{mm} {month_name}"` con nombres de mes en español), `storage_warn_gb`. Nada de esto en el código.
- Skill: al terminar cada stream, llamar `storage_status` y proponer `archive` si hace falta.

**Tests:** con carpetas temporales (sin media real): dry-run lista lo correcto, la verificación detecta un archivo
truncado, no borra si algo no coincide, `restore` deja el proyecto abriendo su VOD.

**Hecho (2026-12-13), notas:** módulo `streamcut/storage.py`; CLI `streamcut storage`, `streamcut archive [nombres]
[--month AAAA-MM] [--go] [--delete]` (sin `--go` es un ensayo) y `streamcut restore <nombre>`; MCP `storage_status`,
`archive_streams` (ensayo por defecto; con `dry_run: false` es un job con progreso) y `restore_stream`. Perfil:
`archive_root`, `archive_month_pattern` (`{month_name}` sale de `ui_language`; `month_names` lo cambia), `vods_root`,
`storage_warn_gb` (los del autor ya están guardados). Un proyecto va a `<mes>/<carpeta de clips_root>/<stream>` y su VOD
a donde apunta su ruta relativa (`<mes>/VODs/`), así abre desde el disco; si no, se re-enlaza. También carpetas que no
son proyecto (p. ej. "Silksong Sea of Sorrow", dos grabaciones sueltas: el mes sale de las fechas de los archivos) y VODs
sueltos de `vods_root`. Copia sin atributos extendidos (nada de `._*` en exFAT), como `.part` + renombrar, conservando la
fecha; salta lo que ya está igual (reanudable) y vuelve a copiar lo que cambió (Game Awards: "update"). Revisa tamaño y
número de archivos, apunta los FCPXML al disco y agrega un índice al final del LEEME entre marcas `=== streamcut ===` (lo
que escribió el autor se queda). Borrar: solo con `delete_source`, todo verificado, nunca `sfx_dir`, `~/.streamcut` ni un
VOD que use otro proyecto local. Sin mes ni nombres toma lo que lleva 48 h sin cambios y sin jobs. Ensayo real
(2026-12-13): `--month 2026-12` → Game Awards (update), día 15 y Silksong (nuevos), 9.9 GB por copiar; no se copió nada
todavía. Tests en `tests/test_v07.py`.

### 4. [x] Avisar cuando el perfil de OBS no coincide con el VOD

**Qué pasó:** el proyecto de los Game Awards se abrió con `obs_profile` del creador (`escena-2026-11-29`, cámara
`[358, 276, 60, 662]`) aunque esa noche la escena era otra (cámara `[544, 396, 0, 540]`, perfil
`escena-2026-12-10-reaccion` detectado después). Se renderizaron clips con la caja equivocada y luego hubo que cambiar
`project.json` a mano con `sed`.

**Arreglo propuesto** (`mcp_server.open_project`, `project.py`, `faces.py`): al abrir un proyecto nuevo, muestrear
~10 cuadros, detectar la cara (YuNet) y comprobar que cae dentro de la caja `cam` del perfil con un tamaño razonable; si
no, devolver `layout_warning` con la sugerencia ("corre detect_layout" o el perfil guardado que sí coincide). Tool nueva
`set_layout(name)` para cambiar el perfil de un proyecto sin editar archivos (los clips renderizados siguen igual).

**Tests:** la comprobación con detecciones sintéticas (cara dentro / fuera / sin cara); `set_layout` actualiza
`project.json` con ruta válida.

**Hecho (2026-12-13), notas:** con caras **no** se distingue: en los Game Awards la caja de `escena-2026-11-29` cae
dentro de la cámara real (`[544, 396, 0, 540]`) y la cara queda "bien" dentro (incluso más centrada que con el perfil
correcto, porque la webcam del autor lo encuadra abajo). Se usan los mismos bordes persistentes de `detect_layout`
(`profile.persistence`, 12 cuadros, ~4 s): cada lado de la caja correcta cae sobre bordes del overlay
(`profile.box_sides`, tolerancia de 5 px de análisis por el recorte hacia adentro; `fits` = el peor lado ≥ 0.45).
Medido: Game Awards con el perfil correcto, peor lado 0.79, con el equivocado 0.21; día 15 con el correcto 0.72, con
el de reacción 0.10; los otros 5 VODs de diciembre del archivo con `escena-2026-11-29`: 0.70–1.0 (sin falsos
avisos). `check_fit` evalúa también todos los perfiles guardados y el aviso sugiere el que coincide. `open_project`
lo corre en un proyecto nuevo o con perfil nuevo (`layout_check` en project.json, `layout_warning` en el estado);
tool `set_layout(name)` cambia el perfil y lo vuelve a revisar. Probado por MCP sobre el VOD de los Game Awards:
avisa y sugiere `escena-2026-12-10-reaccion`; después de `set_layout` el aviso desaparece. Tests en
`tests/test_v07.py` (cuadros sintéticos).

### 5. [x] Terminar la vista completa `game_view: "fit"` (reacciones)

**Ya hecho (2026-12-11, sin commit):** `style_v04.py` (`FIT_*`, `fit_cam_box`, `compose_fit`, `face_on_screen(…, fit)`),
`project.py` (`game_view` en `CLIP_FIELDS`), `mcp_server.add_clip(game_view=…)`, test
`tests/test_v04.py::test_game_view_fit_geometry`. Vertical 1080×1920: cara arriba (1080×1060; `Z` = ventana que sigue
la cara, `S` = caja de cámara completa centrada), línea blanca y **el cuadro completo del stream 16:9 a todo lo ancho**
(1080×608 en y = 1064) sobre una copia difuminada y oscurecida de sí mismo. Se pidió porque en los clips de reacción
(tráileres, la orquesta) el recorte 9:16 dejaba el contenido "fuera de toma". Los 6 clips de los Game Awards se
re-renderizaron así y pasaron `verify`. También se puede poner por defecto en el perfil (`game_view`).

**Falta:**
- **La cámara chica duplicada** dentro del panel 16:9 (la caja de la facecam y el contador de la escena se ven en el
  cuadro completo). Taparla: difuminar o rellenar las cajas `cam` y `viewer_count` del perfil dentro del panel.
- Documentar `game_view` en `docs/MCP.md`/`.en.md`, `docs/ARCHITECTURE.md`, `docs/CREATOR.md`/`.en.md` (valor por
  defecto en el perfil) y la skill (cuándo usarlo: reacciones a tráileres, shows o cualquier cosa donde importa toda la
  pantalla; en gameplay normal no, porque el chat de la escena se vería).
- Revisar `update_clip` (docstring) y que `null` quite el campo.
- Correr el `pytest` real y hacer commit.

**Tests:** geometría (ya está); que el panel tenga las cajas tapadas (cuadro sintético con un color en la caja `cam`).

**Hecho (2026-12-13), notas:** `style_v04.cover_boxes` difumina (reducir ×20, volver a escalar, gaussiana) las cajas
`cam`, `viewer_count` y `chat` del perfil de OBS, con 8 px de margen por el marco del overlay, en el panel 16:9 (también en
`N`, sin cámara). `game_view` ya está en el perfil de creador (`crop` por defecto; antes `save_creator_profile` lo
rechazaba) y un valor desconocido se rechaza al escribir el clip (`project.check_values`) y al renderizar.
`update_clip` documenta `game_view` y que `null` quita el campo (vuelve al del perfil). Documentado en MCP, CREATOR,
ARCHITECTURE y la skill. Clip 03 de los Game Awards re-renderizado en el scratchpad: la cámara chica del panel sale
difuminada, 64.85 s, `verify` OK. El contador de Twitch del panel se sigue viendo porque `escena-2026-12-10-reaccion`
no tiene `viewer_count` (medido: ~`[342, 150, 80, 972]`, casi igual al de la escena normal).

**v0.7 completa (2026-12-13).**


## v0.4.1 — usuario del canal menos invasivo (2026-12-04)

El autor siente que la pastilla del usuario (`handle`) estorba: hoy está fija, centrada en y = 1560, todo el clip,
encima del juego. Pidió que sea **un popup que aparezca en el primer corte a su cara, pegado a la facecam, y que se
quite después de unos segundos**. **No se re-renderizan los clips ya hechos**; aplica a los próximos.

1. **Más chica y pegada a la cámara** (como gafete): texto 44 → 32 px, alto 86 → 62, borde blanco 4 px, alfa 0.92.
   - Modo S (tarjeta): centrada en el borde inferior de la tarjeta de cámara, mitad dentro y mitad fuera
     (centro en y = CARD.y + CARD.h = 710).
   - Modo Z (cara): centrada sobre la línea blanca que separa cara y franja del juego (centro en y = FACE_H = 1180).
   - Se dibuja con la posición del modo del cuadro actual (si cambia de modo mientras está visible, se va con la cámara).
2. **Cuándo sale** (función pura `handle_spans(modes, n, cards, prof) -> [(t0, t1)]`, en tiempo de salida):
   - Entra en el **primer cuadro en modo Z** (primer corte a la cara). Si el clip abre en Z, a los 0.3 s. Si no hay
     Z en los primeros 8 s, entra a los 0.3 s pegada a la tarjeta (modo S).
   - Entrada con el mismo pop (`POP`); se queda **`handle_seconds` = 3.5 s**; sale en 0.25 s (alfa a 0 y escala a 0.9).
   - **Remate** (`handle_outro`, por defecto `true`): vuelve a salir los **últimos 2 s** del clip, como llamado a
     seguir el canal. Si el clip dura menos de 8 s, solo la entrada.
   - **Cede el lugar a las tarjetas de chat** (en modo S chocan: la tarjeta de chat empieza en y = 700): si una
     tarjeta está visible, la pastilla no se dibuja; si eso cae en la entrada, la entrada se recorre a cuando la
     tarjeta se va (mismos 3.5 s).
3. **Configuración** en el perfil de creador: `handle_mode`: `"tag"` (nuevo, por defecto) | `"fixed"` (el
   comportamiento de v0.4, para quien lo quiera) | `"off"`; `handle_seconds` (3.5) y `handle_outro` (true). Por
   clip: `"handle": false` la quita de ese clip. Documentarlo en `docs/CREATOR.md`; nada del autor en el código.
4. **Horizontal**: sigue sin usuario (v0.5, punto 8).
5. **Tests**: `handle_spans` con clip que abre en Z, que abre en S con Z a los 5 s, sin Z, con tarjeta de chat
   encima de la entrada, clip de 6 s; y que `"fixed"` dé lo mismo que v0.4 (todo el clip, y = 1560).

**Hecho (2026-12-04), notas:** `style_v04.handle_spans` + `tag_look` (pop de entrada; sale encogiéndose a 0.9 y
desvaneciéndose en 0.25 s; el remate se queda hasta el final), `Graphics.tag` (la pastilla escalada a 62 px),
`TAG_Y` S = 710 / Z = 1180; perfil `handle_mode`/`handle_seconds`/`handle_outro`, clip `"handle": false` (también en
`add_clip`). Tests en `tests/test_v041.py`. Clip 02 del día 11 re-renderizado en el scratchpad: entra a los 0.3 s
(abre en Z), se va a los ~4 s y vuelve en los últimos 2 s; 62.567 s video = audio, `verify` OK.

## v0.5 — estilo nuevo del resumen horizontal (2026-12-04)

Después de la v0.4 el autor pidió llevar el mismo estilo al resumen horizontal, **sin difuminar el chat** (en el
horizontal quiere el chat de la escena visible: no usar `blur_chat` en sus resúmenes). Prototipo aprobado para
revisión (fuera del repo): `~/Desktop/Streams/_herramientas/prototipos/resumen_v05/` (`resumen_v05.py`, `LEEME.md`).
Resultado: `Clips/2026-12-03 GTA VI dia 11 (20 espectadores en Twitch)/Resumen del stream 2026-12-03 - estilo supercut.mp4`
(el anterior, con el chat difuminado, en `_trabajo/anteriores/`).

Implementar como `style: "v05"` del resumen (spec o perfil de creador), sin romper el estilo actual:

1. **Tarjeta de cámara** en lugar de la caja de OBS: 507x380 (4:3) en (24, 466), esquinas de 30 px, borde blanco
   de 6 px y una sombra suave con la misma forma redondeada (máscara redondeada con desenfoque gaussiano de 16 px,
   60 % de opacidad, desplazada 6 px abajo; no un rectángulo recortado, el autor lo notó); tapa la cámara y el contador de la escena. Recorte que **sigue la cara** (YuNet a 10 fps sobre la
   caja de la cámara, suavizado gaussiano σ ≈ 0.15 s).
2. **Modo reacción**: en `face_ranges` (tiempo del VOD) la tarjeta crece a 900x675 anclada abajo a la izquierda,
   con animación suave (smoothstep, ~0.23 s) y un recorte un poco más cerrado en la cara. Va bien en remates,
   reacciones al chat y cuando el juego está difuminado.
3. **Subtítulos palabra por palabra dentro de la tarjeta de cámara, siguiendo la cara** (como el clip de
   referencia): la palabra va sobre el pecho, en x = x de la cara y y = y de la cara + 0.95 × alto de la cara
   (posiciones de la cara pasadas a coordenadas de la tarjeta), siempre dentro de la tarjeta (con margen de 10–20 px).
   Tamaño proporcional a la tarjeta (alto de letra ≈ 0.16 × alto de la tarjeta, así crece con el modo reacción),
   Poppins Bold, blanco con contorno negro, palabras clave en amarillo y rebote de entrada.
4. **Sin stickers de texto** en el horizontal: al autor no le gustan los enunciados ("LLUVIA DE ROSAS",
   "HUMILLADO"…), siente que no van con el video. Los efectos de sonido sí se quedan.
5. **Tarjetas de chat** (`chat_cards`, igual que v0.4) arriba, en y = 150, en el espacio a la derecha de la tarjeta
   (son mensajes del chat, no enunciados del editor).
6. **Título de capítulo** al inicio de cada capítulo (0.2–2.7 s): pastilla oscura con el número en un círculo
   amarillo y el título, arriba al centro, con rebote.
7. **Contador de Twitch** (`viewer_count` por capítulo) arriba a la derecha, x1.5, sobre fondo negro redondeado.
8. **Sin usuario de Twitch** en el horizontal (el autor no lo quiere ahí; la pastilla `handle` es solo para los
   clips verticales).
9. **Blanco y negro** por tramos (`bw_ranges`).
10. El FCPXML sigue igual (cámara, palabras y tarjetas como marcadores por ahora).

Notas técnicas del prototipo:
- El mapeo VOD → resumen es `inicio del capítulo + out_start del ítem + desplazamiento dentro de sus segmentos
  cuantizados`; el video de un ítem con transición empieza en `out_start` (se verificó cuadro por cuadro).
- Se compuso encima del resumen ya renderizado (sin `ass`), así que en las transiciones de 0.4 s la tarjeta muestra
  la cámara mezclada; en la implementación conviene componer por ítem antes del `xfade`.
- ~33 cuadros/s en la VM de 3 núcleos (15 167 cuadros en 4 bloques de ~2 min).

**Hecho (2026-12-04), notas:** `streamcut/summary/style_v05.py`; `summary_style` en el perfil de creador (el del autor
ya trae `v05`) o `"style"` en el spec. Se compone **cada ítem antes del `xfade`** (`render.cut` → `compose_chapter` →
`i{NN}_v05.mkv`, que `encode` usa como video del ítem; el audio sale de las piezas como siempre). El plan guarda las
palabras de cada ítem en su propio tiempo (`items[].words`) y no escribe subtítulos ni stickers en el `ass`
(`sticker`/`card`/`cam` se ignoran con aviso). Campos del spec: `face_ranges`, `chat_cards`, `bw_ranges`,
`key_words`, y por capítulo `viewer_count`. Perfil de OBS: `summary_card` (por defecto, una tarjeta 4:3 que tapa la
cámara y el contador; el del autor y `examples/layout.2026-11-29.json`: `[507, 380, 24, 466]`). Tamaño de letra
relativo a la tarjeta usando el alto detectado de la cara (YuNet) en vez de una constante. FCPXML/xmeml: marcadores de
cámara en grande, tarjetas de chat y blanco y negro; sin títulos de stickers. Día 11 completo con los tramos del
prototipo (en el scratchpad): mismas duraciones por capítulo, 252.78 s video = audio, `verify` OK, cuadros iguales al
aprobado; ~9 min en la Mac (4.2 min de resumen). Tests en `tests/test_v05.py`.

## v0.4 — estilo nuevo de los clips verticales (2026-12-04)

El autor vio un clip de otra streamer y pidió adoptar su forma de editar. Se hizo un prototipo a mano y lo
aprobó ("me gusta demasiado"); desde el día 11 todos sus clips salen así. Prototipo de referencia (fuera
del repo): `~/Desktop/Streams/_herramientas/prototipos/estilo_v04/` (`estilo.py`, configs por clip y
`LEEME.md`). Resultado: `Clips/2026-12-03 GTA VI dia 11 (20 espectadores en Twitch)/` (las versiones
anteriores están en `_trabajo/anteriores/` para comparar).

Implementar como un **estilo** del render vertical (`style: "v04"` en el perfil de creador o por clip), sin
romper el estilo actual. Todo lo personal (usuario de Twitch, colores, palabras clave) va al perfil de creador.

1. **Dos encuadres en vez de S/Z/G fijos**
   - `S` "tarjeta": el juego llena el lienzo 1080x1920 (recorte `game_full`), oscurecido con un degradado en la
     parte de arriba; la cámara va encima como tarjeta redondeada de 1000x640 en (40, 70), radio 44, con sombra.
   - `Z` "cara": la cara ocupa 1080x1180 arriba (recorte que sigue la cara, ver 2) y una franja de juego de
     1080x740 abajo, separada con una línea blanca de 4 px.
   - En cada cambio de encuadre, un "punch-in" de 0.15 s (escala 1.06 → 1.0 en 9 cuadros).
   - Reglas por defecto (afinar con datos): `Z` cuando habla y el juego no importa; `S` en segmentos `keep`,
     con tarjetas de chat, o cuando la acción del juego es el chiste. Que se pueda forzar con `layout` como hoy.
2. **Seguimiento de cara (el "punto fijo")**
   - OpenCV 5 ya no trae `CascadeClassifier`: `faces.py` falla. Usar `cv2.FaceDetectorYN` con YuNet
     (`face_detection_yunet_2023mar.onnx`, opencv_zoo). Descargarlo a `~/.streamcut/models/` (no al repo).
   - Detectar a 10 fps sobre la caja de la cámara (escalada x2), interpolar a 60 fps y suavizar con una gaussiana
     de σ ≈ 0.23 s **dentro de cada pieza** (no entre cortes). Ventana `Z`: alto 205 px del VOD, ancho para 1080x1180,
     centrada en x de la cara y con la cara al 42 % del alto. Afilar después de escalar (unsharp 1.6/-0.6).
   - Limitación: la cámara del autor mide ~280x210 px en el VOD (escena de OBS) y en `Z` se amplía ~5x.
     Documentar que se ve mejor si la cámara es más grande en la escena o si se graba aparte.
3. **Subtítulos palabra por palabra**
   - Una sola palabra a la vez (de su inicio al inicio de la siguiente, máx. 0.9 s), Poppins Bold 104, blanca,
     contorno negro 11 px y sombra; sin signos de puntuación.
   - Animación de entrada en 7 cuadros: escala 0.55, 0.8, 1.04, 1.12, 1.08, 1.02, 1.0.
   - Palabras clave en amarillo (255, 214, 0): lista por clip (`key_words`) + las del perfil.
   - Posición: y = 1000 en `Z` (sobre el pecho), y = 600 en `S` (parte baja de la tarjeta).
4. **Tarjetas de chat** (`chat_cards: [[texto, t0, t1], ...]` en tiempo del VOD)
   - Dibujadas, no recortadas del stream: tarjeta blanca con borde amarillo de 6 px, radio 36, sombra, etiqueta
     "CHAT" amarilla arriba a la izquierda, texto Poppins Bold 50 con salto de línea a 760 px. Sin nombre de usuario.
   - Entra con el mismo rebote que los subtítulos, flota ±6 px (periodo 1.8 s) y sale encogiéndose en 0.12 s.
   - Posición: centrada en la unión cámara/juego (y = 700 en `S`, 1110 en `Z`).
   - La skill debe sugerirlas cuando el streamer lee el chat y el mensaje es parte del chiste.
5. **Usuario de Twitch fijo** (`handle` del perfil): pastilla morada (145, 70, 255) con borde blanco, glifo de
   globo y el usuario en Poppins Bold 44, centrada en y = 1560 todo el clip.
6. **Blanco y negro por tramos** (`bw_ranges` en tiempo del VOD) para remates tristes o "humillantes".
7. **Contador de espectadores** (`viewer_count`): arriba a la derecha sobre fondo negro al 55 % con esquinas
   redondeadas; en `S` bajarlo a y = 95 para que no tape la orilla de la tarjeta.
8. **Desenfoque**: `blur_ranges` desenfoca el juego en ambos encuadres (fondo en `S`, franja en `Z`); la cara nunca.

**Hecho (2026-12-04), notas:** `streamcut/style_v04.py` (estilo `v04` por perfil de creador o por clip; reutiliza
la etapa 1 de `render_clip`, así cortes, desenfoque y audio son los del render clásico). Campos de clip `face_ranges`
(los tramos `z` del prototipo, tiempo del VOD), `chat_cards`, `bw_ranges`, `key_words`; perfil de creador `style`,
`handle`, `handle_color`, `accent_color`, `key_words` (el del autor ya trae `v04` + su usuario); perfil de OBS
`game_strip` y `chat` (`escena-2026-11-29` y `examples/layout.2026-11-29.json`: `[693, 651, 0, 0]`). **OpenCV:**
`faces.py` usaba `cv2.CascadeClassifier`, que OpenCV 5 quitó (error "module 'cv2' has no attribute
'CascadeClassifier'"), y `pyproject` fijaba `<5`; ahora YuNet (`cv2.FaceDetectorYN`, modelo en `~/.streamcut/models/`,
se descarga la primera vez) con Haar solo de respaldo en OpenCV 4 viejo; `streamcut doctor` lo revisa. Resumen:
`blur_chat` + caja `chat`. Clip 02 del día 11 re-renderizado con los tramos del prototipo: igual al aprobado,
62.567 s video = audio, `verify` OK (~2 min 40 s por clip de 1 min en la Mac).

Notas técnicas del prototipo:
- Componer cuadro por cuadro en Python es simple y fue rápido (~45 fps en la VM con 3 núcleos), pero conviene
  pasarlo a filtros de ffmpeg o a un compositor por bloques si se quiere velocidad.
- El corte debe salir de `refine_long_words` + `tighten` + `quantize` **igual que en `render_clip`**; si no, el
  audio no encaja (pasó con el clip 02 al principio).
- El resumen horizontal: los nombres del chat de la escena se ven en 1080p. En el día 11 se difuminó a mano la
  esquina del chat (520x488 arriba a la izquierda). Agregar una caja `chat` al perfil de OBS y una opción
  `blur_chat` al resumen (y marcarla en el FCPXML).

## v0.3.1 — bugs del día 8 (2026-11-28), primer stream completo con la v0.3 por MCP

Clips y compilado pasaron `verify` a la primera; `rename_project`, `fix_words`, `plan_summary`,
`render_summary` y `export_project` funcionaron. Falló solo la unión del resumen:

1. [x] **`summary/render.join` desfasa el audio**: une los capítulos con el concat demuxer y `-c copy`; cada
   capítulo trae relleno AAC (priming/padding) y el audio unido quedó 0.20 s más largo que el video
   (382.88 vs 383.08 s), desfase que crece capítulo a capítulo (se nota la sincronía al final). Cada
   capítulo por separado está bien. Arreglo probado a mano ese día: video con concat demuxer `-c:v copy -an`;
   audio decodificando cada capítulo con `atrim=duration=<cuadros/60>` + `concat=n=N:v=0:a=1` +
   `apad,atrim=duration=<total>` → AAC; mux sin `-shortest`. Resultado: 377.15 s = 377.15 s, `verify` OK.
   Test: dos capítulos sintéticos (lavfi) unidos deben dar audio = video ±1 cuadro.
2. [x] **Silencios escondidos dentro de una palabra larga**: Whisper a veces alarga una palabra sobre una
   pausa ("no" 7311.57–7313.55, "como" 7303.78–7305.30), así que `tighten` no parte ahí y `verify` marca
   silencio en el resumen. Arreglo: al recortar, tratar como pausa cualquier palabra de más de ~1.2 s
   (o medir el volumen del mic dentro de la palabra) y partir/recortar ahí.

3. [x] **Función nueva: contador de espectadores de Twitch en los clips que hablan de espectadores**
   (pedida por el autor el 2026-11-29/30). Alcance acotado a propósito: **solo** en clips donde el autor habla de
   cuántos espectadores tiene ("tenemos 4 en Twitch", "mi récord", "tu marcador dice 8 pero tienes 3"); en los
   demás clips no se usa. No hace falta un sistema general de overlays ni alertas.
   - Desde el día 9 la escena de OBS tiene el contador bajo la facecam: caja 1080p `(256, 104, 64, 732)`
     (w, h, x, y; en el lienzo 2560 = ×4/3). Va en el perfil de OBS: `"viewer_count": [256, 104, 64, 732]`;
     si el perfil no lo trae (streams anteriores al día 9), la opción se ignora con un aviso.
   - Clip: `"viewer_count": true` (también en `add_clip`/`update_clip`). Render: recortar esa caja de cada
     segmento ya cuantizado (mismos cuadros que el clip, así el número cambia sincronizado con lo que se dice),
     escalar ×1.75, fondo `black@0.55`, `overlay` arriba a la derecha (x=W-w-28, y=28), todo el clip.
     Dentro de `blur_ranges`, desenfocarlo igual que el juego.
   - Hecho a mano y aprobado por el autor en `2026-11-29 GTA VI dia 9 (solo chat de Twitch)/04 - Mi seguidor
     número 100 en Twitch.mp4` (sirve de referencia visual).
   - Skill: añadir a `skills/streamcut-editor/SKILL.md` que el editor active `viewer_count` solo cuando el clip
     trata de espectadores (y nunca en los demás).

**Hecho (2026-11-30), notas:** 1: `render.join_files` (video `-c:v copy`, audio decodificado por capítulo,
`atrim` a cuadros/60, `concat`, `apad,atrim` al total, AAC una vez); test sintético de 4 capítulos: antes +99 ms,
ahora 0. 2: `analyze.refine_long_words` mide el mic dentro de cada palabra de más de 1.2 s y la reduce al tramo
con voz (render de clips y `summary plan`); día 8, rango 7303–7323.7: 2 cortes/16.0 s → 4 cortes/14.2 s.
3: perfil `viewer_count` (lienzo 2560: `(342, 138, 85, 976)`, perfil `escena-2026-11-29` y
`examples/layout.2026-11-29.json`), clip `"viewer_count": true`, `streamcut profile --viewer-count`,
`detect_layout(viewer_count=…)`; clip 04 del día 9 re-renderizado igual al aprobado.

## v0.3 — bugs del primer stream real con la v0.2 (día 7, 2026-11-26) — corregir en este orden

El día 7 (`~/Desktop/Streams/Clips/2026-11-26 GTA VI dia 7 (ya fuimos al tacon)/`, VOD
`~/Desktop/Streams/VODs/2026-11-26 21-40-08.mp4`) se hizo completo con la v0.2 por MCP: 7 clips, 2 compilados,
resumen (`summary plan/render/export` por CLI) y FCPXML. Salió bien, pero estos problemas obligaron a usar
parches a mano. Cada arreglo lleva su test (sin video: fixtures JSON o clips sintéticos de 2–3 s con `lavfi`).

1. [x] **Piezas que no duran un número entero de cuadros** (`vertical.render_clip` etapa 1 y
   `summary/render.cut`): el video se corta con `fps=60,trim=duration={b-a}` (se redondea a cuadros) y el
   audio PCM con `-t {b-a}` (exacto). Cada pieza difiere ±8 ms y se acumula: `verify` falló con
   "video != audio (more than 1 frame)" en clips con muchas piezas (02, 06, Compilado 1) y en el capítulo 06
   del resumen. Arreglo: cuantizar los segmentos justo después de `tighten` a múltiplos de 1/60
   (`b = a + round((b - a) * 60) / 60`) y usar esos mismos segmentos para subtítulos, efectos y `dur`.
   Parche usado ese día: segmentos ya recortados y cuantizados con `keep` = todos (clips 02 y 06) y
   `plan.tighten` envuelto en una versión cuantizada (resumen, `_trabajo/summary_plan.json`).
2. [x] **Las piezas con desenfoque pierden un cuadro** (`censor.blur_filter` / cadena de `blur_ranges`):
   medido en el resumen, piezas 6297–6433 s del VOD: 3.000 s → 179 cuadros, 5.800 s → 347. Sin desenfoque
   dan el número exacto. Revisar `split`/`overlay`/`enable`/`trim` de esa cadena; test: pieza sintética con
   y sin desenfoque debe dar los mismos cuadros.
3. [x] **Al audio final le falta 1 cuadro AAC (≈21 ms)** en algunos clips aun con piezas exactas (02:
   video 59.733 s, audio decodificado 59.712 s). Viene de la etapa 2 (`loudnorm` → `afade` → AAC). Arreglo:
   `apad` + `atrim=duration={dur}` al final de la cadena de audio (sin `-shortest`, regla 4).
   Además **`verify` debe medir el audio decodificado** (muestras), no solo la duración del contenedor: en
   otro clip el contenedor decía 32.812 s y el audio real era 32.832 s (retardo del codificador AAC).
4. [x] **Inserts (meme) truenan en ffmpeg 4.4**: `summary/render.cut` usa
   `...loudnorm=I=-14:TP=-1.5,aresample=48000,asetpts=N/SR/TB` → "Cannot select channel layout for the
   link between filters Parsed_aresample_4 and Parsed_asetpts_5", aunque el archivo sea estéreo. Arreglo
   probado: `aformat=sample_fmts=s16:channel_layouts=stereo` después del segundo `aresample`. Revisar las
   demás cadenas con `loudnorm` (regla 2).
5. [x] **`dur` de los inserts**: el spec decía 2.159 s (audio del meme) pero el video del meme tiene 125
   cuadros (2.083 s) → capítulo desfasado. Arreglo: `plan` lee la duración real del insert (mínimo de video y
   audio, cuantizado a cuadros) y avisa si el spec no coincide.
6. [x] **El FCPXML/xmeml no lleva la censura**: el editor muestra el VOD sin desenfocar. Arreglo mínimo:
   un marcador "CENSURAR" por cada rango de `blur` que cae en el timeline (ese día se agregaron a mano con
   `todo_markers`); mejor: efecto de desenfoque con la caja de la cámara fuera.
7. [x] **Correcciones de transcripción sin herramienta**: se editó `words.json` a mano (mapa global, parches
   por `(tiempo, palabra)`, borrar palabras, unir números partidos "5" ".000" → "5000"). Arreglo: tool MCP
   `fix_words` + `streamcut fix` que guardan `_trabajo/corrections.json` y lo aplican de forma idempotente
   sobre `words.json` (guardar el original como `words (sin correcciones).json`); unir números en `transcribe`.
   Errores típicos del autor: "Ve al tacón" sale como "Veltacón/Beltacón/Meltakon", "votado" como "botado",
   "misión" como "visión", "Lucía" sin acento, "Ladies Night" como "Lady's night".
8. [x] **Rutas absolutas en el proyecto**: renombrar la carpeta (el tema se decide después de transcribir) y
   mover el VOD a `Streams/VODs` rompió `clips.json` (`mic_wav`, `words`, `src`), `project.json` y el FCPXML.
   Arreglo: rutas relativas a la carpeta del proyecto + tool `rename_project` y `relink_vod`.
9. [x] **Resumen en el MCP**: hoy solo existe por CLI. Tools `plan_summary(spec)`, `render_chapter(id)`,
   `export_project(format)` (jobs en segundo plano, como `render_clip`).
10. [x] **El servidor MCP no recarga código**: los renders corren en hilos del mismo proceso, así que un
    arreglo en el paquete no aplica hasta reiniciar Claude Desktop. Documentarlo en `docs/MCP.md`.

**Hecho (2026-11-29), notas:** 1–3: segmentos cuantizados (`timeline.quantize`), cada pieza se corta por
número de cuadros (`setpts=PTS-STARTPTS,fps=60,trim=end_frame=N`, audio `-t N/60`), el desenfoque va después
del corte, el video unido se renumera (`setpts=N/(60*TB)`: los timestamps irregulares del VOD hacían que la
salida a 60 fps repitiera un cuadro) y el audio final lleva `apad,atrim`; `verify` cuenta las muestras
decodificadas. Compilado 1 del día 7 re-renderizado: 140.350 s video = audio, capítulo 06 del resumen OK.
4: cadena única `audio.loudnorm()` (no hay ffmpeg 4.4 en la Mac para probarlo: el orden está en un test).
6: marcadores CENSURAR / QUITAR MÚSICA por clip en FCPXML y xmeml (no el efecto de desenfoque todavía).
7: `streamcut fix` / `fix_words`. 8: rutas relativas a `_trabajo/`, `rename_project`, `relink_vod`.
9: `plan_summary`, `render_summary(chapters?)`, `export_project(format)`. 10: `project_status` avisa
`server_outdated` y `docs/MCP.md` lo explica.

## v0.2 — primera versión funcional (checklist, en este orden)

1. [x] **Bug de `tighten` (`streamcut/timeline.py`)**: la fusión final usa `a - merged[-1][1] < 0.15`,
   que también es verdadero cuando `a` es *anterior* al final del segmento previo (segmentos no
   cronológicos, p. ej. un compilado o un clip que vuelve atrás). Resultado real: un clip de 60 s salió de
   4.5 s. Arreglo ya probado en producción: fusionar solo si `0 <= a - prev_end < 0.15`. Agregar test con
   segmentos no cronológicos (`legacy/vertical_clip_mc8.py` ya lo tiene corregido).
2. [x] **Censura `blur_ranges`** en clips (portar de `legacy/vertical_clip_mc8.py`: desenfoca el juego,
   conserva la caja de la cámara, en esos tramos `G` → `S`) y `BLUR` en el resumen
   (`legacy/summary_render_v4.py`). Rangos en tiempo del VOD. Tests de la lógica de intersección.
3. [x] **Salida con nombres finales**: cada clip se escribe como `NN - Título.mp4` (NN = orden con dos
   dígitos; `:` → ` - `; quitar `/ \ ? ¿ * " < > |`). Compilados en `Compilados/Compilado N - Título.mp4`.
   El campo `title` del clips JSON da el nombre; `id` queda solo como clave interna.
4. [x] **Compilados en el CLI**: un clip con `"kind": "compilado"` y muchos `segs` en orden cronológico
   (validar el orden y avisar si no lo está). Respaldo: concatenar clips ya hechos (`concat_clips.py`).
5. [x] **Comando `verify`** (regla 9 abajo): duraciones v/a, `silencedetect`, decodificación completa
   (`ffmpeg -v error -f null -`). Que `clips` lo corra al final de cada render y falle en voz alta.
6. [x] **Prueba de punta a punta** con el VOD del día 6 (`2026-11-22 14-55-53`, carpeta
   `~/Desktop/Streams/Clips/2026-11-22 GTA VI dia 6 (1000 seguidores)` tiene lo que se entregó con
   legacy). Comparar duración, cortes y subtítulos de 2–3 clips. Diferencias = bugs del port.
7. [x] **Instalación en la Mac del autor** documentada y probada (venv, ffmpeg con libass, Poppins):
   `docs/INSTALL-macOS.md`, `streamcut doctor`. Homebrew: `ffmpeg-full` (el `ffmpeg` normal no trae libass)
   con `/opt/homebrew/opt/ffmpeg-full/bin` primero en el `PATH`; perfil de OBS `examples/layout.2026-11-17.json`.
   En su Mac no hay límite de tiempo por comando: no hace falta partir clips largos en partes
   (eso era una limitación del entorno remoto donde se hicieron los legacy).

Fuera de la v0.2: elegir momentos/títulos automáticamente con un LLM (por ahora `candidates` + criterio
humano o de Claude escribiendo el clips JSON), MCP, GUI.

## Comandos

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,dev,mcp]"      # faces = OpenCV (YuNet, cualquier versión ≥4.8) + Pillow; mcp = servidor MCP
pytest -q -n auto                      # tests (~40 s, sin media); ruff check . = errores reales
streamcut doctor                       # revisa ffmpeg (libass, libx264) y la fuente
streamcut --help                       # CLI: transcribe | candidates | fix | faces | clips | verify | concat | profile | doctor | mcp | ui | summary plan/render/export
```

Requisitos de sistema: **ffmpeg con libass y libx264** (macOS: `brew install ffmpeg-full`, keg-only → PATH),
fuente **Poppins** (`brew install --cask font-poppins`). Ver `docs/INSTALL-macOS.md`.

## Arquitectura y conceptos

- **Dos tiempos**: *tiempo del VOD* (segundos en el archivo original) y *tiempo de salida* (en el
  video final). Todo efecto se define en tiempo del VOD y se mapea con `timeline.map_time`.
- **Flujo**: transcribir → elegir segmentos (`segs` en tiempo del VOD) → `tighten` (recortar silencios
  a la voz, partir en pausas) → cortar cada segmento por separado → componer layout → subtítulos ASS →
  codificar → verificar.
- **Pistas de audio OBS** (configurables): `a:0` mezcla (lo que se publica), `a:1` juego,
  `a:3` **solo micrófono** (se usa para transcribir y para medir volumen; nunca transcribas la mezcla).
  La mezcla = juego + micrófono (comprobado): con `music_ranges` se rearma el audio como mic + juego bajado
  (`streamcut/audio.py`) para quitar música con derechos sin perder la voz.
- **Normalización**: el frame se escala a 2560×1440 antes de recortar; todos los recortes de layout están
  en ese espacio.
- **Layouts verticales**: `S` split (cámara 1080×834 arriba, juego 1080×1086 abajo), `Z` split con zoom a
  la cara (reacciones fuertes), `G` juego completo (recorte 810×1440 centrado), `C` solo cámara
  (recorte 1200×1440 siguiendo la cara, sobre fondo desenfocado). `auto_layout` elige por volumen del mic.
- **Layout de OBS por stream**: la posición de la facecam cambia entre escenas/streams. Hoy hay dos:
  - stream 2026-11-08/09: caja 1080p `(262,202,2,876)` (abajo-izquierda)
  - desde 2026-11-17: borde 1080p x 34–323, y 492–708 → recorte 2560 `CAM=(358,276,60,662)`
  Debe vivir en `examples/layout.json` / un perfil, **nunca hardcodeado**.
- **EDL del resumen** (`summary/plan.py`): capítulos → items (segmentos, `MEME`), transiciones `xfade`
  entre escenas distantes (>45 s), `lead` (J-cut: el audio del siguiente entra antes), efectos en tiempo de
  salida: `cam` (pop-up de cámara), `zoom`, `sticker`, `sfx`, `BLUR`.

## Reglas aprendidas a golpes (NO romper)

1. **Cortar cada segmento por separado** con un solo `-ss` de entrada y unir con el *concat demuxer*.
   Varios `-ss` en un filtergraph = silencios y saltos en los cortes.
2. **Sincronía A/V**: en cada pieza usa `trim=duration=D` en video **y** `-t D` de salida; audio con
   `aformat=s16:48000:stereo` antes de `aresample`. Si no, el video queda más largo que el audio y el
   lipsync se desfasa acumulativamente.
3. **`xfade` con demuxers separados** para video y audio (si no, OOM en máquinas de 4 GB).
4. Inserts (meme, etc.): `setpts=PTS-STARTPTS` / `asetpts=PTS-STARTPTS`; nunca `-shortest` con `loudnorm`.
   En ffmpeg ≥ 7 `loudnorm` corre los timestamps ~0.1 s (audio retrasado): siempre `asetpts=N/SR/TB` después.
5. **Subtítulos**: nunca dos a la vez (recortar el fin de cada uno al inicio del siguiente) y **agrupar
   por fragmento/ítem**, no solo por tiempo (en los J-cuts se mezclaban frases de dos tomas).
6. Zooms y pop-ups **dentro de una sola toma**, nunca cruzando un corte o una transición.
7. Compatibilidad **ffmpeg 4.4 a 9.x** (no existe la transición `zoomin`; usar `fadewhite`). En ffmpeg ≥ 7
   `-filter_complex_script` ya no existe: usar `media.filter_script_args`.
8. **Transcribir por bloques de 15 min** (faster-whisper `small`, int8, `word_timestamps`, VAD, `language=es`):
   el archivo completo de 2 h se queda sin memoria. Pasar audio como numpy (evita problemas de `av`).
9. **Verificar después de cada render**: duraciones de video y audio iguales (±1 frame) y
   `silencedetect=n=-45dB:d=0.6` sin silencios. Un render no está listo sin esto.
10. **Limpiar temporales** (`/tmp/seg_*`) al terminar cada clip: llenaron el disco una vez.
11. Rutas en FCPXML: absolutas `file:///…` URL-encoded; si se mueven los archivos, reescribirlas y validar
    con `xmllint --dtdvalid legacy/fcpxml_subset_1_10.dtd`.

## Funciones a portar desde `legacy/` (prioridad)

1. **Título gancho** (`hook`): **apagado por defecto** (el autor no quiere títulos dentro del clip desde
   2026-11-21). Si se porta, que sea opcional (`"hook": true`); el título siempre va en el nombre del archivo.
2. **Censura** (`blur_ranges`): desenfoque del juego conservando la caja de la cámara; en esos tramos el
   layout `G` se convierte en `S` para que siempre se vea la cara. También en el resumen (`BLUR`).
3. **Diálogos del juego** (`game_subs`: `[ini, fin, "LUCÍA", texto]`) como segunda pista de subtítulos con
   nombre en color + `mask_band` (tapa los subtítulos originales) + `no_full_game`.
4. **Modo cámara por clip** (`mode: "cam"`) con `faces.json` (Haar, OpenCV 4.x) y `cam_x` de respaldo.
5. **Compilados** = un clip con muchos `segs` **ordenados cronológicamente** (no concatenar clips ya
   renderizados, salvo como respaldo con `concat_clips.py`).
6. **Correcciones de transcripción**: mapa global de palabras, parches por `(tiempo, palabra)`, borrados
   por rango e inserción de una línea completa (p. ej. cuando el streamer lee el chat).
7. Resumen: stickers, SFX con volumen/recorte, pop-up de cámara, zoom, meme, censura, J-cuts.
8. FCPXML: VOD + audio mezcla + carriles de SFX + títulos + marcadores por capítulo.

## Criterio editorial (de datos reales)

Clip con mejor resultado: *"En búsqueda del taconcito en GTA VI"* — 78K vistas, 36.8 % lo vio completo,
25 s de 48 s de vista promedio, 96.5 % desde For You, pero solo 4 comentarios y 27 seguidores.

- **Objetivo en el primer segundo** (pregunta o misión: "avísenme si ven un taconcito").
- **Mini historia completa**: objetivo → intentos → remate. Hilos que se repiten en el stream valen oro.
- **Regla de tres** y cortes cada ~3 s, sin aire muerto. Duración 40–65 s.
- **Cerrar con remate o llamada a la acción** (seguir, comentar); es lo que faltó en el viral.
- Mezcla de algo **muy local (México)** + juego en tendencia.
- **Siempre**: orden cronológico, censurar desnudos, no mostrar nombres completos de gente del chat,
  evitar tramos con música con derechos (YouTube, radio del juego) en lo posible.

## Salida (preferencias del autor)

- Carpeta por stream: `~/Desktop/Streams/Clips/AAAA-MM-DD <juego> dia N (<tema>)/`.
- Clips `NN - Título.mp4`, compilados en `Compilados/`, resumen
  `Resumen del stream AAAA-MM-DD - estilo supercut.mp4`, FCPXML en `Final Cut/` con su carpeta de media,
  temporales en `_trabajo/`.
- Títulos en español, tipo gancho de TikTok; nada de título quemado en el video.

## Convenciones

- Python ≥ 3.10, funciones pequeñas y puras para lo que es matemática de tiempos (fácil de testear).
- Código, comentarios y commits **en inglés**; textos de UI/subtítulos pueden estar en español.
- Toda constante dependiente del stream (cajas, pistas, fuente) va en configuración, no en código.
- Tests con `pytest` para `timeline` (map_time, tighten, chunk), `plan` (EDL) y FCPXML (validación DTD).
  Los tests no deben requerir video: usar fixtures JSON pequeños.
- **Nunca** subir media, VODs, `words.json`, modelos, ni rutas personales (`.gitignore` ya lo cubre).

## Siguientes pasos sugeridos

0. ✅ **v0.7** (sección "v0.7", arriba). Pendiente de datos reales: `cam_only_chat` y `viewer_count` del perfil de la
   escena de reacción, y probar `archive --go` con diciembre completo.
1. Terminar la checklist de la v0.2 (arriba). Después, portar el resto de la lista anterior con tests.
2. ✅ Perfiles asistidos: `streamcut profile <VOD> --name X` / MCP `detect_layout` (caja de facecam + pistas de
   audio, vista previa) → `~/.streamcut/profiles/X.json`, usable como `--layout X`. Perfil del autor:
   `escena-2026-11-17`. Siguiente: posición de la cara dentro de la caja (`zoom_y`) y recortes del juego.
3. `streamcut/mcp_server.py`: ya existe (ver `docs/MCP.md`), con resumen y correcciones; falta un `preview`
   en video y el efecto de desenfoque real en los proyectos editables.
4. `skills/streamcut-editor/SKILL.md`: ya existe; mantenerla al día cuando cambien herramientas o el criterio.
5. GUI web: primera versión hecha; siguiente: aprobar/rechazar propuestas y editar títulos desde la página.
