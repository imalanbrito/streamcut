# Editing a stream with an AI agent

[Español](AGENT-GUIDE.md) · **English**

streamcut has two parts that make an AI agent a usable video editor:

- **The MCP server** (`streamcut mcp`) gives the agent tools: transcribe, search the transcript, look
  at frames, write clips, render, verify, plan the summary, export the editable project.
- **The skill** ([`skills/streamcut-editor/SKILL.md`](../skills/streamcut-editor/SKILL.md)) gives it
  editorial judgement: the workflow, what makes a short clip work, titles, descriptions and safety rules.

This guide has two audiences. **Creators** set it up once (part 1) and then talk to the agent
(parts 2–4). **AI agents** working with streamcut should read part 5.

---

## 1. Setup (once, ~10 minutes)

### 1.1 Install streamcut

Follow the [Quick start](../README.en.md#quick-start) in the README, with the `mcp` extra
(`pip install -e ".[faces,mcp]"`). `streamcut doctor` should end with `all good`.

Write down two paths, because the agent's app needs them:

```bash
which streamcut          # e.g. /Users/you/streamcut/.venv/bin/streamcut
dirname "$(which ffmpeg)"  # e.g. /opt/homebrew/opt/ffmpeg-full/bin
```

### 1.2 Connect the MCP server

<details open>
<summary><b>Claude Desktop</b></summary>

Edit `~/Library/Application Support/Claude/claude_desktop_config.json` (Settings → Developer →
Edit Config) and add:

```json
{
  "mcpServers": {
    "streamcut": {
      "command": "/Users/you/streamcut/.venv/bin/streamcut",
      "args": ["mcp"],
      "env": {"PATH": "/opt/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/bin:/usr/bin:/bin"}
    }
  }
}
```

Quit Claude Desktop completely and open it again. Apps started from the Dock do not read your
`~/.zshrc`, so the `PATH` in `env` must point to the ffmpeg that has libass.
</details>

<details>
<summary><b>Claude Code</b></summary>

From the streamcut folder:

```bash
claude mcp add streamcut --scope user \
  --env PATH="$(dirname "$(which ffmpeg)"):/usr/bin:/bin" \
  -- "$PWD/.venv/bin/streamcut" mcp
```
</details>

<details>
<summary><b>Any other MCP client</b> (Cursor, Cline, Continue, your own agent…)</summary>

It is a standard **stdio** server: the command is the full path to `streamcut` with the argument
`mcp`, and `PATH` in its environment must include an ffmpeg with libass. The server also sends
short workflow instructions to clients that support them.
</details>

### 1.3 Install the skill

| App | How |
|---|---|
| **Claude Desktop / claude.ai** | Download `streamcut-editor.zip` from the [latest release](https://github.com/imalanbrito/streamcut/releases/latest) (or zip the `skills/streamcut-editor` folder) → Settings → Capabilities → Skills → Upload. |
| **Claude Code** | `ln -s "$PWD/skills/streamcut-editor" ~/.claude/skills/streamcut-editor` (all projects), or put it in `<project>/.claude/skills/`. |
| **Other agents** | Add the contents of `SKILL.md` to the agent's instructions / system prompt (or its rules file). It is plain Markdown and does not depend on Claude. |

### 1.4 Check it works

Ask the agent:

> What streamcut tools do you have? Show me my creator profile.

It should list the tools and call `creator_profile()`. If the tools are missing, see
[Troubleshooting](#troubleshooting).

### 1.5 (Optional) Watch it work

```bash
streamcut ui ~/Videos/Clips        # your clips folder
```

Open http://127.0.0.1:8765 next to the chat. You will see each stream's clips with a player and the
verification result, running jobs (transcription progress, renders), a timeline of the VOD with the
clips on it, and the transcript.

---

## 2. Your first stream

Say what you want in plain words:

> Edit my stream from yesterday: `~/Videos/VODs/2026-12-03 21-40-08.mp4`. Propose clips; don't render
> until I approve them.

The first time, the agent works through these steps:

1. **Gets to know you.** Your creator profile is empty, so it asks one short message of questions:
   the language you stream in, where your clips should go, how to name stream folders, and your title
   style (send 2–3 titles you like). It saves the answers to `~/.streamcut/creator.json`.
2. **Learns your OBS scene.** It runs `detect_layout` on the recording and shows you a preview with
   the facecam found and the split view. Check that your whole face is in the box. This happens once
   per OBS scene.
3. **Creates the project folder** and **transcribes** in the background (~10 min for 3 h). It only
   transcribes the mic track.
4. **Fixes the transcript** where it matters: names, slang, game terms. These words become the
   subtitles. It may offer to remember recurring fixes in your profile.
5. **Maps the stream.** It reads the loudest reactions and searches for running jokes and goals that
   come back during the stream.
6. **Proposes 3–8 clips**, each with a title, why it works (hook → story → punchline), the segments
   with what is said, and the estimated length. **Nothing is rendered yet.**
7. **After your OK,** it checks the frames (nudity, readable chat names, copyrighted music), renders
   in the background and verifies every file. It reports the file names.

The output, in your stream folder:

```
2026-12-03 my theme/
├── 01 - First clip title.mp4
├── 01 - First clip title.txt        ← text to post: hook, question, hashtags
├── 02 - …
├── Compilados/Compilado 1 - ….mp4   ← if you asked for compilations
└── _trabajo/                        ← transcript, clips.json, temporary files
```

From then on, starting a new stream is just: *"New stream, it's at …"*.

---

## 3. Prompts that work

**Finding moments**
- *"What are the 5 best moments? Look for running jokes, not just loud ones."*
- *"Find every time I talked about my viewer count and make a compilation."*
- *"Is there a clip in the part where we got lost in the city (around 1:20:00)?"*

**Changing a clip**
- *"Clip 3: start 2 seconds earlier and end on the laugh."*
- *"Clip 2 is too long, cut it to 45 s and keep the punchline."*
- *"Change the title of clip 4 to something with more curiosity."*
- *"In clip 1 put the face big when I scream."* (v04 style: `face_ranges`)
- *"I read a chat message at 1:02:10. Show it as a chat card."* (v04: `chat_cards`)
- *"Black and white on the fail at the end."* (v04: `bw_ranges`)

**Safety**
- *"There's a nude NPC around 2:14:30. Blur it."* (`blur_ranges`)
- *"The radio is playing a song in clip 5. Remove the music but keep my voice."* (`music_ranges`)

**Summary and editable project**
- *"Make the supercut summary of the stream, 5–6 minutes, 6 chapters, with a recurring meme."*
- *"Export the summary for Final Cut"* / *"…for DaVinci Resolve."*

**Your profile**
- *"From now on my clips should be 30–45 s."*
- *"Remember that the transcriber always writes 'for night' when I say 'Fortnite'."*
- *"Use the v04 style and put my Twitch name on the clips: mychannel."*

---

## 4. Reviewing and iterating

- Watch the clips (or open them in `streamcut ui`). Ask for changes by clip number. The agent edits the
  clip and renders it again; the old file is replaced.
- A clip is **done only when verification passes**: audio and video the same length, no unexpected
  silence, a clean decode. The agent fixes failures itself (usually a segment that was too short or
  silent).
- Nothing is ever published. You get files and decide what to post.
- When a title or format works on your channel (or flops), tell the agent. It can save the lesson as
  `editorial_notes` in your profile, and those notes take priority over the general advice from then on.

---

## 5. For AI agents

If you are an agent asked to edit a stream with streamcut:

1. **Follow [`skills/streamcut-editor/SKILL.md`](../skills/streamcut-editor/SKILL.md).** It is the
   source of truth for the workflow and the editorial criteria.
2. **Call `creator_profile()` first.** If it reports `missing` fields, onboard the creator before
   editing. Their profile (language, title style, `editorial_notes`) overrides general advice.
3. **Propose before rendering** unless the creator said to go ahead. Renders take minutes.
4. **Times are VOD seconds** (or `"h:mm:ss"`). Every effect is placed in VOD time; streamcut maps it
   to the output.
5. **Long operations are background jobs** (`transcribe`, `render_clip`, `render_summary`): start
   them, then poll `job_status` and do something useful meanwhile, such as reading the transcript or
   writing the next clip.
6. **Look before rendering** (`preview_range`). Blur nudity and readable chat names, and handle
   copyrighted music. These are not optional.
7. **A render is done only when its `ok` is true.** Report problems honestly; don't call a failed
   render finished.
8. **Never publish anything and never put creator data in the repository**. That data goes in the
   creator's profile.
9. If `project_status` shows `server_outdated`, ask the creator to restart their app once no job is
   running. The server only loads new code at start.

**Without MCP** (e.g. a coding agent with a shell): use the CLI. The data files are the same: write
`_trabajo/clips.json` (format in [ARCHITECTURE.md](ARCHITECTURE.md#clipsjson)) and run
`streamcut clips`. The skill's tool table lists the CLI equivalent of each tool.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| The agent has no streamcut tools | Check the `command` path (`which streamcut` inside the venv) and restart the app completely. In Claude Desktop, Settings → Developer shows the server's log. |
| `MISSING filter ass` / subtitles missing | The app sees another ffmpeg: set `PATH` in the server's `env` to the ffmpeg with libass. |
| `server_outdated` | You updated streamcut (`git pull`) while the app was open: restart it when no job is running. |
| A transcription was interrupted | Ask again. It resumes from the missing block. |
| Face tracking / v04 fails offline | The face model downloads to `~/.streamcut/models/` the first time a clip needs it: do that first render online. |
| The facecam box is wrong | Ask the agent to run `detect_layout` again with `candidate=2`/`3`, or give the box by hand. |
| A clip fails verification | Ask the agent to look at the report. Usually one segment is silent or under a second long. |

More: [MCP.en.md](MCP.en.md) (every tool), [CREATOR.en.md](CREATOR.en.md) (profile fields),
[ARCHITECTURE.md](ARCHITECTURE.md) (files and formats).
