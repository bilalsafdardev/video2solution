"""Workflow B input bundles: one run input, not many library documents."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bundles as U  # noqa: E402  # type: ignore
import vslib as V    # noqa: E402  # type: ignore


class BundleTests(unittest.TestCase):
    def test_store_copies_uploads_into_one_run_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "notes.txt"
            source.write_text("hello bundle", encoding="utf-8")
            item = root / "run"
            item.mkdir()

            entries = U.store(item, [str(source)])

            self.assertEqual(len(entries), 1)
            self.assertTrue((item / "inputs" / "notes.txt").is_file())
            self.assertEqual(entries[0]["name"], "notes.txt")
            self.assertTrue(entries[0]["sha256"])
            self.assertFalse((root / "documents.json").exists())

    def test_duplicate_lookup_uses_bundle_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            item = root / "run"
            item.mkdir()
            V.set_state(item, "ready", workflow="B", bundle="documents",
                        input_files=[{"name": "a.txt", "sha256": "abc123"}])

            hit = U.find_duplicate(root, {"abc123"})

            self.assertEqual(hit["slug"], "run")
            self.assertEqual(hit["files"][0]["name"], "a.txt")

    def test_title_comes_from_instruction_context(self):
        self.assertEqual(U.title_for("Write a guide to set up a Hermes vault"),
                         "Set up a Hermes vault")
        self.assertEqual(U.title_for("  "), "Files only run")


if __name__ == "__main__":
    unittest.main()
