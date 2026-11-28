#!/usr/bin/env python3
"""Regressions for the documented provider-limit fixes."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ai_client  # noqa: E402
import document_builder as DB  # noqa: E402
import ingest  # noqa: E402
import rate_limit  # noqa: E402


class AudioCapTests(unittest.TestCase):
    def test_audio_chunk_cap_is_below_the_decimal_upload_limit(self):
        # Groq's free tier documents 25,000,000 bytes; 24 MiB is 25,165,824.
        self.assertLess(ingest.MAX_CHUNK_BYTES, 25_000_000)


class TranslationResumeTests(unittest.TestCase):
    def test_large_translation_chunks_and_resumes_from_saved_progress(self):
        lines = [(float(i), f"line {i} " + "word " * 12) for i in range(2000)]
        calls = []

        def fake(text):
            calls.append(text)
            return "\n".join(
                f"[[{int(m.group(1))}]]translated {int(m.group(1))}"
                for m in re.finditer(r"\[\[(\d+)\]\]", text))

        with tempfile.TemporaryDirectory() as td:
            item = Path(td)
            with mock.patch.object(ingest, "_ai_translate", side_effect=fake), \
                    mock.patch.object(ingest, "TRANS_GAP", 0):
                first, lang, kind = ingest.translate_lines(lines, "ar", item=item)
                call_count = len(calls)
                second, lang2, kind2 = ingest.translate_lines(lines, "ar", item=item)
            progress = list((item / ingest.TRANS_DIR).glob("*.json"))

        self.assertEqual(lang, "en")
        self.assertEqual(kind, "captions-translated")
        self.assertEqual(first, second)
        self.assertGreater(call_count, 1, "large translation must be chunked")
        self.assertEqual(len(calls), call_count, "resume must not re-translate chunks")
        self.assertTrue(progress, "translation progress should be saved")

    def test_changed_source_invalidates_translation_progress(self):
        lines = [(0.0, "A long first sentence about the topic"),
                 (1.0, "A long second sentence about another topic")]

        def fake(text):
            return "\n".join(
                f"[[{int(m.group(1))}]]Translated sentence number {int(m.group(1))} with enough words to pass the gate"
                for m in re.finditer(r"\[\[(\d+)\]\]", text))

        with tempfile.TemporaryDirectory() as td:
            item = Path(td)
            with mock.patch.object(ingest, "_ai_translate", side_effect=fake), \
                    mock.patch.object(ingest, "TRANS_GAP", 0):
                ingest.translate_lines(lines, "ar", item=item)
                ingest.translate_lines([(0.0, "a"), (1.0, "CHANGED")], "ar", item=item)
            manifest = next((item / ingest.TRANS_DIR).glob("*.json"))
            sig = json.loads(manifest.read_text())["sig"]

        self.assertNotEqual(sig, ingest._translation_sig(lines, "ar", "captions"))


class BudgetFitTests(unittest.TestCase):
    VALID_DOC = (
        "# Demo\n\n## Purpose\n- grounded\n\n## Goal\n- grounded\n\n"
        "## Prerequisites\n- none\n\n## Steps\n### Step 1: Verify\n- do it\n\n"
        "## Rules / Guidelines\n- keep it\n\n## Caveats\n- none\n\n"
        "## Ideas / Options\n- none\n\n## Verification\n- check\n\n"
        "## Sources\n- transcript\n")

    def setUp(self):
        self._budget = ai_client.TPM_BUDGET
        ai_client._rate_window.clear()

    def tearDown(self):
        ai_client.TPM_BUDGET = self._budget
        ai_client._rate_window.clear()

    def _item(self, tmp):
        item = Path(tmp) / "item"
        item.mkdir()
        (item / "transcript.md").write_text(
            "[00:01] Purpose: demo.\n[00:02] Steps: verify the result.\n", encoding="utf-8")
        return item

    def _docs(self):
        rows = []
        for section in ("Purpose", "Steps", "Constraints", "Insights", "Ideas", "Success criteria"):
            for i in range(12):
                rows.append(f"### {section}\n- relevant fact {section} number {i} "
                            f"[transcript, line {i + 1}]")
        return [("notes.txt", "\n".join(rows))]

    def test_request_budget_reports_input_and_output_separately(self):
        budget = ai_client.request_budget("x" * 350, "sys", max_tokens=2048)
        self.assertIn("input_tokens", budget)
        self.assertIn("output_reserve", budget)
        self.assertEqual(budget["output_reserve"], 2048)
        self.assertLess(budget["input_tokens"], 200)

    def test_oversized_request_rejection_names_both_numbers(self):
        ai_client.TPM_BUDGET = 100
        with self.assertRaises(ai_client.AIError) as ctx:
            ai_client._reserve("x" * 1000, "sys", max_tokens=2048)
        message = str(ctx.exception)
        self.assertIn("input estimate", message)
        self.assertIn("output reserve", message)

    def test_evidence_brief_is_compressed_to_fit_the_budget(self):
        ai_client.TPM_BUDGET = 1600
        calls = []

        def fake(prompt, system=None, model=None, max_tokens=2048):
            calls.append((prompt, max_tokens))
            return self.VALID_DOC

        with tempfile.TemporaryDirectory() as tmp:
            item = self._item(tmp)
            with mock.patch.object(DB, "ai_available", return_value=True), \
                    mock.patch.object(DB.ai_client, "complete", side_effect=fake):
                doc, meta = DB.build_meta(item, "Write a guide", self._docs(),
                                          "AI agent", "A")
        self.assertTrue(doc.startswith("---\n"))
        self.assertGreater(meta.get("evidence_omitted", 0), 0,
                           "low-relevance evidence should be dropped to fit")
        self.assertIn("evidence omitted", calls[0][0].lower())

    def test_truncation_retry_does_not_exceed_the_remaining_budget(self):
        ai_client.TPM_BUDGET = 2400
        caps = []

        def fake(prompt, system=None, model=None, max_tokens=2048):
            caps.append(max_tokens)
            if len(caps) == 1:
                raise ai_client.AIError("truncated", retryable=False, truncated=True)
            return self.VALID_DOC

        with tempfile.TemporaryDirectory() as tmp:
            item = self._item(tmp)
            with mock.patch.object(DB, "ai_available", return_value=True), \
                    mock.patch.object(DB.ai_client, "complete", side_effect=fake):
                DB.build_meta(item, "Write a guide", self._docs(), "AI agent", "A")
        self.assertEqual(len(caps), 2)
        self.assertLess(caps[1], 4096, "no blind doubling when the retry would overflow")

    def test_output_reserve_shrinks_to_the_available_budget(self):
        ai_client.TPM_BUDGET = 1000
        caps = []

        def fake(prompt, system=None, model=None, max_tokens=2048):
            caps.append(max_tokens)
            return self.VALID_DOC

        with tempfile.TemporaryDirectory() as tmp:
            item = self._item(tmp)
            with mock.patch.object(DB, "ai_available", return_value=True), \
                    mock.patch.object(DB.ai_client, "complete", side_effect=fake):
                DB.build_meta(item, "Write a guide", [], "AI agent", "A")
        self.assertLess(caps[0], 2048, "output reserve must fit the remaining budget")
        self.assertGreaterEqual(caps[0], 128)


class EvidenceSelectionTests(unittest.TestCase):
    def test_flat_brief_prefers_relevant_evidence_over_source_order(self):
        extraction = (
            "### Purpose\n"
            "- important kubernetes deployment rule [transcript, line 1]\n"
            + "".join(f"- unrelated cooking recipe step {i} [transcript, line {i + 2}]\n"
                      for i in range(20)))
        brief = DB._brief(extraction, limit=4000, instruction="kubernetes deployment")
        self.assertIn("kubernetes", brief)
        self.assertLess(brief.count("cooking recipe"), 20)
        self.assertIn("evidence omitted", brief.lower())


class SharedRateLimitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = str(Path(self.tmp.name) / "state.json")
        self.env = mock.patch.dict(os.environ, {
            "V2S_RATE_STATE": self.state, "V2S_SHARED_RATE": "1"})
        self.env.start()
        import rate_limit
        self.rl = rate_limit
        self.rl.reset()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_two_processes_share_one_request_budget(self):
        code = ("import sys; sys.path.insert(0, %r); import rate_limit; "
                "rate_limit.reserve('groq_text', tokens=10, rpm=1, tpm=10000, "
                "max_wait=0.2); print('reserved')" % str(ROOT / "scripts"))
        env = dict(os.environ)
        first = subprocess.run([sys.executable, "-c", code], env=env,
                               capture_output=True, text=True)
        second = subprocess.run([sys.executable, "-c", code], env=env,
                                capture_output=True, text=True)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertNotEqual(second.returncode, 0,
                            "a second process must see the first process's request")

    def test_retry_after_cooldown_blocks_other_processes(self):
        self.rl.note_rate_limit("groq_text", "2")
        with self.assertRaises(self.rl.RateLimitError):
            self.rl.reserve("groq_text", tokens=10, rpm=100, tpm=10000, max_wait=0.2)

    def test_text_client_reserves_through_the_shared_limiter(self):
        with mock.patch.object(ai_client.rate_limit, "reserve") as reserve:
            ai_client._reserve("prompt", "system", 100)
        reserve.assert_called_once()
        self.assertGreater(reserve.call_args.kwargs["tokens"], 0)
        self.assertGreater(reserve.call_args.kwargs["rpm"], 0)

    def test_audio_call_reserves_audio_seconds(self):
        payload = json.dumps({"text": "hi", "segments": []}).encode()

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return payload

        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "a.m4a"
            audio.write_bytes(b"x")
            with mock.patch.object(ingest.rate_limit, "reserve") as reserve, \
                    mock.patch.object(ingest.urllib.request, "urlopen",
                                      return_value=FakeResp()):
                ingest.groq_post("transcriptions", audio, "key")
        reserve.assert_called_once()
        self.assertEqual(reserve.call_args.kwargs["kind"], "groq_audio")
        self.assertGreaterEqual(reserve.call_args.kwargs["seconds"], 0)


class FallbackIndependenceTests(unittest.TestCase):
    def test_oversized_groq_request_still_reaches_openrouter(self):
        oversized = ai_client.AIError(
            "request too large: input estimate (200 tokens) + output reserve (2048 tokens) "
            "exceeds configured TPM_BUDGET (6000)", retryable=False, provider="groq")
        with mock.patch.object(ai_client, "_reserve", side_effect=[oversized, None]), \
                mock.patch.object(ai_client, "groq_complete"), \
                mock.patch.object(ai_client, "openrouter_complete",
                                  return_value="fallback-ok") as orb, \
                mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            self.assertEqual(ai_client.complete("x" * 700), "fallback-ok")
        orb.assert_called_once()

    def test_groq_cooldown_does_not_block_openrouter(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"V2S_SHARED_RATE": "1",
                   "V2S_RATE_STATE": str(Path(tmp) / "state.json"),
                   "OPENROUTER_API_KEY": "test-key"}
            with mock.patch.dict(os.environ, env):
                import rate_limit
                rate_limit.reset()
                rate_limit.note_rate_limit("groq_text", "60")
                err = ai_client.AIError("Groq rate limit (429)", retryable=True,
                                        provider="groq", status=429)
                with mock.patch.object(ai_client, "groq_complete", side_effect=err), \
                        mock.patch.object(ai_client, "openrouter_complete",
                                          return_value="fallback-ok") as orb:
                    self.assertEqual(ai_client.complete("p"), "fallback-ok")
                orb.assert_called_once()


class TimeoutStageTests(unittest.TestCase):
    def test_timeout_error_names_the_failing_stage(self):
        cmd = ["yt-dlp", "-J", "--skip-download", "http://y"]
        with mock.patch.object(ingest.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(cmd=cmd, timeout=90)):
            with self.assertRaisesRegex(ingest.IngestError, "metadata fetch"):
                ingest.yt_meta("http://y")


class QualityRepairTests(unittest.TestCase):
    SOURCE = ("Operators should review weekly sales before ordering replacement "
              "stock for next week.")

    def setUp(self):
        self._budget = ai_client.TPM_BUDGET
        ai_client.TPM_BUDGET = 10 ** 9
        ai_client._rate_window.clear()

    def tearDown(self):
        ai_client.TPM_BUDGET = self._budget
        ai_client._rate_window.clear()

    def test_repair_prompt_names_the_exact_copied_phrase(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            (item / "transcript.md").write_text(
                f"[00:01] {self.SOURCE}\n", encoding="utf-8")
            copied = (
                "# Demo\n\n## Purpose\n- " + self.SOURCE + "\n\n"
                "## Goal\n- grounded\n\n## Prerequisites\n- none\n\n## Steps\n"
                "### Step 1: Verify\n- do it\n\n## Rules / Guidelines\n- keep it\n\n"
                "## Caveats\n- none\n\n## Ideas / Options\n- none\n\n"
                "## Verification\n- check\n\n## Sources\n- [transcript, line 1]\n")
            rewritten = copied.replace(self.SOURCE, "Plan replenishment from recent demand signals.")
            prompts = []

            def fake(prompt, system=None, model=None, max_tokens=2048):
                prompts.append(prompt)
                return copied if len(prompts) == 1 else rewritten

            with mock.patch.object(DB, "ai_available", return_value=True), \
                    mock.patch.object(DB.ai_client, "complete", side_effect=fake):
                DB.build_meta(item, "Write a guide", [], "AI agent", "A")
        self.assertEqual(len(prompts), 2)
        self.assertIn("QUALITY REPAIR", prompts[1])
        self.assertIn(self.SOURCE, prompts[1], "repair must name the copied phrase")
        self.assertIn("8 consecutive words", prompts[1])


class MidnightWindowTests(unittest.TestCase):
    def test_daily_wait_ends_at_local_midnight_not_24h(self):
        wait = rate_limit.seconds_until_midnight()
        self.assertGreater(wait, 0)
        self.assertLessEqual(wait, 86400)

    def test_ai_error_carries_structured_code(self):
        error = ai_client.AIError("request too large", code="oversized")
        self.assertEqual(error.code, "oversized")


if __name__ == "__main__":
    unittest.main()
