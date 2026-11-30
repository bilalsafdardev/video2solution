"""S5: provenance fields and evidence_mode setting."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import document_builder as DB  # noqa: E402
import pipeline as P  # noqa: E402


class ProvenanceTests(unittest.TestCase):
    def test_prompt_version_constant_exists(self):
        self.assertTrue(DB.PROMPT_VERSION)

    def test_front_matter_carries_provenance(self):
        prov = {"provider": "groq", "model": "openai/gpt-oss-120b",
                "prompt_version": DB.PROMPT_VERSION, "evidence_mode": "heuristic",
                "source_sha256": "abc123"}
        text = DB._front_matter("Note", DB.NOTE, "AI agent", "B", [],
                                provenance=prov)
        for key in ("provider", "model", "prompt_version", "evidence_mode", "source_sha256"):
            self.assertIn(f"{key}:", text)

    def test_evidence_mode_defaults_to_heuristic(self):
        self.assertEqual(DB.normalize_evidence_mode(None), "heuristic")
        self.assertEqual(DB.normalize_evidence_mode("full"), "full")
        self.assertEqual(DB.normalize_evidence_mode("mapreduce"), "mapreduce")

    def test_invalid_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            DB.normalize_evidence_mode("magic")

    def test_full_mode_uses_whole_source_when_it_fits(self):
        text = "A short public-domain sentence. Another one follows it."
        brief = DB._whole_source_brief(text, [], DB.INPUT_BUDGET)
        self.assertIn("A short public-domain sentence.", brief)
        self.assertIn("[transcript, line 1]", brief)

    def test_full_mode_falls_back_when_source_exceeds_budget(self):
        mode, used_full = DB.resolve_evidence_mode(
            "full", "x" * 200_000, [], DB.INPUT_BUDGET)
        self.assertEqual(mode, "heuristic")
        self.assertFalse(used_full)

    def test_build_result_forwards_provenance(self):
        meta = {"intent": DB.NOTE, "engine": "ai",
                "provider": "groq", "model": "openai/gpt-oss-120b",
                "prompt_version": DB.PROMPT_VERSION, "evidence_mode": "heuristic",
                "source_sha256": "abc123"}
        row = P._build_result(meta)
        for key in ("provider", "model", "prompt_version", "evidence_mode", "source_sha256"):
            self.assertIn(key, row)


if __name__ == "__main__":
    unittest.main()
