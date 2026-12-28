<p align="center">
  <img src="docs/assets/logo.svg" width="140" alt="logo de streamcut">
</p>

<h1 align="center">streamcut</h1>

<p align="center"><b>Español</b> · <a href="README.en.md">English</a></p>

<p align="center">
  <b>Convierte la grabación de tu stream en clips verticales, un resumen estilo supercut y un proyecto editable, con un agente de IA como editor.</b>
</p>

<p align="center">
  <a href="https://github.com/imalanbrito/streamcut/releases/latest"><img alt="versión" src="https://img.shields.io/github/v/release/imalanbrito/streamcut?label=versi%C3%B3n"></a>
  <a href="https://github.com/imalanbrito/streamcut/actions/workflows/tests.yml"><img alt="tests" src="https://github.com/imalanbrito/streamcut/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <a href="LICENSE"><img alt="licencia" src="https://img.shields.io/badge/licencia-MIT-green"></a>
</p>

<p align="center">
  <a href="#inicio-rápido">Inicio rápido</a> ·
  <a href="docs/AGENT-GUIDE.md">Usarlo con un agente de IA</a> ·
  <a href="docs/ARCHITECTURE.md">Cómo funciona</a>
</p>

---

Haces un stream de tres horas. streamcut lo transcribe, encuentra los momentos y los renderiza como
**clips de 1080×1920 para TikTok / Reels / Shorts**, con subtítulos palabra por palabra, cortes entre
la cámara y el juego, y sin silencios. También arma un **resumen horizontal de 1920×1080 estilo
supercut** del stream y un **proyecto editable** para Final Cut Pro, Premiere Pro o DaVinci Resolve,
para que termines la edición a mano.

streamcut hace el trabajo mecánico. El trabajo editorial (qué momentos, cómo contarlos como una
historia, qué título ponerles) lo haces **tú o un agente de IA**. Para eso trae un
[servidor MCP](docs/MCP.md) y una [skill editorial](skills/streamcut-editor/SKILL.md).

```
"El stream de hoy está en ~/Videos/VODs/2026-12-03 21-40-08.mp4.
 Transcríbelo y propón 5 clips; renderiza los que yo apruebe."
```

## Qué obtienes

| Salida | Detalles |
|---|---|
| **Clips verticales** `NN - Título.mp4` | 1080×1920 a 60 fps. Silencios recortados a la voz y pausas largas partidas. Dos estilos: **clásico** (pantalla dividida / acercamiento a la cara / juego completo, según el volumen del micrófono, con subtítulos tipo karaoke) y **v04** (el juego en pantalla completa con la cámara encima como tarjeta, o la cara siguiendo tu rostro arriba; una palabra a la vez con rebote, mensajes del chat dibujados como tarjetas y tu usuario en una pastilla). Desenfoque opcional para desnudos o nombres, y quita música con derechos sin perder tu voz. |
| **Compilados** | Varios momentos de un mismo tema, en orden, en un solo video vertical. |
| **Resumen supercut** | Capítulos en 1920×1080 a 60 fps con J-cuts, transiciones, efectos de sonido, zooms y un meme recurrente. Dos estilos: **clásico** (subtítulos karaoke, stickers, cámara en grande) y **v05** (la cámara como tarjeta que sigue tu cara y crece en las reacciones, una palabra a la vez sobre ella, tarjetas de chat y título en cada capítulo). |
| **Proyecto editable** | Final Cut Pro (FCPXML 1.10), o Premiere Pro / DaVinci Resolve (FCP7 XML + `.srt`), con marcadores en las partes censuradas. |
| **Texto para publicar** | `NN - Título.txt` junto a cada clip: un gancho, una pregunta para los comentarios y hashtags. |
| **Verificación** | Cada render se revisa: audio y video con la misma duración (±1 cuadro), sin silencios inesperados y sin errores al decodificar. |

No se quema ningún título dentro del video: **el título es el nombre del archivo**.

## Cómo se usa

```mermaid
flowchart LR
    VOD[Grabación de OBS] --> T[transcribir]
    T --> E{editor}
    E -->|agente de IA + skill, por MCP| C[clips.json / spec del resumen]
    E -->|tú, con la terminal| C
    C --> R[render + verificación]
    R --> O[clips · resumen · proyecto editable]
    O --> UI[streamcut ui: síguelo en el navegador]
```

1. **Con un agente de IA (recomendado).** Conecta el servidor MCP a Claude Desktop, Claude Code o
   cualquier cliente MCP e instala la skill. El agente transcribe el stream, lo recorre, te propone
   clips con título, espera tu visto bueno, los renderiza y los verifica.
   → **[docs/AGENT-GUIDE.md](docs/AGENT-GUIDE.md)**
2. **Desde la terminal.** Escribe tú el JSON de los clips y corre `streamcut clips`.
   → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
3. **Para ver el avance.** Corre `streamcut ui <carpeta de clips>`: una página local con los clips de
   cada stream (con reproductor), los trabajos en curso, una línea de tiempo del VOD y la transcripción.

## Inicio rápido

### 1. Instalación

Necesitas Python 3.10+ y **ffmpeg con libass y libx264**.

<details open>
<summary><b>macOS</b> (probado en Apple Silicon)</summary>

```bash
brew install ffmpeg-full
brew install --cask font-poppins
echo 'export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

El `ffmpeg` normal de Homebrew no trae libass (no hay subtítulos). `ffmpeg-full` sí, pero no se
enlaza solo, así que va primero en el `PATH`. Detalles: [docs/INSTALL-macOS.md](docs/INSTALL-macOS.md).
</details>

<details>
<summary><b>Linux</b> (Debian / Ubuntu)</summary>

```bash
sudo apt install ffmpeg python3-venv
```

Instala la fuente [Poppins](https://fonts.google.com/specimen/Poppins) en `~/.local/share/fonts`, o
pon otra fuente en tu perfil de OBS.
</details>

<details>
<summary><b>Windows</b> (todavía sin probar)</summary>

Usa WSL2 con los pasos de Linux. En Windows nativo debería funcionar con un ffmpeg que traiga libass
(por ejemplo, las versiones "full" de gyan.dev), pero nadie lo ha probado todavía. Si lo pruebas,
cuéntanos.
</details>

Después instala streamcut:

```bash
git clone https://github.com/imalanbrito/streamcut.git
cd streamcut
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp]"
streamcut doctor          # debe terminar con "all good"
```

Extras: `faces` instala OpenCV y Pillow, necesarios para seguir la cara y para el estilo v04. `mcp`
instala el servidor para agentes de IA. `dev` instala pytest y ruff.

### 2. Dile a streamcut quién eres (una vez)

Tu perfil de creador, `~/.streamcut/creator.json`, guarda tu configuración: el idioma en que haces
stream, dónde van los clips, cómo se llaman las carpetas de cada stream, tu estilo de títulos y las
palabras que la transcripción escribe mal. Un agente te pregunta esto la primera vez. A mano:

```bash
streamcut creator --set language=es clips_root=~/Videos/Clips "folder_pattern={date} {theme}"
```

Ver [docs/CREATOR.md](docs/CREATOR.md) y [`examples/creators/`](examples/creators).

### 3. Enséñale tu escena de OBS (una vez por escena)

```bash
streamcut profile "$HOME/Videos/VODs/2026-12-03 21-40-08.mp4" --name mi-escena
# -> ~/.streamcut/profiles/mi-escena.json + mi-escena.jpg (abre la vista previa y revísala)
streamcut creator --set obs_profile=mi-escena
```

Desde entonces, los comandos sin `--layout` usan este perfil. Encuentra dónde está tu cámara y qué
pista de audio es la mezcla, cuál el juego y cuál **solo tu micrófono**. **Graba tu micrófono en su
propia pista de audio de OBS**: streamcut la transcribe y la usa para detectar reacciones. Sin ella,
Whisper inventa texto sobre la música del juego.

### 4. Edita un stream

Con un agente, pídelo con tus palabras: *"Edita el stream de ayer, está en …"*.
[docs/AGENT-GUIDE.md](docs/AGENT-GUIDE.md) lo explica paso a paso.

Con la terminal:

```bash
SRC="$HOME/Videos/VODs/2026-12-03 21-40-08.mp4"
OUT="$HOME/Videos/Clips/2026-12-03 primer stream"

streamcut transcribe "$SRC" --work "$OUT/_trabajo"            # ~10 min para un stream de 3 h
streamcut candidates --work "$OUT/_trabajo" --top 30          # reacciones fuertes + lo que se dijo
# escribe $OUT/_trabajo/clips.json (ver examples/clips.example.json) y luego:
streamcut clips "$OUT/_trabajo/clips.json" --out "$OUT"       # renderiza y verifica cada clip
```

El resumen supercut y el proyecto editable:

```bash
streamcut summary plan   resumen.json --words "$OUT/_trabajo/words.json" --src "$SRC" --out plan.json
streamcut summary render plan.json --src "$SRC" --assets assets --work work --out resumen.mp4
streamcut summary export plan.json --format fcpxml --spec resumen.json --words "$OUT/_trabajo/words.json" \
          --src "$SRC" --assets assets --out "Final Cut/resumen.fcpxml"      # o --format xmeml
```

**Este repositorio no incluye media.** Trae tus propios efectos de sonido e inserts (`assets/`) y
cuida los derechos de lo que publiques.

## Comandos

| Comando | Qué hace |
|---|---|
| `streamcut doctor` | Revisa ffmpeg (libass, libx264), OpenCV, el modelo de caras y la fuente |
| `streamcut creator` | Muestra o edita tu perfil de creador |
| `streamcut profile` | Detecta tu escena de OBS a partir de una grabación |
| `streamcut transcribe` | Pista del micrófono → palabras con tiempos (faster-whisper, bloques de 15 min, se puede retomar) |
| `streamcut fix` | Corrige la transcripción (nombres, modismos); se vuelve a aplicar cada vez |
| `streamcut candidates` | Ordena las reacciones más fuertes con la transcripción alrededor |
| `streamcut faces` | Sigue la cara para clips de solo cámara |
| `streamcut clips` | Renderiza (y verifica) clips verticales y compilados |
| `streamcut verify` | Revisa cualquier archivo renderizado |
| `streamcut summary plan / render / export` | Resumen supercut y proyecto editable |
| `streamcut mcp` | Servidor MCP para agentes de IA ([docs/MCP.md](docs/MCP.md)) |
| `streamcut ui` | Página local para seguir cada stream (http://127.0.0.1:8765) |
| `streamcut storage` / `archive` / `restore` | Espacio libre; copia los streams terminados a tu disco de archivo por mes (revisa cada archivo, borra solo si lo pides); los trae de vuelta |

## Documentación

| | |
|---|---|
| [docs/AGENT-GUIDE.md](docs/AGENT-GUIDE.md) | Editar un stream con un agente de IA: instalación, primera sesión, peticiones que funcionan, revisión |
| [skills/streamcut-editor/SKILL.md](skills/streamcut-editor/SKILL.md) | La skill editorial que sigue el agente (en inglés: la leen los agentes) |
| [docs/MCP.md](docs/MCP.md) | Servidor MCP: cómo conectarlo y todas sus herramientas |
| [docs/CREATOR.md](docs/CREATOR.md) | Campos del perfil de creador |
| [docs/INSTALL-macOS.md](docs/INSTALL-macOS.md) | Instalación paso a paso en macOS |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Flujo, `clips.json`, spec del resumen, perfil de OBS, notas de render (en inglés) |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Hacia dónde va el proyecto (en inglés) |
| [AGENTS.md](AGENTS.md) | Para agentes de IA que trabajan en el código (en inglés) |
| [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) | Cómo contribuir, notas de cada versión |

## Bueno saber

- **Probado en streams reales.** Cada función se usó en streams reales de Twitch de 2–3 h grabados con
  OBS, en macOS con ffmpeg 9. En Linux debería funcionar igual y los tests automáticos corren ahí.
  Windows está sin probar.
- **En el encuadre de cara del estilo v04, la cámara se amplía.** Una cámara chica (~280×210 px en
  una escena de 1080p) se agranda unas 5 veces, así que una cámara más grande en la escena, o grabada
  aparte, se ve mucho más nítida.
- **Velocidad** en una Mac con chip M: un stream de 3 horas se transcribe en ~10 min, y un clip v04
  de 1 minuto se renderiza en ~2.5 min (los cuadros del v04 se componen en Python).
- **Privacidad:** todo corre en tu computadora. Lo único que se descarga es el modelo de Whisper
  (Hugging Face) y el modelo de detección de caras (OpenCV Zoo), una sola vez cada uno.

## Estado

**v0.4**: clips (estilos clásico y v04), compilados, resumen supercut, exportación a Final Cut /
Premiere / Resolve, servidor MCP, skill editorial y una página web de solo lectura. Los streams son el
primer tipo de contenido; vlogs, podcasts y tutoriales están planeados sobre el mismo motor. Ver
[docs/ROADMAP.md](docs/ROADMAP.md) y [CHANGELOG.md](CHANGELOG.md).

## Licencia

[MIT](LICENSE)
