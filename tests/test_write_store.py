"""S4 step (d): write paths switch to SQLite; D1 = versioned runs."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import store  # noqa: E402
import store_write as W  # noqa: E402
import vslib as V  # noqa: E402


class WriteStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib = self.root / "library"
        self.item = self.lib / "item-direct"
        (self.item / "inputs").mkdir(parents=True)
        (self.item / "inputs" / "a.md").write_text("a", encoding="utf-8")
        (self.item / "instruction.txt").write_text("first instruction", encoding="utf-8")
        self.db = self.root / "store.sqlite3"
        self.s = store.Store(self.db)
        self.s.initialize()
        self.s.close()
        self.env = patch.dict(os.environ, {"V2S_STORE": "sqlite"})
        self.env.start()
        self.dbp = patch.object(W, "DB_PATH", self.db)
        self.dbp.start()

    def tearDown(self):
        self.dbp.stop()
        self.env.stop()
        self.tmp.cleanup()

    def status(self, state="queued", instruction="first instruction", **extra):
        return {"workflow": "B", "state": state, "stage": "ready",
                "output_type": "note", "output_file": "NOTE.md",
                "input_files": [{"name": "a.md", "sha256": "abc", "bytes": 1,
                                 "path": "inputs/a.md", "convert_status": "ok"}],
                "instruction": instruction, **extra}

    def test_flag(self):
        self.assertTrue(W.enabled())
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(W.enabled())

    def test_first_sync_creates_run(self):
        rid = W.sync_run(self.item, self.status())
        s = store.Store(self.db)
        self.assertEqual(s.get_run(rid)["state"], "queued")
        self.assertEqual(len(s.get_files(rid)), 1)
        s.close()

    def test_same_instruction_rerun_reuses_id(self):
        first = W.sync_run(self.item, self.status())
        again = W.sync_run(self.item, self.status(state="ready"))
        self.assertEqual(first, again)

    def test_new_instruction_creates_versioned_run(self):
        first = W.sync_run(self.item, self.status())
        (self.item / "instruction.txt").write_text("second instruction", encoding="utf-8")
        second = W.sync_run(self.item, self.status(instruction="second instruction"))
        self.assertNotEqual(first, second)
        s = store.Store(self.db)
        self.assertEqual(len(s.list_runs()), 2)
        self.assertEqual(s.get_run(second)["supersedes_run_id"], first)
        s.close()

    def test_new_version_keeps_the_old_deliverable_in_history(self):
        (self.item / "NOTE.md").write_text("old note", encoding="utf-8")
        first = W.sync_run(self.item, self.status(state="ready"))
        (self.item / "instruction.txt").write_text("second instruction", encoding="utf-8")
        W.sync_run(self.item, self.status(state="ready", instruction="second instruction"))
        s = store.Store(self.db)
        rows = s.get_files(first, "output")
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["relpath"].startswith("history/"))
        self.assertTrue(rows[0]["relpath"].endswith("/NOTE.md"))
        self.assertEqual((self.item / rows[0]["relpath"]).read_text(encoding="utf-8"),
                         "old note")
        s.close()

    def test_state_transitions_follow_the_table(self):
        rid = W.sync_run(self.item, self.status())
        W.sync_run(self.item, self.status(state="running"))
        W.sync_run(self.item, self.status(state="ready"))
        s = store.Store(self.db)
        self.assertEqual(s.get_run(rid)["state"], "ready")
        s.close()

    def test_set_state_writes_db_when_flag_is_on(self):
        st = V.set_state(self.item, "running", workflow="B")
        self.assertEqual(st["state"], "running")
        rid = W.current_run_id(self.item)
        s = store.Store(self.db)
        self.assertEqual(s.get_run(rid)["state"], "running")
        s.close()

    def test_soft_delete_marks_run_deleted(self):
        rid = W.sync_run(self.item, self.status(state="ready"))
        W.soft_delete(self.item)
        s = store.Store(self.db)
        self.assertTrue(s.get_run(rid)["deleted_at"])
        s.close()


if __name__ == "__main__":
    unittest.main()
