# Design: separate Source from Run, move metadata to SQLite (S4)

**Status: APPROVED 2026-11-30. Steps (a)–(e) complete. Legacy code is gated, not physically removed; registry retirement is recoverable via `trash/`.**

**D1 decided 2026-11-30: versioned runs — a new ULID per new instruction.** The
`runs` table therefore has no UNIQUE(source_id, instruction, output_type) key;
`meta.slug:<slug>` points at the current run and `meta.instruction:<slug>` detects
a new instruction.
Branch: `hardening/S4`. Scope: this document only. Steps (a)–(e) in §5 are
gated: each needs an explicit "go" after I show the diff and the test output.

## 1. Goal

One run gets one identity that cannot collide. Metadata lives in one
transactional store; the bytes stay on disk. One run-state enum replaces the
current mixed vocabularies. Old JSON registries are read and folded into the
DB, and are deleted only in step (e) after explicit approval.

## 2. Confirmed facts from the code

Each problem statement in the slice was checked against the current tree.
Line numbers are anchors, not contracts.

| Claim | Evidence |
|---|---|
| Workflow B identity = first 60 chars of instruction + `-direct` | `scripts/pipeline.py:220` — `slug = ... f"{V.slugify(instruction[:60])}-direct"` |
| Two long instructions sharing a 60-char prefix collide | direct consequence of the line above |
| Workflow A identity = video id/url | `server.py:193-195` — `find_item_by_url` compares `status.url` |
| Run state split across `status.json` and `data/records.json` | `scripts/vslib.py:19` (`RECORDS`), `scripts/vslib.py:101` (`record`), `scripts/pipeline.py:32,49` |
| Three upload models | `scripts/ingest.py:657` (`inputs/attachments.json`), `scripts/documents.py:85` (`register`), `scripts/bundles.py` (`inputs/.converted`) |
| A attachments registered `owner=run`, hidden from `/api/documents`, absent from Files tab | `scripts/pipeline.py:263` (`D.register(doc, owner=item.name, ...)`), `server.py:599-601` (owner filter), `server.py:211-221` (`item_files` lists only `inputs/` and `attachments/`) |
| Removal touches folder + `documents.json` + `records.json` with no transaction | `server.py:925-935` — `shutil.move` then `D.mark_removed` then `V.record` |
| Group rename rewrites labels in N `status.json` files | `server.py:779-805` — loops `LIB.iterdir()` and calls `V.set_state(..., group=title)` |
| Legacy mapping in four paths | `server.py:200` (`legacy_bundle_files`), `server.py:592-600` (`/api/library`, `/api/documents`), `server.py:221` (`/api/item`), `scripts/bundles.py:88` (`find_duplicate`) |
| Two state vocabularies | `scripts/vslib.py:69` (`STAGES`), `scripts/vslib.py:78` (`STATES`), `scripts/vslib.py:80` (`DONE_STATES`) |

## 3. Storage design

stdlib `sqlite3` only. One DB file: `data/store.sqlite3`.
Open with `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`,
`synchronous=NORMAL`. All metadata in the DB; files stay on disk and the DB
stores their relative path, never their bytes.

### 3.1 Tables (proposed)

- `meta(key TEXT PRIMARY KEY, value TEXT)` — schema version, migration id.
- `sources(id TEXT PK, kind TEXT, video_id TEXT, url TEXT, content_hash TEXT,
  language TEXT, engine TEXT, transcript_relpath TEXT, created TEXT, updated TEXT)`.
  `kind` is `video` or `files`. Unique on `(kind, video_id)` for video sources;
  unique on `content_hash` for files sources.
- `runs(id TEXT PK, source_id TEXT FK, workflow TEXT, instruction TEXT,
  output_type TEXT, state TEXT, stage TEXT, error TEXT, retryable INTEGER,
  pid INTEGER, heartbeat_at TEXT, created TEXT, updated TEXT, deleted_at TEXT)`.
  `id` is a ULID generated in-process (timestamp + `secrets.token_bytes`, no
  dependency). `stage` is progress text only, never an identity or badge key.
- `files(id TEXT PK, run_id TEXT FK, role TEXT, name TEXT, relpath TEXT,
  sha256 TEXT, bytes INTEGER, converted_relpath TEXT, convert_status TEXT,
  convert_error TEXT)`. `role` is `input`, `output`, or `evidence`.
  `ON DELETE RESTRICT` on `run_id`. Unique on `(run_id, role, relpath)`.
- `groups(id TEXT PK, name TEXT, kind TEXT, aliases TEXT, removed INTEGER)` —
  browsing labels only.
- `group_members(group_id TEXT FK, run_id TEXT FK, label TEXT)` — membership.
  Renaming a group updates `groups.name`; it never rewrites run rows.

**Run identity:** the ULID is authoritative. A dedupe key of
`(source_id, instruction, output_type)` replaces the 60-character prefix.
Whether that key is a UNIQUE constraint or whether every rerun makes a new
ULID depends on D1 — see §6. I will not choose.

**On-disk folders:** keep their current slugs so existing links and the user's
library do not break. The DB maps slug/folder to ULID. Renaming folders is not
part of this slice.

### 3.2 State enum and transitions

Enum: `queued | running | ready | failed | cancelled`. Retire
`building`, `verifying`, `done`, `archived` (they become `stage` text or
disappear). Badges read `state`; `stage` is display-only progress text.

| From | To | Trigger | Notes |
|---|---|---|---|
| (new) | `queued` | create run | `pid` null |
| `queued` | `running` | worker start | set `pid`, `heartbeat_at` |
| `running` | `ready` | success | output file row written first |
| `running` | `failed` | error | set `error`, `retryable` |
| `running` | `cancelled` | user stop | `retryable = 1` |
| `failed` | `queued` | retry | clear `error` |
| `cancelled` | `queued` | rerun | — |
| `ready` | `queued` | rerun | exact behavior depends on D1 |
| any live | soft-deleted | remove | set `deleted_at` |
| soft-deleted | `queued` | restore from trash | clear `deleted_at` |

Anything not in this table is rejected and logged. No direct
`queued -> ready`, no `ready -> running` without `queued`, no `failed -> ready`.

### 3.3 Startup reconciliation

Before the server serves requests: select runs where `state = 'running'`.
For each, if `pid` is null, `os.kill(pid, 0)` raises, or `heartbeat_at` is older
than a TTL (proposed: 120 s), set `state='failed'`, `retryable=1`,
`error='reconciled: dead pid or stale heartbeat'`, clear `pid`/`heartbeat_at`.
Never auto-retry. Log how many were reconciled.

Proposal to confirm: the server's `watch_job` loop owns the heartbeat (it
already owns the child pid), so `pipeline.py` needs no new network or signal
code.

## 4. Constraints

- stdlib only; no new dependencies, network calls, or paid calls.
- Never run the migration on the real library without explicit instruction and
  a verified backup. Steps (b) and (c) operate on a COPY.
- No deletion before step (e) and explicit approval.
- No stop/restart of the server on port 8765; use a spare port for comparisons.
- After every step: `python3 -m unittest discover -s tests -q` plus every node
  test in `tests/`.

## 5. Steps — each needs an explicit "go"

- **(a)** Schema + `scripts/store.py` repository module + `tests/test_store.py`.
  No behavior change. Show diff and test output, then wait.
- **(b)** `scripts/migrate_to_sqlite.py`: `--dry-run` is the default,
  `--apply` is required to write. Timestamped backup of `library/` and `data/`
  under `backups/<UTC-stamp>/` (gitignored) before any write. Idempotent via
  `meta` and stable ids. Folds legacy documents (A and B) into `runs`/`files`.
  Deletes nothing. Show dry-run report and test output, then wait.
- **(c)** Read paths switch behind `V2S_STORE=sqlite`. Run old and new against
  a COPY of the real library and show every difference in the JSON responses
  (`/api/library`, `/api/documents`, `/api/item`, `/api/output`, `/api/file`).
  Then wait.
- **(d)** Write paths switch behind the same flag. Rerun semantics follow the
  answer to D1 — I will ask, not choose. Show diff and test output, then wait.
- **(e)** Delete: the JSON registries, the legacy-mapping code in the four
  paths above, `legacy_bundle_files`, the owner filter, `ingest.py` attachment
  handling, and `records.json`. Show diff and test output, then wait.

## 6. Decisions

**D1 decided 2026-11-30: versioned runs.** A new instruction creates a new
ULID; the old run stays queryable. `runs` has no uniqueness key on
`(source_id, instruction, output_type)`. `meta.slug:<slug>` holds the current
run id and `meta.instruction:<slug>` detects a changed instruction.

Smaller proposals, confirm with the design approval (not blocking): keep
on-disk folder slugs; `backups/<stamp>/` gitignored; heartbeat TTL 120 s owned
by `watch_job`; dedupe on full instruction text, not 60 characters.

## 7. Verification plan

- `tests/test_store.py`: schema creation, FK enforcement, WAL/busy pragmas,
  every allowed and one forbidden state transition, reconciliation with a dead
  pid and a stale heartbeat, idempotent re-inserts.
- `tests/test_migration.py`: dry-run writes nothing; backup appears before
  write; two runs produce the same DB; no source file is modified; legacy A and
  B documents land in the right `runs`/`files` rows.
- Each step: full unittest suite, every node test, and a diff report on the
  copied library.
