import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import document_builder as DB  # noqa: E402
import pipeline  # noqa: E402


class DeliverableTypeTests(unittest.TestCase):
    def setUp(self):
        self.ai_enabled = DB.AI_ENABLED
        DB.AI_ENABLED = False
        self.tmp = tempfile.TemporaryDirectory()
        self.item = Path(self.tmp.name) / "item"
        self.item.mkdir()
        (self.item / "transcript.md").write_text(
            "[00:01] Purpose: help operators complete the setup.\n"
            "[00:02] Prerequisites: access to the project and source files.\n"
            "[00:03] First, inspect the current configuration.\n"
            "[00:04] Key insight: preserve the existing configuration unless required.\n"
            "[00:05] Success criteria: verify the setup with a test run.\n",
            encoding="utf-8",
        )

    def tearDown(self):
        DB.AI_ENABLED = self.ai_enabled
        self.tmp.cleanup()

    def build(self, output_type):
        return DB.build_meta(self.item, "Prepare the requested deliverable", [],
                             "AI agent", "A", output_type=output_type, allow_ai=False)

    def test_guide_has_prerequisites_numbered_steps_and_verification(self):
        text, meta = self.build(DB.GUIDE)
        self.assertEqual(meta["output_type"], DB.GUIDE)
        self.assertIn("## Prerequisites", text)
        self.assertRegex(text, r"(?m)^### Step 1:")
        self.assertIn("## Verification", text)
        self.assertTrue(DB.is_complete(text, DB.GUIDE))

    def test_directive_uses_normative_must_and_should(self):
        text, meta = self.build(DB.DIRECTIVE)
        self.assertEqual(meta["output_type"], DB.DIRECTIVE)
        self.assertIn("## Policy", text)
        self.assertIn("## Requirements", text)
        self.assertIn("MUST:", text)
        self.assertIn("SHOULD:", text)
        self.assertTrue(DB.is_complete(text, DB.DIRECTIVE))

    def test_note_keeps_source_citations_with_takeaways(self):
        text, meta = self.build(DB.NOTE)
        self.assertEqual(meta["output_type"], DB.NOTE)
        self.assertIn("## Key takeaways", text)
        self.assertIn("transcript, line 4", text)
        self.assertNotRegex(text, r"\[\s*(?:\d{1,2}:)?\d{1,2}:\d{2}\s*\]")
        self.assertIn("## Source references", text)
        self.assertTrue(DB.is_complete(text, DB.NOTE))

    def test_prompt_contains_system_and_user_pair(self):
        text, meta = self.build(DB.PROMPT)
        self.assertEqual(meta["output_type"], DB.PROMPT)
        self.assertIn("## System", text)
        self.assertIn("## User", text)
        self.assertTrue(DB.is_complete(text, DB.PROMPT))

    def test_ai_rewrites_verbatim_source_and_removes_timecodes(self):
        source_line = (
            "Operators should review weekly sales before ordering replacement stock for next week."
        )
        (self.item / "transcript.md").write_text(
            f"[00:01] {source_line}\n", encoding="utf-8"
        )
        copied = (
            "# Weekly Stock Guide\n\n## Purpose\n- " + source_line + "\n\n"
            "## Prerequisites\n- Sales records\n\n## Steps\n"
            "### Step 1: Review sales\n\n## Verification\n- Confirm stock levels\n"
        )
        rewritten = (
            "# Weekly Stock Guide\n\n## Purpose\n"
            "- Use recent demand to plan the next replenishment cycle.\n\n"
            "## Prerequisites\n- Recent sales records\n\n## Steps\n"
            "### Step 1: Compare demand with available stock\n\n"
            "## Verification\n- Confirm the reorder plan matches current needs.\n"
            "## Sources\n- [transcript, line 1]\n"
        )
        with patch.object(DB, "ai_available", return_value=True), \
             patch.object(DB.ai_client, "complete", side_effect=[copied, rewritten]) as complete:
            text, meta = DB.build_meta(
                self.item, "Write a guide", [], "AI agent", "A", output_type=DB.GUIDE
            )
        self.assertEqual(meta["engine"], "ai")
        self.assertEqual(complete.call_count, 2)
        self.assertIn("QUALITY REPAIR", complete.call_args.args[0])
        self.assertNotIn(source_line, text)
        self.assertNotRegex(text, r"\[\s*(?:\d{1,2}:)?\d{1,2}:\d{2}\s*\]")
        self.assertIn("[transcript, line 1]", text)

    def test_final_deliverable_requires_configured_ai(self):
        with patch.object(DB, "ai_available", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "AI synthesis is required"):
                DB.build_meta(
                    self.item, "Write a guide", [], "AI agent", "A",
                    output_type=DB.GUIDE,
                )

    def test_nested_bullet_markers_are_flattened(self):
        raw = "# T\n\n- - Lesson 1. Collect receipts\n- • Use scoped keys\n\n## Sources\n- [transcript, line 1]\n"
        out = DB._normalize(raw)
        self.assertNotIn("- -", out)
        self.assertIn("- Lesson 1. Collect receipts", out)
        self.assertIn("- Use scoped keys", out)

    def test_repeated_truncation_falls_back_for_any_type(self):
        """finish_reason=length on every attempt still delivers a grounded document."""
        err = DB.ai_client.AIError(
            "truncated", retryable=False, provider="groq", status=200, truncated=True)
        with patch.object(DB, "ai_available", return_value=True), \
             patch.object(DB.ai_client, "complete", side_effect=[err, err, err]) as complete:
            text, meta = DB.build_meta(
                self.item, "Write a guide", [], "AI agent", "A", output_type=DB.GUIDE
            )
        self.assertEqual(complete.call_count, 3)
        self.assertEqual(meta["engine"], "rule-fallback")
        self.assertIn("## Prerequisites", text)
        self.assertTrue(DB.is_complete(text, DB.GUIDE))

    def test_pipeline_writes_selected_artifact_name(self):
        with patch.object(DB, "AI_ENABLED", False):
            result = pipeline.build_prompt(
                self.item, "Prepare the requested deliverable", [],
                "AI agent", output_type=DB.NOTE, allow_ai=False,
            )
        self.assertEqual(result["output_file"], "NOTE.md")
        self.assertTrue((self.item / "NOTE.md").is_file())
        self.assertFalse((self.item / "PROMPT.md").exists())

    def test_unsupported_output_type_is_rejected(self):
        with self.assertRaises(ValueError):
            self.build("unknown")


if __name__ == "__main__":
    unittest.main()
