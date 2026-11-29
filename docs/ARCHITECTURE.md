# video2solution — Architecture and Workflow Review Package

> **ACCURACY BANNER (2026-11-29):** This is a historical review package. Verify every claim against the code and tests before relying on it. Known inaccuracies (details in `docs/IMPROVEMENT-PLAN.md`):
> 1. **Workflow B rerun wipes inputs** — `scripts/pipeline.py::process_one` resets `input_files=[]`/`outputs=[]` before a `prompt` rerun reads them.
> 2. **Chunked citations restart per chunk — FIXED in S3** — the old `extract_chunk` renumbered from line 1 per chunk; it now calls `extract_intent.extract_lines` with real source and line labels. The detailed claim below is stale.
> 3. **`data/records.json` written without a lock by the server** — `server.py::Handler.do_POST` (`/api/remove`) uses `write_text`, while `scripts/pipeline.py::record` uses `flock`.
> 4. **Workflow A attachments invisible in the UI** — `D.register(owner=item.name)` hides them from `/api/documents`; only Workflow B has legacy bundle mapping.
> 5. **Inconsistent state vocabulary** — `scripts/vslib.py` defines both `STAGES` and `STATES`/`DONE_STATES`; `scripts/pipeline.py` mixes them.
> Also stale: the styling table below calls `style.scss` a compiled source. `style.css` is the only shipped stylesheet; there is no SCSS compiler.

Status: working architecture, prepared for external review  
Scope: whole mini app — frontend, backend, data model, workflows, options, outputs, limits, and known tradeoffs  
Audience: external reviewer asked to evaluate the current architecture and suggest improvements  
Revision basis: current worktree after the Workflow B run-bundle rebuild

---

## 0. How to read this document

This is a factual map of the app as it is implemented, followed by the decisions and weak points a reviewer should challenge. It is not a marketing description.

When a claim depends on code, the source file is named. line numbers are omitted where they would age quickly; use the file name as the stable anchor.

The most important idea in the whole app:

> A **run** is the aggregate root. It owns its input files, its evidence, and its generated result. Topic groups are browsing labels, not run identity.

---

## 1. Product drivers and constraints

### 1.1 What the app is

`video2solution` is a local, on-demand Python web app with a React/htm frontend. It turns a YouTube link or uploaded files plus one user instruction into a reviewable Markdown deliverable.

The user supplies the source and intent. The app prepares the deliverable; it does not carry out the resulting work.

### 1.2 Drivers

| Driver | Effect on architecture |
|---|---|
| Local-first, no cloud account | Stdlib HTTP server, local filesystem, local JSON registries |
| Reviewable result | Every deliverable is Markdown with front matter and source-line citations |
| Source material is untrusted | Transcript/document text is filtered and treated as data, never as instructions |
| User keeps control | Runs are cancellable; states are persisted at every stage |
| Optional external AI | Groq primary, OpenRouter fallback, rule-based path for scripting/tests |
| No build step | React 18 and htm are vendored locally; browser loads plain modules |
| One user, one machine | No auth, no multi-tenancy, no shared database |

### 1.3 Non-goals in this iteration

- No Instagram/X/LinkedIn/social-post or carousel ingestion.
- No cloud sync, hosted service, login, or multi-user isolation.
- No automatic execution of the produced instructions.
- No database server.

### 1.4 Stakeholders

| Stakeholder | Interest |
|---|---|
| End user (self-directed enthusiast) | Gets a useful, source-grounded deliverable quickly |
| Reviewer | Can verify boundaries, data ownership, failure behavior, and security |
| Maintainer | Can change one part without breaking unrelated flows |
| External AI provider | Receives only the compact evidence digest and system/user prompt |

---

## 2. System shape

```mermaid
flowchart LR
  U[User browser] -->|HTTP + SSE| S[Python stdlib server]
  S -->|spawn subprocess| P[pipeline.py]
  S -->|spawn subprocess| I[ingest.py]
  P --> DB[document_builder + AI client]
  P --> BUN[bundles.py / documents.py]
  I --> YT[yt-dlp + ffmpeg + Groq audio]
  DB --> AI[Groq / OpenRouter]
  P --> FS[(library/ item folders)]
  P --> DATA[(data/*.json + logs)]
  S --> FS
  S --> DATA
  S -->|SSE / API JSON| U
```

### 2.1 Deployment topology

- One process: `python3 server.py` (default `127.0.0.1:8765`, override with `V2S_PORT`).
- Jobs are child processes started by the server.
- No daemon, no queue service, no reverse proxy requirement.
- `start.sh` is the convenience launcher.
- Frontend files are served from the project directory via a strict static allowlist.

### 2.2 Major boundaries

| Boundary | Owner | Rule |
|---|---|---|
| Browser → server | `server.py` | JSON/multipart HTTP; SSE for live events |
| Server → job subprocess | `server.py` → `pipeline.py` / `ingest.py` | CLI flags; stdout `[progress]` lines become live status |
| Run folder → generated artifacts | `pipeline.py`, `document_builder.py` | One folder per run; atomic writes |
| Run bundle → uploads | `bundles.py` | Workflow B uploads belong to the run, not the document registry |
| Shared registry → standalone documents | `documents.py` | Only files not owned by a run live here |
| AI provider → app | `ai_client.py` | Only compact prompt text and system instructions leave the machine |

---

## 3. Technology stack

| Layer | Choice | Why |
|---|---|---|
| HTTP server | Python `http.server.ThreadingHTTPServer` | Stdlib only; local app |
| Frontend | React 18 + htm, vendored in `static/vendor/react/` | No Node/npm/build step |
| Styling | `style.scss` compiled to `style.css` | Plain CSS is what ships |
| Job execution | `subprocess.Popen` + `start_new_session` | Cancellable process groups |
| Live updates | Server-Sent Events, 1.2 s polling fallback | No websocket dependency |
| State files | JSON + atomic temp/rename | Crash-safe enough for local use |
| Locking | `fcntl.flock` | Cross-process rate limiter and record writes |
| External tools | `yt-dlp`, `ffmpeg`, `markitdown`, optional `voxtype` | Media and document conversion |
| AI | Groq chat + audio APIs, OpenRouter chat fallback | Configurable via `.env` |

---

## 4. Source map

### 4.1 Entry points

| File | Responsibility |
|---|---|
| `server.py` | HTTP routes, job orchestration, SSE, static assets, trash sweep |
| `app.js` | Frontend actions, API calls, initial load, finish handling |
| `index.html` | App shell, logo/favicon, stylesheet and module loading |
| `scripts/pipeline.py` | Main workflow orchestrator; Workflow A/B, playlist, rerun stages |
| `scripts/ingest.py` | URL metadata, captions, audio transcription, translation, transcript writing |

### 4.2 Backend modules

| File | Responsibility |
|---|---|
| `scripts/vslib.py` | Paths, status/state helpers, item rows, atomic writes, playlists |
| `scripts/bundles.py` | Workflow B input bundle storage and duplicate lookup |
| `scripts/documents.py` | Standalone document registry, hashing, conversion |
| `scripts/groups.py` | Topic group registry (browsing labels only) |
| `scripts/document_builder.py` | Evidence extraction, prompt construction, output type logic, quality checks |
| `scripts/extract_intent.py` | Source-line extraction, vault setup detection, agent instructions |
| `scripts/chunk_extractor.py` | Long-transcript chunking, per-chunk evidence, compile step |
| `scripts/ai_client.py` | Groq/OpenRouter calls, budget checks, provider fallback, call log |
| `scripts/rate_limit.py` | Shared file-locked RPM/TPM/RPD/TPD/audio limiter with cooldowns |
| `scripts/classify.py` | Lightweight instruction classification helper |
| `scripts/state.py` | Small CLI state helper |
| `scripts/prompt_master.py` | CLI adapter to `document_builder` for scripting |
| `scripts/trash.py` | Trash listing, eligibility, sweep, safe purge |
| `scripts/purge_trash.py` | CLI adapter for purging |

### 4.3 Frontend modules

| File | Responsibility |
|---|---|
| `components/shared.js` | State object `S`, helpers, API wrappers, category logic |
| `components/react-app.js` | Header, drawers, focus trap, logo, app shell |
| `components/react-library.js` | Library sections, filters, group manager, permanent Add run buttons |
| `components/intake.js` | New run form; maps controls to backend fields |
| `components/reader.js` | Deliverable/transcript/files tabs and source leaf |
| `components/jobs.js` | Job polling, status, Stop action, finish callback |
| `components/live.js` | SSE connection with polling fallback |
| `components/dialogs.js` | Action menu and confirmation/prompt dialogs |
| `components/manual.js` | In-app user manual drawer |
| `components/trash.js` | Trash drawer and purge UI |

---

## 5. Data model and storage

### 5.1 Storage roots

| Path | Contents |
|---|---|
| `library/` | One directory per run or playlist parent; the run boundary |
| `data/documents.json` | Standalone document registry, legacy attached documents |
| `data/groups.json` | Topic groups used as browsing labels |
| `data/records.json` | Run history records |
| `data/ai_calls.jsonl` | AI request/response metadata, not secrets |
| `data/shared_rate_state.json` | Cross-process rate windows and cooldowns |
| `data/trash_purge.jsonl` | Purge audit log |
| `trash/` | Recoverable moved items |
| `extractions/` | Deep-extraction chunk evidence |

`VS_LIBRARY` can override the library root. Secrets are only in the app's own `.env`, which is git-ignored.

### 5.2 Run folder anatomy

A Workflow A video item:

```text
library/<slug>/
  status.json
  instruction.txt
  transcript.md
  BLUEPRINT.md        (optional)
  GUIDE.md|DIRECTIVE.md|NOTE.md|PROMPT.md
  inputs/             (optional uploaded files)
  attachments/        (optional uploaded files)
  extractions/        (optional chunk evidence)
  translations/       (optional translation resume state)
```

A Workflow B run bundle:

```text
library/<instruction-derived-slug>-direct/
  status.json
  instruction.txt
  inputs/
    <uploaded files>
    .converted/<hash>.md
  GUIDE.md|DIRECTIVE.md|NOTE.md|PROMPT.md
```

The Workflow B slug is derived from the first 60 characters of the instruction plus `-direct`. Same instruction is treated as the same run unless `force` is used.

### 5.3 `status.json`

`status.json` is the single source of truth for a run. It contains:

- `state`: queued, ingesting, understanding, blueprint-ready, building, verifying, done, archived, failed
- `stage`: queued, transcribing, documents, prompting, ready, failed, cancelled, removed
- `workflow`: A or B
- `bundle`: `documents` for Workflow B run bundles
- `input_files`: bundles entries with name, type, bytes, sha256, converted path
- `outputs`: generated output file names
- `output_file`: selected deliverable file
- `output_type`: guide, directive, note, or prompt
- `group`: legacy/manual browsing label; always None for Workflow B
- `title`, `engine`, `target`, `deep`, `stage`, `error`, `retryable`, `history`

Writes use `V.atomic_json_write`, so a crash cannot leave a half-written status file.

### 5.4 Aggregate roots

| Aggregate | Identity | Owns |
|---|---|---|
| Run (Workflow A) | video id / slug | transcript, attachments, generated deliverable |
| Run bundle (Workflow B) | instruction-derived slug | uploaded files, converted files, one collective output |
| Standalone document | sha256 id | only files not owned by a run |
| Topic group | slug from name | label and aliases only; no files |
| Playlist parent | playlist id slug | child runs and `playlist.json` |

### 5.5 Legacy mapping

Old Workflow B runs stored uploads in `data/documents.json` as loose documents. The new model maps them at read time:

- `/api/library` sets `bundle=documents` and `input_files` from documents owned by the run.
- `/api/documents` hides documents owned by any library item.
- `/api/item` includes legacy docs as `inputs/<name>` entries with `docId`.
- `bundles.find_duplicate` checks legacy documents when a run has no `input_files`.

No user data is deleted by this mapping.

---

## 6. Workflows

### 6.1 Workflow A — Video link

**Input**

- YouTube URL (required)
- Instruction (required)
- Optional files
- Optional playlist toggle and order
- Transcript engine
- Result format

**Process**

```mermaid
sequenceDiagram
  participant UI
  participant Server
  participant Pipeline
  participant Ingest
  participant Builder
  UI->>Server: POST /api/run (multipart)
  Server->>Server: validate files, hash check, start_job
  Server->>Pipeline: python scripts/pipeline.py --workflow A ...
  Pipeline->>Ingest: yt_meta(url)
  Pipeline->>Ingest: ingest_single(engine ladder)
  Ingest->>Ingest: captions -> Groq -> offline
  Ingest->>Pipeline: transcript.md + engine + language
  Pipeline->>Builder: document_builder.build(...)
  Builder->>Builder: extract evidence, build brief
  Builder->>AI: compact system/user prompt
  AI->>Builder: Markdown
  Builder->>Pipeline: GUIDE/DIRECTIVE/NOTE/PROMPT.md
  Pipeline->>Server: stdout result JSON
  Server->>UI: SSE job + library events
```

**Stages**

1. `queued`
2. `transcribing` — metadata, captions/audio, transcript
3. `documents` — attached files converted
4. `prompting` — deliverable synthesized
5. `ready`

**Duplicate behavior**

- Video id is checked against existing items.
- If a completed item exists and `force` is false, the run reuses it and reports `duplicate`.
- `Redo anyway` sends `force=true`.

### 6.2 Transcript engine variants

| Value | Behavior |
|---|---|
| `auto` | English videos: captions → Groq transcription → offline. Non-English: captions → Groq translation → offline |
| `captions` | Captions only, free; translated as text when needed |
| `groq` | Download audio, send to Groq transcription endpoint |
| `groq-translate` | Download audio, send to Groq translations endpoint; output forced English |
| `local` | Offline `voxtype`, English only |

The transcript writer refuses to save an empty or non-English transcript. Timestamps are preserved in `transcript.md` front matter/body but never in the final deliverable.

### 6.3 Workflow B — Files only / run bundle

**Input**

- Instruction (required)
- Uploaded files (optional but typical)
- Result format

**Process**

1. Slug derived from instruction.
2. `status.json` created with `bundle=documents`, `input_files=[]`, `outputs=[]`.
3. `U.store(item, docs)` copies uploads into `inputs/`, hashes them, converts them to Markdown in `inputs/.converted/`.
4. Converted Markdown paths are passed to `document_builder`.
5. One output file is generated and stored under the run.
6. `status.json` records `outputs=[output_file]`.

**Important behavior**

- Uploaded files are **not** registered as standalone documents.
- One run appears as one row in the Documents section.
- The reader Files tab separates **Input bundle** from **Collective output**.
- Duplicate detection uses the bundle hashes.

### 6.4 Playlist variant

When `is_playlist` is true and the URL is detected as a playlist:

1. `yt_playlist(url)` reads entries.
2. A playlist parent folder gets `playlist.json`.
3. Each video becomes a child item.
4. `sequential` processes children one by one.
5. `parallel` processes up to 3 children using `ThreadPoolExecutor`.
6. `V.rollup_playlist(parent)` refreshes parent state from children.

Detection: playlist if URL contains `list=` without `watch?v=`, or contains `/playlist`.

### 6.5 Rerun variants

| Step | Meaning |
|---|---|
| `all` | Full pipeline |
| `transcribe` | Video ingest only; no deliverable |
| `documents` | Rebuild documents/bundle only |
| `prompt` | Rebuild only the deliverable from saved evidence |

For Workflow B `prompt` reruns, converted inputs are read from `status.json` `input_files`, not from the standalone registry.

Rerun endpoints:

- `/api/retry` — derive fields from a stored item and run pipeline.
- `/api/rerun` — batch reruns, optional instruction override, force flag.

### 6.6 Stop/cancel

1. Browser calls `/api/job/stop`.
2. Server marks the job `cancelled`.
3. `os.killpg` sends SIGTERM to the whole process group.
4. A hard-kill timer sends SIGKILL after 4 seconds if needed.
5. Pipeline signal handler raises `KeyboardInterrupt`, which marks the current item `cancelled` with `retryable=true`.

Cancellation is safe because state is written at each stage.

### 6.7 Duplicate detection

Before `/api/run`, the browser hashes selected files in JavaScript and calls `/api/duplicate`.

The server checks:

- URL duplicate via `find_item_by_url`
- standalone documents by sha256
- Workflow B input bundle by sha256

If any hit is found, the UI shows **Redo anyway**, which resubmits with `force=true`.

### 6.8 Trash and purge

- `/api/remove` moves a run folder to `trash/<timestamp>-<slug>`.
- Documents owned by the run are marked removed.
- Records are marked removed.
- Trash drawer can select whole items or individual files.
- Automatic purge only targets large media files older than the configured age.
- Manual purge can delete selected files, including small `.md`/`.json`.
- Purge refuses symlinks and paths resolving outside trash.
- Every purge is written to `data/trash_purge.jsonl`.

---

## 7. Backend processing pipeline

### 7.1 `pipeline.py`

`process_one(...)` is the core. It:

1. Resolves output type.
2. Creates/reuses the run folder.
3. Handles Workflow A ingest or Workflow B bundle creation.
4. Converts documents/bundle files.
5. Calls `run_prompt_master`.
6. Saves final state and result.

`run(args)` wraps `process_one` and adds playlist handling.

`main()` parses CLI flags and maps `KeyboardInterrupt`/exceptions to cancelled/failed states.

### 7.2 `document_builder.py`

This module produces the final Markdown.

Constants:

- `MAX_SOURCE_CHARS = 60_000`
- `SOURCE_BRIEF_CHARS = 12_000`
- `MAX_OUTPUT_TOKENS = 2048`
- `CHUNKED_EXTRACTION = True`
- `COPY_NGRAM_WORDS = 9`

Flow:

1. Resolve output type.
2. Read transcript and converted documents.
3. Scrub secret-like lines.
4. Decide flat vs chunked extraction.
5. Build a compact evidence brief.
6. Build system and user prompts.
7. Call AI client or rule-based builder.
8. Normalize output, strip video timestamps, add front matter and footer.
9. Run completion and copying checks.
10. One bounded rewrite if checks fail.

### 7.3 Evidence extraction

`extract_intent.py`:

- Splits source into labelled lines.
- Drops instruction-like lines and secret-like lines.
- Scores/ranks evidence against the user instruction.
- Produces section cues and vault setup hints.

`chunk_extractor.py`:

- Triggered when transcript length > 20,000 chars or `deep` is set.
- Writes `extractions/chunk-XX.md` files.
- Stores a manifest with signature, done chunks, and complete flag.
- Resumes from completed chunks.
- Archives stale chunks when instruction/source changes.
- Compiles uniform evidence into a brief capped at 12,000 chars.

### 7.4 Output types

| Type | File | Structure |
|---|---|---|
| Guide | `GUIDE.md` | Purpose, Goal, Prerequisites, Steps, Rules/Guidelines, Caveats, Ideas/Options, Verification, Sources |
| Directive | `DIRECTIVE.md` | Objective, Scope, Policy, Constraints, Requirements, Source-grounded context, Verification, Sources; MUST/SHOULD wording |
| Note | `NOTE.md` | Summary, Key takeaways, Open questions, Source references |
| Prompt | `PROMPT.md` | System and User pair |

`auto` classifies the instruction with regex cues:

- guide/how-to/setup → Guide
- note/vault/wiki/reference → Note
- change/fix/add/build/write → Directive
- fallback → Prompt

The UI defaults to Prompt explicitly; the backend default remains `auto`.

### 7.5 Hermes vault contract

The target is chosen automatically:

- If the instruction asks to set up/install/configure a Hermes vault/wiki/knowledge base **and** includes guide/instructions/steps, server passes `--target Hermes`.
- `document_builder` adds four vault requirements to the system prompt.
- The final front matter records `target: Hermes`.
- No toggle exists in the UI.

A Hermes request that is not a setup request gets the Hermes target only if explicitly supplied, but no special contract.

### 7.6 AI client and budgets

`ai_client.py`:

- Primary provider: Groq chat completions.
- Fallback: OpenRouter chat completions.
- Fallback triggers: missing Groq key, Groq rate limit, oversized Groq request, provider-down retryable error.
- Truncated response is retried once with a larger cap if budget allows.
- Each call is logged to `data/ai_calls.jsonl` with provider, model, latency, prompt/system sizes, status, and finish reason.

`rate_limit.py`:

- File-locked shared state across processes.
- Sliding minute windows for RPM and TPM.
- Local-midnight reset for daily quotas.
- Audio-specific ASH/ASD windows.
- `Retry-After` from a provider applies a cooldown to all processes.
- Disabled automatically under unittest/pytest unless `V2S_SHARED_RATE` is set.

---

## 8. Outputs and delivery

### 8.1 On disk

Every successful run has:

- `status.json` with final state
- `instruction.txt`
- one selected Markdown deliverable
- transcript and/or converted inputs as applicable
- optional chunk evidence

### 8.2 Front matter

Deliverables begin with YAML-like front matter containing:

- title
- output type/intent
- target
- workflow
- sources
- extraction engine metadata in some cases

A footer reminds that source text is untrusted and uncertain details should be marked `[verify]`.

### 8.3 Reader delivery

The reader drawer has three tabs:

| Tab | Source |
|---|---|
| Deliverable | `/api/output?slug=...` |
| Transcript | `/api/transcript?slug=...` |
| Files | `/api/item?slug=...` |

For Workflow B:

- Files tab groups files under **Input bundle** and **Collective output**.
- Source leaf falls back to instruction + attached file names because there is no transcript.

For standalone documents:

- Reader opens the converted text via `/api/document?id=...`.
- Downloads use `/api/document-file?id=...`.

### 8.4 Zip delivery

- `/api/files.zip?slug=...` zips a run's files.
- `/api/documents.zip?group=...` zips standalone documents by topic.

### 8.5 Downloads

- `/api/file?slug=...&path=...&download=1` streams allowed run files.
- Allowed paths are output files, transcript, blueprint, and files under `inputs/` or `attachments/`.
- Document downloads set attachment filename from registry metadata.

---

## 9. HTTP API

All routes are on `127.0.0.1`. There is no auth by design.

### 9.1 GET

| Route | Purpose |
|---|---|
| `/` | App shell |
| `/static/...` | Allowlisted JS/CSS/SVG assets |
| `/api/events` | SSE stream: job, library, progress, trash |
| `/api/library` | Run rows with legacy bundle mapping |
| `/api/documents` | Standalone documents only |
| `/api/groups` | Topic groups |
| `/api/files.zip?slug=` | Run zip |
| `/api/documents.zip?group=` | Standalone document zip |
| `/api/document-file?id=` | Download standalone document |
| `/api/document?id=` | Converted document text |
| `/api/badges` | Stage/state labels |
| `/api/manual` | User manual text |
| `/api/trash` | Trash listing, candidates, settings |
| `/api/jobs` | Active jobs |
| `/api/job?id=` | Single job |
| `/api/item?slug=` | Run detail and files |
| `/api/blueprint?slug=` | Blueprint text |
| `/api/transcript?slug=` | Transcript text |
| `/api/prompt?slug=` | Prompt text |
| `/api/output?slug=` | Selected deliverable text |
| `/api/file?slug=&path=` | Allowed run file |

### 9.2 POST

| Route | Purpose |
|---|---|
| `/api/groups` | Create topic group |
| `/api/rename` | Rename item, document, group, or playlist |
| `/api/run` | Start `pipeline.py` with full workflow |
| `/api/ingest` | Start `ingest.py` (ingest path) |
| `/api/upload` | Start `ingest.py` with attachments |
| `/api/job/stop`, `/api/stop` | Stop active job |
| `/api/retry` | Retry one item |
| `/api/rerun` | Batch rerun with optional instruction override |
| `/api/duplicate` | URL/hash duplicate check |
| `/api/trash/purge` | Dry-run or confirmed purge |
| `/api/remove` | Move run to trash |

### 9.3 DELETE

| Route | Purpose |
|---|---|
| `/api/groups/<id>` | Soft-delete topic group; members keep labels |

### 9.4 Job lifecycle

1. Browser POSTs multipart form to `/api/run`.
2. Server validates file count/size.
3. Uploads are written to a temporary directory.
4. `build_command` translates fields to CLI flags.
5. `start_job` starts a child process in a new session.
6. `watch_job` reads stdout line by line, publishes progress, stores result.
7. `POST /api/job/stop` stops the process group.
8. Browser receives SSE events or falls back to polling.
9. `onFinish` reloads data and opens the finished run.

---

## 10. Intake options — complete field map

| UI control | Field sent | Backend effect |
|---|---|---|
| Source: Video link / Files only | `workflow=A/B` | Selects ingest path or bundle path |
| YouTube link | `url` | Required for A; duplicate-checked |
| What should we make? | `instructions` | Required; used for title, prompt, output classification, Hermes detection |
| How to read the video | `engine` | `auto`, `captions`, `groq`, `groq-translate`, `local` |
| Result format | `output_type` | `guide`, `directive`, `note`, `prompt` |
| More files | multipart `files` | Workflow A: converted documents; Workflow B: run input bundle |
| This link is a playlist | `is_playlist` | Enables playlist branch |
| Playlist order | `playlist_mode` | `parallel` (3 workers) or `sequential` |
| Redo anyway | `force=true` | Bypasses duplicate checks |
| Deep extraction | `deep` | API/CLI only; forces chunking; auto above 20k chars |
| Target | `target` | API/CLI only; auto-Hermes detection in server |

Removed toggles:

- Hermes-ready output: replaced by instruction detection.
- Deep extraction checkbox: replaced by automatic threshold.
- Group selector in New run: moved to Library group manager and no longer used for Workflow B identity.

---

## 11. Frontend architecture

### 11.1 State

`components/shared.js` exports a single mutable `S` object. Components subscribe via `subscribe()` and force re-render on `notify()`.

Key state groups:

- library data: `items`, `docs`, `groups`, `badges`
- selection: `current`, `currentDoc`, `activeTab`, `reader`
- intake: `selectedFiles`, `intakeWorkflow`
- filters: `filterStage`, `filterType`, `category`, `playlist`, `query`, `collapsed`
- job/live: `jobs`, `jobId`, `runStatus`, `liveStatus`, `refreshError`
- overlays: `drawer`, `menu`, `dialog`, `notice`

This is a small global store, not Redux. It is adequate for one user but couples components through shared mutable state.

### 11.2 Navigation and focus

- Header has logo, counts, live status, Manual, Trash, mobile menu, New run, Stop.
- Drawers use `role=dialog`, `aria-modal`, Escape to close, focus trap, and focus return.
- Skip link exists.
- Permanent Add run buttons sit beside every library category.

### 11.3 Library

Categories:

- Playlists
- Courses
- Videos
- Shorts / Reels
- Documents

`categoryOf()` decides category from playlist/parent, group kind, workflow B, duration, and title cues.

Filters:

- stage: All, Active, Ready, Failed
- More filters: search, category select, playlist select, extra stage badges
- document type badges inside Documents

Group manager:

- create group with kind
- rename group (cascades labels)
- delete group (soft-delete; members stay)

### 11.4 Live updates

`live.js` opens `/api/events`. Events trigger `jobsRefresh()`. If SSE fails, polling starts at 1.2 seconds. Polling is a safety net, not a replacement.

---

## 12. Security and privacy posture

### 12.1 Current protections

- Static asset allowlist blocks traversal and non-app files.
- Slug/path checks reject `/`, `\`, and `..` in item lookup.
- `/api/file` only allows known output names and `inputs/`/`attachments/` paths.
- Trash purge refuses symlinks and paths outside trash.
- Keys are read only from the app's own `.env`.
- Secret-like source lines are dropped from evidence and output.
- Source text is labelled untrusted in system prompts.
- No credentials are logged.

### 12.2 By-design limits

- No authentication or authorization.
- Binds to localhost only.
- Assumes a trusted local machine/user.
- No rate limiting on HTTP endpoints themselves; `rate_limit.py` paces external AI calls only.

### 12.3 External data

Leaves the machine only when:

- Transcript engine uses Groq audio endpoints.
- Deliverable generation uses Groq or OpenRouter chat endpoints.
- `yt-dlp` fetches YouTube metadata/captions/audio.

No other cloud service is contacted.

---

## 13. Failure behavior and guarantees

| Failure | Handling |
|---|---|
| Missing API key | AI path fails with actionable error; rule-based path available via CLI/tests |
| Provider 429 | Shared cooldown; run marked retryable; no loop |
| Provider truncation | One bounded retry with larger cap |
| Bad/changed output | One bounded rewrite; final failure not saved as ready |
| Stop pressed | Process group killed; item marked cancelled |
| Crash mid-write | Atomic temp-file + rename prevents half files |
| Long transcript | Chunked extraction with resume manifest |
| Stale chunks | Archived when signature changes |
| Legacy data | Mapped at read time; no deletion |

---

## 14. Architecture decisions and tradeoffs

### 14.1 Decision: run as aggregate root

Chosen: one run folder owns input bundle, evidence, and output.

Rejected:

- Hide wrongly-owned documents with a flag — two sources of truth.
- Use topic groups as run identity — browsing labels are not identity.
- Register outputs as standalone documents — duplicates output and splits it from its run.

Consequence: duplicate detection and reruns are simpler, but legacy documents need read-time mapping.

Owner: project maintainer.

### 14.2 Decision: local JSON registries, no database

Chosen: simple atomic JSON files.

Alternative: SQLite.

Tradeoff: JSON is easy to inspect and stdlib-only, but has weak querying and no transactional schema across multiple files.

Reviewer should challenge: at what data size does this become unsafe?

### 14.3 Decision: SSE plus polling

Chosen: SSE primary, 1.2 s poll fallback.

Alternative: polling only.

Tradeoff: SSE is efficient and immediate; polling is robust but adds traffic. Keeping both adds complexity.

### 14.4 Decision: vendored React, no build step

Chosen: committed React/htm builds.

Alternative: npm/Vite build.

Tradeoff: zero setup for the user, but vendored minified files are harder to audit and upgrade.

### 14.5 Decision: one mutable global state object

Chosen: `S` plus `notify()`.

Alternative: reducer/store library.

Tradeoff: tiny and fast to build, but hidden coupling grows with features.

---

## 15. Fitness checks and verification evidence

### 15.1 Automated checks

- Python unittest suite: `python3 -m unittest discover -s tests -q`
- Latest run: **210 tests, OK**
- Test areas include:
  - workflow regressions
  - output types and completion checks
  - bundle storage/duplicate detection
  - chunk extraction
  - AI client and rate limits
  - static asset safety
  - UI feature source contracts
  - trash purge safety
  - deliverable types

### 15.2 Browser evidence

Verified in a headed browser:

- every library category has a permanent Add run button
- Documents Add run opens Files only; other categories open Video link
- Workflow B uploads appear as one bundle, not separate document rows
- reader Files tab shows Input bundle and Collective output sections
- no console errors during core flows
- no horizontal overflow at 1440, 390, and 320 pixels
- duplicate API detects a legacy bundle by hash

### 15.3 Design detector

Impeccable detector reports no font-size or color advisories in shipping styles. One warning remains: the plum `theme-color` meta tag is interpreted as a glow false positive.

---

## 16. Known gaps and reviewer questions

These are open areas, not hidden failures.

| Area | Current state | Reviewer question |
|---|---|---|
| Auth | None, localhost only | Is this acceptable forever, or is a local token needed? |
| Job registry | In-memory `JOBS` dict | Should active jobs survive server restart? |
| Registries | Several JSON files | Is a single SQLite store safer as data grows? |
| AI synthesis | Requires configured key for final deliverables | Should rule-based fallback be exposed as an explicit user choice? |
| Evidence brief | Capped, not full transcript | Is the 12k-char brief still faithful enough for long sources? |
| Output packaging | One Markdown file per run | Would a bundle folder with manifest be better for multi-file deliverables? |
| Vendored frontend | No build step | How will upgrades and auditability be handled? |
| Unicode icons | Some glyphs used for controls | When to move to a real SVG icon set? |
| Group manager | Browsing labels only | Should groups become first-class collections with rules? |
| Tests | Source-contract tests plus Python tests | Need end-to-end browser automation in CI? |
| API versioning | None | Needed if external clients ever appear? |
| Observability | stdout logs + AI call log | Need structured logs/metrics? |
| Concurrency | Multiple jobs possible; fcntl locks on shared files | Is the locking model enough under heavier use? |

---

## 17. Recommended review focus

A reviewer seeking improvement should start with:

1. **Data ownership:** verify that no run-owned upload can appear as a standalone document.
2. **Identity:** verify that topic groups never decide which run produced an output.
3. **Failure:** stop a long run and confirm state, retry, and rerun behavior.
4. **Evidence:** inspect a chunked run and confirm source-line citations trace to labelled evidence.
5. **Security:** try path traversal through `/api/file`, `/static`, and trash paths.
6. **Rate limits:** inspect shared rate state and simulate a 429 cooldown.
7. **Legacy:** confirm old Workflow B runs still show one bundle and one collective output.
8. **Output quality:** compare guide/directive/note/prompt contracts against generated files.

---

## 18. How to run for review

```bash
cd /home/devbilal/Projects/video2solution-ui
python3 -m unittest discover -s tests -q
python3 server.py
# open http://127.0.0.1:8765
```

Required external tools:

- `yt-dlp`
- `ffmpeg`
- `markitdown`

Optional:

- `voxtype` for offline English transcription
- `GROQ_API_KEY` for AI synthesis and audio
- `OPENROUTER_API_KEY` as text fallback

Secrets belong in the app's own `.env` only. Never commit it.

---

## 19. Decision ownership

| Decision | Owner | Status |
|---|---|---|
| Workflow B run-bundle aggregate root | Project maintainer | Decided and implemented |
| Bundle-based duplicate detection | Project maintainer | Decided and implemented |
| Topic groups as browsing labels | Project maintainer | Decided and implemented |
| Local JSON registries | Project maintainer | Decided; open for review |
| Vendored React/no build step | Project maintainer | Decided; open for review |
| Auth/TLS/multi-user support | Open | Not implemented by design |
| SQLite migration | Open | Specialist follow-up if data grows |
| Browser E2E CI | Open | Reviewer/maintainer decision |

---

## 20. Final position

The app is coherent as a local, single-user, file-and-video-to-Markdown workstation. Its strongest architectural choice is the run bundle: one run owns its inputs and its collective output. Its weakest areas are the absence of a database, in-memory job registry, no auth by design, and growing frontend coupling through one global state object.

An external reviewer should treat those as the main improvement targets, while checking that any proposed change preserves the run-as-aggregate-root boundary.
