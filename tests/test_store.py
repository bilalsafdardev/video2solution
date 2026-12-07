"""S4 step (a): SQLite store module — schema, pragmas, transitions, reconciliation."""
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import store  # noqa: E402


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "store.sqlite3"
        self.s = store.Store(self.db)
        self.s.initialize()

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def _run(self, state="queued", pid=None, heartbeat=None):
        src = self.s.add_source("files", content_hash="hash-" + os.urandom(4).hex())
        rid = self.s.add_run(src, "B", "instruction", "note", state=state)
        if pid is not None or heartbeat is not None:
            self.s.set_heartbeat(rid, pid, heartbeat)
        return rid

    def test_schema_creates_all_six_tables(self):
        names = {row[0] for row in self.s.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"meta", "sources", "runs", "files", "groups",
                         "group_members"} <= names)

    def test_pragmas_are_set(self):
        conn = self.s.conn
        self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        self.assertEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], 5000)

    def test_foreign_keys_are_enforced(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.s.add_file("missing-run", "input", "a.md", "a.md")

    def test_allowed_transition_and_forbidden_transition(self):
        rid = self._run()
        self.s.transition(rid, "running", pid=os.getpid(), heartbeat=store.now_iso())
        self.s.transition(rid, "ready")
        self.assertEqual(self.s.get_run(rid)["state"], "ready")
        other = self._run()
        with self.assertRaises(store.InvalidTransition):
            self.s.transition(other, "ready")

    def test_reconcile_fails_dead_pid_and_stale_heartbeat(self):
        dead = self._run(state="running", pid=999999, heartbeat=store.now_iso())
        live = self._run(state="running", pid=os.getpid(), heartbeat=store.now_iso())
        stale = self._run(state="running", pid=os.getpid(),
                          heartbeat="2000-01-01T00:00:00+00:00")
        changed = self.s.reconcile()
        self.assertEqual(changed, 2)
        self.assertEqual(self.s.get_run(dead)["state"], "failed")
        self.assertEqual(self.s.get_run(dead)["retryable"], 1)
        self.assertEqual(self.s.get_run(stale)["state"], "failed")
        self.assertEqual(self.s.get_run(live)["state"], "running")

    def test_reinserts_are_idempotent(self):
        a = self.s.add_source("files", content_hash="same")
        b = self.s.add_source("files", content_hash="same")
        self.assertEqual(a, b)
        rid = self.s.add_run(a, "B", "i", "note", id="fixed-id")
        self.assertEqual(self.s.add_run(a, "B", "i", "note", id="fixed-id"), rid)
        self.assertEqual(len(self.s.list_runs()), 1)

    def test_ids_are_ulid_shaped(self):
        self.assertRegex(store.new_id(), r"^[0-9A-HJKMNP-TV-Z]{26}$")


if __name__ == "__main__":
    unittest.main()
