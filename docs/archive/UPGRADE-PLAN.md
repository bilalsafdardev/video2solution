ARCHIVED 2026-11-29: historical, may be stale; the code is the source of truth.

# Upgrade Plan — manual, trash purge, live UI, frontend stack

Status: **COMPLETE** — all five workstreams shipped on branch `upgrade/manual-trash-live-ui`.
Branch: `upgrade/manual-trash-live-ui`
Baseline commit: `67c1b33` (on `main`) — the known-good recovery point.

This document is the plan the implementation follows. It was written **before** any
code change, as requested.

---

## 1. Purpose

Three requested upgrades for the `video2solution` mini-app, plus version control:

1. A **user manual** reachable from inside the app, not only on disk.
2. A clear **trash policy**, including a 24-hour auto-purge for **big files only**.
3. A **live-updating frontend**, and a move to a real component framework.

---

## 2. Goals / non-goals

**Goals**
- In-app manual: source of truth `docs/USER-MANUAL.md`, served by a whitelisted route,
  rendered in a drawer with the existing markdown formatter.
- Trash purge: touches only `APP/trash/`, only big/media files, only old enough;
  dry-run, audit log, manual trigger, background sweep.
- Live UI: job progress, completion, failure and cancellation appear without a full
  page refresh.
- One component framework, migrated incrementally, with the vanilla UI as a fallback.
- Documentation that matches shipped behavior.

**Non-goals**
- No new paid services, no cloud, no auth, no account system.
- No per-chunk model calls; the extraction pipeline is unchanged.
- No purge of `library/`, `data/`, or small/non-media trash files.
- No change to the `.md`-only output rule.

---

## 3. Decisions and assumptions

### D1 — Frontend stack: **React 18, vendored, no build step**
"React+Vue" names two frameworks; a single app must pick one. WS4 first shipped
**Vue 3**; D1 was revised on 2026-11-23 and the stack is now **React 18.3.1** with
`htm`, vendored under `vendor/react/`, mounted incrementally, with the existing
vanilla UI kept as a fallback if the vendor files are missing.

Rationale: §2 of `docs/Design Guide.md` says the app must run with only Python,
`yt-dlp`, `ffmpeg`, `markitdown` and its own `.env`. A vendored asset keeps runtime
Python-only — **no Node, no `npm install`, no build step**. That is the lowest-risk,
most recoverable option for a local single-user app.

Alternative (not chosen): Vite + Vue SFCs with a committed `dist/`. That adds Node as a
build-only dependency and a rebuild step after every UI change. Say the word and it can
be swapped in; the component boundaries below are the same either way.

### D2 — Live updates are a server-push problem, not a framework problem
`app.js` already polls `/api/jobs` every 1.2 s, but it never refreshes `/api/library`,
so row status and counts go stale until a manual reload or an explicit action. A
framework swap alone would not fix that. Decision: **SSE first** (`GET /api/events`),
polling fallback, then migrate rendering. The live layer is therefore independently
verifiable and rollback-safe.

### D3 — Trash purge is destructive, so it is narrow, dry-runnable and logged
§2 says destructive actions need a confirm step. Decision: the 24 h sweep is
**enabled by default but scoped to `trash/` only**, targets only big/media files,
never follows symlinks, and writes a JSONL audit log. The UI exposes a **dry-run
preview** and a **Purge now** button that requires confirmation. `library/` is never
scanned.

### D4 — Manual location and trust
Source of truth: `docs/USER-MANUAL.md`. Served by an exact-path whitelisted route
(`GET /api/manual`), never by opening `docs/` to `/static`. The manual is trusted doc
text, but the renderer still escapes it (no raw `innerHTML` of untrusted strings).

### D5 — Version control
`git init -b main`, `.gitignore` extended, baseline commit, then one commit per
workstream on `upgrade/manual-trash-live-ui`. `main` stays the recovery point.

---

## 4. §2 constraint handling

| §2 rule | How this plan respects it |
|---|---|
| Standalone, Python + CLI tools only | Vue is a committed vendor asset; no Node at runtime |
| Free-tier discipline | No new API calls; purge/manual/SSE are local |
| No secrets in chat/logs/commits | `.env` ignored; audit log stores paths/sizes only |
| Untrusted ingested data | Manual text is escaped; no `v-html` on untrusted content |
| Non-destructive by default | Remove still moves to `trash/`; purge is narrow + confirmable |
| Crash-resumable | SSE/polling degrade gracefully; purge is idempotent |

---

## 5. Workstreams

### WS0 — Version control  ✅ DONE
- `git init -b main`; `.gitignore` extended (`.env`, `data/`, `library/`, `trash/`,
  `node_modules/`, `dist/`, `__pycache__/`, `*.pyc`, `.DS_Store`, `*.log`, `*.tmp`).
- Redacted a live Groq API token found in `docs/NORTH-STAR.md` before the first commit.
- Normalized a nested git repo at `skills/prompt-master` (removed its `.git`, tracked
  the MIT-licensed files normally).
- Baseline commit `67c1b33`; branch `upgrade/manual-trash-live-ui`.

### WS1 — User manual  ✅ DONE (`62d6b6c`)
**Files**
- `docs/USER-MANUAL.md` (new) — source of truth.
- `server.py` — `GET /api/manual` returns that exact file's text (404 if missing).
- `index.html` — a **Manual** button in the header.
- `app.js` — open/close a manual drawer.
- `components/manual.js` (new) — drawer + render via the existing formatter.
- `style.css` / `style.scss` — drawer styles (kept in sync).

**Content outline**: what the app does; requirements; quick start (URL/instruction,
workflow A/B, engine, target, Deep extraction); stage and status meanings; Library
filters; Retry vs Rerun; Files; trash policy + 24 h purge; limits (Groq TPM, chunked
extraction, atomic writes, no partial artifacts); privacy & untrusted-source rule;
config env vars; troubleshooting (413, 429, cancelled runs); "outputs are `.md` only".

**Acceptance**: `GET /api/manual` returns the file; the header button opens the drawer;
no console errors; the route cannot serve arbitrary paths.

### WS2 — Trash handling + 24 h big-file purge  ✅ DONE (`c990036`)
**Files**
- `scripts/trash.py` (new) — criteria, dry-run, audit log.
- `scripts/purge_trash.py` (new) — CLI with `--dry-run`.
- `server.py` — `GET /api/trash` (listing, total size, big-file candidates, next sweep),
  `POST /api/trash/purge` (`{"confirm": true, "dry_run": false}`), background sweep
  thread started at boot (start + every `V2S_TRASH_PURGE_INTERVAL_MIN`).
- `components/trash.js` (new) + header entry — list, dry-run preview, Purge now.
- `tests/test_trash_purge.py` (new).

**Criteria (all must hold)**: path resolves under `APP/trash/`; regular file; not a
symlink; `mtime` older than `V2S_TRASH_PURGE_HOURS`; and (size ≥
`V2S_TRASH_PURGE_MIN_BYTES` **or** extension in the media set).

**Acceptance**: a 60 MB media file older than 24 h is purged on a real run and reported
by a dry run; a small `.md` in trash survives; `library/`, `data/`, `.env` untouched; a
symlink pointing into `library/` is skipped; audit log line written.

### WS3 — Live UI (the actual refresh fix)  ✅ DONE (`1530ee4`)
**Files**
- `server.py` — `GET /api/events` (`text/event-stream`), subscriber queues, publish
  helper called from `start_job`, job watch, stop, and library mutations.
- `components/live.js` (new) — `EventSource`, store updates, re-render changed rows,
  pause when the tab is hidden, polling fallback on error.
- `app.js` — wire SSE + keep the existing polling as fallback.
- `tests/test_events.py` (new).

**Acceptance**: starting a run updates the row status and job log with no page reload;
completion, failure and cancellation all surface live; killing the stream falls back to
polling; the open reader/drawer and scroll position are preserved.

### WS4 — Frontend framework migration (Vue 3, vendored)  ✅ DONE (`ab6b505`) — superseded by WS7 (React)
**Files (as shipped in WS4)**
- `vendor/vue/vue.global.prod.js` (new, committed) — Vue 3.4.38 global build, MIT.
- `static_asset_path` extended to allow exactly `vendor/vue/*.js`.
- `components/vue-library.js` (new) — the Library surface. `intake`, `reader`,
  `manual` and `trash` stay vanilla and can migrate later.
- `components/shared.js` — the store `S` becomes reactive when Vue is present.
- `app.js` — mounts Vue when the vendor build loaded; otherwise the vanilla UI.
- `tests/test_static_assets.py` (new) — vendor asset servable; traversal still 404.

**Acceptance**: the Vue library renders identically to the vanilla list; responsive
checks still pass at 320–1366 px; no console errors; the app still works if
`vendor/` is absent.

### WS5 — Documentation update  ✅ DONE
**Files**: `README.md`, `docs/Design Guide.md` (new sections: manual, trash policy,
live-update architecture, frontend stack), `docs/USER-MANUAL.md` (final),
`docs/UPGRADE-PLAN.md` (mark complete), `.env.example` (new env vars).

**Acceptance**: every doc matches shipped behavior; no API-key prefixes anywhere in the tree; suite green.

### WS6 — English outputs, manual trash purge, UI cleanup  ✅ DONE
**Files**: `scripts/ingest.py` (`english_enabled`, `_ai_translate`,
`translate_lines`, `auto_ladder`, `write_transcript(translated_from=...)`,
`--no-english`), `scripts/document_builder.py` (`_system` English mandate),
`scripts/trash.py` (`all_files`, `purge_paths`), `server.py` (`/api/trash`
`files`, `/api/trash/purge` `paths`), `components/{intake,trash,dialogs,library,
vue-library}.js`, `index.html`, `style.{scss,css}`,
`tests/{test_english_output,test_trash_purge}.py`, `.env.example`,
`docs/USER-MANUAL.md`, `README.md`, `CHANGELOG.md`, `docs/Design Guide.md`,
`docs/NORTH-STAR.md`.

**Decisions**: the app may carry its own packages and only needs to be standalone
from Hermes / another AI backend; a small `.mp4` in trash is purge-eligible by
extension; merge to `main` once verified.

**Acceptance**: suite green (**129 tests**); no token prefixes; every UI edit
observed in a real browser; `docs/`, `library/`, `data/`, `trash/` never served.

### WS7 — React 18 replaces Vue  ✅ DONE
**Files**
- `vendor/react/react.production.min.js`, `react-dom.production.min.js`,
  `htm.js` (new, committed) — React 18.3.1 UMD + htm 3.1.1, all MIT.
- `components/react-library.js` (new) — the Library surface in React + htm.
- `components/vue-library.js`, `vendor/vue/` (deleted) — superseded.
- `index.html` — three script tags instead of the single Vue tag.
- `server.py` — the vendor whitelist now allows `vendor/react/*.js`.
- `components/shared.js` — store stays a plain object; comment updated.
- `app.js` — mounts React when `window.React && window.ReactDOM`, else vanilla.
- `tests/test_static_assets.py` — asserts the three React assets are served and
  referenced by `index.html`.

**Acceptance**: suite green (**129 tests**); React renders the same 4 rows / 5
groups as vanilla; filters, search, disclosure and outside-click behave;
`overflowX` 0 at 1366/1100/600/420/320; blocking `*vendor/react*` falls back to
the vanilla UI with no console errors; `docs/` still never served.

### WS8 — English synthesis and output quality
English is mandatory for transcripts and final deliverables. Translation failures
stop ingestion; final outputs require a configured AI provider and must pass
format, source-line citation, timestamp-removal, and verbatim-copy checks.
Deliverable retries are bounded to one rewrite.

---

## 6. Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `V2S_PORT` | `8765` | server port |
| `VS_LIBRARY` | `./library` | library root |
| `V2S_TPM_BUDGET` | `6000` | local estimated text-token budget; provider limits vary by account/model |
| `V2S_GROQ_TRANSCRIPTION_MODEL` | `whisper-large-v3-turbo` | Groq audio transcription model |
| `V2S_GROQ_TRANSLATION_MODEL` | `whisper-large-v3` | Groq audio translation model |
| `V2S_GROQ_MIN_GAP` | `3.5` | local seconds between Groq audio requests |
| `V2S_TRANSLATION_GAP` | `1.0` | local seconds between text translation requests |
| `V2S_TRASH_PURGE_ENABLED` | `true` | enable the background sweep |
| `V2S_TRASH_PURGE_HOURS` | `24` | age threshold |
| `V2S_TRASH_PURGE_MIN_BYTES` | `52428800` | 50 MiB size threshold |
| `V2S_TRASH_PURGE_INTERVAL_MIN` | `15` | sweep interval |
| `V2S_TRASH_PURGE_DRY_RUN` | `false` | log-only mode |

---

## 7. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Secret committed | `.env` ignored; token-prefix scan checked before every commit |
| Purge escapes `trash/` | resolve + `is_relative_to(trash)`; never follow symlinks |
| Purge deletes user assets | big/media + age criteria; `library/` never scanned |
| `/api/manual` path traversal | exact-path whitelist only |
| Framework migration regresses UI | incremental, vanilla fallback, responsive re-check |
| SSE stalls | polling fallback; pause when tab hidden |
| Suite regression | keep `suite_exit=0`; add tests per workstream |

---

## 8. Verification checklist

- [x] `git log --oneline` shows baseline → plan → manual → trash → live → Vue → docs → React.
- [x] `git status` clean; no token prefixes in the tree; `.env` ignored.
- [x] Suite green (**129 tests**) plus new tests for manual, purge, SSE, assets,
      English output and manual trash selection.
- [x] Manual opens in-app; `GET /api/manual` works; no traversal.
- [x] Purge: dry-run changes nothing; real sweep removes only the eligible big file;
      `library/`, `data/`, `.env` untouched; symlink attack blocked; log written.
- [x] Live: a run updates the row with no reload; failure/cancel surface; fallback works.
- [x] React UI renders; responsive checks pass; vanilla fallback works without `vendor/`.
- [x] Docs updated and consistent.

---

## 9. Rollback

Each workstream is one commit on `upgrade/manual-trash-live-ui`. To undo a step:
`git revert <commit>`; to return to the pre-upgrade state: `git checkout main`.
