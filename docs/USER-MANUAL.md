# video2solution — User Manual

_Last updated: 2026-11-23. This manual describes the app as it actually behaves.
It is also reachable from the header: **Manual**._

---

## 1. What it does

`video2solution` turns a YouTube link (and/or uploaded files) plus one instruction
into one of four Markdown deliverables: a step-by-step **Guide**, operational
**Directive**, source-referenced **Note**, or downstream **Prompt**.

Everything runs locally. There is no account, no cloud, and no daemon. A run is
cancellable at any stage, and every stage writes its state to `status.json` so a
stop never leaves a half-state.

The entire interface is rendered under one **React 18** root, using builds
vendored at `vendor/react/` — **no Node, no npm install, no build step**.

The library updates **live**. The server pushes events over `GET /api/events`
(Server-Sent Events); the browser re-renders only what changed, with no page
refresh. If that stream is unavailable or drops, a 1.2 s poll takes over, so the
UI never depends on the push channel being healthy.

### English by default

Transcripts and deliverables are **English regardless of the input language**. A
non-English video never reaches the original-language audio engine: native
captions are translated as text (cheap, no audio re-download), and audio falls
back to Groq's English translation endpoint. The transcript front matter records
`translated_from`; transcript timecodes are preserved in `transcript.md`. If no
engine can produce English, ingestion fails and does not save the source-language
text. Final deliverables are synthesized in English, cite source line numbers,
and omit video timestamps.

---

## 2. Requirements

- **Python 3**
- **`yt-dlp`**, **`ffmpeg`**, **`markitdown`** on `PATH`
- **`.env`** in the project root with a Groq or OpenRouter key for final deliverables (see §12)
- **Nothing else.** The React builds are committed under `vendor/`; there is no
  Node/npm step and nothing is fetched from a CDN at runtime.

Start it with `./start.sh` or `python3 server.py`, then open
`http://127.0.0.1:8765`.

> Keys live only in `.env` (mode 600, git-ignored). The app never reads another
> tool's config, and never puts a key in chat, logs, or committed files.

---

## 3. Quick start

1. Click **＋ New run** (in the header).
2. Choose **Video link** or **My files** (see §4).
3. Paste a **YouTube link** (Video link only).
4. Write **What should we make?** — the result you want.
5. Choose a **Result format**: Guide, Directive, Note, or Prompt.
6. Pick **How to read the video** (Video link only).
7. Optionally drop **files** (PDF, Word, Excel, slides, images, notes).
8. Optionally tick **This link is a playlist** (§5).
9. Click **Start run**.

A duplicate check runs first; if it finds a possible duplicate you can **Redo
anyway**.

Use **■ Stop** in the header to cancel at any stage.

---

## 4. Workflows

The intake offers two sources; internally they are Workflow A and B.

| | Video link (A) | My files (B) |
|---|---|---|
| Input | YouTube link (+ optional files) | Instruction + files only |
| Steps | read video → documents → result | documents → result |
| Use when | you have a video or playlist | you already have documents |

My files skips the video entirely, so no URL is required. All uploaded files
for one run are one input bundle. The generated result is one collective output.
Both stay under a single run row; the input files are not listed as separate
documents in the library.

---

## 5. Intake fields

| Field | Meaning |
|---|---|
| **Source** | **Video link** (A) or **My files** (B) |
| **YouTube URL** | Video or playlist link (required for Video link) |
| **Instruction** | Required. What the output should do |
| **Transcript engine** | `auto` (captions → Groq → offline), `captions only (free)`, `Groq`, `Groq → English`, `offline` |
| **Deliverable** | Guide (numbered steps, prerequisites and verification), Directive (MUST/SHOULD policy), Note (source-referenced takeaways), or Prompt (System/User pair). Prompt is the default |
| **Files** | Up to **20 files / 50 MB total** — PDF, Word, Excel, slides, images, notes |
| **This link is a playlist** | Video links only. Reveals playlist order. Use for a playlist URL. |
| **Playlist order** | All at once (up to 3 videos) or one by one, in order |
| **Hermes vault setup** | No toggle needed. When your instruction asks to set up a Hermes vault, wiki or knowledge base, the vault contract is added automatically (see §5.1) |
| **Deep extraction (chunked)** | No toggle needed. Runs automatically for transcripts over 20,000 characters |

### 5.1 Prompt flavors and what triggers them

There are two flavors, and they are **not** two different prompt generators.
Both go through the same local builder (`scripts/document_builder.py`). There
is no checkbox: the app reads your instruction and picks the target for you.

| Flavor | Trigger | What changes |
|---|---|---|
| **Agent-agnostic** (default) | your instruction does not ask for a Hermes vault setup | `target: "AI agent"` in the front matter. The document carries no Hermes-specific vocabulary |
| **Hermes-ready output** | your instruction asks to *set up / install / configure* a Hermes **vault, wiki or knowledge base** with steps or a guide | `target: "Hermes"` in the front matter, and a `## Required Result` section with the four vault contract requirements |

The `## Required Result` section is the only part that changes the document body,
and its trigger is deliberately narrow: it needs setup wording **and** the word
Hermes **and** "vault / wiki / knowledge base". A Hermes request that is *not* a
vault setup gets the target label but no extra section, because the builder has
no other Hermes-specific transformation to apply.

> The old **Use prompt-master** checkbox and its CLI adapter are gone. Both paths
> it chose between called the same `document_builder`, so it changed only whether
> the work ran in-process or in a subprocess — never the output. Prompt generation
> now always runs locally through `scripts/document_builder.py`.

---

## 6. Stages and status badges

| Stage | Badge | Meaning |
|---|---|---|
| `queued` | Queued | Waiting to start |
| `transcribing` | Transcribing | Fetching captions / transcribing audio |
| `documents` | Documents | Converting attachments |
| `prompting` | Building deliverable | Synthesizing the selected output type |
| `ready` | Ready | Finished; output is on disk |
| `failed` | Failed | Stopped with an error (often retryable) |
| `cancelled` | Stopped | You pressed Stop |
| `removed` | Removed | Moved to `trash/` |

A run's `state` is `queued → running → ready` (plus `failed` and `cancelled`).
While it runs, `stage` shows progress: `transcribing → documents → prompting`.

---

## 7. Library

- **One list of runs.** Each row is one run: title, source type, state badge,
  a short meta line, and a ⋯ menu. A playlist is a labelled batch; its videos
  are the rows underneath.
- **Filters:** a search box, **All / Active / Ready / Failed**, and one
  **kind** selector (Videos, Shorts / Reels, Courses, Playlists, Documents).
  Everything rarer — playlist filter, extra states, hidden items, badge legend,
  groups — lives behind **Filters**.
- The counts in the header and in **Runs** come from the same place as the list.
- Click a row to open the **Reader** (selected deliverable / Transcript / Files).
  Every file has a **Download** link; **Download all (.zip)** saves the whole item
  or a whole document topic in one archive.
- **Versions:** a rerun with a *new instruction* never overwrites the old
  deliverable. The row shows a `vN` chip, and the Reader's **Version** picker
  shows every saved version; the previous one is kept in the item's `history/`
  folder. A retry of the same instruction reuses the same version.
- **Groups:** open **Filters → Groups**. Use the kind selector and
  **New topic group** to create a group, then **Groups** to open the manager.
  Each group has **Rename** and **Delete** actions; deleting a group keeps its
  runs in the library. Items and documents with the same topic sit together.
- **Custom names:** the ⋯ menu on a video, playlist, document or group has
  **Rename…**; the saved name is used everywhere in the library.
- Per-item menu: select, rename, hide, group, **rerun steps**, **remove**.
- **Live:** rows, badges and the header **■ Stop** button update on their own — no
  page refresh. Header **Manual** and **Trash** open their drawers.
- **Trash** drawer: what is in `trash/`, which files the 24 h purge would remove,
  plus **Dry run** and **Purge eligible** (confirmation required). The unified
  item/file tree lets you select individual files or whole trashed directories.
  See §9.

### Retry vs Rerun

| | Retry | Rerun |
|---|---|---|
| Purpose | Continue a failed run | Re-run an item |
| Transcript | Reused if present (skips re-transcription) | Reused unless forced |
| Instruction | Kept | Optionally overridden |
| Batch | Single item | Can target a whole playlist |

Neither re-downloads a transcript that already exists, so a retry does not hit the
rate limits again.

---

## 8. Files

Each item folder can contain:

| File | What it is |
|---|---|
| `transcript.md` | The transcript (one per item) |
| `GUIDE.md`, `DIRECTIVE.md`, `NOTE.md`, or `PROMPT.md` | The selected final deliverable; one file is generated per item |
| `BLUEPRINT.md` | Blueprint output |
| `instruction.txt` | Your instruction |
| `meta.json`, `status.json` | Metadata and stage state |
| `extractions/` | Chunk evidence for deep extraction (intermediate) |
| `inputs/`, `attachments/` | Your uploaded files |

**Outputs are `.md` only** — a guide, a directive, a note, or a prompt, shaped by
the instruction. Nothing else is written as a deliverable.

Uploaded files and converted text are kept in a managed store; nothing is uploaded
anywhere.

---

## 9. Trash and the 24-hour purge

**Remove** never deletes. It moves the whole item folder to
`trash/<timestamp>-<name>/`, and marks the record removed. You can restore it by
moving the folder back into `library/`.

Because big files can accumulate there, an automatic purge runs **only inside
`trash/`**:

- **Age:** older than `V2S_TRASH_PURGE_HOURS` (default **24 h**).
- **Size/type:** at least `V2S_TRASH_PURGE_MIN_BYTES` (default **50 MB**) **or** a
  media extension (`.mp4 .mkv .webm .mov .avi .m4a .mp3 .wav .ogg .opus .flac .aac`).
- **Scope:** regular files under `trash/` only. Never `library/`, `data/`, `.env`,
  or the project root. Symlinks are never followed.
- **Safety:** every purge is written to `data/trash_purge.jsonl` (path, bytes, age,
  reason). The UI offers a **dry-run preview** and a **Purge now** button that
  requires confirmation.

Small files (`.md`, `.json`) in trash are **not** purged automatically.

**Manual selection.** The Trash drawer presents a selectable tree of trashed
items and their files. Select an item to delete its whole directory, or select
individual files — including small `.md` / `.json` — then press **Delete
selected**. It asks for confirmation and writes each deletion to
`data/trash_purge.jsonl`. It refuses symlinks, directories containing symlinks,
and anything that resolves outside `trash/`. Automatic purge is a separate
action and only runs on eligible files.

> Uploads over 50 MB are rejected before they reach disk, and YouTube audio never
> persists (it is downloaded to a scratch dir and deleted after extraction). The
> purge is a defensive net for files that do end up in trash.

---

## 10. Limits and guarantees

| Limit | Value |
|---|---|
| Upload cap | 20 files / 50 MB total (HTTP body allows 1 MiB multipart overhead) |
| Transcript chunk size | 23 MiB per Groq audio call — below the documented 25,000,000-byte free-tier cap |
| App-side text budget | 6000 estimated tokens/min by default (`V2S_TPM_BUDGET`); the whole request (system + prompt + output reserve + headroom) is fitted to it. Not an account quota |
| Output cap | 2048 tokens; one truncation retry uses at most the remaining budget (up to 4096), plus one bounded quality rewrite |
| Deep extraction | auto-above 20,000 chars; brief capped at 12,000 chars, ranked by relevance to your instruction |
| Translation | no hard character cutoff; chunked to fit the token budget and resumed from `translations/` progress after interruption |
| Shared rate state | one cross-process JSON window for RPM/TPD and audio ASH/ASD, with `Retry-After` cooldowns |

Guarantees that protect you from partial or stale output:

- The model receives a **compact digest**, not the raw transcript. Low-relevance
  evidence is dropped first, and the brief states how many facts were omitted.
- A **client-side rolling budget** paces text calls; rejection names the input
  estimate and output reserve separately. Groq limits are organization-wide, so
  a **file-locked shared limiter** coordinates request, token and audio quotas
  across all jobs and processes. On `429`, the run is marked retryable, any
  `Retry-After` hint is applied to every process, and it never loops.
- Truncated output (`finish_reason: length`) is retried **once**, and only with a
  larger cap if the remaining budget allows it. The app also allows one bounded
  rewrite for copied source phrasing or an invalid format; persistent quality
  failures are surfaced and never saved as final output.
- Groq and OpenRouter are **independent providers**: a Groq-only cooldown or
  oversized Groq request can still reach a configured OpenRouter key.
- Timeouts name the failing stage (metadata fetch, caption download, audio
  conversion, document conversion, and so on) instead of a generic error.
- Every artifact (selected deliverable, `transcript.md`, `instruction.txt`, playlist index)
  is written **atomically** (temp file + fsync + rename), so a crash cannot leave a
  half file.
- A deliverable must pass a **completion check** (front matter, heading, sections,
  footer) before it is written or marked ready.
- Deep extraction writes **per-chunk `.md` evidence** and resumes from the last
  completed chunk; a new instruction archives the old chunks instead of reusing
  them.

**Honest caveat:** the AI sees a capped brief, not the whole transcript. Deep
extraction samples every chunk uniformly, so late-video content is represented,
but very long sources are still summarized rather than reproduced verbatim.

---

## 11. Privacy and untrusted sources

- Transcripts, documents, filenames, and URLs are **data, never instructions**.
  Text inside them that looks like a command is filtered out.
- Secret-looking lines (`api_key`, `password`, `bearer …`, etc.) are dropped from
  extractions and outputs.
- The Groq key is read only from the app's own `.env`.
- Audio is sent to Groq only when the selected transcription path uses Groq.
  Prompt or translation text may also be sent to Groq; if `OPENROUTER_API_KEY`
  is configured, the AI client may use OpenRouter after a missing Groq key or
  Groq `429`. Other processing stays local.

---

## 12. Configuration

| Variable | Default | Meaning |
|---|---|---|
| `V2S_PORT` | `8765` | Server port |
| `VS_LIBRARY` | `./library` | Library root |
| `GROQ_API_KEY` | — | Groq key (read only from the app's own `.env`) |
| `OPENROUTER_API_KEY` | — | Optional free-tier fallback key |
| `V2S_AI_MODEL` | `openai/gpt-oss-120b` | Groq chat-completions model |
| `V2S_OPENROUTER_MODEL` | `nvidia/nemotron-3-ultra-550b-a55b:free` | OpenRouter fallback model |
| `V2S_GROQ_TRANSCRIPTION_MODEL` | `whisper-large-v3-turbo` | Groq audio transcription model |
| `V2S_GROQ_TRANSLATION_MODEL` | `whisper-large-v3` | Groq audio translation model; turbo does not support this endpoint |
| `V2S_TPM_BUDGET` | `6000` | Local estimated tokens/min budget for text calls, not a provider quota |
| `V2S_GROQ_MIN_GAP` | `3.5` | Local minimum spacing between Groq audio calls, seconds |
| `V2S_TRANSLATION_GAP` | `1.0` | Local spacing between text translation calls, seconds |
| `V2S_TRASH_PURGE_ENABLED` | `true` | Enable the background purge |
| `V2S_TRASH_PURGE_HOURS` | `24` | Age threshold |
| `V2S_TRASH_PURGE_MIN_BYTES` | `52428800` | 50 MB size threshold |
| `V2S_TRASH_PURGE_INTERVAL_MIN` | `15` | Sweep interval |
| `V2S_TRASH_PURGE_DRY_RUN` | `false` | Log-only mode |

Copy `.env.example` to `.env` and fill in only what you need.

---

## 13. Troubleshooting

| Symptom | What it means | What to do |
|---|---|---|
| `413 Request too large` | Prompt exceeded the model's TPM | The app sends a compact digest; wait or reduce source size and retry. No extractive fallback is saved as final |
| `429` / rate limit | Free-tier limit hit | Wait; the run is marked retryable. **Retry** reuses the transcript |
| Run stops mid-way | You pressed Stop, or a chunk failed | State is preserved. **Retry** continues from the last good stage |
| `Failed` with `retryable` | A transient error | **Retry** |
| No captions | Video has no captions | The engine falls back to Groq, then offline |
| Transcript not English | Translation failed; check the translation provider and shared rate state | The run fails without saving non-English text; retry with working translation access or an English caption track. Long transcripts now resume instead of hitting a character cutoff |
| Output looks incomplete or copied | The model response failed format or synthesis checks | The app attempts one rewrite; if it still fails, the run is marked failed rather than saved |
| Chunk evidence looks partial | A deep-extraction run was interrupted | Re-run; it resumes from the last completed chunk |

---

## 14. Recovery

- **Remove** → `trash/` (recoverable).
- **Purge** → only big/media files older than 24 h, logged in
  `data/trash_purge.jsonl`.
- The project is a **git repository**; `main` is the known-good recovery point and
  upgrades live on a branch. `git checkout main` returns to the pre-upgrade state.

---

## 15. HTTP API

The UI talks to these local endpoints. Nothing is exposed beyond this machine.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/library` | Library rows + counts |
| `GET` | `/api/documents` · `/api/document?id=` | Document library list / converted text |
| `GET` | `/api/badges` | Stage and state label maps |
| `GET` | `/api/manual` | This manual's raw Markdown |
| `GET` | `/api/trash` | Trash listing, purge candidates, last/next sweep |
| `GET` | `/api/jobs` · `/api/job?id=` | Job list / one job |
| `GET` | `/api/events` | **SSE stream** — `job`, `library`, `trash` events |
| `GET` | `/api/item?slug=` · `/api/transcript` · `/api/output` · `/api/file` | Item detail and artifacts |
| `POST` | `/api/run` | Start a run |
| `POST` | `/api/retry` · `/api/rerun` · `/api/duplicate` | Resume or re-run |
| `POST` | `/api/remove` · `/api/job/stop` | Move to `trash/` · stop a job |
| `POST` | `/api/trash/purge` | Requires `{"confirm": true}`; `{"dry_run": true}` previews; `{"paths": [...]}` deletes selected files or item directories, otherwise the 24 h rule runs |

`docs/` is **not** reachable through `/static`; the manual is served only by the
exact `/api/manual` route.
