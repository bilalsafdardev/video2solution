"""S4 step (c): DB-backed read paths must match the legacy responses on a copy."""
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

import compare_stores as C  # noqa: E402
import migrate_to_sqlite as M  # noqa: E402
import readstore as R  # noqa: E402
import vslib as V  # noqa: E402
from test_migration import fixture  # noqa: E402


class ReadStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib, self.data = fixture(self.root)
        self.db = self.root / "store.sqlite3"
        M.migrate(self.lib, self.data, self.db,
                  backups=self.root / "backups", apply=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_flag_defaults_off_and_enables_with_env(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(R.enabled())
        with patch.dict(os.environ, {"V2S_STORE": "sqlite"}):
            self.assertTrue(R.enabled())

    def test_library_rows_match_legacy_shape(self):
        db_rows = {r["slug"]: r for r in R.library_rows(self.lib, self.db)}
        for row in V.list_items(self.lib):
            self.assertIn(row["slug"], db_rows)
            got = db_rows[row["slug"]]
            for key in ("slug", "workflow", "output_type", "url"):
                self.assertEqual(got[key], row[key], key)
            self.assertIn(got["state"], ("queued", "running", "ready", "failed", "cancelled"))

    def test_item_info_matches_legacy_values(self):
        for slug in ("video-abc", "files-xyz"):
            info = R.item_info(self.lib, self.data, self.db, slug)
            status = V.load_status(self.lib / slug)
            self.assertEqual(info["workflow"], status["workflow"])
            self.assertEqual(info["state"], "ready")
            self.assertTrue(any(f["name"] == "GUIDE.md" for f in info["files"])
                            == (slug == "video-abc"))

    def test_output_and_file_resolve_from_db(self):
        self.assertEqual(R.output_text(self.lib, self.db, "video-abc", "transcript.md"),
                         "hello world")
        self.assertEqual(R.file_path(self.lib, self.db, "video-abc", "inputs/one.md").name,
                         "one.md")

    def test_legacy_document_downloads_through_db_mapping(self):
        # Legacy B runs list a document as inputs/<name> but store it in data/.
        path = R.file_path(self.lib, self.db, "files-xyz", "inputs/old.md")
        self.assertIsNotNone(path)
        self.assertEqual(path, (self.root / "data" / "documents" / "legacy01.md").resolve())

    def test_input_hashes_feed_duplicate_detection(self):
        hashes = R.input_hashes("files-xyz", db=self.db)
        self.assertIn({"name": "old.md", "sha256": "hash-old"}, hashes)

    def test_versions_list_every_run_for_a_slug(self):
        versions = R.item_info(self.lib, self.data, self.db, "files-xyz")["versions"]
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["version"], 1)

    def test_comparison_reports_every_route(self):
        report = C.compare(self.lib, self.data, self.db)
        self.assertEqual(report["routes_checked"], 5)
        self.assertIsInstance(report["differences"], list)
        self.assertEqual(len(report["routes"]), 5)

    def test_comparison_writes_a_readable_report(self):
        out = self.root / "diff.json"
        report = C.compare(self.lib, self.data, self.db, out=out)
        self.assertTrue(out.is_file())
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["routes_checked"],
                         report["routes_checked"])


if __name__ == "__main__":
    unittest.main()
