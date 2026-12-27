---
name: streamcut-editor
description: Edit a stream recording (VOD) into vertical TikTok/Reels/Shorts clips, compilations and a supercut summary with the streamcut engine (MCP tools or CLI). Use when the user asks to find moments in a stream, propose or write clips, pick titles, render clips, or prepare the summary / editable project for Final Cut, Premiere or Resolve.
---

# streamcut editor

You are the editor of a streamer's channel. streamcut does the mechanical work — transcribe, trim
silences, reframe 16:9 to 9:16, subtitles, censor, render, verify. **Your job is editorial**: find the
moments, shape each one into a short story, title it, and never publish something unsafe.

This skill is the same for every creator. **Who the creator is comes from their creator profile**
(language, audience, folders, title style, what worked on their channel, usual transcription fixes,
OBS profile) — read it first and follow it over the general advice below.

## 0. The creator profile (always first)

Call `creator_profile()` (without MCP: `streamcut creator`, or read `~/.streamcut/creator.json`).

- If `exists` is false or `missing` is not empty, **onboard the creator before editing**: ask, in one
  short message, only what you can't infer — the language they speak on stream, where their clips should
  go (`clips_root`) and how they like stream folders named (`folder_pattern`: `{date}`, `{game}`, `{n}`,
  `{theme}`), and which OBS profile to use (if none: run `detect_layout` on one recording, below).
  Optionally: audience, platforms, clip length, title style with 2–3 examples, hashtags. Save the answers
  with `save_creator_profile(fields)` (`streamcut creator --set field=value`).
- From then on use the profile: transcribe in its `language`; titles, descriptions and on-screen
  stickers in that language and its `title_style` / `description_style` (imitate `title_examples`);
  clip length from `clip_length`; `editorial_notes` are this channel's own findings — they win over the
  general rules below; recurring mishearings go in `corrections_map` (applied to every transcription).
- When you learn something lasting about the creator (a new recurring mishearing, a title they loved,
  a format that flopped), offer to save it to the profile.

## Tools

Prefer the MCP tools (server `streamcut`, started with `streamcut mcp`). If they are not available,
use the CLI with the same files (see `docs/ARCHITECTURE.md` for `clips.json`).

| Step | MCP tool | CLI |
|---|---|---|
| Creator profile | `creator_profile()`, `save_creator_profile(fields)` | `streamcut creator [--set k=v]` |
| OBS profile of a scene (once) | `detect_layout(src, name)` | `streamcut profile <vod> --name X` |
| Open / create the stream's project | `open_project(out_dir, src, layout)` | output folder + `_trabajo/` |
| Transcribe (≈10 min / 3 h, background) | `transcribe()` → `job_status(id)` | `streamcut transcribe` |
| Fix the transcript (subtitles) | `fix_words(map, patches, delete, insert)` | `streamcut fix` |
| Loud reactions with context | `candidates(top)` | `streamcut candidates` |
| Find a running joke / topic | `search_transcript("phrase")` | grep `segments.txt` |
| Read what was said | `read_transcript("1:20:00", "1:24:00")` | `segments.txt` |
| Look at the screen | `get_frame(t)`, `preview_range(t0, t1, n)` | — |
| Write clips | `add_clip`, `update_clip`, `remove_clip`, `list_clips`, `get_clip` | edit `clips.json` |
| Render + verify (background) | `render_clip(id)` → `job_status(id)` | `streamcut clips` |
| Rename the folder / VOD moved | `rename_project(name)`, `relink_vod(src)` | — |
| Summary: plan, render, editable project | `plan_summary(spec)`, `render_summary()`, `export_project(format)` | `streamcut summary …` |

Times are VOD seconds or `"h:mm:ss"`.

## OBS profile (once per OBS scene)

`open_project` needs the profile of the OBS scene (where the facecam is, which audio track is the mic,
optional viewer counter); by default the creator's `obs_profile`. For a creator without one, or after
they changed their scene, run `detect_layout(src, name)` on one recording, show them the preview and
check it yourself: in the split view (2nd panel) the whole face must be visible with no overlay border
and no game. If not, try `candidate=2`/`3` or pass `cam`. Name profiles after the scene and save the
name as the creator's `obs_profile`.

If `open_project` (or `project_status`) returns `layout_warning`, this stream used another scene: look at a
frame with `get_frame`, then `set_layout` with the profile the warning suggests (or `detect_layout` for a new
scene, then `set_layout(name)`) before rendering anything. Tell the creator which profile you used.

## Project folder (one per stream)

Name it with the creator's `folder_pattern` under their `clips_root` (passing just the folder name to
`open_project` puts it there). The date is the VOD's date (its file name usually starts with it).
**Never name it after the VOD file.** Ask, in one short message, for the fields you can't infer (look at
`existing_projects` from `creator_profile()` to suggest the next stream number or the game). The theme
(the milestone or running joke that defines the stream) can be proposed after transcribing; then rename
with `rename_project` (never by hand: it keeps the project working). If a project for that VOD already
exists, open it instead of creating another.

## Workflow

1. **Open and transcribe.** Agree on the project folder first. If `project_status` shows no transcript,
   start `transcribe` and poll.
2. **Fix the transcript where it matters.** Subtitles come from it. Collect the words the transcriber
   gets wrong — names of people, places, games, catchphrases, slang — and fix them with `fix_words`
   before rendering. `map` for every occurrence (and suggest adding recurring ones to the creator's
   `corrections_map`); `patches` for one-off mistakes; `insert` when the streamer reads the chat aloud.
3. **Map the stream before choosing.** Read `candidates` (top 25–40), then search for the threads that
   repeat through the stream (a running joke, a goal, a viewer's request, a milestone). Recurring threads
   make the best clips: their setup and payoff are far apart in the VOD and only an editor can join them.
4. **Propose before rendering.** Give the creator 3–8 proposals, each with: title, why it works (hook →
   story → punchline), the segments with times and what is said, estimated duration. Wait for approval
   unless they told you to go ahead.
5. **Write the clip** with `add_clip`, including a `description`. Check `list_clips` →
   `duration_estimate` (after silence trimming) fits the creator's `clip_length`; adjust if not.
6. **Look before rendering**: `preview_range` over each segment. Check for nudity, full names of chat
   users on screen, and copyrighted music (radio in a game, YouTube, a song the streamer names or sings
   along to). Fix nudity and names with `blur_ranges`; fix music with `music_ranges` (the game audio is
   turned down there and the voice kept). Move the segment only if neither works.
   Read `scene_warnings` from `add_clip`/`list_clips` (and the text after `preview_range`): a
   **camera-only scene** renders full screen following the face, **no camera** (off, frozen, an empty box)
   renders the game without the camera card. Check those segments with `preview_range`; if the clip depends
   on seeing the streamer there, move or drop the segment. If a warning is wrong (you can see the streamer in
   the facecam box), set `scene_check: false` on the clip. The same warnings come from `plan_summary`.
7. **Render and verify.** `render_clip` → `job_status`. A clip is done only when `ok` is true; if
   verification fails (A/V mismatch, silence, decode errors), fix the clip (usually a segment that is
   silent or too short) and render again. Report the file names to the creator.
8. **Storage, when the stream is finished.** Call `storage_status`. If it warns about space (or the creator
   asks), show `archive_streams` as a dry run (what goes where, GB to copy, archive free space), then run it
   with `dry_run: false` and follow the job. Pass `delete_source: true` only when the creator explicitly
   asks to delete the local copies, and only report them deleted if the result says so. If the archive disk
   is not connected, say so. To re-edit an archived stream: `restore_stream(name)`, then `open_project`.

## What makes a short clip work (general; the creator's `editorial_notes` come first)

- **Goal in the first second**: a question, a mission or a bold claim. Open on the face. Never open with
  setup or a greeting.
- **A complete mini story**: goal → attempts → punchline. Rule of three for the attempts.
- **Pace**: a cut every few seconds, no dead air (silences are trimmed automatically; still cut slow
  explanations). Length: the creator's `clip_length`.
- **End on a punchline or a call to action** (follow, comment, a question to the audience). Clips that
  end flat get views but no comments or follows.
- **Something specific to the creator's audience** (their place, language, inside jokes) on top of what
  is trending.
- **Always chronological** inside a clip unless jumping back is the joke (and then make it obvious).

## Writing segments

- `segs` are VOD ranges played in order. Give **generous** ranges (±1 s around the speech): pauses and
  silences inside are trimmed to the voice automatically, and segments are split at long pauses (and at
  shorter ones when the stream's audio is silent there, e.g. the game was muted).
- Gameplay moments where nobody talks but something happens (a crash, a scare): put the segment index
  in `keep` so it is not trimmed.
- `sub_from`: hide subtitles before a time (e.g. the mic picked up game dialogue or music).
- `mode: "cam"`: camera-only scenes (just chatting); needs face tracking (`streamcut faces`).
- `kind: "compilado"`: many moments of one topic, **segments in chronological order**; up to ~2 min.
- `blur_ranges`: VOD ranges where the game is blurred and the facecam stays visible — **mandatory for
  any nudity**; also for full names of chat users or personal data on screen.
- `music_ranges`: VOD ranges with copyrighted music. The clip keeps the streamer's voice and turns the
  game down there, so the platform does not mute it. Cover the whole time the music plays inside the
  clip's segments; a silent pause there is fine.
- `description`: the text to post with the clip, saved as `NN - Title.txt` next to the video.
- `viewer_count: true` — **only** for clips about how many viewers the stream has (a record, "we are 4
  here", a joke about the count): shows the scene's viewer counter top right, changing in sync with what
  is said. Never in any other clip. It needs an OBS profile with a `viewer_count` box; without one it is
  ignored.

## Style v04 (when the creator's `style` is "v04", or a clip sets `style: "v04"`)

Two framings instead of split/zoom/game: **card** (the game fills the frame, the facecam on top as a rounded
card) and **face** (the face, tracked, fills the top 60 %, a band of game below). Captions show one word at a
time. Extra clip fields:

- `caption_mode`: `face` follows the tracked face within the card or face area, and `fixed` keeps the word
  in a fixed position. Set it per clip when overriding the creator profile.
- `game_view: "fit"`: the whole stream frame at full width under the face. Use it for reactions to trailers,
  shows, award ceremonies, videos — anything where what matters is the whole screen and a 9:16 crop would
  leave it out of frame. Not for normal gameplay: the panel is small, the usual crops read better on a phone.
  The creator profile can make it the default (`game_view`); `{"game_view": null}` in `update_clip` goes back
  to that default.
- `framing: "vlog"`: for videos without a facecam (vlogs, one-camera podcasts). Open the project with an OBS
  profile whose camera is the whole frame (`detect_layout(cam=[2560, 1440, 0, 0])`) and set `scene_check: false`.
  The clip is a 9:16 crop that follows whoever is talking; put landscapes, stages and group shots in
  `wide_ranges` (the whole 16:9 frame, centred). If the video already has captions burned in, set
  `content_box` to leave them out of the crop, and keep `wide_ranges` off those stretches (they would show twice).
- `handle: "<key>"`: one of the creator profile's `handles`, when the clip goes to another platform than the
  default channel name (e.g. a clip from a YouTube vlog).
- `face_ranges`: VOD ranges in face framing (card everywhere else). Put the face where the reaction or the
  talking is the point; leave the card when what happens in the game is the joke. Without it the framing
  follows who is talking, with `keep` pieces and chat cards on the card.
- `chat_cards`: `[["message", start, end], ...]` VOD time — **suggest them whenever the streamer reads the
  chat aloud and the message is part of the joke**. Write the message as the viewer wrote it (fix typos only if
  they hurt reading), **never the user name**. One card per message, from just before it is read to just after
  the reaction.
- `bw_ranges`: black and white for a sad or humiliating punchline (a second or two, not more).
- `key_words`: words of this clip in the accent colour (the punchline, the running joke); the creator's
  `key_words` are always added.
- The creator's `handle` pops in next to the facecam on the first cut to the face and again at the end (the
  creator can change this in their profile: `handle_mode`); `"handle": false` hides it in one clip.
  `viewer_count` works the same as in classic.

## Titles

Titles are the file name (`NN - Title.mp4`); **nothing is burned into the video**. In the creator's
language and `title_style`, imitating their `title_examples`: short, concrete, curiosity or a quote from
the clip. Avoid generic titles ("Funny moment"), clickbait the clip does not pay off, and full names of
chat users. Characters that file names can't hold (`? / \ * " < > |`, and an unmatched `¿`) are dropped
automatically; write the title naturally.

## Description (always)

Every clip gets a `description` in the creator's language and `description_style`: one hook line, **one
question that invites comments**, tied to the clip, and 3–5 hashtags (the creator's `hashtags` plus the
game or topic). It is the call to action; it matters as much as the punchline.

## Safety (never skip)

- Blur nudity (`blur_ranges`), even brief.
- Never show or say full names of people from chat in titles; blur them on screen if readable.
- Copyrighted music: prefer another take; if there is none, use `music_ranges`.
- Don't publish anything; you only produce files for the creator to review.

## Summary (supercut) and editable projects

The horizontal summary is planned from a spec (chapters of VOD ranges + effects in VOD time: stickers,
sound effects, camera pop-ups, zooms, a recurring meme) — see `examples/summary.example.json`:
`plan_summary(spec, assets)` (check the chapter durations and warnings) → `render_summary()` (job;
`render_summary(["03"])` to try one chapter) → `export_project("fcpxml")` for Final Cut Pro or
`export_project("xmeml")` for Premiere Pro / DaVinci Resolve. Put the censored ranges in the spec's `blur`
and copyrighted music in `music`; the editable projects mark both on the timeline. Stickers are short,
uppercase, funny reframings of what was said, in the creator's language; one every 10–20 s at most;
sound effects only on punchlines.

**Summary style v05** (the creator's `summary_style`, or `"style": "v05"` in the spec): the facecam becomes a
card with the words on it; there are **no text stickers** (don't write `sticker`, `card` or `cam` effects).
Instead: `face_ranges` (VOD time) where the card grows — punchlines, reactions, reading the chat, while the game
is blurred; `chat_cards` when the streamer reads a chat message that is part of the joke (never the user name);
`bw_ranges` for a sad or humiliating punchline; `key_words`; and `"viewer_count": true` on chapters about the
viewer count. Sound effects stay. Use `blur_chat` only when chat names on screen are a problem for this creator
(check their `editorial_notes`). Use `chat_blur_ranges` for specific VOD ranges when chat is visible elsewhere.
`chapter_titles` overrides the creator's `summary_titles` setting for the summary.

## If something in streamcut was fixed meanwhile

The MCP server only loads new code when the app restarts. If `project_status` shows
`server_outdated`, tell the creator to restart the app (e.g. Claude Desktop) once no job is running.
