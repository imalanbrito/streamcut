# Cómo contribuir

**Español** · [English](CONTRIBUTING.en.md)

Gracias por ayudar. streamcut se usa en streams reales, así que la regla es: "el clip sigue saliendo
sincronizado".

## Preparar el entorno

```bash
git clone https://github.com/imalanbrito/streamcut.git && cd streamcut
python -m venv .venv && source .venv/bin/activate
pip install -e ".[faces,mcp,dev]"
pytest -q -n auto
ruff check .
streamcut doctor
```

Los tests no necesitan media: usan fixtures JSON y unos segundos de video sintético generado con
ffmpeg (`lavfi`). Los tests que necesitan ffmpeg, OpenCV o el modelo de caras se saltan solos si no
están.

## Antes de abrir un pull request

- `pytest -q -n auto` y `ruff check .` pasan.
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

## Hacer un fork

Haz un fork para lo que quieras (licencia MIT: conserva `LICENSE`). Para hacerlo tuyo:

1. **Tu configuración no está en el código.** Idioma, carpetas, títulos y escena viven en `~/.streamcut/`. Con
   `STREAMCUT_HOME=/otra/carpeta` los perfiles, modelos y ajustes de tu fork quedan aparte de otra instalación.
2. **Dirección del repositorio**: `[project.urls]` en `pyproject.toml`, los enlaces de `README*.md`,
   `CHANGELOG*.md` y este archivo, y `REPO_URL` en `tests/test_generic.py`.
3. **`CLAUDE.md`** es la bitácora de desarrollo del autor original, con sus rutas y preferencias. Cámbiala por la
   tuya o bórrala: `AGENTS.md` tiene el mapa y las reglas que necesita un agente de IA.
4. **Versión**: solo en `streamcut/__init__.py`.

Dónde agregar cada cosa:

| Para agregar | Dónde |
|---|---|
| Un comando del CLI | sus argumentos en `_parser()` y su función en `COMMANDS` (`cli.py`) |
| Una herramienta MCP | una función con `@tool` en `mcp_server.py`; la lógica, sin MCP, en `project.py` o en su propio módulo |
| Un campo de clip | `CLIP_FIELDS` (`project.py`; si lleva tiempos, también `parse_times`) y `add_clip` en `mcp_server.py` |
| Un ajuste del creador | `DEFAULTS` en `creator.py` |
| Algo de la escena de OBS | un campo de `Layout` en `config.py` |
| Un estilo vertical | un módulo como `style_v04.py` (recibe las piezas cortadas) y su nombre en `vertical.render_clip` |
| Un estilo de resumen | un módulo como `summary/style_v05.py` y su nombre en `STYLES` (`summary/plan.py`) |
| Exportar a otro editor | un módulo como `summary/xmeml.py`: solo traduce el `Timeline` de `timeline_model.py` |
| Un idioma de las etiquetas | `LABELS` en `creator.py` y `STRINGS` en `webui/index.html` |

## Reportar un error

Abre un issue con la salida de `streamcut doctor`, tu sistema operativo, el comando o lo que le
pediste al agente, y el error. Si es sobre un clip renderizado, incluye la salida de
`streamcut verify`. Por favor no adjuntes grabaciones de streams ni nada con datos personales de otras
personas.

## Ideas

[docs/ROADMAP.md](docs/ROADMAP.md) lista lo planeado: probar la importación en Premiere / Resolve, un
render v04 más rápido, tipos de contenido además de streams (vlogs, podcasts, tutoriales). Abre un
issue antes de empezar algo grande.
