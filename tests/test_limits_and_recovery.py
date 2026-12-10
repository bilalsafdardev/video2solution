import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ai_client  # noqa: E402
import document_builder as DB  # noqa: E402
import ingest  # noqa: E402
import pipeline  # noqa: E402
import vslib as V  # noqa: E402


class TruncationTests(unittest.TestCase):
    def setUp(self):
        self._budget = ai_client.TPM_BUDGET
        ai_client.TPM_BUDGET = 10 ** 9
        ai_client._rate_window.clear()

    def tearDown(self):
        ai_client.TPM_BUDGET = self._budget
        ai_client._rate_window.clear()

    def _item(self, tmp):
        item = Path(tmp) / "item"
        item.mkdir()
        (item / "transcript.md").write_text("[00:01] Purpose: demo.\n", encoding="utf-8")
        return item

    def test_finish_reason_length_is_reported_as_truncated(self):
        data = {"choices": [{"message": {"content": "# Doc"}, "finish_reason": "length"}]}
        with patch.object(ai_client, "_key", return_value="k"), \
             patch.object(ai_client, "_post_json", return_value=(200, data, 10)), \
             patch.object(ai_client, "_log"):
            with self.assertRaises(ai_client.AIError) as ctx:
                ai_client.groq_complete("p")
        self.assertTrue(ctx.exception.truncated)
        self.assertFalse(ctx.exception.retryable)

    def test_truncated_output_retries_once_with_compact_cap(self):
        calls = []

        def fake(prompt, system=None, model=None, max_tokens=2048):
            calls.append(max_tokens)
            if len(calls) == 1:
                raise ai_client.AIError("truncated", retryable=False, truncated=True)
            return (
                "# Doc\n\n## Purpose\n- grounded\n\n## Prerequisites\n- source evidence\n\n"
                "## Steps\n### Step 1: Verify\n- grounded\n\n## Verification\n- confirm result\n"
            )

        with tempfile.TemporaryDirectory() as tmp:
            item = self._item(tmp)
            with patch.object(DB, "ai_available", return_value=True), \
                 patch.object(DB.ai_client, "complete", side_effect=fake):
                doc, meta = DB.build_meta(item, "Write a guide", [], "AI agent", "A")
        self.assertEqual(meta["engine"], "ai")
        self.assertEqual(calls[0], 2048)
        self.assertLessEqual(calls[1], 900)

    def test_repeated_truncation_falls_back_to_grounded_rule_document(self):
        """P3: after retries are exhausted the run delivers a rule-based grounded
        document (engine=rule-fallback) instead of failing the whole run."""
        def fake(prompt, system=None, model=None, max_tokens=2048):
            raise ai_client.AIError("truncated", retryable=False, truncated=True)

        with tempfile.TemporaryDirectory() as tmp:
            item = self._item(tmp)
            with patch.object(DB, "ai_available", return_value=True), \
                 patch.object(DB.ai_client, "complete", side_effect=fake):
                doc, meta = DB.build_meta(item, "Write a guide", [], "AI agent", "A")
        self.assertEqual(meta["engine"], "rule-fallback")
        self.assertIn("## Prerequisites", doc)


class AtomicWriteTests(unittest.TestCase):
    def test_atomic_write_text_replaces_and_leaves_no_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "PROMPT.md"
            V.atomic_write_text(p, "first\n")
            V.atomic_write_text(p, "second\n")
            self.assertEqual(p.read_text(encoding="utf-8"), "second\n")
            self.assertEqual([x for x in Path(tmp).iterdir() if x.suffix == ".tmp"], [])

    def test_failed_replace_keeps_previous_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "PROMPT.md"
            V.atomic_write_text(p, "good\n")
            with patch.object(V.os, "replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    V.atomic_write_text(p, "partial\n")
            self.assertEqual(p.read_text(encoding="utf-8"), "good\n")
            self.assertEqual([x for x in Path(tmp).iterdir() if x.suffix == ".tmp"], [])

    def test_completion_gate_rejects_incomplete_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            (item / "transcript.md").write_text("[00:01] Purpose: demo.\n", encoding="utf-8")
            with patch.object(pipeline.DB, "build_meta",
                              return_value=("# broken", {"engine": "rule", "intent": "guide"})):
                with self.assertRaises(RuntimeError):
                    pipeline.build_prompt(item, "Write a guide", [], "AI agent", "A")
            self.assertFalse((item / "PROMPT.md").exists())


class PartialTranscriptTests(unittest.TestCase):
    def test_chunk_failure_writes_no_transcript_and_keeps_old(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            library = tmpdir / "library"
            library.mkdir()
            item = library / "old-item"
            item.mkdir()
            old = "---\nold: true\n---\n\n# Old\n"
            (item / "transcript.md").write_text(old, encoding="utf-8")
            meta = {"id": "vidX", "title": "Old", "duration": 100}

            def fake_download(url, tmp):
                (Path(tmp) / "src.m4a").write_bytes(b"x")
                return Path(tmp) / "src.m4a"

            def boom(endpoint, audio_path, key):
                raise ingest.IngestError("chunk 2 failed", retryable=True)

            with patch.object(ingest.V, "find_by_video_id", return_value=item), \
                 patch.object(ingest, "yt_meta", return_value=meta), \
                 patch.object(ingest, "download_audio", side_effect=fake_download), \
                 patch.object(ingest, "groq_post", side_effect=boom):
                res = ingest.ingest_single("https://youtube.com/watch?v=vidX", library,
                                           engine="groq", instructions="t")
            self.assertFalse(res.get("ok"))
            self.assertEqual((item / "transcript.md").read_text(encoding="utf-8"), old)


class PacingTests(unittest.TestCase):
    def test_groq_post_paces_calls(self):
        clock = {"t": 0.0}

        def mono():
            return clock["t"]

        def sleep(s):
            clock["t"] += s

        payload = json.dumps({"language": "english",
                              "segments": [{"start": 0, "text": "hi"}]}).encode()

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return payload

        with patch.object(ingest, "_LAST_GROQ", [0.0]), \
             patch.object(ingest.time, "monotonic", mono), \
             patch.object(ingest.time, "sleep", sleep), \
             patch.object(ingest.urllib.request, "urlopen", return_value=FakeResp()):
            with tempfile.TemporaryDirectory() as tmp:
                audio = Path(tmp) / "a.m4a"
                audio.write_bytes(b"x")
                ingest.groq_post("transcriptions", audio, "k")
                ingest.groq_post("transcriptions", audio, "k")
        self.assertGreaterEqual(clock["t"], ingest.MIN_GROQ_GAP)


if __name__ == "__main__":
    unittest.main()
