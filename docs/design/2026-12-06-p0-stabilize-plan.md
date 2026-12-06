# P0 — Stabilize: plan and acceptance

Branch: `hardening/P0` (from `mini-app` @ 968d219)
Parent design: `docs/design/2026-12-06-production-ready-design.md`

## Scope

No new features. The app must behave exactly as it looks today, with one red test
fixed, one status vocabulary, and honest docs.

## Tasks

1. **Oversize body returns 413, not a broken pipe.**
   Current: `server.Handler.body_json()` raises 413 before reading the body, so a
   client still writing 1 MiB gets `BrokenPipeError` and never sees the status.
   Fix: drain the body up to a hard cap, then answer 413; close the connection when
   the body is larger than the drain cap.
   RED: `tests/test_security.py::test_oversize_body_is_413` (already failing).
   GREEN: same test, full `test_security.py`.

2. **One status vocabulary.**
   Current: `status.json` carries both a legacy `state`
   (`understanding`, `blueprint-ready`) and a display `stage` (`ready`).
   Target (matches the approved S4 design):
   - `state` is the canonical enum: `queued | running | ready | failed | cancelled`.
   - `stage` is progress text from `STAGES` (`transcribing`, `documents`, ...).
   - legacy values are read-only aliases, never written.
   - `DONE_STATES = {ready}`; `is_done()` understands old and new files.
   RED: updated `tests/test_state_vocabulary.py` plus a pipeline test asserting no
   legacy state is written.
   GREEN: full Python suite.

3. **Docs tell the truth.** `.env.example` says a missing key falls back to the
   rule-based builder; the code fails the run instead. Fix the comment. Update the
   `docs/ARCHITECTURE.md` banner item 5 once task 2 lands.

4. **Close the S6 leftovers that are still open.** Verified 2026-12-06 — all six are
   already fixed, each covered by a passing test or a direct code check:
   - case-insensitive search — `components/react-library.js:124` lowercases both sides
   - reader title double-escape — `components/reader.js` no longer calls `esc()` on
     the title; htm escapes interpolations
   - live polling stops after reconnect — `tests/frontend-bugs.test.mjs` passes
   - `pipeline.CURRENT` across playlist threads — `mark_active_items` cancels the
     whole `items` list under a lock; `test_s6_regressions.py` passes
   - Workflow A with no URL — rejected at `scripts/pipeline.py:212`, not B
   - `/api/jobs` null entries — filtered by `if row` in `server.py:684`; test passes
   No code change was needed for this task.

## Acceptance

- `python3 -m unittest discover -s tests -q` green.
- every `tests/*.test.mjs` and `tests/test_*.mjs` green.
- one `state` enum; a grep shows no legacy value is written by the app.
- 413 test passes without a socket error.
- diff limited to this scope; anything else goes under "Noticed, not fixed".

## Out of scope

- UI changes (P1), SQLite/migration (P2), eval changes (P3).
