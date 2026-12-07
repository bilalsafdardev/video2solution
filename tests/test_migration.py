"""S4 step (b): migration folds legacy JSON registries into SQLite without deleting."""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import migrate_to_sqlite as M  # noqa: E402
import store  # noqa: E402


def fixture(root):
    lib, data = root / "library", root / "data"
    a = lib / "video-abc"
    (a / "inputs").mkdir(parents=True)
    (a / "inputs" / "one.md").write_text("one", encoding="utf-8")
    (a / "status.json").write_text(json.dumps({
        "workflow": "A", "video_id": "abc", "url": "https://www.youtube.com/watch?v=abc",
        "state": "done", "stage": "ready", "updated": "2026-11-01T00:00:00Z",
        "engine": "auto", "transcript_lang": "en", "group": "Nate Roast",
        "output_type": "guide", "output_file": "GUIDE.md"}), encoding="utf-8")
    (a / "instruction.txt").write_text("Summarize", encoding="utf-8")
    (a / "transcript.md").write_text("hello world", encoding="utf-8")
    (a / "GUIDE.md").write_text("guide", encoding="utf-8")

    b = lib / "files-xyz"
    (b / "inputs").mkdir(parents=True)
    (b / "inputs" / "two.md").write_text("two", encoding="utf-8")
    (b / "status.json").write_text(json.dumps({
        "workflow": "B", "state": "blueprint-ready", "stage": "ready",
        "updated": "2026-11-02T00:00:00Z", "instructions": "Compare files",
        "output_type": "note", "output_file": "NOTE.md"}), encoding="utf-8")

    data.mkdir(parents=True)
    (data / "documents.json").write_text(json.dumps({"documents": [{
        "id": "legacy01", "name": "old.md", "path": "documents/legacy01.md",
        "bytes": 3, "sha256": "hash-old", "owner": "files-xyz",
        "created": "2026-11-02T00:00:00Z", "removed": False}]}), encoding="utf-8")
    (data / "records.json").write_text(json.dumps({"records": [{
        "slug": "video-abc", "workflow": "A", "created": "2026-11-01T00:00:00Z",
        "instruction": "Summarize"}]}), encoding="utf-8")
    (data / "groups.json").write_text(json.dumps({"groups": [{
        "id": "nate-roast", "name": "Nate Roast", "kind": "video", "removed": False}]}),
        encoding="utf-8")
    (data / "documents").mkdir(exist_ok=True)
    (data / "documents" / "legacy01.md").write_text("old", encoding="utf-8")
    return lib, data


def snapshot(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib, self.data = fixture(self.root)
        self.db = self.root / "store.sqlite3"

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_writes_nothing(self):
        report = M.migrate(self.lib, self.data, self.db,
                           backups=self.root / "backups", apply=False)
        self.assertFalse(self.db.exists())
        self.assertFalse((self.root / "backups").exists())
        self.assertEqual(report["runs"], 2)

    def test_apply_creates_backup_before_writing_rows(self):
        report = M.migrate(self.lib, self.data, self.db,
                           backups=self.root / "backups", apply=True)
        backup = Path(report["backup"])
        self.assertTrue((backup / "library" / "video-abc" / "status.json").is_file())
        self.assertTrue((backup / "data" / "documents.json").is_file())
        self.assertTrue(self.db.exists())

    def test_two_runs_produce_the_same_rows(self):
        other = self.root / "second"
        olib, odata = fixture(other)
        M.migrate(self.lib, self.data, self.db, backups=self.root / "backups", apply=True)
        M.migrate(olib, odata, other / "store.sqlite3",
                  backups=other / "backups", apply=True)
        def rows(db):
            s = store.Store(db)
            out = {t: [dict(r) for r in s.conn.execute(f"SELECT * FROM {t}")]
                   for t in ("sources", "runs", "files", "groups", "group_members")}
            s.close()
            return out
        self.assertEqual(rows(self.db), rows(other / "store.sqlite3"))

    def test_no_source_file_is_modified(self):
        before = snapshot(self.root / "library") | snapshot(self.root / "data")
        M.migrate(self.lib, self.data, self.db,
                  backups=self.root / "backups", apply=True)
        after = snapshot(self.root / "library") | snapshot(self.root / "data")
        self.assertEqual(before, after)

    def test_legacy_a_and_b_documents_land_in_right_runs(self):
        M.migrate(self.lib, self.data, self.db,
                  backups=self.root / "backups", apply=True)
        s = store.Store(self.db)
        runs = {r["workflow"]: r for r in s.list_runs()}
        a = runs["A"]
        self.assertEqual(s.get_run(a["id"])["state"], "ready")
        b_files = s.get_files(runs["B"]["id"])
        self.assertTrue(any(f["name"] == "old.md" for f in b_files))
        self.assertTrue(any(f["name"] == "two.md" for f in b_files))
        s.close()

    def test_migration_is_idempotent(self):
        M.migrate(self.lib, self.data, self.db, backups=self.root / "backups", apply=True)
        M.migrate(self.lib, self.data, self.db, backups=self.root / "backups", apply=True)
        s = store.Store(self.db)
        self.assertEqual(len(s.list_runs()), 2)
        s.close()


if __name__ == "__main__":
    unittest.main()
