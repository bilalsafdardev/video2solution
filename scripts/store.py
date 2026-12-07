#!/usr/bin/env python3
"""S4 step (a): stdlib-only metadata store. No behavior change to the app yet."""
import hashlib
import os
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = APP_ROOT / "data" / "store.sqlite3"
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
STATES = ("queued", "running", "ready", "failed", "cancelled")
ALLOWED = {
    "queued": {"running"},
    "running": {"ready", "failed", "cancelled"},
    "failed": {"queued"},
    "cancelled": {"queued"},
    "ready": {"queued"},
}


class InvalidTransition(ValueError):
    """A state change outside the written transition table."""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def id_from_key(key):
    """Stable ULID-shaped id derived from a legacy key, for idempotent migration."""
    value = int.from_bytes(hashlib.sha256(str(key).encode("utf-8")).digest()[:16], "big")
    out = []
    for _ in range(26):
        out.append(ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(out))


def new_id():
    """ULID-shaped, dependency-free: 48-bit time + 80 random bits."""
    stamp = int(time.time() * 1000)
    head = []
    for _ in range(10):
        head.append(ALPHABET[stamp & 31])
        stamp >>= 5
    tail = []
    value = int.from_bytes(secrets.token_bytes(10), "big")
    for _ in range(16):
        tail.append(ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(head)) + "".join(reversed(tail))


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, video_id TEXT, url TEXT,
    content_hash TEXT, language TEXT, engine TEXT, transcript_relpath TEXT,
    created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS sources_video ON sources(kind, video_id)
    WHERE kind = 'video' AND video_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS sources_files ON sources(content_hash)
    WHERE kind = 'files' AND content_hash IS NOT NULL;
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id),
    slug TEXT, workflow TEXT NOT NULL, instruction TEXT NOT NULL, output_type TEXT NOT NULL,
    state TEXT NOT NULL, stage TEXT, error TEXT, retryable INTEGER NOT NULL DEFAULT 0,
    pid INTEGER, heartbeat_at TEXT, created TEXT NOT NULL, updated TEXT NOT NULL,
    deleted_at TEXT, supersedes_run_id TEXT
);
CREATE INDEX IF NOT EXISTS runs_state ON runs(state);
CREATE TABLE IF NOT EXISTS files (
    id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE RESTRICT,
    role TEXT NOT NULL, name TEXT NOT NULL, relpath TEXT NOT NULL,
    sha256 TEXT, nbytes INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0,
    converted_relpath TEXT, convert_status TEXT, convert_error TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS files_unique ON files(run_id, role, relpath);
CREATE TABLE IF NOT EXISTS groups (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT, aliases TEXT,
    removed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS group_members (
    group_id TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    label TEXT, PRIMARY KEY (group_id, run_id)
);
"""


class Store:
    def __init__(self, path=None):
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=5, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.execute("PRAGMA synchronous=NORMAL")

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def initialize(self):
        self.conn.executescript(SCHEMA)
        # Upgrades for databases created by an earlier S4 build.
        columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(runs)")}
        for name, decl in (("slug", "TEXT"), ("supersedes_run_id", "TEXT")):
            if name not in columns:
                self.conn.execute(f"ALTER TABLE runs ADD COLUMN {name} {decl}")
        file_columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(files)")}
        if "position" not in file_columns:
            self.conn.execute(
                "ALTER TABLE files ADD COLUMN position INTEGER NOT NULL DEFAULT 0")
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS runs_slug ON runs(slug)")
        self.conn.execute(
            "INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', '2')")

    def add_source(self, kind, video_id=None, url=None, content_hash=None,
                   language=None, engine=None, transcript_relpath=None, id=None):
        if kind not in ("video", "files"):
            raise ValueError(f"unknown source kind: {kind}")
        existing = None
        if kind == "video" and video_id:
            existing = self.conn.execute(
                "SELECT id FROM sources WHERE kind='video' AND video_id=?",
                (video_id,)).fetchone()
        elif content_hash:
            existing = self.conn.execute(
                "SELECT id FROM sources WHERE kind='files' AND content_hash=?",
                (content_hash,)).fetchone()
        if existing:
            return existing["id"]
        sid = id or new_id()
        stamp = now_iso()
        self.conn.execute(
            "INSERT INTO sources(id,kind,video_id,url,content_hash,language,engine,"
            "transcript_relpath,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (sid, kind, video_id, url, content_hash, language, engine,
             transcript_relpath, stamp, stamp))
        return sid

    def add_run(self, source_id, workflow, instruction, output_type,
                state="queued", stage="", id=None, slug=None,
                supersedes_run_id=None):
        if state not in STATES:
            raise ValueError(f"unknown state: {state}")
        if id and self.conn.execute(
                "SELECT 1 FROM runs WHERE id=?", (id,)).fetchone():
            return id
        rid = id or new_id()
        stamp = now_iso()
        self.conn.execute(
            "INSERT INTO runs(id,source_id,slug,workflow,instruction,output_type,state,"
            "stage,supersedes_run_id,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (rid, source_id, slug, workflow, instruction, output_type, state, stage,
             supersedes_run_id, stamp, stamp))
        return rid

    def add_file(self, run_id, role, name, relpath, sha256=None, nbytes=0,
                 position=0, converted_relpath=None, convert_status=None,
                 convert_error=None, id=None):
        if role not in ("input", "output", "evidence"):
            raise ValueError(f"unknown file role: {role}")
        if id and self.conn.execute("SELECT 1 FROM files WHERE id=?", (id,)).fetchone():
            return id
        fid = id or new_id()
        self.conn.execute(
            "INSERT INTO files(id,run_id,role,name,relpath,sha256,nbytes,position,"
            "converted_relpath,convert_status,convert_error) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (fid, run_id, role, name, relpath, sha256, nbytes, int(position),
             converted_relpath, convert_status, convert_error))
        return fid

    def get_run(self, run_id):
        row = self.conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return dict(row) if row else None

    def list_runs(self, include_deleted=False):
        sql = "SELECT * FROM runs" if include_deleted else "SELECT * FROM runs WHERE deleted_at IS NULL"
        return [dict(row) for row in self.conn.execute(sql)]

    def get_files(self, run_id, role=None):
        sql = "SELECT * FROM files WHERE run_id=?"
        args = [run_id]
        if role:
            sql += " AND role=?"
            args.append(role)
        return [dict(row) for row in self.conn.execute(sql, args)]

    def set_heartbeat(self, run_id, pid, heartbeat):
        self.conn.execute(
            "UPDATE runs SET pid=?, heartbeat_at=?, updated=? WHERE id=?",
            (pid, heartbeat, now_iso(), run_id))

    def transition(self, run_id, to, pid=None, heartbeat=None, error=None,
                   retryable=None):
        row = self.get_run(run_id)
        if not row:
            raise KeyError(run_id)
        if to not in STATES:
            raise ValueError(f"unknown state: {to}")
        if to not in ALLOWED.get(row["state"], set()):
            raise InvalidTransition(f"{row['state']} -> {to}")
        sets, args = ["state=?", "updated=?"], [to, now_iso()]  # type: ignore[list-item]
        for key, value in (("pid", pid), ("heartbeat_at", heartbeat),
                           ("error", error),
                           ("retryable", None if retryable is None else int(bool(retryable)))):
            if value is not None or key == "error":
                sets.append(f"{key}=?")
                args.append(value)
        args.append(run_id)
        self.conn.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id=?", args)

    def set_meta(self, key, value):
        self.conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
            (str(key), str(value)))

    def get_meta(self, key):
        row = self.conn.execute(
            "SELECT value FROM meta WHERE key=?", (str(key),)).fetchone()
        return row["value"] if row else None

    def replace_files(self, run_id, entries):
        """Replace metadata rows for one run; files on disk are untouched."""
        self.conn.execute("DELETE FROM files WHERE run_id=?", (run_id,))
        for entry in entries:
            self.add_file(run_id, **entry)

    def add_group(self, id, name, kind=None, aliases=None, removed=0):
        self.conn.execute(
            "INSERT OR IGNORE INTO groups(id,name,kind,aliases,removed) VALUES(?,?,?,?,?)",
            (id, name, kind, aliases, int(bool(removed))))
        return id

    def add_group_member(self, group_id, run_id, label=None):
        self.conn.execute(
            "INSERT OR REPLACE INTO group_members(group_id,run_id,label) VALUES(?,?,?)",
            (group_id, run_id, label))

    def soft_delete(self, run_id):
        self.conn.execute(
            "UPDATE runs SET deleted_at=?, updated=? WHERE id=?",
            (now_iso(), now_iso(), run_id))

    def restore(self, run_id):
        self.conn.execute(
            "UPDATE runs SET deleted_at=NULL, updated=? WHERE id=?",
            (now_iso(), run_id))

    def reconcile(self, ttl=120, now=None):
        """Fail live runs whose pid is dead or whose heartbeat is stale. No retry."""
        current = datetime.fromisoformat(now) if now else datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        changed = 0
        rows = self.conn.execute(
            "SELECT id, pid, heartbeat_at FROM runs WHERE state='running'").fetchall()
        for row in rows:
            dead = not row["pid"]
            if not dead:
                try:
                    os.kill(int(row["pid"]), 0)
                except (ProcessLookupError, ValueError):
                    dead = True
                except PermissionError:
                    dead = False
            stale = True
            if row["heartbeat_at"]:
                try:
                    seen = datetime.fromisoformat(row["heartbeat_at"])
                    if seen.tzinfo is None:
                        seen = seen.replace(tzinfo=timezone.utc)
                    stale = current - seen > timedelta(seconds=int(ttl))
                except ValueError:
                    stale = True
            if dead or stale:
                self.conn.execute(
                    "UPDATE runs SET state='failed', retryable=1, "
                    "error='reconciled: dead pid or stale heartbeat', "
                    "pid=NULL, heartbeat_at=NULL, updated=? WHERE id=?",
                    (now_iso(), row["id"]))
                changed += 1
        return changed
