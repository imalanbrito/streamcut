# Editar un stream con un agente de IA

**Español** · [English](AGENT-GUIDE.en.md)

streamcut tiene dos partes que convierten a un agente de IA en un editor de video útil:

- **El servidor MCP** (`streamcut mcp`) le da herramientas al agente: transcribir, buscar en la
  transcripción, ver cuadros del video, escribir clips, renderizar, verificar, planear el resumen y
  exportar el proyecto editable.
- **La skill** ([`skills/streamcut-editor/SKILL.md`](../skills/streamcut-editor/SKILL.md)) le da
  criterio editorial: el flujo de trabajo, qué hace que un clip corto funcione, títulos, descripciones
  y reglas de seguridad.

Esta guía tiene dos públicos. **Los creadores** lo configuran una vez (parte 1) y después solo hablan
con el agente (partes 2–4). **Los agentes de IA** que trabajen con streamcut deben leer la parte 5.

---

## 1. Configuración (una vez, ~10 minutos)

### 1.1 Instala streamcut

Sigue el [Inicio rápido](../README.md#inicio-rápido) del README, con el extra `mcp`
(`pip install -e ".[faces,mcp]"`). `streamcut doctor` debe terminar con `all good`.

Anota dos rutas, porque la app del agente las necesita:

```bash
which streamcut            # p. ej. /Users/tu-usuario/streamcut/.venv/bin/streamcut
dirname "$(which ffmpeg)"  # p. ej. /opt/homebrew/opt/ffmpeg-full/bin
```

### 1.2 Conecta el servidor MCP

<details open>
<summary><b>Claude Desktop</b></summary>

Edita `~/Library/Application Support/Claude/claude_desktop_config.json` (Configuración →
Desarrollador → Editar configuración) y agrega:

```json
{
  "mcpServers": {
    "streamcut": {
      "command": "/Users/tu-usuario/streamcut/.venv/bin/streamcut",
      "args": ["mcp"],
      "env": {"PATH": "/opt/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/bin:/usr/bin:/bin"}
    }
  }
}
```

Cierra Claude Desktop por completo y vuelve a abrirlo. Las apps que abres desde el Dock no leen tu
`~/.zshrc`, así que el `PATH` de `env` debe apuntar al ffmpeg que trae libass.
</details>

<details>
<summary><b>Claude Code</b></summary>

Desde la carpeta de streamcut:

```bash
claude mcp add streamcut --scope user \
  --env PATH="$(dirname "$(which ffmpeg)"):/usr/bin:/bin" \
  -- "$PWD/.venv/bin/streamcut" mcp
```
</details>

<details>
<summary><b>Cualquier otro cliente MCP</b> (Cursor, Cline, Continue, tu propio agente…)</summary>

Es un servidor **stdio** estándar: el comando es la ruta completa de `streamcut` con el argumento
`mcp`, y el `PATH` de su entorno debe incluir un ffmpeg con libass. El servidor también manda
instrucciones breves del flujo de trabajo a los clientes que las aceptan.
</details>

### 1.3 Instala la skill

| App | Cómo |
|---|---|
| **Claude Desktop / claude.ai** | Descarga `streamcut-editor.zip` de la [última versión](https://github.com/imalanbrito/streamcut/releases/latest) (o comprime la carpeta `skills/streamcut-editor`) → Configuración → Capacidades → Skills → Subir. |
| **Claude Code** | `ln -s "$PWD/skills/streamcut-editor" ~/.claude/skills/streamcut-editor` (todos los proyectos), o ponla en `<proyecto>/.claude/skills/`. |
| **Otros agentes** | Agrega el contenido de `SKILL.md` a las instrucciones del agente (system prompt o archivo de reglas). Es Markdown normal y no depende de Claude. |

La skill está en inglés porque la leen los agentes; el agente te habla en el idioma de tu perfil.

### 1.4 Comprueba que funciona

Pregúntale al agente:

> ¿Qué herramientas de streamcut tienes? Muéstrame mi perfil de creador.

Debe listar las herramientas y llamar a `creator_profile()`. Si no aparecen, ve a
[Problemas comunes](#problemas-comunes).

### 1.5 (Opcional) Míralo trabajar

```bash
streamcut ui ~/Videos/Clips        # tu carpeta de clips
```

Abre http://127.0.0.1:8765 junto al chat. Verás los clips de cada stream con reproductor y el
resultado de la verificación, los trabajos en curso (avance de la transcripción, renders), una línea
de tiempo del VOD con los clips encima y la transcripción.

---

## 2. Tu primer stream

Pide lo que quieres con tus palabras:

> Edita mi stream de ayer: `~/Videos/VODs/2026-12-03 21-40-08.mp4`. Propón clips; no renderices nada
> hasta que yo los apruebe.

La primera vez, el agente sigue estos pasos:

1. **Te conoce.** Como tu perfil de creador está vacío, te hace unas preguntas en un solo mensaje:
   el idioma de tus streams, dónde guardar los clips, cómo nombrar las carpetas de cada stream y tu
   estilo de títulos (mándale 2–3 títulos que te gusten). Guarda las respuestas en
   `~/.streamcut/creator.json`.
2. **Aprende tu escena de OBS.** Corre `detect_layout` sobre la grabación y te muestra una vista
   previa con la cámara encontrada y la vista dividida. Revisa que tu cara completa quede dentro del
   recuadro. Esto se hace una vez por escena de OBS.
3. **Crea la carpeta del proyecto** y **transcribe** en segundo plano (~10 min para 3 h). Solo
   transcribe la pista del micrófono.
4. **Corrige la transcripción** donde importa: nombres, modismos, términos del juego. Esas palabras
   se vuelven los subtítulos. Puede ofrecerte guardar en tu perfil las correcciones que se repiten.
5. **Recorre el stream.** Lee las reacciones más fuertes y busca los chistes recurrentes y los
   objetivos que regresan a lo largo del stream.
6. **Te propone 3–8 clips**, cada uno con título, por qué funciona (gancho → historia → remate), los
   tramos con lo que se dice y la duración estimada. **Todavía no renderiza nada.**
7. **Cuando das el visto bueno,** revisa los cuadros (desnudos, nombres del chat legibles, música con
   derechos), renderiza en segundo plano y verifica cada archivo. Te dice los nombres de los archivos.

Lo que queda en la carpeta del stream:

```
2026-12-03 mi tema/
├── 01 - Título del primer clip.mp4
├── 01 - Título del primer clip.txt   ← texto para publicar: gancho, pregunta, hashtags
├── 02 - …
├── Compilados/Compilado 1 - ….mp4    ← si pediste compilados
└── _trabajo/                         ← transcripción, clips.json, temporales
```

Desde entonces, empezar un stream nuevo es solo: *"Stream nuevo, está en …"*.

---

## 3. Peticiones que funcionan

**Encontrar momentos**
- *"¿Cuáles son los 5 mejores momentos? Busca chistes que se repitan, no solo gritos."*
- *"Encuentra todas las veces que hablé de cuántos espectadores tengo y haz un compilado."*
- *"¿Hay un clip en la parte donde nos perdimos en la ciudad (como en 1:20:00)?"*

**Cambiar un clip**
- *"Clip 3: empieza 2 segundos antes y termina en la risa."*
- *"El clip 2 está muy largo, déjalo en 45 s y conserva el remate."*
- *"Cámbiale el título al clip 4 por algo que dé más curiosidad."*
- *"En el clip 1 pon la cara en grande cuando grito."* (estilo v04: `face_ranges`)
- *"En 1:02:10 leo un mensaje del chat. Muéstralo como tarjeta de chat."* (v04: `chat_cards`)
- *"Blanco y negro en el fail del final."* (v04: `bw_ranges`)

**Seguridad**
- *"Hay un NPC desnudo como en 2:14:30. Desenfócalo."* (`blur_ranges`)
- *"En el clip 5 suena una canción en la radio. Quita la música pero deja mi voz."* (`music_ranges`)

**Resumen y proyecto editable**
- *"Haz el resumen supercut del stream, de 5–6 minutos, 6 capítulos, con un meme recurrente."*
- *"Exporta el resumen para Final Cut"* / *"…para DaVinci Resolve."*

**Tu perfil**
- *"De ahora en adelante mis clips deben durar 30–45 s."*
- *"Recuerda que la transcripción siempre escribe 'for night' cuando digo 'Fortnite'."*
- *"Usa el estilo v04 y pon mi usuario de Twitch en los clips: micanal."*

---

## 4. Revisar y ajustar

- Mira los clips (o ábrelos en `streamcut ui`). Pide cambios por número de clip. El agente edita el
  clip y lo vuelve a renderizar; el archivo anterior se reemplaza.
- Un clip **está listo solo cuando pasa la verificación**: audio y video de la misma duración, sin
  silencios inesperados y sin errores al decodificar. El agente arregla los fallos por su cuenta
  (normalmente un tramo demasiado corto o en silencio).
- Nunca se publica nada. Tú recibes archivos y decides qué subir.
- Cuando un título o formato funcione en tu canal (o no funcione), díselo al agente. Puede guardar la
  lección como `editorial_notes` en tu perfil, y esas notas tienen prioridad sobre los consejos
  generales desde entonces.

---

## 5. Para agentes de IA

Si eres un agente al que le pidieron editar un stream con streamcut:

1. **Sigue [`skills/streamcut-editor/SKILL.md`](../skills/streamcut-editor/SKILL.md).** Es la
   referencia para el flujo de trabajo y el criterio editorial.
2. **Llama primero a `creator_profile()`.** Si reporta campos en `missing`, configura el perfil con
   el creador antes de editar. Su perfil (idioma, estilo de títulos, `editorial_notes`) tiene
   prioridad sobre los consejos generales.
3. **Propón antes de renderizar**, salvo que el creador te haya dicho que adelante. Los renders tardan
   minutos.
4. **Los tiempos son segundos del VOD** (o `"h:mm:ss"`). Todo efecto se coloca en tiempo del VOD;
   streamcut lo traduce al video final.
5. **Las operaciones largas son trabajos en segundo plano** (`transcribe`, `render_clip`,
   `render_summary`): inícialas, consulta `job_status` y mientras tanto haz algo útil, como leer la
   transcripción o escribir el siguiente clip.
6. **Mira antes de renderizar** (`preview_range`). Desenfoca desnudos y nombres del chat legibles, y
   resuelve la música con derechos. No es opcional.
7. **Un render está listo solo cuando su `ok` es verdadero.** Reporta los problemas con honestidad; no
   des por terminado un render que falló.
8. **Nunca publiques nada y nunca pongas datos del creador en el repositorio.** Esos datos van en el
   perfil del creador.
9. Si `project_status` muestra `server_outdated`, pide al creador que reinicie su app cuando no haya
   trabajos corriendo. El servidor solo carga código nuevo al iniciar.

**Sin MCP** (p. ej. un agente de programación con terminal): usa la línea de comandos. Los archivos
son los mismos: escribe `_trabajo/clips.json` (formato en
[ARCHITECTURE.md](ARCHITECTURE.md#clipsjson)) y corre `streamcut clips`. La tabla de herramientas de
la skill da el comando equivalente de cada herramienta.

---

## Problemas comunes

| Síntoma | Solución |
|---|---|
| El agente no tiene herramientas de streamcut | Revisa la ruta de `command` (`which streamcut` dentro del venv) y reinicia la app por completo. En Claude Desktop, Configuración → Desarrollador muestra el registro del servidor. |
| `MISSING filter ass` / no salen subtítulos | La app ve otro ffmpeg: pon en el `env` del servidor un `PATH` con el ffmpeg que trae libass. |
| `server_outdated` | Actualizaste streamcut (`git pull`) con la app abierta: reiníciala cuando no haya trabajos corriendo. |
| Se interrumpió una transcripción | Pídela otra vez. Retoma desde el bloque que faltaba. |
| El seguimiento de cara / v04 falla sin internet | El modelo de caras se descarga a `~/.streamcut/models/` la primera vez que un clip lo necesita: haz ese primer render con internet. |
| El recuadro de la cámara está mal | Pide al agente que corra `detect_layout` otra vez con `candidate=2`/`3`, o dale el recuadro a mano. |
| Un clip no pasa la verificación | Pide al agente que lea el reporte. Normalmente un tramo está en silencio o dura menos de un segundo. |

Más: [MCP.md](MCP.md) (todas las herramientas), [CREATOR.md](CREATOR.md) (campos del perfil),
[ARCHITECTURE.md](ARCHITECTURE.md) (archivos y formatos, en inglés).
