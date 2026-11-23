# Instalación en macOS (probada en Apple Silicon, macOS 27, 2026-11-22)

## 1. Requisitos del sistema (Homebrew)

```bash
brew install ffmpeg-full            # ffmpeg CON libass (el filtro `ass` de los subtítulos) y libx264
brew install --cask font-poppins    # fuente de subtítulos y stickers
```

> **Ojo:** el `ffmpeg` normal de Homebrew (`brew install ffmpeg`) **no trae libass** (comprobado con la 9.0.2):
> sin el filtro `ass` no hay subtítulos. `ffmpeg-full` es *keg-only* (no se enlaza a
> `/opt/homebrew/bin`), así que hay que ponerlo primero en el `PATH`:

```bash
echo 'export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
which ffmpeg        # -> /opt/homebrew/opt/ffmpeg-full/bin/ffmpeg
```

## 2. Paquete (venv)

```bash
cd streamcut                         # el repo
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,dev]"       # faces = opencv-python-headless<5 (solo para clips en modo cámara)
pytest -q                           # tests rápidos, sin video
streamcut doctor                    # revisa ffmpeg, filtros, libx264 y la fuente
```

`streamcut doctor` debe terminar con `all good`. Si dice `MISSING filter ass`, el `PATH` sigue
apuntando a otro ffmpeg.

## 3. Modelo de Whisper

`transcribe` descarga `small` de Hugging Face la primera vez. Para usar el modelo local:
`--model ~/Desktop/Streams/_herramientas/"modelo whisper"/modelo`.

## 4. Flujo de un stream nuevo

```bash
S=~/Desktop/Streams
SRC="$S/VODs/2026-11-22 14-55-53.mp4"
OUT="$S/Clips/2026-11-22 GTA VI dia 6 (1000 seguidores)"
L=examples/layout.2026-11-17.json            # perfil de la escena de OBS (facecam desde el 2026-11-17)

streamcut --layout $L transcribe "$SRC" --work "$OUT/_trabajo"
streamcut --layout $L candidates --work "$OUT/_trabajo" --top 30
# escribir "$OUT/_trabajo/clips.json" (ver docs/ARCHITECTURE.md) y luego:
streamcut --layout $L clips "$OUT/_trabajo/clips.json" --out "$OUT"
```

`clips` escribe `NN - Título.mp4` (y `Compilados/Compilado N - Título.mp4`), usa `$OUT/_trabajo/`
para temporales (se borran al terminar cada clip) y **verifica cada render**: si alguno falla
(duraciones de audio/video distintas, silencios, errores de decodificación) lo dice y termina con
error. Para revisar archivos sueltos: `streamcut verify archivo.mp4 ...`.

En la Mac no hay límite de tiempo por comando: los clips largos y los compilados se renderizan de
una sola vez.
