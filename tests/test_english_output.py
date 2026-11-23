#!/usr/bin/env python3
"""To-Do 1: transcripts and deliverables are English regardless of input language."""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import document_builder as DB  # noqa: E402
import ingest  # noqa: E402

ENV_KEYS = ("V2S_ENGLISH_TRANSCRIPT",)


class EnglishPolicyTests(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # -- deliverable ---------------------------------------------------

    def test_system_prompt_demands_english_for_every_intent(self):
        for intent in (DB.GUIDE, DB.DIRECTIVE, DB.NOTE, DB.PROMPT):
            sysmsg = DB._system(intent, "AI agent", "make something")
            self.assertIn("in English", sysmsg, intent)
            self.assertIn("another language", sysmsg, intent)

    def test_english_is_the_default_policy(self):
        self.assertTrue(ingest.english_enabled())

    def test_opt_out_is_honoured(self):
        os.environ["V2S_ENGLISH_TRANSCRIPT"] = "false"
        self.assertFalse(ingest.english_enabled())

    # -- engine ladder -------------------------------------------------

    def test_auto_ladder_translates_a_non_english_video(self):
        self.assertEqual(ingest.auto_ladder({"language": "ur"}, True),
                         ["captions", "groq-translate", "local"])

    def test_auto_ladder_keeps_the_original_engine_for_english(self):
        self.assertEqual(ingest.auto_ladder({"language": "en"}, True),
                         ["captions", "groq", "local"])
        self.assertEqual(ingest.auto_ladder({}, True), ["captions", "groq", "local"])

    def test_auto_ladder_keeps_the_source_language_when_opted_out(self):
        self.assertEqual(ingest.auto_ladder({"language": "ur"}, False),
                         ["captions", "groq", "local"])

    def test_native_captions_are_translated_not_re_downloaded(self):
        # The captions step must translate native text in place; the audio
        # translations endpoint is only a later ladder step.
        with mock.patch.object(ingest, "captions_path",
                               return_value=([(0.0, "نص عربي طويل")], "ar", "captions-native")), \
             mock.patch.object(ingest, "translate_lines",
                               return_value=([(0.0, "long arabic text")], "en",
                                             "captions-translated")) as tr, \
             mock.patch.object(ingest, "groq_path") as gq, \
             mock.patch.object(ingest, "english_enabled", return_value=True), \
             mock.patch.object(ingest, "yt_meta", return_value={"id": "x", "language": "ar"}), \
             mock.patch.object(ingest.V, "find_by_video_id", return_value=None), \
             mock.patch.object(ingest.V, "set_state") as st, \
             mock.patch.object(ingest, "write_transcript") as wt:
            with tempfile.TemporaryDirectory() as td:
                ingest.ingest_single("http://y", td, engine="auto")
        self.assertTrue(tr.called)
        self.assertFalse(gq.called, "native captions should be translated, not re-downloaded")
        # the written source is English and the origin is recorded
        self.assertEqual(wt.call_args[0][1], [(0.0, "long arabic text")])
        self.assertEqual(wt.call_args[1].get("translated_from"), "ar")
        self.assertEqual(st.call_args[1].get("transcript_lang"), "en")

    def test_failed_translation_keeps_the_source_language(self):
        # A translation that fails (short captions, dropped markers, cap) must
        # not throw away the only transcript the item has.
        src = [(0.0, "نص عربي طويل جداً يحتوي على كلمات مختلفة عديدة")]
        with mock.patch.object(ingest, "captions_path",
                               return_value=(src, "ar", "captions-native")), \
             mock.patch.object(ingest, "translate_lines",
                               side_effect=ingest.IngestError(
                                   "translation lost 1 of 1 lines", retryable=True)), \
             mock.patch.object(ingest, "groq_path",
                               return_value=(None, "ar", "groq")), \
             mock.patch.object(ingest, "voxtype_path",
                               side_effect=ingest.IngestError("no english audio",
                                                              retryable=True)), \
             mock.patch.object(ingest, "english_enabled", return_value=True), \
             mock.patch.object(ingest, "yt_meta", return_value={"id": "x", "language": "ar"}), \
             mock.patch.object(ingest.V, "find_by_video_id", return_value=None), \
             mock.patch.object(ingest.V, "set_state") as st, \
             mock.patch.object(ingest, "write_transcript") as wt:
            with tempfile.TemporaryDirectory() as td:
                res = ingest.ingest_single("http://y", td, engine="auto")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["transcript_lang"], "ar")
        self.assertIsNone(res["translated_from"])
        self.assertIsNotNone(res["translation_error"])
        self.assertEqual(wt.call_args[0][1], src)
        self.assertEqual(st.call_args[1].get("transcript_lang"), "ar")
        self.assertEqual(st.call_args[1].get("translation_error"),
                         "translation lost 1 of 1 lines")

    # -- translate_lines ----------------------------------------------

    def test_translate_lines_keeps_offsets_and_line_count(self):
        lines = [(0.0, "السلام عليكم، هذا نص عربي طويل يحتوي على عدة كلمات مختلفة"),
                 (5.0, "هذه الجملة الثانية تتحدث عن موضوع آخر تماماً في الفيديو")]
        eng = ("[[0]]Hello and welcome, this is a long Arabic text containing "
               "several different words\n"
               "[[1]]This second sentence talks about a completely different topic")
        with mock.patch.object(ingest, "_ai_translate", return_value=eng):
            out, lang, kind = ingest.translate_lines(lines, "ar")
        self.assertEqual(lang, "en")
        self.assertEqual(kind, "captions-translated")
        self.assertEqual(out, [(0.0, "Hello and welcome, this is a long Arabic text "
                                     "containing several different words"),
                               (5.0, "This second sentence talks about a completely "
                                     "different topic")])
        self.assertNotIn("النص", "\n".join(t for _, t in out))

    def test_translate_lines_refuses_when_lines_are_lost(self):
        lines = [(0.0, "a"), (1.0, "b")]
        with mock.patch.object(ingest, "_ai_translate", return_value="[[0]]A"):
            with self.assertRaises(ingest.IngestError):
                ingest.translate_lines(lines, "ar")

    def test_translate_lines_cap_keeps_the_source_language(self):
        lines = [(0.0, "x" * (ingest.TRANS_MAX_CHARS + 1))]
        with self.assertRaises(ingest.IngestError) as cm:
            ingest.translate_lines(lines, "ar")
        self.assertIn("cap", str(cm.exception))
        self.assertFalse(cm.exception.retryable)

    def test_translate_lines_chunks_long_input(self):
        lines = [(float(i), f"line {i}") for i in range(2000)]
        calls = []

        def fake(text):
            calls.append(text)
            return "\n".join(f"[[{int(m.group(1))}]]translated line {int(m.group(1))}"
                             for m in re.finditer(r"\[\[(\d+)\]\]", text))

        with mock.patch.object(ingest, "_ai_translate", side_effect=fake), \
                mock.patch.object(ingest, "TRANS_GAP", 0):
            out, _, _ = ingest.translate_lines(lines, "ur")
        self.assertEqual(len(out), 2000)
        self.assertGreater(len(calls), 1)

    # -- front matter --------------------------------------------------

    def test_write_transcript_records_the_translation(self):
        with tempfile.TemporaryDirectory() as td:
            ingest.write_transcript(Path(td), [(0.0, "Hello")],
                                    {"id": "x", "title": "T"},
                                    "captions-translated", "en", "http://y",
                                    translated_from="ur")
            text = (Path(td) / "transcript.md").read_text(encoding="utf-8")
            self.assertIn("translated_from", text)
            self.assertIn('"en"', text)

    def test_write_transcript_omits_the_field_for_an_english_source(self):
        with tempfile.TemporaryDirectory() as td:
            ingest.write_transcript(Path(td), [(0.0, "Hello")],
                                    {"id": "x", "title": "T"},
                                    "captions-manual-en", "en", "http://y")
            self.assertNotIn("translated_from",
                             (Path(td) / "transcript.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
