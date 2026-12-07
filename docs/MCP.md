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
| `open_project(out_dir, src?, layout?)` | Abre o crea el proyecto de un stream. `out_dir` es la carpeta de salida del stream; los archivos de trabajo van en `out_dir/_trabajo`. |
| `project_status()` | VOD, transcripción, clips (duración estimada, renderizado o no), trabajos en curso. |
| `transcribe(model?, language?, force?)` | Trabajo en segundo plano: pista del micrófono → `words.json` (~10 min para 3 h). Retoma una transcripción interrumpida; no repite una completa salvo con `force`. |
| `job_status(job_id?)` | Estado de un trabajo: corriendo / terminado / falló, con el resultado o el error. |
| `candidates(top?)` | Las reacciones más fuertes con la transcripción alrededor. |
| `search_transcript(query)` | Dónde se dice una palabra o frase (sin importar acentos ni mayúsculas). |
| `read_transcript(start, end)` | Transcripción de un tramo, una línea por frase (≤ 15 min). |
| `get_frame(t)` | Imagen del VOD en `t`. |
| `preview_range(start, end, n?)` | n imágenes de un tramo en una sola hoja. |
| `list_clips()` / `get_clip(id)` | Clips del proyecto / un clip con su transcripción. |
| `add_clip(title, segs, ...)` / `update_clip(id, changes)` / `remove_clip(id)` | Editan `clips.json`. |
| `render_clip(id)` | Trabajo en segundo plano: renderiza `NN - Título.mp4` y lo verifica. |
| `fix_words(map?, patches?, delete?, insert?)` | Corrige la transcripción (se guarda en `_trabajo/corrections.json` y se vuelve a aplicar sobre el original cada vez). |
| `rename_project(new_name)` / `relink_vod(src)` | Renombra la carpeta del stream / apunta a un VOD que se movió (las rutas dentro del proyecto son relativas). |
| `plan_summary(spec, assets?)` | Planea el resumen horizontal; devuelve capítulos, duraciones y avisos. |
| `render_summary(chapters?)` | Trabajo en segundo plano: renderiza el resumen (o algunos capítulos) y lo verifica. |
| `export_project(format)` | Resumen editable: `fcpxml` (Final Cut Pro) o `xmeml` (Premiere Pro / DaVinci Resolve). |

Los tiempos son segundos del VOD o `"h:mm:ss"`. Las operaciones largas devuelven un `job_id`; consulta
`job_status`. Las instrucciones del servidor incluyen el flujo de trabajo y el criterio editorial de
los clips.

Para v04, `add_clip` y `update_clip` aceptan `caption_mode` (`face` o `fixed`), que prevalece sobre el perfil del creador.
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
