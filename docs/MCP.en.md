# MCP server

[Español](MCP.md) · **English**

New here? Start with the step-by-step [AI agent guide](AGENT-GUIDE.en.md); this page is the reference.

`streamcut mcp` runs an MCP server on stdio, so an AI agent (Claude Desktop, Claude Code, any MCP
client) can edit a stream: open the project, transcribe, search the transcript, look at frames, write
clips and render them.

```bash
pip install -e ".[mcp]"
streamcut mcp
```

## Connect it

The client starts the server itself, so give it the full path of the `streamcut` executable inside
the venv. GUI apps (Claude Desktop) do **not** read `~/.zshrc`: put the ffmpeg with libass on the
`PATH` in the config.

**Claude Desktop** — `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "streamcut": {
      "command": "/ABSOLUTE/PATH/TO/streamcut/.venv/bin/streamcut",
      "args": ["mcp"],
      "env": {"PATH": "/opt/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/bin:/usr/bin:/bin"}
    }
  }
}
```

Restart Claude Desktop after editing it.

**Claude Code** (from the repo folder):

```bash
claude mcp add streamcut --env PATH="/opt/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/bin:/usr/bin:/bin" \
  -- "$PWD/.venv/bin/streamcut" mcp
```

## Tools

| Tool | What it does |
|---|---|
| `detect_layout(src, name, candidate?, cam?)` | Once per OBS scene: detect the facecam box and the audio tracks, save profile `name`, return a preview image to check. |
| `creator_profile()` / `save_creator_profile(fields)` | Who is editing (language, folders, title style, channel notes, usual fixes); onboarding when it's missing. See `docs/CREATOR.en.md`. |
| `open_project(out_dir, src?, layout?)` | Open or create the project of one stream. `out_dir` is the stream's output folder; working files go to `out_dir/_trabajo`. A new project (or a new profile) is checked against the VOD (~5 s): if the OBS profile's facecam box does not match that recording's scene, it returns `layout_warning` with a saved profile that does. |
| `set_layout(name)` | Switch the project's OBS profile (saved name or JSON path) without editing files, and check it against the VOD; clips already rendered do not change. |
| `project_status()` | VOD, transcript, clips (estimated duration, rendered or not), running jobs. |
| `transcribe(model?, language?, force?)` | Background job: mic track → `words.json` (~10 min for 3 h). Resumes an interrupted run; skips a complete one unless `force`. Without `language` it uses the creator profile's. |
| `job_status(job_id?)` | State of a job: running / done / failed, result or error. |
| `candidates(top?)` | Loudest reactions with the transcript around them. |
| `search_transcript(query)` | Where a word or phrase is said (accent/case-insensitive). |
| `read_transcript(start, end)` | Transcript of a range, one line per phrase (≤ 15 min). |
| `get_frame(t)` | Still of the VOD at `t` (image). |
| `preview_range(start, end, n?)` | n stills of a range tiled into one image; a text warning if the range (≤ 10 min) has a camera-only scene or the camera off. |
| `list_clips()` / `get_clip(id)` | Clips of the project / one clip with its transcript. |
| `add_clip(title, segs, ...)` / `update_clip(id, changes)` / `remove_clip(id)` | Edit `clips.json`. `add_clip` (and `update_clip` when `segs` change) returns `scene_warnings` per segment; `list_clips` shows them too. |
| `render_clip(id)` | Background job: render `NN - Title.mp4` and verify it. If that clip is already rendering it says so instead of starting again. |
| `fix_words(map?, patches?, delete?, insert?)` | Correct the transcript (kept in `_trabajo/corrections.json`, re-applied to the original every time). |
| `rename_project(new_name)` / `relink_vod(src)` | Rename the stream folder / point to a moved VOD (paths inside the project are relative). |
| `plan_summary(spec, assets?)` | Plan the horizontal summary; returns chapters, durations and warnings. |
| `render_summary(chapters?)` | Background job: render the summary (or some chapters) and verify it. |
| `export_project(format)` | Editable summary: `fcpxml` (Final Cut Pro) or `xmeml` (Premiere Pro / DaVinci Resolve). |
| `storage_status()` | Free space, what each stream takes (by month, and whether it is already archived) and the archive disk; warns under `storage_warn_gb`. |
| `archive_streams(month?, names?, dry_run?, delete_source?)` | Copy finished streams (folder + VOD) to `archive_root/<month>/…` and check every file (size and count). By default it only says what it would do; with `dry_run: false` it is a job with progress, resumable. `delete_source` deletes the local copies only if everything matches and nothing changed while copying (never your tools). |
| `restore_stream(name, with_vod?)` | Bring an archived stream (and its VOD) back to edit or re-render it. Refuses if files here are newer than in the archive. |

Times are VOD seconds or `"h:mm:ss"`. Long operations return a `job_id`; poll `job_status`.
The server instructions carry the workflow and the editorial criteria for clips.

**Scene changes.** Every segment is checked at 2 frames per second (YuNet, saved in `_trabajo/scenes.json`): if
the facecam box has no face and doesn't look like that stream's camera, and there is a big face elsewhere, it is a
**camera-only** scene; with no face anywhere, the camera is **off or empty**. Style v04 shows camera-only stretches
full screen following the face (framing `C`) and camera-off stretches without the card (framing `N`); the v05
summary does the same. `add_clip`, `list_clips`, `preview_range` and `plan_summary` warn before rendering. If a
warning is wrong, `scene_check: false` on the clip (or in the spec) turns it off. If the camera-only scene has its own chat, add its box to the
OBS profile as `cam_only_chat` (2560x1440 canvas, like `chat`): it is always blurred in clips, and in the summary
under the same rules as `chat`. If the box never has a face in the
whole VOD (wrong OBS profile, a face the detector doesn't see), the check is skipped and says so.

For v04, `add_clip` and `update_clip` accept `caption_mode` (`face` or `fixed`), which overrides the creator profile, and `game_view`: `fit` puts the whole stream frame (16:9) at full width under the face, for reactions to trailers, shows or anything where the whole screen matters; the scene's small facecam, viewer counter and chat (OBS profile boxes) are smeared in that panel. `crop` (default, or the creator profile's `game_view`) uses the usual crops. `null` in `update_clip` removes the field.

Videos without a facecam (vlogs, one-camera podcasts): `framing: "vlog"` puts the whole clip in framing `C` (a 9:16 crop of the whole frame that follows the face) and `wide_ranges` (VOD time) shows those stretches as the whole 16:9 frame, centred over a blurred copy (landscapes, a stage, group shots). `content_box` `[w, h, x, y]` (2560x1440 canvas) limits the crop, e.g. to leave out captions already burned into the video. Use an OBS profile whose camera is the whole frame (`detect_layout(cam=[2560, 1440, 0, 0])`) and `scene_check: false`. `handle` also takes the name of one of the profile's `handles` (another channel name with its colour and icon).
In a summary spec, `chat_blur_ranges` takes pairs of VOD seconds and blurs the OBS chat box during those ranges. `blur_chat: true` covers the entire summary. `chapter_titles` overrides the creator's title setting for v05.

## Example session

> Today's stream is `~/Videos/VODs/2026-11-23 15-00-00.mp4`. Transcribe it and propose 5 clips;
> render the ones I approve.

The agent reads `creator_profile` (and, the first time, asks the creator for the missing fields and
saves them), names the project folder with the creator's pattern, calls `open_project`, `transcribe`, polls `job_status`, reads `candidates` and
`search_transcript`, checks moments with `preview_range`, writes clips with `add_clip` and renders
them with `render_clip`.

## Updating streamcut

The server runs renders in threads of its own process, so **changes to the package (a fix, a
`git pull`) only apply after the client restarts the server** — in Claude Desktop, quit and open it
again. `project_status` says `server_outdated` when the code on disk is newer than the running
server. Don't restart while a job runs: transcriptions resume where they stopped, renders start over.

## Watching what the agent does

Run `streamcut ui <clips folder>` (the creator's `clips_root`) in a terminal and keep the page open next to Claude
Desktop. It lists every stream folder with a project, and for the selected one shows the clips (with
a player and the verification result), running jobs (transcription progress, renders), a timeline of
the VOD with each clip's segments and the loud reactions, and the transcript of any segment you click.
It refreshes every 2.5 s and only reads files, so it works the same with the CLI.

## Editorial skill

`skills/streamcut-editor/SKILL.md` teaches the agent how to edit with these tools: the workflow
(map the stream, propose, then render), what makes a clip work on this channel, titles, and the
safety rules (blur nudity, no chat users' names, avoid copyrighted music).

- **Claude Code**: copy or link the folder into `~/.claude/skills/` (all projects) or
  `<project>/.claude/skills/` (one project):
  `ln -s "$PWD/skills/streamcut-editor" ~/.claude/skills/streamcut-editor`
- **Claude Desktop / claude.ai**: download `streamcut-editor.zip` from the latest release (or zip the
  `streamcut-editor` folder) and upload it in Settings → Capabilities → Skills.
- **Other agents**: add `SKILL.md` to the agent's instructions.
