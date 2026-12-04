# Cómo contribuir

**Español** · [English](CONTRIBUTING.en.md)

Gracias por ayudar. streamcut se usa en streams reales, así que la regla es: "el clip sigue saliendo
sincronizado".

## Preparar el entorno

```bash
git clone https://github.com/imalanbrito/streamcut.git && cd streamcut
python -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp,dev]"
pytest -q
streamcut doctor
```

Los tests no necesitan media: usan fixtures JSON y unos segundos de video sintético generado con
ffmpeg (`lavfi`). Los tests que necesitan ffmpeg, OpenCV o el modelo de caras se saltan solos si no
están.

## Antes de abrir un pull request

- `pytest -q` pasa.
- Lo nuevo tiene un test, sobre todo lo que toca la matemática de tiempos (`timeline.py`), los cortes
  o el audio. Los errores de sincronía aparecen como un cuadro de diferencia después de veinte cortes:
  comprueba números de cuadros y de muestras, no "se ve bien".
- Nada específico de un creador en el código, la skill o la documentación (`tests/test_generic.py`):
  la configuración personal va en el perfil de creador y la geometría de la escena en el perfil de OBS.
- Si cambias una herramienta MCP o un campo de los clips, actualiza `docs/MCP.md` y `docs/MCP.en.md`,
  `docs/ARCHITECTURE.md` y `skills/streamcut-editor/SKILL.md`.
- Nada de media, VODs, transcripciones ni modelos en el repositorio.
- Código, comentarios y mensajes de commit en inglés; los textos que ve el usuario pueden traducirse.
  La documentación para usuarios va en español (`.md`) y en inglés (`.en.md`).

[AGENTS.md](AGENTS.md) tiene un mapa del código y las reglas detrás de él. El porqué de cada regla está
en la sección de reglas aprendidas a golpes de [CLAUDE.md](CLAUDE.md).

## Reportar un error

Abre un issue con la salida de `streamcut doctor`, tu sistema operativo, el comando o lo que le
pediste al agente, y el error. Si es sobre un clip renderizado, incluye la salida de
`streamcut verify`. Por favor no adjuntes grabaciones de streams ni nada con datos personales de otras
personas.

## Ideas

[docs/ROADMAP.md](docs/ROADMAP.md) lista lo planeado: probar la importación en Premiere / Resolve, un
render v04 más rápido, tipos de contenido además de streams (vlogs, podcasts, tutoriales). Abre un
issue antes de empezar algo grande.
