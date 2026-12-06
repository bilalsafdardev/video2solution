"""P0: one canonical run state; legacy values are read-only aliases."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import vslib as V  # noqa: E402


class StateVocabularyTests(unittest.TestCase):
    def test_canonical_states_are_the_s4_enum(self):
        self.assertEqual(V.STATES, ["queued", "running", "ready", "failed", "cancelled"])
        self.assertEqual(V.DONE_STATES, {"ready"})

    def test_dead_states_are_not_advertised(self):
        for dead in ("building", "verifying", "done", "archived"):
            self.assertNotIn(dead, V.STATES, dead)

    def test_legacy_states_map_on_read(self):
        cases = {
            "ingesting": "running",
            "understanding": "running",
            "blueprint-ready": "ready",
            "removed": "cancelled",
        }
        for old, new in cases.items():
            self.assertEqual(V.canonical_state(old), new, old)
            self.assertEqual(V.effective_state({"state": old}), new, old)

    def test_stage_only_files_derive_a_state(self):
        self.assertEqual(V.effective_state({"stage": "prompting"}), "running")
        self.assertEqual(V.effective_state({"stage": "ready"}), "ready")
        self.assertEqual(V.effective_state({}), "queued")

    def test_is_done_reads_old_and_new_files(self):
        self.assertTrue(V.is_done({"state": "ready"}))
        self.assertTrue(V.is_done({"state": "blueprint-ready"}))
        self.assertFalse(V.is_done({"state": "running"}))
        self.assertFalse(V.is_done({"stage": "prompting"}))

    def test_set_state_never_writes_a_legacy_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp)
            V.set_state(item, "blueprint-ready", stage="ready")
            data = json.loads((item / "status.json").read_text(encoding="utf-8"))
            self.assertEqual(data["state"], "ready")
            self.assertEqual(data["history"][-1]["state"], "ready")


if __name__ == "__main__":
    unittest.main()
