# Creator profile

[Español](CREATOR.md) · **English**

streamcut, its MCP server and the editorial skill are the same for everyone. What belongs to one creator
lives in `~/.streamcut/creator.json` (or the file named by `$STREAMCUT_CREATOR`), never in the code:

| Field | What it is | Default |
|---|---|---|
| `language` | Language spoken on stream (Whisper code: `es`, `en`, ...) | detected automatically |
| `ui_language` | Language of the labels streamcut writes (markers, job names) and of the web UI: `en` / `es` | `en` |
| `audience`, `platforms` | Who watches, where clips go | — / TikTok, Reels, Shorts |
| `clips_root` | Folder with one sub-folder per stream | `~/Videos/streamcut` |
| `folder_pattern` | Stream folder name: `{date}`, `{game}`, `{n}`, `{theme}` | `{date} {theme}` |
| `summary_file`, `editable_name` | Summary video / editable project names (`{date}`) | `Summary {date}.mp4` / `Summary {date} (editable)` |
| `obs_profile` | OBS scene profile used by default (`streamcut profile`) | — |
| `clip_length` | Target clip length, seconds | `[40, 65]` |
| `title_style`, `title_examples` | How titles should sound, with examples | — |
| `description_style`, `hashtags` | Text posted with each clip | — |
| `editorial_notes` | What worked or flopped on this channel; the agent follows it over general advice | — |
| `corrections_map` | Words the transcriber keeps getting wrong → right; applied after every transcription | `{}` |
| `style` | Vertical clip style: `classic` or `v04` (card / face, one word at a time) | `classic` |
| `handle` | Channel name on a pill all through v04 clips (`""` = none) | `""` |
| `handle_color`, `accent_color` | v04 colours (RGB): the pill; key words and chat cards | purple / yellow |
| `key_words` | Words always shown in the accent colour in v04 captions | `[]` |

```bash
streamcut creator                                  # show it (and what is still missing)
streamcut creator --set language=en "folder_pattern={date} {theme}" 'hashtags=["#shorts"]'
```

With the MCP server the agent does this itself: `creator_profile()` tells it what is missing, it asks the
creator in one message and saves the answers with `save_creator_profile`. Examples:
`examples/creators/streamer-es.json`, `examples/creators/streamer-en.json`.

Keeping streamcut general is enforced by `tests/test_generic.py`: it fails if a creator's personal data
(names, folders, catchphrases, games, channel numbers) shows up in the package, the skill or the docs
that ship with them.
