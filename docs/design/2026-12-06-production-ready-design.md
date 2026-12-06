# video2solution — production-ready design

Date: 2026-12-06
Owner: Bilal
Status: draft for approval
Supersedes nothing; adds a delivery plan on top of `docs/IMPROVEMENT-PLAN.md` (S0–S6).

## 1. Intent and why

`video2solution` already does the hard part: it turns a video or a set of files plus
one instruction into a reviewable Markdown deliverable, locally, with citations.
It is not shippable yet because three things disagree with each other: the UI, the
data, and the output quality.

The goal is a **local, single-user tool Bilal can trust every day**: it starts on
demand, never loses data, produces output he can defend, and is simple enough to
use without a manual.

"Production ready" here means:

- every test green and the green result proven in the terminal;
- one truth for a run's state and one place its metadata lives;
- a library that is obvious on first use, at desktop and phone widths;
- output that is grounded, citation-valid, and does not repeat injected text;
- a documented ship checklist that can be re-run after any change.

## 2. Goals

1. **G1 Stability.** Full suite green (Python + node). No silent failures.
2. **G2 One model.** One status vocabulary. Runs own their sources. Versioned reruns.
3. **G3 Clear UI.** One library list, one filter bar, correct counts, honest labels.
4. **G4 Provable quality.** A real eval set and a pass/fail gate before "done".
5. **G5 Safety.** No data loss on rerun, removal, migration or crash.

## 3. Non-goals

- No hosting, accounts, login, cloud sync, or multi-user server.
- No Instagram/X/LinkedIn ingestion in this round.
- No mobile app, no build step, no new paid AI provider.
- No visual rebrand: the DESIGN.md system stays; the layout gets simpler.

## 4. Anti-goals (these count as failure even if they look finished)

- A prettier UI sitting on two competing data models.
- A big-bang rewrite that leaves the app unusable for a week.
- Any migration that runs on the real library without a verified backup.
- Deleting a user file or an old deliverable to "clean up".
- Marking a phase done without pasted command output.

## 5. Constraints

- Local only: `127.0.0.1`, Linux, Python stdlib + existing deps (`yt-dlp`,
  `ffmpeg`, `markitdown`), vendored React, no build step.
- Free tier only. No paid API, no new network call without approval.
- Never read or print `.env` or any secret.
- Do not stop/restart the server on port 8765; use a spare port.
- One branch per phase, one commit per slice, no push or merge.
- Data is user property: move to `trash/`, never delete; back up before migration.
- Both test commands must pass at every phase boundary.

## 6. Approaches considered

| # | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | Foundation first, UX last | Safest, but the bad UI stays for weeks | Rejected: morale and trust cost |
| B | UX first, internals later | Fast visible win, but polish is rebuilt when storage moves | Rejected: double work |
| C | Two lanes with ship gates: P0 stabilize, P1 simplify UI, P2 unify storage, P3 quality gate | Every phase ends with a working app; no double rework | **Chosen** |

## 7. Decisions already made by Bilal

- **D1 (reruns):** keep both as versions. A new instruction creates a new run,
  linked to the same source; the old deliverable is never overwritten.
- **D5 (platform):** Linux only, this laptop.
- **D6 (scope):** local single-user. Three deliverable classes that already exist
  (Guide, Directive, Note/Prompt) stay; nothing new is added.
- **Priority:** all of it, in the order P0 → P1 → P2 → P3.
- **D3 (citations):** keep `[source, line N]` only, no video deep link.
- **D2 (model):** Groq free tier, `openai/gpt-oss-120b`, $0 ceiling.

## 7.1 Calls I made after the builder review

These are engineering calls, not product changes; correct any you disagree with.

- **Start P2 from `hardening/S4`, not from scratch.** That branch already holds
  an approved S4a–S4e: SQLite store, dry-run migration with backups,
  `V2S_STORE` read/write gates, versioned runs, and recoverable legacy
  retirement. It branches from the S2 tip, so it must be rebased onto
  `mini-app` (S3/S5/S6 are not in it). Its comparison report is close but not
  equal: 19 differences, including `data/data/documents/...` paths, mixed
  input/output ordering, an output-count difference, and a dropped `bundle`
  field. P2 is therefore **verify, rebase, fix, then switch**.
- **Each version gets its own run.** A new instruction creates a new run row and
  its own deliverable file under a per-run path; old files are never overwritten.
  `supersedes_run_id` chains versions of the same source. Existing `history/`
  copies stay as-is and are not promoted to versions automatically.
- **SQLite is the authority after P2; `status.json` stays as a derived mirror.**
  The AGENTS rule "write `status.json` at every stage" is preserved: the app
  writes the mirror atomically after each stage for crash recovery, but reads go
  to SQLite. Reconciliation can rebuild the DB from the mirror if the DB is lost.
  `warnings`, `citations`, provenance and history all move into SQLite; the mirror
  keeps only the fields needed to resume a run.
- **The P3 gate scores the final deliverable, not the heuristic brief.** The
  current harness scores `document_builder._brief`, and its injection check
  passes when the payload is echoed with a `[possible injection]` tag — the same
  output this design calls a failure. The gate must score the Markdown a user
  would receive. Cached final outputs make this replayable without spending quota.

## 7.2 Decisions from the builder review (answered 2026-12-06)

1. **Playlist shape:** keep the batch. One instruction over N sources still
   produces N runs, shown as child runs under a playlist header. P2 adds a batch
   label to group them; the parent is not a run row.
2. **Real golden cases:** Bilal supplies 12–15 real cases now. P3 starts once
   they land, so the gate is real rather than "partial".
3. **Live eval:** one cached run of live Groq calls (free tier, $0) is approved
   to capture real deliverables. The gate replays them after that.

## 8. P0 — Stabilize (one session)

No new features. Leave the app working exactly as it looks today.

1. **Fix the red test.** `body_json()` raises 413 before reading the body, so the
   client sees a broken pipe. Read and discard up to a hard cap, then answer 413
   with `Connection: close`. Add a regression test that fails on the current code.
2. **One status vocabulary.** `status.json` currently carries a legacy `state`
   (`understanding`, `blueprint-ready`) and a display `stage` (`ready`) at once.
   Align with the approved S4 design: `state` is the canonical enum
   (`queued | running | ready | failed | cancelled`); `stage` is progress text from
   `STAGES`; legacy values are read-only aliases, never written; `DONE_STATES` is
   `{ready}` and an `is_done()` helper understands old files.
3. **Docs truth pass.** Correct `.env.example` ("no key → rule-based builder" is
   false), the ARCHITECTURE banner, and any README claim the code contradicts.
4. **Close the S6 leftovers.** Re-check the small-bug list (search, live polling,
   shared `pipeline.CURRENT`, `/api/jobs` nulls) and fix what is still open.

Acceptance: `python3 -m unittest discover -s tests -q` and every `tests/*.mjs`
green; a script proves one vocabulary; diff limited to these fixes.

## 9. P1 — Simplify the UI to match the product (the big visible win)

**Product model, stated once:** a **run** = one source + one instruction → one
deliverable. Sources live *inside* a run. The library lists runs, not sources.

Changes:

1. **One list.** Replace the five collapsible kind sections (Documents, Courses,
   Playlists, Shorts/Reels, Videos) with one flat run list. Kind becomes a filter,
   not page structure. No empty sections, no repeated "Add run".
2. **One filter bar.** Search + state chips (All/Active/Ready/Failed) + a single
   kind/group selector. Move rare actions into one "Filters" popover.
3. **Correct counts.** Header shows runs and active runs from the same derived
   function the list uses. "Video link", "Files", "Document" are labels for a
   run's source, not separate libraries.
4. **Clear new-run flow.** Two explicit choices: *Add a video link* or *Use my
   files*. Backend workflow A/B stays; the user stops seeing "Workflow A/B".
5. **Reader stays deliverable-first.** Deliverable / Transcript / Files tabs, with
   the source leaf on demand. One close control, focus returns to the row.
6. **Rows.** Title, source type, state badge, one meta line, one actions menu.
   Selection by row, not by checkbox first.
7. **Mobile.** One column, sticky filter row, full-width drawers, 44px targets.
8. **Accessibility.** Name the hidden file input and the playlist checkbox, fix the
   "New group appears under" copy, keep visible focus, no letter-spaced labels.
9. **Playlists and versions fit the model.** A playlist is a **batch**: one
   instruction over N sources, producing N runs. The list shows the child runs
   under a playlist header; the batch is a label, not a competing row type (D1
   answered: keep the batch). A rerun with a new instruction adds a version next
   to the current one with a `v2` chip; the newest is primary, older versions
   stay one click away.

Acceptance:

- each run appears exactly once and counts match the list;
- at 1440 / 1024 / 768 / 390 px: no horizontal overflow, one taxonomy,
  no more than ~12 controls above the list;
- keyboard-only walkthrough works (open, filter, open reader, close, new run);
- `impeccable` review on fresh screenshots at three widths, issues triaged;
- existing tests plus new behavior tests for counts, filter, and empty state.

**P1 implementation notes (2026-12-06).** Landed: one flat run list; kind as a
single filter; search, state chips and kind in one bar; rare controls moved into
**Filters**; header and list counts from `runSummary`; two source choices in the
intake; playlist batches expanded by default; labeled file input; 44px mobile
targets. Audited in headless Chromium at 1440/1024/768/390: no horizontal
overflow, 7 controls above the list, no console errors. The `v2` version chip is
**deferred to P2**, because it needs the per-run identity P2 adds; until then
nothing is overwritten that a version chip would point at.

## 10. P2 — Unify storage (after P0/P1)

Start from `hardening/S4`; do not rebuild.

1. **Review the branch.** Read `docs/design/source-run-sqlite.md` (already
   approved) and the five S4 commits. Re-run its tests on the branch.
2. **Rebase onto `mini-app`** (S2 base → S3/S5/S6). Resolve conflicts; keep S3
   citation and S6 pruning behavior. Show the diff before writing data.
3. **Fix the known comparison gaps:** the `data/data/documents/...` path, input
   vs output ordering and roles, the `outputs.length` difference, and the dropped
   `bundle` field (or prove the UI no longer needs it).
4. **Versioned files:** per-run deliverable path + `supersedes_run_id`; never
   overwrite an old deliverable. Backfill existing `history/` only if asked.
5. **Truth:** SQLite authoritative, `status.json` a write-through mirror for
   crash recovery. One state enum; `stage` is progress text only.
6. **Switch behind a flag.** `V2S_STORE=sqlite`; compare old vs new on a **copy**
   of the real library and show every remaining difference before writes switch.
7. **Retire** `records.json` and `documents.json` only after the comparison is
   clean and a backup is verified. Deletion is recoverable via `trash/`.

Acceptance: identical library output on the real copy; `kill -9` during a write
loses nothing; rollback to the JSON path still works; both suites green on the
rebased branch.

## 11. P3 — Quality gate (before any "shipped" claim)

- Score the **final deliverable**, not the heuristic brief.
- Grow `tests/golden/` to 12–15 real cases supplied by Bilal, with expected key
  points and forbidden strings, before the gate is called real.
- Capture one live Groq pass (free tier, $0, approved) as cached outputs; the gate
  replays them by default. Further `--live` runs need a fresh go-ahead.
- Score: citation validity, key-point coverage, 9-gram copying (uncited runs
  only; a cited quote is allowed up to a stated length), injection resisted,
  truncation rate. Report one table.
- Fix the two failures seen in the baseline: the injected payload is printed as a
  bullet, and 61–84 nine-word runs are copied. Never echo an instruction-shaped
  line; quote-sandbox or drop it.
- Ship checklist: both suites green, eval thresholds met, backup verified, manual
  updated, screenshots at three widths, and a 10-minute real-use walkthrough.

Acceptance: thresholds written down and met on the real set; failures are visible
(not silently saved as "ready").

## 12. What is left to the builder

- Exact row layout, spacing and copy inside the P1 rules.
- Whether the 5 kind labels survive as filters or collapse to All/Videos/Files.
- How "Sources" are browsed after P1 (drawer vs section) — pick the smaller one.
- Exact 413 drain cap and retry wording.
- Which Playwright smoke flows to add (already dev-only, no product dependency).

## 13. Risks

| Risk | Mitigation |
|---|---|
| P1 churns files and breaks hidden tests | Behavior tests first; keep API and `components/` module boundaries |
| S4 rebase silently drops S3/S6 fixes | Rebase commit by commit; run both suites after each; compare on a copy |
| SQLite migration corrupts real library | Dry run, copy, backup, `V2S_STORE` flag, no deletes |
| Quality work burns free quota | Cached replays by default; `--live` explicit |
| Scope creep ("while we're here") | Anything not in P0–P3 goes under "Noticed, not fixed" |
