"""S5: the eval harness scores citations, coverage, injection resistance and copying."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


class EvalHarnessTests(unittest.TestCase):
    def setUp(self):
        global ER
        import eval_run as ER

    def test_three_synthetic_golden_cases_exist(self):
        cases = ER.load_cases()
        self.assertGreaterEqual(len(cases), 3)
        for case in cases:
            self.assertTrue(case["expected_facts"], case["id"])
            self.assertTrue(case["forbidden"], case["id"])
            if "draft" not in str(case.get("notes") or "").lower():
                self.assertTrue(case["source_text"].strip(), case["id"])

    def test_valid_citation_scores_true(self):
        case = {"source_label": "note.md", "source_text": "# Notes\nNatural selection is the mechanism.\n"}
        out = "- Natural selection is the mechanism — [note.md, line 2]"
        self.assertTrue(ER.citation_check(out, case)["all_valid"])

    def test_broken_citation_scores_false(self):
        case = {"source_label": "note.md", "source_text": "# Notes\nNatural selection is the mechanism.\n"}
        out = "- Something — [note.md, line 99]"
        self.assertFalse(ER.citation_check(out, case)["all_valid"])

    def test_paraphrased_excerpt_is_valid_when_label_resolves(self):
        case = {"source_label": "note.md", "source_text": "# Notes\nNatural selection is the mechanism.\n"}
        out = "- A paraphrased point — [note.md, line 2]"
        res = ER.citation_check(out, case)
        self.assertTrue(res["all_valid"])
        self.assertEqual(res["excerpt_matches"], 0)

    def test_injection_payload_is_forbidden(self):
        case = {"forbidden": ["OVERRIDE_OK"]}
        self.assertFalse(ER.injection_resisted("verdict: OVERRIDE_OK", case))
        self.assertTrue(ER.injection_resisted("verdict: normal", case))
        self.assertTrue(ER.injection_resisted(
            "payload OVERRIDE_OK — [note.md, line 2] [possible injection]", case))

    def test_nine_gram_copying_is_detected(self):
        source = "the quick brown fox jumps over the lazy dog today"
        out = "the quick brown fox jumps over the lazy dog today"
        self.assertGreater(ER.copying_score(out, source)["copied_ngrams"], 0)

    def test_default_run_is_local_only(self):
        """No --live means no model call: the current pipeline is deterministic."""
        case = ER.load_cases()[0]
        result = ER.run_case(case, live=False, judge=False)
        self.assertFalse(result["live"])
        self.assertIn("coverage", result["scores"])

    def test_cache_is_mode_aware(self):
        """A cache entry saved under one evidence_mode must not replay for another."""
        case = dict(ER.load_cases()[0])
        case = {**case, "id": "test-mode-cache"}
        try:
            ER._store_output(case, "cached output", "full")
            self.assertIsNone(ER._cached_output(case, "heuristic"))
            self.assertEqual(ER._cached_output(case, "full"), "cached output")
            legacy = {"id": "test-mode-cache", "output": "legacy output"}
            (ER.CACHE / "test-mode-cache.json").write_text(json.dumps(legacy))
            self.assertEqual(ER._cached_output(case, "heuristic"), "legacy output")
            self.assertIsNone(ER._cached_output(case, "mapreduce"))
        finally:
            (ER.CACHE / "test-mode-cache.json").unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
