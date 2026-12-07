"""S4 step (e): retire legacy JSON registries recoverably, never destructively."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import retire_legacy as R  # noqa: E402
import store  # noqa: E402
from test_migration import fixture  # noqa: E402


class RetireLegacyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib, self.data = fixture(self.root)
        self.db = self.root / "store.sqlite3"
        self.backups = self.root / "backups" / "stamp"
        self.backups.mkdir(parents=True)
        s = store.Store(self.db)
        s.initialize()
        src = s.add_source("files", content_hash="fixture")
        s.add_run(source_id=src, workflow="B", instruction="i", output_type="note")
        s.close()
        self.trash = self.root / "trash"

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_moves_nothing(self):
        plan = R.run(self.data, self.db, self.backups, self.trash, apply=False)
        self.assertEqual(len(plan["files"]), 3)
        self.assertTrue((self.data / "documents.json").is_file())
        self.assertFalse(self.trash.exists())

    def test_refuses_without_backup(self):
        with self.assertRaises(R.NotEligible):
            R.run(self.data, self.db, self.root / "missing", self.trash, apply=True)

    def test_refuses_when_flag_is_off(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(R.NotEligible):
                R.run(self.data, self.db, self.backups, self.trash, apply=True)

    def test_apply_moves_registries_to_trash(self):
        with patch.dict(os.environ, {"V2S_STORE": "sqlite"}):
            plan = R.run(self.data, self.db, self.backups, self.trash, apply=True)
        self.assertFalse((self.data / "documents.json").exists())
        self.assertFalse((self.data / "groups.json").exists())
        self.assertFalse((self.data / "records.json").exists())
        moved = Path(plan["destination"])
        for name in ("documents.json", "groups.json", "records.json"):
            self.assertTrue((moved / name).is_file())


if __name__ == "__main__":
    unittest.main()
