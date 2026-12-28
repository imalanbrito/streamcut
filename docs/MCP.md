# Servidor MCP

**Español** · [English](MCP.en.md)

¿Eres nuevo? Empieza con la [guía para agentes de IA](AGENT-GUIDE.md), paso a paso; esta página es la
referencia.

`streamcut mcp` corre un servidor MCP por stdio para que un agente de IA (Claude Desktop, Claude Code,
cualquier cliente MCP) edite un stream: abrir el proyecto, transcribir, buscar en la transcripción,
ver cuadros del video, escribir clips y renderizarlos.

```bash
pip install -e ".[mcp]"
streamcut mcp
```

## Conectarlo

El cliente inicia el servidor por su cuenta, así que dale la ruta completa del ejecutable `streamcut`
dentro del venv. Las apps con ventana (Claude Desktop) **no** leen `~/.zshrc`: pon en la configuración
un `PATH` con el ffmpeg que trae libass.

**Claude Desktop** — `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "streamcut": {
      "command": "/RUTA/ABSOLUTA/A/streamcut/.venv/bin/streamcut",
      "args": ["mcp"],
      "env": {"PATH": "/opt/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/bin:/usr/bin:/bin"}
    }
  }
}
```

Reinicia Claude Desktop después de editarlo.

**Claude Code** (desde la carpeta del repo):

```bash
claude mcp add streamcut --env PATH="/opt/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/bin:/usr/bin:/bin" \
  -- "$PWD/.venv/bin/streamcut" mcp
```

## Herramientas

| Herramienta | Qué hace |
|---|---|
| `detect_layout(src, name, candidate?, cam?)` | Una vez por escena de OBS: detecta el recuadro de la cámara y las pistas de audio, guarda el perfil `name` y devuelve una vista previa para revisarla. |
| `creator_profile()` / `save_creator_profile(fields)` | Quién edita (idioma, carpetas, estilo de títulos, notas del canal, correcciones habituales); si falta, el agente lo configura con el creador. Ver `docs/CREATOR.md`. |
| `open_project(out_dir, src?, layout?)` | Abre o crea el proyecto de un stream. `out_dir` es la carpeta de salida del stream; los archivos de trabajo van en `out_dir/_trabajo`. Un proyecto nuevo (o un perfil nuevo) se revisa contra el VOD (~5 s): si la caja de la facecam del perfil de OBS no coincide con la escena de esa grabación, devuelve `layout_warning` con el perfil guardado que sí coincide. |
| `set_layout(name)` | Cambia el perfil de OBS del proyecto (nombre guardado o ruta JSON) sin editar archivos y lo revisa contra el VOD; los clips ya renderizados no cambian. |
| `project_status()` | VOD, transcripción, clips (duración estimada, renderizado o no), trabajos en curso. |
| `transcribe(model?, language?, force?)` | Trabajo en segundo plano: pista del micrófono → `words.json` (~10 min para 3 h). Retoma una transcripción interrumpida; no repite una completa salvo con `force`. Sin `language` usa el del perfil de creador. |
| `job_status(job_id?)` | Estado de un trabajo: corriendo / terminado / falló, con el resultado o el error. |
| `candidates(top?)` | Las reacciones más fuertes con la transcripción alrededor. |
| `search_transcript(query)` | Dónde se dice una palabra o frase (sin importar acentos ni mayúsculas). |
| `read_transcript(start, end)` | Transcripción de un tramo, una línea por frase (≤ 15 min). |
| `get_frame(t)` | Imagen del VOD en `t`. |
| `preview_range(start, end, n?)` | n imágenes de un tramo en una sola hoja; si el tramo (≤ 10 min) tiene una escena de solo cámara o la cámara apagada, un aviso en texto. |
| `list_clips()` / `get_clip(id)` | Clips del proyecto / un clip con su transcripción. |
| `add_clip(title, segs, ...)` / `update_clip(id, changes)` / `remove_clip(id)` | Editan `clips.json`. `add_clip` (y `update_clip` al cambiar `segs`) devuelve `scene_warnings` por segmento; `list_clips` también los muestra. |
| `render_clip(id)` | Trabajo en segundo plano: renderiza `NN - Título.mp4` y lo verifica. Si ese clip ya se está renderizando, lo dice en vez de lanzarlo otra vez. |
| `fix_words(map?, patches?, delete?, insert?)` | Corrige la transcripción (se guarda en `_trabajo/corrections.json` y se vuelve a aplicar sobre el original cada vez). |
| `rename_project(new_name)` / `relink_vod(src)` | Renombra la carpeta del stream / apunta a un VOD que se movió (las rutas dentro del proyecto son relativas). |
| `plan_summary(spec, assets?)` | Planea el resumen horizontal; devuelve capítulos, duraciones y avisos. |
| `render_summary(chapters?)` | Trabajo en segundo plano: renderiza el resumen (o algunos capítulos) y lo verifica. |
| `export_project(format)` | Resumen editable: `fcpxml` (Final Cut Pro) o `xmeml` (Premiere Pro / DaVinci Resolve). |
| `storage_status()` | Espacio libre, lo que ocupa cada stream (por mes, y si ya está en el archivo) y el disco de archivo; avisa si queda menos de `storage_warn_gb`. |
| `archive_streams(month?, names?, dry_run?, delete_source?)` | Copia streams terminados (carpeta + VOD) a `archive_root/<mes>/…` y revisa cada archivo (tamaño y número). Por defecto solo dice qué haría; con `dry_run: false` es un trabajo con progreso, que se puede retomar. `delete_source` borra lo local solo si todo coincide y nada cambió mientras se copiaba (nunca tus herramientas). |
| `restore_stream(name, with_vod?)` | Trae de vuelta un stream archivado (y su VOD) para editarlo o volver a renderizar. Se niega si aquí hay archivos más nuevos que en el archivo. |

Los tiempos son segundos del VOD o `"h:mm:ss"`. Las operaciones largas devuelven un `job_id`; consulta
`job_status`. Las instrucciones del servidor incluyen el flujo de trabajo y el criterio editorial de
los clips.

**Cambios de escena.** Cada segmento se revisa a 2 cuadros por segundo (YuNet, guardado en `_trabajo/scenes.json`):
si en la caja de la facecam no hay cara ni se parece a la cámara de ese stream, y hay una cara grande en otro lado,
es una escena de **solo cámara**; si no hay cara en ningún lado, la cámara está **apagada o vacía**. El estilo v04
muestra la solo cámara a pantalla completa siguiendo la cara (encuadre `C`) y la cámara apagada sin la tarjeta
(encuadre `N`); el resumen v05 hace lo mismo. `add_clip`, `list_clips`, `preview_range` y `plan_summary` avisan
antes de renderizar. Si un aviso está mal, `scene_check: false` en el clip (o en el spec) lo desactiva. Si la escena de solo cámara tiene
su propio chat, agrega su caja al perfil de OBS como `cam_only_chat` (lienzo 2560×1440, igual que `chat`): se
difumina siempre en los clips y en el resumen con las mismas reglas que `chat`. Si la caja
nunca tiene una cara en todo el VOD (perfil de OBS equivocado, una cara que el detector no ve), la revisión se salta
y lo dice.

Para v04, `add_clip` y `update_clip` aceptan `caption_mode` (`face` o `fixed`), que prevalece sobre el perfil del creador, y `game_view`: `fit` pone el cuadro completo del stream (16:9) a todo lo ancho debajo de la cara, para reacciones a tráileres, shows o cualquier cosa donde importa toda la pantalla; en ese panel se difuminan la cámara chica de la escena, el contador y el chat del perfil de OBS. `crop` (por defecto, o el `game_view` del perfil del creador) usa los recortes de siempre. `null` en `update_clip` quita el campo.

Videos sin facecam (vlogs, podcasts con una cámara): `framing: "vlog"` hace todo el clip en el encuadre `C` (un recorte 9:16 del cuadro completo que sigue la cara) y `wide_ranges` (tiempo del VOD) muestra esos tramos como el cuadro 16:9 completo, centrado sobre una copia difuminada (paisajes, un escenario, tomas de grupo). `content_box` `[w, h, x, y]` (lienzo 2560x1440) limita el recorte, p. ej. para dejar fuera subtítulos ya quemados en el video. Usa un perfil de OBS con la cámara = cuadro completo (`detect_layout(cam=[2560, 1440, 0, 0])`) y `scene_check: false`. `handle` también acepta el nombre de uno de los `handles` del perfil (otro nombre de canal con su color e ícono).
En el spec del resumen, `chat_blur_ranges` recibe pares de segundos del VOD y desenfoca el recuadro de chat de OBS durante esos intervalos. `blur_chat: true` abarca todo el resumen. `chapter_titles` controla los títulos de v05 por encima del ajuste del perfil.

## Ejemplo de sesión

> El stream de hoy está en `~/Videos/VODs/2026-11-23 15-00-00.mp4`. Transcríbelo y propón 5 clips;
> renderiza los que yo apruebe.

El agente lee `creator_profile` (y, la primera vez, pregunta al creador los campos que faltan y los
guarda), nombra la carpeta del proyecto con el patrón del creador, llama a `open_project`,
`transcribe`, consulta `job_status`, lee `candidates` y `search_transcript`, revisa momentos con
`preview_range`, escribe clips con `add_clip` y los renderiza con `render_clip`.

## Actualizar streamcut

El servidor renderiza en hilos de su propio proceso, así que **los cambios al paquete (un arreglo, un
`git pull`) solo aplican cuando el cliente reinicia el servidor**: en Claude Desktop, ciérralo y
vuelve a abrirlo. `project_status` dice `server_outdated` cuando el código en disco es más nuevo que el
servidor en marcha. No reinicies mientras corre un trabajo: las transcripciones retoman donde se
quedaron, pero los renders empiezan de nuevo.

## Ver lo que hace el agente

Corre `streamcut ui <carpeta de clips>` (el `clips_root` del creador) en una terminal y deja la
página abierta junto a Claude Desktop. Lista cada carpeta de stream con proyecto y, para la
seleccionada, muestra los clips (con reproductor y el resultado de la verificación), los trabajos en
curso (avance de la transcripción, renders), una línea de tiempo del VOD con los tramos de cada clip
y las reacciones fuertes, y la transcripción del tramo en el que hagas clic. Se actualiza cada 2.5 s
y solo lee archivos, así que funciona igual con la terminal.

## Skill editorial

`skills/streamcut-editor/SKILL.md` enseña al agente a editar con estas herramientas: el flujo de
trabajo (recorrer el stream, proponer y después renderizar), qué hace que un clip funcione, los
títulos y las reglas de seguridad (desenfocar desnudos, no mostrar nombres del chat, evitar música
con derechos).

- **Claude Code**: copia o enlaza la carpeta en `~/.claude/skills/` (todos los proyectos) o en
  `<proyecto>/.claude/skills/` (un proyecto):
  `ln -s "$PWD/skills/streamcut-editor" ~/.claude/skills/streamcut-editor`
- **Claude Desktop / claude.ai**: descarga `streamcut-editor.zip` de la última versión (o comprime la
  carpeta `streamcut-editor`) y súbelo en Configuración → Capacidades → Skills.
- **Otros agentes**: agrega `SKILL.md` a las instrucciones del agente.
