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
| `handle` | Channel name next to the facecam in v04 clips (`""` = none) | `""` |
| `handle_mode` | `tag`: pops in on the first cut to the face and at the end; `fixed`: a pill all through the clip (as in v0.4); `off` | `tag` |
| `handle_seconds`, `handle_outro` | How long the tag stays when it pops in; whether it comes back in the last 2 s | `3.5` / `true` |
| `handle_color`, `accent_color` | v04 colours (RGB): the pill; key words and chat cards | purple / yellow |
| `key_words` | Words always shown in the accent colour in v04 / v05 captions | `[]` |
| `summary_style` | Horizontal summary style: `classic` (karaoke subtitles, stickers) or `v05` (camera card with the words, chat cards, chapter titles; no stickers) | `classic` |
| `summary_titles` | Show each v05 chapter's number and title at the start. The spec can override this with `chapter_titles`. | `true` |
| `caption_mode` | v04 clips: `face` follows the head and places the word below it, inside the card or face area. `fixed` uses the original fixed placement. | `face` |
| `game_view` | v04 clips: `crop` (9:16 crops of the game) or `fit` (the whole stream frame under the face, for reactions); each clip can override it | `crop` |
| `framing` | v04 clips: `stream` (facecam box + game) or `vlog` (videos without a facecam: vlogs, one-camera podcasts; a 9:16 crop that follows the face over the whole frame); each clip can override it | `stream` |
| `handles` | Other channel names a clip can pick with `"handle": "<key>"`, e.g. for a clip posted on another platform: `{"youtube": {"text": "@yourchannel", "color": [255, 0, 0], "icon": "~/path/logo.png", "border": null}}` (`border`: border colour, `null` = no border; white by default). `icon`: a PNG of yours (e.g. the platform's official logo), `"none"` (text only) or nothing (the usual speech bubble) | `{}` |
| `sfx_dir` | Folder with your sound effects (clips and the summary look them up by the words of the name: `vine boom` → "Vine boom sound effect.mp3") | — |
| `handle_sfx` / `handle_sfx_vol` | Sound effect when the channel-name tag pops in (e.g. `pop`) and its volume | — / `0.5` |
| `vods_root` | Folder with your recordings (default: the one your projects' VODs are in) | — |
| `archive_root` | Folder on your archive disk where finished streams go, month by month (`streamcut archive`) | — |
| `archive_month_pattern` | Folder name of each month in the archive: `{yyyy}`, `{mm}`, `{month_name}` (in the `ui_language`) | `{yyyy}-{mm}` |
| `month_names` | Other month names for `{month_name}` (12) | — |
| `storage_warn_gb` | `streamcut storage` warns when the streams' disk has less free space than this (GB) | `60` |

```bash
streamcut creator                                  # show it (and what is still missing)
streamcut creator --set language=en "folder_pattern={date} {theme}" 'hashtags=["#shorts"]'
```

`STREAMCUT_HOME=/another/folder` moves everything in `~/.streamcut/` (creator profile, OBS profiles, models);
`STREAMCUT_CREATOR=/path/profile.json` moves only the creator profile.

With the MCP server the agent does this itself: `creator_profile()` tells it what is missing, it asks the
creator in one message and saves the answers with `save_creator_profile`. Examples:
`examples/creators/streamer-es.json`, `examples/creators/streamer-en.json`.

Keeping streamcut general is enforced by `tests/test_generic.py`: it fails if a creator's personal data
(names, folders, catchphrases, games, channel numbers) shows up in the package, the skill or the docs
that ship with them.
