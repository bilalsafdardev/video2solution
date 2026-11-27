# video2solution — local on-demand mini-app

One project directory: `~/Projects/video2solution-ui/`. No plugin, no daemon,
no auth, no cloud. Hermes is the brain; local scripts do deterministic work.

## Start / stop

```bash
cd ~/Projects/video2solution-ui
./start.sh
```

Opens `http://127.0.0.1:8765`. The server runs in the foreground; press
**Ctrl+C** to stop. Nothing auto-starts. Port override: `V2S_PORT=8899 ./start.sh`.

## Workflows

### A — full transcription

1. Choose **Workflow A** and paste a video/playlist URL.
2. Write the instruction (what to do with the transcript).
3. Drop related documents (any format; MarkItDown parses them locally).
4. Pick the transcript engine (`auto` tries captions → Groq → offline).
5. Press **Run workflow**. Use **■ Stop** at any stage.
6. Open a library row to read **Prompt**, **Transcript**, or **Files**.

### B — direct, no transcription

Same as A from the instruction onward, with the URL field hidden. The item slug
ends in `-direct`.

## Library controls

- Category dropdown: all / playlists / courses / **Videos** / **Shorts / Reels**.
- Playlist dropdown groups children; playlist rows have rerun-all / hide / remove.
- Badge chips filter by live stage; **What do the badges mean?** explains them.
- Per-video checklist menu: select, hide, group, rerun step, remove.
- **Live:** rows, badges and **■ Stop** update on their own — no page refresh
  (Server-Sent Events with a 1.2 s polling fallback).
- Header **Manual** opens the in-app manual; **Trash** opens the trash drawer with
  a purge dry-run preview and a tick-box list for deleting any file by hand.
- **Remove** asks for confirmation and moves the folder to `trash/`. Nothing is
  permanently deleted. Use **Show hidden** to restore hidden rows.
- Document Library lists uploads by type (PDF, Word, Spreadsheet, Slides,
  Image, Audio, Text, Other).
- Duplicate URL or document detection offers **Redo anyway** to force a rerun.

## Prompt output and reruns

- Select **Guide**, **Directive**, **Note**, or **Prompt** to create `GUIDE.md`, `DIRECTIVE.md`, `NOTE.md`, or `PROMPT.md`.
- The AI builder synthesizes source evidence in its own English wording and cites source lines; video timestamps stay in `transcript.md` only. It makes one bounded rewrite if the format is incomplete or prose is copied from a source.
- Final deliverables require Groq or OpenRouter. If neither is configured, or the AI response fails quality checks, the run fails instead of saving an extractive draft as a finished deliverable. **Hermes-ready output** appends a `## Required Result` contract only for Hermes vault/wiki/knowledge-base setup. See `docs/USER-MANUAL.md` §5.1.
- Whole-process and prompt-only reruns show the saved intention with **Use stored intention**, **Run with this intention**, and **Cancel**. Transcribe-only and documents-only reruns skip the dialog.
- A custom intention is saved to the item before its rerun starts. Batch reruns can apply one custom intention to all selected items, or reuse each item's saved one.
- Uploads are capped at **20 files / 50 MB total** at the picker, server, and ingest layers.
- Long transcripts are extracted in **chunks** (automatic above 20,000 characters,
  or tick **Deep extraction**): per-chunk `.md` evidence under `extractions/`, then
  one compiled `PROMPT.md`. Re-running with the same instruction reuses the chunks;
  a new instruction archives the old ones to `trash/` instead of reusing.
- AI provider chain: **Groq → OpenRouter** (when configured). Keys come only
  from the app's own `.env`; every call is recorded (redacted) in `data/ai_calls.jsonl`.
- **English is mandatory:** a non-English transcript is translated to English.
  Native captions are translated as text (no audio re-download); audio uses
  Groq's translations endpoint. A failed translation fails ingestion; source-
  language text is never saved as an English transcript.

## Layout

| Path | Purpose |
|---|---|
| `index.html` | shell only; loads external CSS + JS modules |
| `style.scss` / `style.css` | source style file / served copy |
| `app.js`, `components/` | component-based frontend (vanilla ES modules) |
| `components/react-library.js` | React 18 library surface (used when `vendor/` loads) |
| `vendor/react/` | vendored React 18.3.1 + ReactDOM + htm — no build step, no CDN |
| `components/live.js` | SSE (`/api/events`) client with polling fallback |
| `components/manual.js`, `components/trash.js` | Manual and Trash drawers |
| `docs/USER-MANUAL.md` | in-app manual source of truth (served at `/api/manual`) |
| `docs/UPGRADE-PLAN.md` | WS0–WS5 plan, decisions and verification checklist |
| `.env.example` | environment template — copy to `.env` |
| `server.py` | local HTTP backend, job registry, static routes |
| `scripts/` | `pipeline.py`, `ingest.py`, `documents.py`, `prompt_master.py`, `extract_intent.py`, `vslib.py`, `ai_client.py`, `chunk_extractor.py`, `document_builder.py`, `trash.py`, `purge_trash.py`, `classify.py`, `state.py` |
| `library/` | all video/playlist items (moved inside this project) |
| `data/` | `documents.json`, `records.json`, copied documents |
| `trash/` | recoverable removals |
| `skills/prompt-master/` | stand-alone optional MIT skill (reviewed, no network) |
| `docs/NORTH-STAR.md` | current contract §11 + build history |
| `CHANGELOG.md` | full chronological change record |
| `design-system/` | ui-ux-pro-max token output |

## Notes

- Everything is inside this one directory; the old split `~/Projects/video2solution/`
  was removed after moving its library here.
- Attached files are copied raw and converted to Markdown by the local `markitdown`
  CLI (uv tool v0.1.9, MIT). Converted files appear in the Files tab.
- Pipeline stages are written to `status.json` after each step, so Stop never leaves
  a broken state. Stage reruns do not re-transcribe.
- Playlists can run in `parallel` (max 3 workers) or `sequential` (1-by-1).
- Prompt generation is one local path (`scripts/document_builder.py`). The former
  prompt-master checkbox is gone because both of its branches converged on that
  builder; the CLI adapter (`--use-prompt-master`) remains for scripting.
- Full rules and verification: `docs/NORTH-STAR.md` §11 and `CHANGELOG.md`.
- Design references (Screenrove + Refcat, with sources and limits): `docs/DESIGN-REFERENCES.md`.
- The frontend is **React 18, vendored** (no Node, no build step); the original vanilla
  UI is an automatic fallback if `vendor/` is missing. The library updates live.
- In-app manual: `docs/USER-MANUAL.md`, served at `/api/manual`. Upgrade history,
  decisions and the verification checklist: `docs/UPGRADE-PLAN.md`.
