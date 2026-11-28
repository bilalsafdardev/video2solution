# CHANGELOG — video2solution

This is the durable change record for the single project at
`~/Projects/video2solution-ui/`. Add one line per change, with evidence where possible.
Earlier entries (2026-11-21) were recovered from the session build record; the
2026-11-22 entries were made directly in this workspace.

## 2026-11-28 — One document library

- Removed the separate top "Document Library" panel that duplicated documents shown
  again under the grouped Documents section.
- Uploaded documents now live only inside the Documents group: type filters, topic
  subgroups with Files/actions, and loose documents. The group count now includes both
  workflow-B items and uploaded documents.
- Verified in the live preview at port 8765: the duplicate heading is gone and Documents
  shows one list with count 5. 193 tests OK; Hallmark gate clean.

## 2026-11-28 — Independent audit execution

- Four fresh-context reviewers audited the live app in a browser at port 8765 (design,
  architecture, UX, a11y/performance); their findings were merged into
  `docs/superpowers/specs/2026-11-28-independent-audit-plan.md`.
- Overlays now read as overlays: translucent plum scrim, lifted panel shadow, stronger
  panel edge; failed badges use a dashed outline; selected tags stay legible.
- Header is a fixed 64px single-line bar with a mobile overflow menu; buttons have 40px
  targets; empty groups have a compact "None yet / Add a run" row; labels are plain
  ("Badge legend", "New topic group").
- Workflow B hides A-only controls, validates with a workflow-aware message, and focuses
  the missing field; drawer focus returns to the trigger and background scroll is locked.
- Fixed group rename for ungrouped topics and old names (aliases), download names after
  rename, Workflow B source-leaf fallback, SIGTERM cancelled state, structured AI error
  codes, shared/local limiter commit order, and daily waits until local midnight.
- Verified: 193 tests OK, Hallmark gate 0 FAIL / 0 REFLEX / 0 WARN, browser DOM checks at
  1440x900 and 390x844 confirmed no horizontal overflow, 64px header, 40px targets,
  drawer scrim/shadow/focus lock, and Workflow B state. No commit made.

## 2026-11-28 — Plum and rose palette

- Replaced the light acetate palette with a darker system using only the five supplied hex
  values: `#450920`, `#a53860`, `#da627d`, `#ffa5ab`, `#f9dbbd`.
- Mapped plum to shell and surfaces, rose to raised panels and the source leaf, pink to
  borders and active states, blush to primary actions and links, and cream to all text.
- Updated `DESIGN.md`, `.impeccable/design.json`, the surface brief, `index.html`
  theme-colour, and the token tests. Status badges and hover states use contrast-checked
  pairings from the same five colours.
- Verified: 188 tests OK, Hallmark gate 0 FAIL / 0 REFLEX / 0 WARN, browser computed styles
  show only the five colours, `impeccable first-viewport` ok at 1440x900 and 390x844.

## 2026-11-28 — Independent audits and fixes

- Four fresh-context subagent audits ran on the app: functional acceptance, visual/Hallmark,
  code reuse/quality, and architecture/verification. Three completed in the first pass; the
  timed-out code audit was rerun narrow and completed.
- Fixed from their evidence: item Files tab now shows **Download all (.zip)**; group rename
  cascades to documents and items; New run is visually primary; empty groups no longer push
  real rows below the fold; Source leaf skips YAML frontmatter and opens on transcript lines;
  metadata no longer uses status colour; subtle text meets contrast; sticky group heads no
  longer pretend to pin.
- A saved custom title now wins in the generated deliverable, not just the library row.
- Reviewer cleanups: removed dead `docGroup` state, used one atomic writer, one slugify,
  and one group-kind vocabulary instead of four copies.
- Verified: 188 tests OK, JS syntax OK, compileall OK, Hallmark 0 FAIL / 0 REFLEX,
  browser DOM checks green on the previously failing facts.

## 2026-11-28 — Acetate Manual redesign

- Replaced the field-guide visual system with the Acetate Manual direction chosen in a
  Hallmark/Impeccable direction round: divider-board shell, milk working paper, oxide
  index colour, hairline ruled rows, sentence-case labels and instant focus rings.
- Added the **Source leaf** in the reader: one button opens real timestamped transcript
  lines over the deliverable. No new backend or invented evidence.
- Hallmark static gate went from 36 FAIL / 25 REFLEX to 0 FAIL / 0 REFLEX. The one WARN
  is in `tests/visual-badge-tag.html`, a test fixture, not a shipped page.
- Rewrote `DESIGN.md` and `.impeccable/design.json` for the shipped system, updated the
  surface-brief direction contract and logged the redesign in `.hallmark/log.json`.
- Verified: 186 tests OK, `impeccable first-viewport` ok at 1440x900 and 390x844,
  browser checks confirmed the palette, pointer cursors and a working Source leaf.
  Hallmark's render tier could not run (no puppeteer-core), so its screenshots are not
  claimed; browser captures were used instead. The finish reviewer had to run inline
  because the CLI has no OpenRouter key.

## 2026-11-28 — Library UX: downloads, groups and custom titles

- Files tab now downloads each artifact (`Content-Disposition: attachment`), with a
  per-file Download button and a **Download all (.zip)** action for items and topics.
- Added topic groups (`data/groups.json`) shared by items and documents. Workflow B
  documents get a real title, a group field, and appear under Documents or their
  group's category instead of being misclassified as Videos.
- Document Library groups files by topic with one Files section per group; each
  document, playlist, item and group has a Rename action saved to its own store.
- Intake offers a group picker (existing or new, with target category).
- Pointer cursor on all pointable controls; the library scrollbar is contained in
  the list panel with symmetric 10px leading edges.
- Verified: 186 unit tests OK, compileall clean, live browser at 1440/375px showed
  no horizontal overflow, pointer cursors active, Files downloads and zip endpoint working.

## 2026-11-28 — Provider-limit hardening

- Verified live Groq docs: 25 MB free-tier audio upload, `whisper-large-v3-turbo`
  has no translation support, and limits are organization-wide (RPM/RPD/TPM/TPD/ASH/ASD,
  sometimes separate ITPM/OTPM). Lowered the audio chunk cap from 24 MiB to 23 MiB.
- Prompt fitting now compresses the evidence brief by relevance until the full
  request fits with headroom; the output reserve shrinks to the remaining budget,
  truncation retries obey that budget, and rejections name input and reserve separately.
- Evidence selection is relevance-ranked and reports omitted facts; long translations
  are chunked, persisted under `translations/`, and resumed instead of hitting a
  60,000-character cutoff.
- Added a file-locked cross-process limiter (`scripts/rate_limit.py`) for text and
  audio quotas with shared `Retry-After` cooldowns; Groq and OpenRouter budget
  checks are now provider-independent.
- Timeouts name the failing stage. Added 16 regression tests (175 total pass),
  updated the manual and `.env.example`, and smoke-tested the running server.
- Follow-up on the deliverable-only rerun failure: the single allowed quality
  rewrite now names the exact 9-word spans copied from source and states the
  "no more than 8 consecutive source words" rule; the detector returns those
  spans instead of only a boolean. Repair attempts stay at one bounded rewrite,
  budget-fitted. 176 tests pass.

## 2026-11-27 — English synthesis and output quality

- Made English mandatory: native-language transcript translation failures stop
  ingestion instead of writing non-English text; removed the opt-out setting.
- Deliverables cite source lines, strip video timestamps, and synthesize source
  knowledge in original wording. One bounded rewrite rejects copied phrasing or
  invalid format; AI failures no longer become successful extractive outputs.
- Fixed the React Stop button to render the active-job count as a number.

## 2026-11-21 — build day (recovered record)

- Created scaffold `~/Projects/test/video2solution/` with `scripts/`, `dashboard/`,
  `desktop/`, `skill/`, `legacy/`, `tests/`, `library-seed/`, `.gitignore`; git init.
- Wrote `README.md` describing Hermes-centered design; no opencode/n8n/new daemons.
- Built `scripts/ingest.py`: captions → Groq → voxtype ladder, quality gate, playlist
  enumeration, idempotency, timestamped Markdown transcript, attachment support.
- Fixed Cloudflare 1010 (custom UA) and normalized Groq language names via `LANG_MAP`.
- Verified live: English captions, Groq, Urdu case, playlist `PLddXDOtiaRnGVdCeEbgm92szUrRBhyY4q`
  (15 children), idempotent skip. Commit `9486fd9`.
- Wrote `scripts/migrate_seed.py`, `tests/test_engine.py`; 9/9 unit tests; migrated
  17 blueprints / 19 items. Commit `53662d8`.
- Built Hermes plugin backend (4 tools), bundled skill, REST dashboard, and desktop page.
  Commit `add4af5913003215f0abc0a3e3138703a230e5ef`.
- Validated plugin: register OK, no tool collisions; security flags only in migrated
  course data (code-only scan clean).
- Cutover: `library-seed/` → `~/Projects/video2solution/library/`; repo →
  `~/.hermes/plugins/video2solution`; GitHub HTTPS push to
  `bilalsafdardev/video2solution` branch `master`; plugin enabled.
- Fixed `module 'tools' has no attribute 'vs_ingest'` by renaming to
  `vs_tools.py` / `vs_schemas.py` with explicit-path importlib loading.
- Built first solution `~/Projects/bash-100-demo`; `bash tests/run-tests.sh` →
  `9 passed, 0 failed`; state set to `done`.
- Verified instructions + attachment marker `THE_QUICK_BROWN_FOX_MARK_42`.
- User correction: desktop "Video2Solution" was only a session entry, not a visible UI.
  Old plugin-page claim withdrawn.
- Created standalone UI `~/Projects/video2solution-ui/` (`server.py`, `index.html`),
  initially always-on; verified HTTP 200, 19 items, and a live `POST /api/ingest`.
- User requested upload section, duplicate cleanup, better design, start steps, on-demand.
- Copied `vslib.py`, `ingest.py`, `state.py`, `classify.py`, `docs/NORTH-STAR.md` out of
  the plugin into the app; killed always-on server (PID 226853, SIGTERM).
- Rewrote `server.py`, `index.html`; added `start.sh` (foreground, Ctrl+C, `xdg-open`).
- Took snapshot `~/.hermes/cache/scratch/video2solution-plugin-snapshot-20261121-212623.tar.gz`,
  removed the Hermes plugin, desktop half, and `known_plugin_toolsets.cli` entry.
- Fixed `start.sh` permission (`chmod +x`); verified upload endpoint, stop/retry/sections,
  resizable gutters, live browser status roles; added `V2S_PORT` override.
- Found MarkItDown already installed as uv tool v0.1.9; wired `markitdown` into
  `scripts/ingest.py` for raw copy + `.md` conversion + `inputs/attachments.json`.
- Installed Hermes community skill `ui-ux-pro-max` after reviewing its security scan
  (HIGH finding was a test copying `os.environ` to remove an API key; no network calls).
  Generated `design-system/video2solution/MASTER.md` and applied tokens/accessibility
  to `index.html`.

## 2026-11-22 — workflow upgrade (this turn)

- Received instruction file `pasted_content_2026-11-22_02-30-32-584_d67eca.txt`
  (Workflows A/B, parallel processing, badges, rerun, library controls, duplicates,
  document library, badge filtering, component frontend, scope and stop conditions).
- Moved `~/Projects/video2solution/library/` into
  `~/Projects/video2solution-ui/library/`; removed the empty old project dir with `rmdir`.
- Cloned `nidhinjs/prompt-master` into the project for review; read SKILL.md, README,
  LICENSE, and scanned for dangerous patterns (none found). Moved it to
  `skills/prompt-master/` as a stand-alone optional skill (MIT, v1.8.2).
- Updated `scripts/vslib.py`: default library is now `APP/library`, reserved dirs are
  skipped, stage/workflow fields added, `STAGES` and `STAGE_LABELS` added.
- Added `scripts/documents.py`: SHA-256 duplicate detection, type classification,
  local MarkItDown conversion, document registry at `data/documents.json`, recoverable
  removal marking.
- Added `scripts/prompt_master.py`: local, optional adapter producing `PROMPT.md` with
  target/task/context/inputs/constraints/output/verification; strips secret-looking lines;
  no API call.
- Added `scripts/pipeline.py`: Workflow A/B orchestrator, stage writes after every step,
  SIGTERM/KeyboardInterrupt handler records `cancelled`, playlist parallel (max 3) and
  sequential modes, step rerun (`all|transcribe|documents|prompt`), duplicate URL/document
  handling, records in `data/records.json`.
- Rewrote `server.py`: `/api/run`, `/api/documents`, `/api/badges`, `/api/duplicate`,
  `/api/remove` (moves to `trash/`), `/api/rerun`, `/api/prompt`, safe `/static/` serving,
  pipeline-backed job registry, job stop with process-group kill.
- Replaced monolithic `index.html` with a shell linking `/static/style.css` and
  `/static/app.js`; created component modules `shared.js`, `intake.js`, `library.js`,
  `reader.js`, `jobs.js`, `dialogs.js`.
- Created `style.scss` (source of truth, CSS-compatible SCSS) and copied it to `style.css`.
- Updated `docs/NORTH-STAR.md` with §11 current workflow contract and single-directory map.
- Created this `CHANGELOG.md` as the full record.
- Verified without running the dev server (explicit scope rule):
  - `python3 -m py_compile server.py scripts/*.py` → OK
  - `node --input-type=module --check` on `app.js` + `components/*.js` → OK
  - Workflow A live: `ok:true`, ready stage, `PROMPT.md` by prompt-master
  - Workflow B live: `ok:true`, duplicate document detected, `PROMPT.md` generated
  - `--step prompt` left `transcript.md` mtime unchanged
  - duplicate URL run returned `duplicate:true` with redo reason
- Test artifacts moved to `trash/`; `data/documents.json` and `data/records.json`
  reset to empty registries.

## File summary for 2026-11-22

| File | Change |
|---|---|
| `index.html` | Replaced with shell only; links external CSS + ES module |
| `style.scss` | New source style file (component classes, badges, menus, modal) |
| `style.css` | New served copy of `style.scss` |
| `app.js` | New orchestrator loading components and wiring all actions |
| `components/shared.js` | New shared state, API helpers, hashing, resizable gutters |
| `components/intake.js` | New Workflow A/B intake with uploads and duplicate check |
| `components/library.js` | New library with dropdowns, badge filters, document section, menus |
| `components/reader.js` | New prompt/transcript/files reader |
| `components/jobs.js` | New job polling, stop, and live badge refresh |
| `components/dialogs.js` | New remove confirmation and checklist menus |
| `server.py` | Rewritten for pipeline jobs, static components, documents, rerun, remove |
| `scripts/vslib.py` | Library path/local dirs, stage fields, labels |
| `scripts/documents.py` | New document classification/hash/convert/registry |
| `scripts/prompt_master.py` | New optional local prompt generator |
| `scripts/pipeline.py` | New Workflow A/B stage orchestrator |
| `skills/prompt-master/` | New stand-alone optional MIT skill (reviewed) |
| `docs/NORTH-STAR.md` | Updated status + §11 current contract |
| `CHANGELOG.md` | New full chronological record |
| `library/` | Moved from old split root into the single project dir |
| `data/documents.json`, `data/records.json` | New empty registries after test cleanup |
| `trash/` | New recoverable removal area; holds test artifacts for this turn |

## 2026-11-22 — loading fix

- Symptom: app shell appeared but all three panels stayed empty and the header
  remained `loading…`. User supplied a screenshot.
- Root cause: `app.js` was served at `/static/app.js`, but its imports used
  `./intake.js`, `./library.js`, etc., which resolved to `/static/intake.js` (404).
  The component files actually live at `/static/components/*.js`.
- Fix: changed all six imports in `app.js` to `./components/*.js`.
- Verified against the already-running server (no new dev server started):
  `count = 21 videos · 0 docs`, intake/library/reader populated, 21 rows,
  workflow select present, 9 badge filters, Document Library section visible.
- No server restart needed; static files are read per request. Browser hard reload
  clears any cached old `app.js` if needed.

## 2026-11-22 — UI/UX polish pass (ui-ux-pro-max)

- User approved the design suggestions from the screenshot review.
- Rewrote `style.scss` with semantic tokens, a 12/14/16/18/24 type scale, 4/8px
  spacing rhythm, brighter borders/muted text, and obvious active/hover/focus states.
  `style.css` copied from it; no external font fetch.
- Rebuilt intake as four grouped fieldsets (Workflow / Source / Files / Options),
  with visible labels, helper text, progressive disclosure for playlist mode,
  a pinned bottom action bar, and focus-to-invalid-field validation.
- Moved badge help into the Library header. Library now has compact 2-line rows,
  max 2 tags plus an operable `+n` overflow menu, quiet empty groups, helpful empty
  document state, wrapped filter chips with `aria-pressed`, and a live count.
- Reader tabs now use `role=tablist/tab/tabpanel` + underline active state.
  Transcript is set to 15px/1.75 with ~76ch measure, highlighted `[00:00]` timestamp
  spans, and collapsible YAML metadata.
- Gutters are keyboard-resizable (`ArrowLeft/Right`, Shift for larger steps) with
  `role=separator`, `aria-valuenow`, and visible focus. Added skip link.
- Menus and modal now trap focus, close on Escape, and return focus to the opener.
- Verified on the already-running app (no new server started): 4 form groups,
  playlist options hidden by default, badge help in Library, 9 stage filters,
  21 rows, max 3 row tags, gutters expose separator/valuenow, 351 highlighted
  transcript timestamps, metadata details present, active tab = Transcript.
- Contrast ratios checked: fg/bg 17.89:1, muted/bg 12.61:1, link/panel 9.47:1,
  warn/panel 10.23:1, err/panel 9.00:1, on-accent/accent 6.66:1 — all ≥4.5:1.
- 375px viewport: no horizontal overflow after header compaction; panels stack,
  body text 16px. JS and Python syntax checks passed.

## 2026-11-22 — library dropdowns, badges, and feedback follow-up

- User reported 5 issues with screenshots: overflowing dropdowns, wrong chevron
  target, +2 not expanding, queued items stuck, and weak hover/click feedback.
- `scripts/vslib.py`: derived `stage` from legacy `state` when `stage` is missing
  (blueprint-ready/done/archived → ready, ingesting → transcribing, etc.), exposed
  `stage_inferred`, and added a synthetic playlist-parent row from `playlist.json`
  so playlist names can be shown directly.
- `components/library.js`: category headers are now collapsible disclosures with
  chevrons; Playlists section shows playlist names first and expands child videos;
  Courses section groups by course name and expands its videos. Nested groups are
  collapsed by default. `+n` now opens a read-only tag menu.
- `components/dialogs.js`: added `tagMenu()` and updated the Queued badge
  description to say it is registered but not started; use Rerun.
- `style.scss`: fixed select overflow with `min-width:0` and flex basis; added
  chevron/disclosure styles; stronger row hover lift/shadow, active press scale,
  selected left-bar, and pop-in/menu + modal animations (reduced-motion respected).
- Verified: JS/Python syntax OK; 22 library rows including 1 synthetic playlist
  parent; stages now 19 ready / 3 documents from direct backend import; in browser,
  category disclosures work, course dropdown expands, `+2` opens
  `workflow A / build-spec / legacy / blueprint`, selects no longer overflow,
  375px has no horizontal overflow, hover/press/animation CSS rules present.
- NOTE: the already-running server still has the old backend module loaded. A
  browser hard reload updates CSS/JS, but the new stage values and synthetic
  playlist row require restarting `./start.sh` (Ctrl+C then run again).

## 2026-11-22 — MCP design references (Screenrove + Refcat)

- Both MCPs were configured but disabled. Enabled with `manage_connections enable`;
  Screenrove and Refcat tools are now callable. No paid action taken.
- Screenrove used as primary reference: Kommodo library (counts, active green,
  pills, selected tint), Neon dashboard (three-pane scope/workspace/inspector),
  Linear design guide (free Inter/Fira Code fallbacks, 8px compact controls),
  Glasp reader (tabbed right pane), GitBook success state (status feedback).
- Refcat searched. Results were mostly locked dark-mode flows; Dovetail screen
  returned `lockedReason: pro_required`. Metadata only; `export_design_system`
  was NOT called because it costs model spend and one monthly export.
- `docs/DESIGN-REFERENCES.md` created with sources, capture dates, applied items,
  and non-applied items.
- Applied Screenrove `suggest_polish` guidance: inline validation on first blur
  with `aria-invalid`, chevron rotation on disclosures, and reader panel reveal
  motion. Added `.field-error`, rotation and `panelIn` keyframes to `style.scss`,
  then copied to `style.css`.
- Verified: JS/Python syntax OK, CSS copy matches, browser inline validation shows
  and clears, chevron rotation and panel motion rules present.
- User concern "small corrections missed without inform" addressed by recording
  every MCP result, including the unusable/paid Refcat ones, in the docs.

## 2026-11-22 — permanent prompt, responsive, and playlist fixes

- The old prompt only changed the extraction shape. A setup request such as
  “setup my Hermes Vault … complete guide” still left the model to decide what
  the result should contain, so the old output was too much raw transcript and
  too little actionable setup guidance.
- Both prompt builders now emit an `## Agent Instructions` contract plus, for
  Hermes Vault setup requests, a `## Required Result` contract: synthesize a
  complete implementation-ready guide, distinguish the three AI levels,
  include prerequisites / steps / raw-source and wiki roles / schema /
  ingest-query-lint / index.md + append-only log.md / verification, avoid
  invented commands, and mark uncertain details `[verify]`.
- Setup extraction now filters vault-design evidence, drops unrelated sponsored
  and inbox/health segments, and keeps no more than three facts per source
  chunk. It scans all chunks but cannot let one dense chunk dominate.
- The Library “Playlists” category now counts playlist parents, not every
  playlist-linked child; the linked course still correctly shows 15 children.
- Fixed two real responsive defects: the desktop breakpoint overflowed between
  1000px and 1100px, and sub-420px widths compressed the header/pills. Panels
  now stack at 1100px; 320px keeps a usable 320px app width.
- Verified: 28 Python tests passed; 1 JS playlist-count test passed; Python,
  JavaScript, and SCSS/CSS parity checks passed; browser checks at 320px,
  1050px, and 1440px showed no horizontal overflow, Playlists = 1, and children
  = 15. No jobs were started.
- The existing item's `PROMPT.md` is unchanged because prompt-only reruns were
  already tested in the prior change and no job was started here.

## 2026-11-22 — counter mismatch fix

- User said "still nothing changed" with a screenshot. OCR of the screenshot showed
  the new grouped form, Document Library empty state, Playlists / Courses disclosures,
  and inline URL error — i.e. the changes were present.
- One real mismatch was found: global header showed **22 videos** because it counted
  the synthetic playlist header row; Library showed **21**.
- Fixed `app.js` load() to count only non-synthetic items in the global header.
- Verified in browser: header = `21 videos · 0 docs`, Library = `21`, playlist header present.
- No server change needed; static `app.js` is read per request. Browser hard reload recommended.

## 2026-11-22 — workflow and UI correctness follow-up

- Added regression tests before implementation; the initial run failed on the prompt context, document inputs, and playlist grouping defects.
- Prompt generation now uses converted Markdown, records the correct Workflow A/B context, excludes nonexistent transcripts from Workflow B, and reuses converted documents on prompt-only reruns. Both prompt paths mark transcript/document content as untrusted data.
- Playlist pipeline now creates the parent folder, queued child entries, playlist index, and rolls up child states. Existing unfinished child entries no longer get mistaken for completed duplicates.
- Upload picker now enforces the same 20-file / 50 MB limit the pipeline accepts. Duplicate detection always re-enables the form after returning.
- Tightened static-file serving to known UI assets; `/api/file` blocks traversal and symlink escapes. Added a bounded document-text route for the document library.
- UI: prose reader uses system sans text; video/document selection uses keyboard-operable buttons; card cursor now points only at the actual open action, and action menus use an overflow glyph.
- Design references reviewed: Screenrove Kommodo and Feedly; Refcat Slite (unlocked; other results mostly locked); Context7 CPython `http.server`. Sources and rejected items are recorded in `docs/DESIGN-REFERENCES.md`.
- Verification: 8 previous regression tests passed during audit; new behavior is covered with focused regression tests, full suite and syntax checks. Browser rerun dialog was exercised on the already-running app without submitting a job or restarting its server; backend runtime verification may require a later user-controlled restart.

## 2026-11-22 — compact prompt extraction and rerun intention

- Added local `scripts/extract_intent.py`; both prompt builders now produce a compact Extraction section instead of embedding transcript/document bodies. It scans source chunks, retains distinct cue-bearing lines plus a short fallback for otherwise-empty chunks, and places bounded timestamp/filename evidence inline (no separate appendix).
- Source text is treated as untrusted data; instruction-like lines and secret-looking lines are omitted. Existing transcript/document files are read only.
- Prompt-only and whole-process reruns now let users cancel, reuse the saved intention, or edit it. Edits persist to `instruction.txt` before job launch. Transcribe-only/documents-only reruns do not prompt; batch overrides can update each selected item's saved intention.
- UI, server, and ingest now agree on 20 files / 50 MB of file payload. Multipart framing is allowed separately, and the server rejects oversized file payloads.
- Updated README and North-Star §11 with the compact prompt and rerun behavior.
- Verification: `python3 -m unittest discover -s tests -v` → 25 passed; Python and ES-module syntax checks passed; `style.scss` and `style.css` match. Browser checks passed for prompt-rerun modal stage/read-only field, cancel/reuse/edit choices, 375px overflow, and 50 MB / 20-file picker boundaries. No job was submitted. The existing foreground server stayed running and still has its pre-change backend loaded, so live API behavior needs a user-controlled restart to verify end to end.

## 2026-11-23 — React 18 replaces Vue (WS7)

- **Decision.** The frontend framework is now **React 18.3.1** with **htm 3.1.1**,
  vendored under `vendor/react/` (React + ReactDOM UMD production builds, MIT).
  There is still **no Node, no npm, no build step, no runtime CDN fetch** — `htm`
  binds to `React.createElement`, so the JSX-like syntax is served as-is. Vue 3
  was shipped in WS4 and is removed.
- `components/react-library.js` (new) renders the Library; `components/vue-library.js`
  and `vendor/vue/` are deleted. `components/shared.js` keeps `S` a plain object;
  `app.js` mounts React when `window.React && window.ReactDOM` are present and the
  vanilla `components/library.js` otherwise. The module-level `window.React`
  destructuring is guarded so a blocked vendor build degrades instead of breaking
  the module graph.
- `index.html` loads `react`, `react-dom`, `htm`, then `app.js`;
  `server.py` allows `vendor/react/*.js`; `tests/test_static_assets.py` updated.
- Two port bugs found and fixed by real-browser testing: React's `style` prop
  needs an object (a string throws **React error #62** and renders nothing), and
  React escapes text children by default so untrusted titles stay text.
- Verification: suite **129/129**; React renders 4 rows / 5 groups; stage filter,
  search, category select, disclosure toggle and More-filters outside-click all
  work; `overflowX` 0 at 1366/1100/600/420/320; with `*vendor/react*` blocked the
  vanilla UI still renders 4 rows with zero console errors and only resource-load
  events. Docs: `README.md`, `docs/Design Guide.md` §10.1, `docs/USER-MANUAL.md`,
  `docs/NORTH-STAR.md` §11.16, `docs/UPGRADE-PLAN.md` WS7.

## 2026-11-23 — manual, trash purge, live UI, Vue frontend (WS0–WS5)

- `git init` on branch `main`, baseline commit `67c1b33`; upgrade work on branch
  `upgrade/manual-trash-live-ui`. `.gitignore` excludes `.env`, `library/`, `data/`,
  `trash/`; `skills/prompt-master/.git` removed so the vendored skill tracks as
  plain files. A live token prefix found in `docs/NORTH-STAR.md` was redacted.
- **WS1 — user manual** (`62d6b6c`): `docs/USER-MANUAL.md`, served read-only at
  `GET /api/manual`; header **Manual** button opens it in a drawer. `docs/` stays
  unreachable through `/static`.
- **WS2 — trash purge** (`c990036`): `scripts/trash.py` + `scripts/purge_trash.py`.
  Only `APP/trash/`, regular files, symlinks never followed; eligible when
  age-in-trash ≥ 24 h **and** (≥ 50 MiB **or** media extension). `library/`, `data/`,
  `.env` and the project root are never scanned. Audit at `data/trash_purge.jsonl`;
  header **Trash** drawer with dry-run preview and confirm-gated **Purge now**.
  `os.utime` stamps entry time on removal so the age clock is time-in-trash.
- **WS3 — live updates** (`1530ee4`): `GET /api/events` (SSE) pushes `job`,
  `library` and `trash` events; `components/live.js` listens and calls
  `jobsRefresh()`, which now refreshes `/api/jobs` **and** `/api/library` — the
  second fetch was the root cause of "the UI needs a whole page refresh". A 1.2 s
  poll takes over if the stream drops. `protocol_version = HTTP/1.1` and
  `Content-Length` set on JSON/static responses for keep-alive safety.
- **WS4 — Vue 3** (`ab6b505`): Vue 3.4.38 global build vendored at
  `vendor/vue/vue.global.prod.js` (MIT); `components/vue-library.js` renders the
  Library, `components/shared.js` makes the store reactive when Vue is present, and
  `app.js` falls back to the vanilla `components/library.js` when `window.Vue` is
  absent. No Node, no npm, no build step, no runtime CDN.
- **WS5 — documentation** (this commit): `.env.example` added; `docs/USER-MANUAL.md`
  gains Vue/live notes, config rows and an HTTP API table; `docs/UPGRADE-PLAN.md`
  marked complete with per-workstream hashes and a ticked checklist;
  `docs/Design Guide.md` gains §10 (shipped operational surface); `README.md`
  updated; `docs/NORTH-STAR.md` gains §11.14; `CHANGELOG.md` updated.
- Verification: `python3 -m unittest discover -s tests` → **100 passed**;
  `py_compile scripts/*.py server.py` OK; `node --input-type=module --check` on
  `app.js` + `components/*.js` OK; `style.css` identical to `style.scss`; token
  scan clean. Browser (headless Chromium): manual drawer renders; trash drawer shows
  listing + eligible count; Vue Library renders 21 rows with 0 console errors; a
  published `library` event flipped a row `Ready` → `Failed` with the error line and
  no page reload; with `/static/vendor/vue/*` blocked the vanilla fallback rendered
  the same row; horizontal overflow 0 at 1366/1100/600/420/320 px.

## 2026-11-23 — English outputs, manual trash purge, UI cleanup (WS6)

Decisions taken: the app may carry its own packages and only needs to be
standalone from Hermes / another AI backend (so Vue is vendored, no Node needed);
a small `.mp4` in trash is purge-eligible by extension; merge to `main` after this
batch is verified.

- **English outputs (To-Do 1).** `scripts/ingest.py` gained `english_enabled()`
  (`V2S_ENGLISH_TRANSCRIPT`, default true), `_ai_translate()`, `translate_lines()`
  and `auto_ladder()`. A non-English video never reaches the original-language
  audio engine: native captions are translated as text (no audio re-download), and
  audio falls back to Groq's translations endpoint. Lines are numbered `[[n]]`
  before the call and matched back afterwards, so a model that reflows a paragraph
  cannot shift timestamps. Past 60,000 chars the source language is kept and the
  reason is recorded instead of failing. `transcript.md` front matter records
  `translated_from`; `status.json` records `transcript_translated_from`.
  `--no-english` opts out. `scripts/document_builder._system()` now always
  instructs the model to write the whole deliverable in English. New
  `tests/test_english_output.py`.
- **Manual trash purge (To-Do 2).** `scripts/trash.py` gained `all_files()` and
  `purge_paths()`; `GET /api/trash` returns `files`, and `POST /api/trash/purge`
  accepts `{"paths": [...]}`. Selection can target any regular file in `trash/`,
  including small `.md` / `.json`; it refuses symlinks and anything resolving
  outside `trash/`, and still requires `confirm: true`. An empty selection falls
  back to the 24 h rule. `components/trash.js` gained the tick-box list with
  Select all / Clear / Delete selected, and `confirmPurge(count, what)` now takes
  the wording. Automatic eligibility is unchanged: age-in-trash ≥ 24 h **and**
  (≥ 50 MiB **or** a media extension, which already includes `.mp4`).
- **UI cleanup (To-Do 3, 5, 6).** Header `local · on demand` badge removed;
  "— parsed locally with MarkItDown" removed from the Files helper; the
  **Use prompt-master** checkbox removed (both of its branches call the same
  `document_builder`, so it changed only in-process vs subprocess — never the
  output; the CLI adapter and `--use-prompt-master` remain for scripting);
  **Hermes-flavored prompt** renamed to **Hermes-ready output**; library
  categories renamed to **Videos** and **Shorts / Reels** in both the vanilla and
  Vue surfaces; `.drawer .panel-head { padding-right: 44px }` stops the ✕
  covering drawer headings in New run, Manual and Trash.
- Docs refreshed: `docs/USER-MANUAL.md` (English section, §5.1 flavor table with
  exact triggers, manual trash selection, config rows, API row), `README.md`,
  `docs/Design Guide.md` §10, `docs/NORTH-STAR.md` §11.15,
  `docs/UPGRADE-PLAN.md` WS6.
- Verification: `python3 -m unittest discover -s tests` → **129 passed**;
  `py_compile` OK; node syntax check OK; `style.css` identical to `style.scss`;
  trash engine probe (selected `.md` deleted, `/etc/hostname` and a symlink
  refused, non-selected `.mp4` untouched); token scan clean.
