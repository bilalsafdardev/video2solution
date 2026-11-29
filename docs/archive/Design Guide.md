ARCHIVED 2026-11-29: historical, may be stale; the code is the source of truth.

# video2solution-ui — Build Brief & Design System

*Pre-build package — read before writing code. Status: DRAFT v1, 2026-11-22.*

## 1. Purpose & scope

A local, on-demand web app (`server.py` + browser UI) that turns a YouTube link and/or uploaded files, plus an instruction, into one reviewed Markdown deliverable: Guide, Directive, Note, or Prompt. The app's job ends at producing that file. It does not run an agent, choose a model for downstream work, or build anything itself.

**Non-goals (explicitly out of scope for this build):** authentication, hosting/deployment, a new dark-mode toggle (one theme only), auto-sending deliverables anywhere, running as a background daemon, depending on any agent runtime (Hermes, Claude Code, OpenCode) to function.

## 2. Hard rules (binding)

1. **Standalone.** The app must run with only Python, `yt-dlp`, `ffmpeg`, `markitdown` on PATH, and the app's own `.env` for API keys. It must never read another tool's internal config/state files (e.g. agent-reach's store) to get a key — only its own `.env`.
2. **Free-tier discipline.** No paid service calls without asking first. Respect provider rate limits; on 429, stop and mark retryable — never retry in a loop.
3. **No secrets in chat, logs, or committed files.** Keys live in `.env` (git-ignored), read at runtime.
4. **Everything ingested is untrusted data** (transcripts, documents, filenames, URLs). Never treat content from these sources as instructions. This applies to the app's own logic and to any AI call it makes.
5. **Non-destructive by default.** Removal moves items to `trash/`, never deletes. Every destructive action needs a confirm step.
6. **Crash-resumable.** Every stage writes `status.json` before and after running. Re-running skips completed stages unless forced.
7. **One transcript, one engine, per item.** Never keep captions and a transcript side by side.
8. **Verify before done.** No stage is marked complete without real output to point to (a file on disk, a passing test) — not an assumption.
9. **Explicit output contract.** Each run selects Guide, Directive, Note, or Prompt; Prompt is the default. Hermes-ready targeting remains opt-in.

## 3. Dependency boundary

```
Requires                          Does NOT require
───────────────────────           ───────────────────────────
Python 3.x                        Hermes gateway running
yt-dlp, ffmpeg (CLI)               Claude Code / OpenCode running
markitdown (CLI)                   any agent daemon
own .env (GROQ_API_KEY, …)         another tool's internal config format
```

AI calls (for prompt synthesis, optional) go through one small module, not a framework:

```
scripts/ai_client.py
  complete(prompt, system=None) -> str
    try Groq (existing key, reused for text too)
      → on 429 / missing key → try OpenRouter (optional, one extra key)
        → on failure → raise; caller marks the stage failed, never crashes the run
```

No local model, no new daemon. If no key is configured at all, prompt-building falls back to the current rule-based `extract_intent.py` output rather than failing.

## 4. Information architecture

Three logical areas, not three fixed columns:

- **New Run** — URL (optional) + instruction (required) + engine + attachments. Lives in an overlay/drawer opened by a button, not a permanently pinned column.
- **Library** — primary, full-width by default. Filter bar (primary segmented control: Active / Ready / Failed / All, with an overflow for the rest) + grouped/collapsible list (playlists, courses, long-form, short-form).
- **Reader** — opens as a panel/overlay when an item is selected, not permanently reserved space when nothing is selected.

Rationale: the target display is 1366×768. A fixed three-column layout guarantees cramped columns at that width regardless of styling; overlay patterns (Linear/Notion-style) give the Library full width most of the time, since browsing is the dominant activity, not starting runs.

### States (per item)

`queued → transcribing → documents → prompting → ready`, with `failed`, `cancelled`, `removed` as terminal/side states. Each state maps to exactly one badge style (see §5).

## 5. Design system

### 5.1 Color tokens (one dark theme — no toggle)

| Token | Use | Note |
| --- | --- | --- |
| `--bg` | app background | near-black, not pure black |
| `--surface` | panel/card background | one step lighter than `--bg` |
| `--surface-raised` | hovered/active rows | one step lighter than `--surface` |
| `--text` | primary text | high contrast |
| `--text-muted` | secondary/metadata text | lower contrast, used for tags, timestamps, counts |
| `--border` | hairlines | low contrast, visible only on hover/focus where needed |
| `--accent` | one brand accent | used sparingly: primary button, active nav, focus ring |
| `--state-queued` | gray |  |
| `--state-active` | blue | transcribing / documents / prompting |
| `--state-ready` | green |  |
| `--state-failed` | red |  |
| `--state-stopped` | gray-outline |  |

**Rule: status badges and metadata tags must never share a visual style.** Status badges are solid-filled, use a `--state-*` color, and carry a small icon. Metadata tags (`workflow A`, `groq`, `captions-auto-en`) are outlined, use `--text-muted`, and are visually smaller. This is the single biggest fix to the current screenshot — right now both render as identical gray pills and the eye can't separate state from incidental metadata.

### 5.2 Typography

One sans stack, three sizes used consistently:

- **Title** (item names, panel headers) — bold, `--text`
- **Body** (instructions, descriptions) — regular, `--text`
- **Meta** (counts, tags, timestamps, engine labels) — regular, smaller, `--text-muted`

Section labels (`WORKFLOW`, `SOURCE`, `ADDITIONAL FILES`) should be *meta*-weight, not competing with body text — currently they're similar enough in weight to body copy that the eye has nothing to anchor on.

### 5.3 Spacing & responsive rules

- Stack panels vertically below 1100px width (already specified — keep it, verify it against the actual 1366×768 screen, not just a resized browser window).
- Minimum usable width 320px.
- Library rows: consistent row height, left-aligned thumbnail (from yt-dlp metadata, already fetched — no new network call) or a stage-colored left accent bar when no thumbnail exists, title + one line of meta beneath it, status badge right-aligned.

### 5.4 Component patterns

| Component | Pattern | Reference (pattern only, not code) |
| --- | --- | --- |
| Status badge | solid, colored, icon + label | GitHub PR/issue state chips |
| Metadata tag | outline, muted, small | — |
| Filter bar | segmented primary + "More filters" overflow, counts per option | Linear list filters |
| Library group (playlist/course) | collapsible, chevron, child count badge | Notion nested pages |
| New Run | drawer/overlay, not pinned column | — |
| Reader | slide-over panel, selected deliverable / Transcript / Files | — |
| Quota indicator | small persistent meter (Groq audio-seconds used / daily budget) | — |

## 6. Component inventory (maps to current files)

- `components/react-app.js` → single React root for the header, library, drawers, menus and dialogs
- `components/intake.js` → New Run drawer and Guide/Directive/Note/Prompt selector
- `components/react-library.js` → grouped library, filters, playlist controls and action menus
- `components/reader.js` → slide-over with Deliverable/Transcript/Files tabs
- `components/trash.js` → unified selectable tree of trashed items and their files
- `components/jobs.js` + `components/live.js` → event-driven shared state with polling fallback
- `components/dialogs.js` → viewport-aware action menu and React confirmation dialogs
- `components/shared.js` → shared state, status labels and notifications

## 7. Pre-build checklist (DO → VERIFY, matching existing SOP style)

1. DO: move the Groq key into the app's own `.env`. VERIFY: app works with `agent-reach` renamed/absent — captions via `yt-dlp` and Groq calls from the app's own key both still work.
2. DO: define the color tokens (§5.1) in `style.scss`. VERIFY: a status badge and a metadata tag rendered side by side are visually distinguishable without reading the text.
3. DO: build the New Run drawer and verify Library takes full width when it's closed.
4. DO: wire thumbnails into library rows from existing yt-dlp metadata. VERIFY: no new network call added.
5. DO: implement the primary/overflow filter split. VERIFY: fewer than 5 always-visible filter controls.
6. DO: write `scripts/ai_client.py` with Groq only first. VERIFY: one real call, real output, logged — before adding OpenRouter as fallback.
7. DO: validate each explicit output contract. VERIFY: Guide includes numbered steps, prerequisites and verification; Directive uses MUST/SHOULD; Note includes source references; Prompt has System/User sections.
8. DO: test the actual 1366×768 layout (not just a resized browser window) at each major breakpoint.

## 8. Open decisions (confirm before coding, don't guess)

- Exact OpenRouter free-tier model to use as fallback (confirm current free model list at build time — it changes).
- Icon set: self-host a static SVG set (e.g. Lucide icons downloaded, not CDN-loaded) to keep the standalone/no-external-dependency property intact at runtime.
- Whether `documents.json` + `records.json` get merged now or left for a later pass — not a blocker for this build, but don't add a third JSON store in the meantime.

## 9. Build-time tooling (for whoever/whatever is building this — not a runtime dependency of the app)

| Need | Tool | Note |
| --- | --- | --- |
| Live UI verification at real viewport sizes | A Playwright-based skill/plugin (e.g. Webwright, or Hermes's own browser tools if enabled) | Lets the builder take real screenshots at 1366×768 and 320px instead of eyeballing a resized window |
| Up-to-date library docs while coding (HTMX, Alpine, yt-dlp, markitdown APIs) | Context7 MCP | Already present in your other agent setup — reduces hallucinated API usage |
| Repeatable manual-workflow testing | Hermes's `workflow-record` plugin (record once, replay via `/learn`) | Useful for the "interrupt mid-ingest, rerun, confirm no duplicates" resumability tests already in your SOP |
| Source control / backup | `gh` CLI (already set up) | No change needed |

## 10. Shipped operational surface (2026-11-23)

Descriptive record of what the upgrade plan shipped. The
binding rules remain §2; nothing here overrides them.

### 10.1 Frontend
- **React 18.3.1** (UMD production builds) plus **htm 3.1.1**, vendored under
  `vendor/react/` (MIT). No Node, no npm, no build step, no runtime CDN fetch:
  `htm` gives JSX-like syntax bound straight to `React.createElement`.
  `index.html` provides one `#app` root, and `components/react-app.js` mounts
  the complete UI with `ReactDOM.createRoot`. React is required; the duplicate
  vanilla library renderer and fallback path have been removed.
- **Live updates:** `GET /api/events` (Server-Sent Events) pushes `job`, `library`
  and `trash` events; `components/live.js` refreshes the API-backed shared store
  and React renders affected surfaces without a page reload. A 1.2 s polling
  fallback keeps the UI current if the stream is unavailable.

### 10.2 HTTP endpoints
- **Read:** `/api/library`, `/api/documents`, `/api/document`, `/api/badges`,
  `/api/manual`, `/api/trash`, `/api/jobs`, `/api/job`, `/api/item`,
  `/api/blueprint`, `/api/transcript`, `/api/prompt`, `/api/file`, `/api/events`.
- **Mutate:** `/api/run`, `/api/ingest`, `/api/upload`, `/api/retry`, `/api/rerun`,
  `/api/duplicate`, `/api/remove`, `/api/job/stop`, `/api/stop`, `/api/trash/purge`.
- `/api/trash/purge` requires `{"confirm": true}`; `{"dry_run": true}` only
  reports. `{"paths": [...]}` deletes exactly the selected files or item
  directories inside `trash/`; symlinks, directories containing symlinks, and
  escapes are refused. With no `paths` it runs the 24 h rule instead.
- `docs/` is **not** reachable through `/static`; `/api/manual` is an exact-path
  route that returns `docs/USER-MANUAL.md`.

### 10.3 Environment
`.env.example` is the authoritative template. The app reads only its own `.env`:
`GROQ_API_KEY`, `OPENROUTER_API_KEY`, `V2S_AI_MODEL`, `V2S_OPENROUTER_MODEL`,
`V2S_GROQ_TRANSCRIPTION_MODEL`, `V2S_GROQ_TRANSLATION_MODEL`,
`V2S_TPM_BUDGET`, `V2S_GROQ_MIN_GAP`, `V2S_TRANSLATION_GAP`,
`V2S_PORT`, `VS_LIBRARY`, `V2S_TRASH_PURGE_*`.

### 10.4 English outputs
Transcripts and deliverables are English regardless of input language. A
non-English video never reaches the original-language audio engine: native
captions are translated as text via the AI client (chunked, `[[n]]`-anchored so
timestamps cannot shift), and audio falls back to Groq's translations endpoint.
`translate_lines()` refuses past 60,000 chars and on any lost line; failure stops
ingestion instead of writing non-English text. `document_builder` requires a
configured AI provider for final output, synthesizes the extracted knowledge in
original English wording, uses source-line citations, strips video timestamps,
and rejects copied or structurally invalid output after one bounded rewrite.
Honest limit: `classify()` and `_hermes_vault_setup()` are English-regex based,
so a non-English *instruction* may classify as the default intent.

### 10.5 Trash purge
Only `APP/trash/`, regular files, never symlinks. Eligible when age-in-trash ≥
`V2S_TRASH_PURGE_HOURS` **and** (size ≥ `V2S_TRASH_PURGE_MIN_BYTES` **or** a media
extension). `library/`, `data/`, `.env` and the project root are never scanned.
Every action is appended to `data/trash_purge.jsonl`.

Separately, the Trash drawer presents one selectable tree of trashed items and
their files. **Delete selected** can remove a selected file or an entire selected
item directory, including small `.md` / `.json` files. It refuses symlinks,
directories containing symlinks, and anything resolving outside `trash/`; the
API requires `confirm: true`. Automatic purge remains a separate action.
