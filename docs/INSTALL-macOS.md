# Instalación en macOS (probada en Apple Silicon)

**Español** · [English](INSTALL-macOS.en.md)

Los bloques de comandos no llevan comentarios para que se puedan copiar y pegar tal cual: zsh, en
modo interactivo, no trata `#` como comentario e intenta ejecutar el texto.

## 1. Requisitos del sistema (Homebrew)

`ffmpeg-full` es ffmpeg **con libass** (el filtro `ass` de los subtítulos) y libx264; `font-poppins`
es la fuente de subtítulos y stickers.

```bash
brew install ffmpeg-full
brew install --cask font-poppins
```

> **Ojo:** el `ffmpeg` normal de Homebrew (`brew install ffmpeg`) **no trae libass** (comprobado con la 9.0.2):
> sin el filtro `ass` no hay subtítulos. `ffmpeg-full` es *keg-only* (no se enlaza a
> `/opt/homebrew/bin`), así que hay que ponerlo primero en el `PATH`:

```bash
echo 'export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
which ffmpeg
```

`which ffmpeg` debe responder `/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg`.

## 2. Paquete (venv)

```bash
git clone https://github.com/imalanbrito/streamcut.git
cd streamcut
```

Desde la carpeta del repo. El extra `faces` instala OpenCV y Pillow (seguimiento de cara: clips en modo
cámara y estilo v04; el modelo YuNet se descarga una vez a `~/.streamcut/models/`); `mcp` instala el
servidor para agentes de IA; `pytest` corre los tests rápidos, sin video; `streamcut doctor` revisa ffmpeg,
los filtros, libx264 y la fuente.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp,dev]"
pytest -q -n auto
streamcut doctor
```

`streamcut doctor` debe terminar con `all good`. Si dice `MISSING filter ass`, el `PATH` sigue
apuntando a otro ffmpeg (abre una terminal nueva o revisa `~/.zshrc`).

## 3. Modelo de Whisper

`transcribe` descarga `small` de Hugging Face la primera vez. Para usar un modelo local, pasa
`--model` con una carpeta que tenga **juntos** `model.bin`, `config.json`, `tokenizer.json` y
`vocabulary.txt` (si falta `tokenizer.json`, faster-whisper intenta bajarlo de internet). Si el
tokenizer y el vocabulario quedaron en otra carpeta, cópialos junto a `model.bin`.

Con `small` en int8 (CPU, M-series) un VOD de 2 h 45 min tarda ~10 min, en bloques de 15 min.
Si se interrumpe (reinicio de Claude Desktop, Ctrl+C), volver a correr `transcribe` retoma desde el
bloque que faltaba; si ya estaba completa no repite nada (`--force` empieza de cero).

## 4. Flujo de un stream nuevo

Primero, una sola vez: el perfil de creador (`streamcut creator --set language=es clips_root=~/Videos/Clips`,
ver `docs/CREATOR.md`) y el perfil de tu escena de OBS (`streamcut profile <una grabación> --name mi-escena`).
`L` es ese perfil de OBS (si lo guardaste como `obs_profile` en tu perfil de creador, puedes omitir
`--layout`). Entre `candidates` y `clips` se escribe `$OUT/_trabajo/clips.json` (formato en
`docs/ARCHITECTURE.md`).

```bash
SRC=~/Videos/VODs/2026-11-22\ 14-55-53.mp4
OUT=~/Videos/Clips/2026-11-22\ mi-tema
L=mi-escena

streamcut --layout $L transcribe "$SRC" --work "$OUT/_trabajo"
streamcut --layout $L candidates --work "$OUT/_trabajo" --top 30
streamcut --layout $L clips "$OUT/_trabajo/clips.json" --out "$OUT"
```

`clips` escribe `NN - Título.mp4` (y `Compilados/Compilado N - Título.mp4`), usa `$OUT/_trabajo/`
para temporales (se borran al terminar cada clip) y **verifica cada render**: si alguno falla
(duraciones de audio/video distintas, silencios, errores de decodificación) lo dice y termina con
error. Para revisar archivos sueltos: `streamcut verify archivo.mp4 ...`.

## 5. Con un agente de IA (Claude Desktop, Claude Code u otro cliente MCP)

Conectar el servidor MCP e instalar la skill toma unos minutos; después le pides al agente, en tus
palabras, que edite el stream. Paso a paso: [AGENT-GUIDE.md](AGENT-GUIDE.md).
