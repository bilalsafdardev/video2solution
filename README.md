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
5. Optionally tick **Use prompt-master**.
6. Press **Run workflow**. Use **■ Stop** at any stage.
7. Open a library row to read **Prompt**, **Transcript**, or **Files**.

### B — direct, no transcription

Same as A from the instruction onward, with the URL field hidden. The item slug
ends in `-direct`.

## Library controls

- Category dropdown: all / playlists / courses / long form / short form.
- Playlist dropdown groups children; playlist rows have rerun-all / hide / remove.
- Badge chips filter by live stage; **What do the badges mean?** explains them.
- Per-video checklist menu: select, hide, group, rerun step, remove.
- **Remove** asks for confirmation and moves the folder to `trash/`. Nothing is
  permanently deleted. Use **Show hidden** to restore hidden rows.
- Document Library lists uploads by type (PDF, Word, Spreadsheet, Slides,
  Image, Audio, Text, Other).
- Duplicate URL or document detection offers **Redo anyway** to force a rerun.

## Prompt output and reruns

- `PROMPT.md` is built from compact local extraction, not a raw transcript/document dump. Evidence excerpts are short and labelled inline (timestamp or filename); source files are unchanged.
- Both builders require the target model to synthesize a result rather than recite the transcript. Hermes Vault setup requests additionally require a complete implementation-ready guide covering prerequisites, ordered steps, the three AI levels, raw sources/wiki/schema, ingest/query/lint, `index.md`, append-only `log.md`, verification, and `[verify]` markers for uncertain implementation details.
- Whole-process and prompt-only reruns show the saved intention with **Use stored intention**, **Run with this intention**, and **Cancel**. Transcribe-only and documents-only reruns skip the dialog.
- A custom intention is saved to the item before its rerun starts. Batch reruns can apply one custom intention to all selected items, or reuse each item's saved one.
- Uploads are capped at **20 files / 50 MB total** at the picker, server, and ingest layers.

## Layout

| Path | Purpose |
|---|---|
| `index.html` | shell only; loads external CSS + JS modules |
| `style.scss` / `style.css` | source style file / served copy |
| `app.js`, `components/` | component-based frontend |
| `server.py` | local HTTP backend, job registry, static routes |
| `scripts/` | `pipeline.py`, `ingest.py`, `documents.py`, `prompt_master.py`, `extract_intent.py`, `vslib.py` |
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
- No external service or API was added for prompt creation; prompt-master is local.
- Full rules and verification: `docs/NORTH-STAR.md` §11 and `CHANGELOG.md`.
- Design references (Screenrove + Refcat, with sources and limits): `docs/DESIGN-REFERENCES.md`.
