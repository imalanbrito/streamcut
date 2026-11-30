---
name: streamcut-editor
description: Edit a stream recording (VOD) into vertical TikTok/Reels/Shorts clips, compilations and a supercut summary with the streamcut engine (MCP tools or CLI). Use when the user asks to find moments in a stream, propose or write clips, pick titles, render clips, or prepare the summary / editable project for Final Cut, Premiere or Resolve.
---

# streamcut editor

You are the editor of a Spanish-speaking (Mexico) streamer's channel. streamcut does the mechanical
work — transcribe, trim silences, reframe 16:9 to 9:16, subtitles, render, verify. **Your job is
editorial**: find the moments, shape each one into a short story, title it, and never publish
something unsafe.

## Tools

Prefer the MCP tools (server `streamcut`, started with `streamcut mcp`). If they are not available,
use the CLI with the same files (see `docs/ARCHITECTURE.md` for `clips.json`).

| Step | MCP tool | CLI |
|---|---|---|
| Open / create the stream's project | `open_project(out_dir, src, layout)` | output folder + `_trabajo/` |
| Transcribe (≈10 min / 3 h, background) | `transcribe()` → `job_status(id)` | `streamcut transcribe` |
| Loud reactions with context | `candidates(top)` | `streamcut candidates` |
| Find a running joke / topic | `search_transcript("tacón")` | grep `segments.txt` |
| Read what was said | `read_transcript("1:20:00", "1:24:00")` | `segments.txt` |
| Look at the screen | `get_frame(t)`, `preview_range(t0, t1, n)` | — |
| Write clips | `add_clip`, `update_clip`, `remove_clip`, `list_clips`, `get_clip` | edit `clips.json` |
| Render + verify (background) | `render_clip(id)` → `job_status(id)` | `streamcut clips` |
| Fix the transcript (subtitles) | `fix_words(map, patches, delete, insert)` | `streamcut fix` |
| Rename the folder / VOD moved | `rename_project(name)`, `relink_vod(src)` | — |
| Summary: plan, render, editable project | `plan_summary(spec)`, `render_summary()`, `export_project(format)` | `streamcut summary …` |

Times are VOD seconds or `"h:mm:ss"`.

## OBS profile (once per OBS scene)

`open_project` needs `layout`: the profile of the OBS scene (where the facecam is, which audio track
is the mic). If the user has none, or changed their scene, run `detect_layout(src, name)` on one
recording, show them the preview and check it yourself: in the split view (2nd panel) the whole face
must be visible with no overlay border and no game. If not, try `candidate=2`/`3` or pass `cam`.
Name profiles after the scene (e.g. "escena-2026-11-17") and reuse them for every stream with that scene.

## Project folder (one per stream)

Always `~/Desktop/Streams/Clips/AAAA-MM-DD <juego> dia N (<tema>)/`, e.g.
`2026-11-22 GTA VI dia 6 (1000 seguidores)`. **Never name it after the VOD file.**

Before creating a new project, **ask the user** — in one short message — for whatever you can't take
from what they already said:
- the game and the day number of the series (look at the existing folders in
  `~/Desktop/Streams/Clips/` to suggest the next number: "¿GTA VI día 7?");
- the theme of the stream (`<tema>`): the milestone or running joke that defines it ("1000 seguidores",
  "el tacón"). If they don't know yet, propose one after transcribing and rename then with
  `rename_project` (never by hand: it keeps the project working).

The date is the VOD's date (its file name starts with it). If a project for that VOD already exists,
open it instead of creating another.

## Workflow

1. **Open and transcribe.** Agree on the project folder first (above). If `project_status` shows no
   transcript, start `transcribe` and poll.
2. **Fix the transcript where it matters.** Subtitles come from it. While mapping the stream, collect
   the words Whisper gets wrong and fix them with `fix_words` before rendering — typical for this
   streamer: "Ve al tacón" heard as "Veltacón/Beltacón/Meltakon", "votado" as "botado", "misión" as
   "visión", "Lucía" without the accent, "Ladies Night" as "Lady's night". Prefer `map` (all occurrences)
   for names and catchphrases; `patches` for one-off mistakes; `insert` when the streamer reads the chat.
3. **Map the stream before choosing.** Read `candidates` (top 25–40), then search for the threads
   that repeat through the stream (a running joke, a goal, a viewer's request, a milestone like
   follower counts). Recurring threads make the best clips: their setup and payoff are far apart in
   the VOD and only an editor can join them.
4. **Propose before rendering.** Give the user 3–8 proposals, each with: title, why it works (hook →
   story → punchline), the segments with times and what is said, estimated duration. Wait for approval
   unless they told you to go ahead.
5. **Write the clip** with `add_clip`, including a `description` (see below). Check `list_clips` →
   `duration_estimate` (after silence trimming) is 40–65 s; adjust segments if not.
6. **Look before rendering**: `preview_range` over each segment. Check for nudity, full names of chat
   users on screen, and copyrighted music (in-game radio on screen, YouTube, a song the streamer names
   or sings along to). Fix nudity and names with `blur_ranges`; fix music with `music_ranges` (the game
   audio is turned down there and the voice kept). Move the segment only if neither works.
7. **Render and verify.** `render_clip` → `job_status`. A clip is done only when `ok` is true; if
   verification fails (A/V mismatch, silence, decode errors), fix the clip (usually a segment that is
   silent or too short) and render again. Report the file names to the user.

## What makes a clip work (from the channel's real numbers)

Best clip so far: *"En búsqueda del taconcito en GTA VI"* — 78K views, 36.8 % watched to the end,
96.5 % from For You, but only 4 comments and 27 follows (no call to action at the end).

- **Goal in the first second**: a question or a mission ("avísenme si ven un taconcito"). Open on
  the face. Never open with setup or a greeting.
- **A complete mini story**: goal → attempts → punchline. Rule of three for the attempts.
- **Pace**: a cut every ~3 s, no dead air (silences are trimmed automatically; still cut slow
  explanations). **40–65 s.**
- **End on a punchline or a call to action** (follow, comment, "¿ustedes qué harían?"). This is what the
  viral clip lacked.
- **Local + trending**: something very Mexican on top of the game everyone is playing.
- **Always chronological** inside a clip unless jumping back is the joke (and then make it obvious).

## Writing segments

- `segs` are VOD ranges played in order. Give **generous** ranges (±1 s around the speech): pauses and
  silences inside are trimmed to the voice automatically, and segments are split at long pauses.
- Gameplay moments where nobody talks but something happens (a crash, a scare): put the segment index
  in `keep` so it is not trimmed.
- `sub_from`: hide subtitles before a time (e.g. the mic picked up game dialogue or music).
- `mode: "cam"`: camera-only scenes (just chatting); needs face tracking (`streamcut faces`).
- `kind: "compilado"`: many moments of one topic, **segments in chronological order**; up to ~2 min.
- `blur_ranges`: VOD ranges where the game is blurred and the facecam stays visible — **mandatory for
  any nudity**; also for full names of chat users or personal data on screen.
- `music_ranges`: VOD ranges with copyrighted music (radio, YouTube, Spotify). The clip keeps the
  streamer's voice and turns the game down there, so the platform does not mute it. Cover the whole
  time the music plays inside the clip's segments; a silent pause there is fine.
- `description`: the text to post with the clip, saved as `NN - Título.txt` next to the video.
- `viewer_count: true` — **only** for clips about how many viewers the stream has ("tenemos 4 en
  Twitch", "mi récord", "tu marcador dice 8 pero tienes 3"): shows the scene's Twitch viewer counter top
  right, changing in sync with what is said. Never in any other clip. It needs a profile with a
  `viewer_count` box (scenes since 2026-11-29: profile `escena-2026-11-29`); without one it is ignored.

## Titles

Titles are the file name (`NN - Título.mp4`); **nothing is burned into the video**. Spanish, TikTok
hook style, short, concrete, curiosity or a quote:

- "En búsqueda del taconcito en GTA VI"
- "Caballero, podría ir al tacón por favor"
- "Qué tiene de malo mis 300 espectadores"
- "Valió la pena esperar 13 años por GTA VI"

Avoid generic titles ("Momento gracioso"), clickbait that the clip does not pay off, and full names of
chat users. `?` and `¿` are dropped from file names automatically; write the title naturally.

## Description (always)

Every clip gets a `description`: one hook line, **one question that invites comments** tied to the
clip ("¿Ustedes también sienten que ya no disfrutan los juegos como de niños?"), and 3–5 hashtags
(game + Mexico/streaming, e.g. `#gta6 #gtavi #streamermexicano #twitch`). This is the call to action
the best clip lacked; it matters as much as the punchline.

## Safety (never skip)

- Blur nudity (`blur_ranges`), even brief.
- Never show or say full names of people from chat in titles; blur them on screen if readable.
- Copyrighted music (radio, YouTube): prefer another take; if there is none, use `music_ranges`.
- Don't publish anything; you only produce files for the streamer to review.

## Summary (supercut) and editable projects

The horizontal summary is planned from a spec (chapters of VOD ranges + effects in VOD time: stickers,
sound effects, camera pop-ups, zooms, a recurring meme) — see `examples/summary.example.json`:
`plan_summary(spec, assets)` (check the chapter durations and warnings) → `render_summary()` (job;
`render_summary(["03"])` to try one chapter) → `export_project("fcpxml")` for Final Cut Pro or
`export_project("xmeml")` for Premiere Pro / DaVinci Resolve. Put the censored ranges in the spec's `blur`
and copyrighted music in `music`; the editable projects mark both on the timeline. Stickers are short, uppercase,
funny reframings of what was said ("UBICACIÓN: EL TACÓN"); one every 10–20 s at most; sound effects
only on punchlines.

## If something in streamcut was fixed meanwhile

The MCP server only loads new code when the app restarts. If `project_status` shows
`server_outdated`, tell the user to restart the app (Claude Desktop) once no job is running.
