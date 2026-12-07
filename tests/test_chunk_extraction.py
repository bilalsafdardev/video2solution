import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import chunk_extractor as CX  # noqa: E402
import document_builder as DB  # noqa: E402
import server  # noqa: E402
import vslib as V  # noqa: E402


def long_transcript(n_chunks=8):
    """Distinctive per-chunk facts, each chunk over the extractor's 4k budget."""
    lines = []
    for c in range(n_chunks):
        lines.append(f"[{c:02d}:00] Step: install widget-{c} now")
        lines.append(f"[pad {c}] " + "background discussion continues " * 120)
    return "\n".join(lines)


def repeated_transcript(n=4):
    return "\n".join(
        line for _ in range(n)
        for line in ("Step: install widget-shared now", "[pad] " + "filler " * 900)
    )


class SplitAndCompileTests(unittest.TestCase):
    def test_split_is_deterministic_and_ordered(self):
        a = CX.split_chunks(long_transcript(), [])
        b = CX.split_chunks(long_transcript(), [])
        self.assertEqual([c["index"] for c in a], [c["index"] for c in b])
        self.assertGreater(len(a), 1)
        self.assertEqual([c["index"] for c in a], list(range(1, len(a) + 1)))
        self.assertEqual(a[0]["start"], "00:00")
        self.assertTrue(all(c["chars"] > 0 for c in a))

    def test_compile_dedupes_repeated_bullets(self):
        texts = [CX.extract_chunk(c, "Write a guide", "AI agent", "A")
                 for c in CX.split_chunks(repeated_transcript(), [])]
        compiled = CX.compile_chunks(texts, CX.split_chunks(repeated_transcript(), []),
                                     "Write a guide", "AI agent", "A")
        self.assertEqual(compiled.count("widget-shared"), 1)
        self.assertIn("## Extraction", compiled)
        self.assertIn("### Coverage", compiled)

    def test_sig_invalidates_on_new_instruction(self):
        t = long_transcript()
        self.assertNotEqual(CX.extraction_sig(t, [], "a", "AI agent", "A"),
                            CX.extraction_sig(t, [], "b", "AI agent", "A"))
        self.assertNotEqual(CX.extraction_sig(t, [], "a", "Hermes", "A"),
                            CX.extraction_sig(t, [], "a", "AI agent", "A"))
        self.assertEqual(CX.extraction_sig(t, [], "a", "AI agent", "A"),
                         CX.extraction_sig(t, [], "a", "AI agent", "A"))


class ResumeTests(unittest.TestCase):
    def test_resume_reuses_all_chunks_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            first = CX.run_chunked(item, long_transcript(), [], "Write a guide", "AI agent", "A")
            mtimes = {p.name: p.stat().st_mtime_ns
                      for p in (item / CX.CHUNK_DIR).glob("chunk-*.md")}
            second = CX.run_chunked(item, long_transcript(), [], "Write a guide", "AI agent", "A")
            mtimes2 = {p.name: p.stat().st_mtime_ns
                       for p in (item / CX.CHUNK_DIR).glob("chunk-*.md")}
            self.assertEqual(second["stats"]["chunks_reused"], second["stats"]["chunks_total"])
            self.assertEqual(mtimes, mtimes2)
            self.assertEqual(first["compiled"], second["compiled"])
            self.assertIn("complete: true", (item / CX.CHUNK_DIR / "index.md").read_text(encoding="utf-8"))

    def test_interrupted_run_resumes_from_last_completed_chunk(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            real = CX.extract_chunk
            calls = {"n": 0}

            def flaky(chunk, instruction, target, workflow, template=None):
                calls["n"] += 1
                if calls["n"] == 3:
                    raise ValueError("chunk 3 boom")
                return real(chunk, instruction, target, workflow, template=template)

            with patch.object(CX, "extract_chunk", side_effect=flaky):
                with self.assertRaises(ValueError):
                    CX.run_chunked(item, long_transcript(), [], "Write a guide", "AI agent", "A")
            names = sorted(p.name for p in (item / CX.CHUNK_DIR).glob("chunk-*.md"))
            self.assertEqual(names, ["chunk-01.md", "chunk-02.md"])
            man = (item / CX.CHUNK_DIR / "index.md").read_text(encoding="utf-8")
            self.assertIn("done: 1,2", man)
            self.assertIn("complete: false", man)

            resumed = CX.run_chunked(item, long_transcript(), [], "Write a guide", "AI agent", "A")
            self.assertEqual(resumed["stats"]["chunks_reused"], 2)
            self.assertEqual(resumed["stats"]["chunks_done"], resumed["stats"]["chunks_total"])
            self.assertEqual(len(list((item / CX.CHUNK_DIR).glob("chunk-*.md"))),
                             resumed["stats"]["chunks_total"])

    def test_missing_chunk_file_is_recomputed(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            CX.run_chunked(item, long_transcript(), [], "Write a guide", "AI agent", "A")
            (item / CX.CHUNK_DIR / "chunk-02.md").unlink()
            res = CX.run_chunked(item, long_transcript(), [], "Write a guide", "AI agent", "A")
            self.assertEqual(res["stats"]["chunks_reused"], res["stats"]["chunks_total"] - 1)
            self.assertTrue((item / CX.CHUNK_DIR / "chunk-02.md").is_file())

    def test_stale_chunks_are_archived_on_new_instruction(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            CX.run_chunked(item, long_transcript(), [], "Write a guide", "AI agent", "A")
            res = CX.run_chunked(item, long_transcript(), [], "Write a checklist", "AI agent", "A")
            self.assertEqual(res["stats"]["chunks_reused"], 0)
            archived = list((item / "trash").rglob("chunk-*.md"))
            self.assertTrue(archived, "superseded chunks were not archived")
            self.assertEqual(len(list((item / CX.CHUNK_DIR).glob("chunk-*.md"))),
                             res["stats"]["chunks_total"])


class BriefTests(unittest.TestCase):
    def test_brief_represents_late_chunks(self):
        chunks = CX.split_chunks(long_transcript(), [])
        texts = [CX.extract_chunk(c, "Write a guide", "AI agent", "A") for c in chunks]
        brief = CX.brief_from_chunks(texts, chunks)
        self.assertIn("widget-0", brief)
        self.assertIn(f"widget-{len(chunks) - 1}", brief)
        self.assertIn("### Coverage", brief)

    def test_brief_stays_under_total_cap(self):
        chunks = CX.split_chunks(long_transcript(24), [])
        texts = [CX.extract_chunk(c, "Write a guide", "AI agent", "A") for c in chunks]
        brief = CX.brief_from_chunks(texts, chunks)
        self.assertLessEqual(len(brief), CX.BRIEF_TOTAL_CHARS)

    def test_brief_is_deterministic(self):
        chunks = CX.split_chunks(long_transcript(), [])
        texts = [CX.extract_chunk(c, "Write a guide", "AI agent", "A") for c in chunks]
        self.assertEqual(CX.brief_from_chunks(texts, chunks), CX.brief_from_chunks(texts, chunks))


class SafetyAndIntegrationTests(unittest.TestCase):
    def test_vault_section_survives_compile(self):
        t = "\n".join(
            line for c in range(1, 5)
            for line in (f"[{c:02d}:00] raw sources stay immutable and the index.md maps notes",
                         f"[pad {c}] " + "filler " * 900)
        )
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            res = CX.run_chunked(item, t, [], "Write setup instructions for my Hermes vault wiki.",
                                 "Hermes", "A", template="hermes-vault")
        self.assertIn("### Source-grounded vault facts", res["compiled"])
        self.assertIn("raw sources", res["compiled"])

    def test_secrets_scrubbed_from_chunk_files(self):
        t = long_transcript() + "\napi_key = super-secret-value\npassword: hunter2\n"
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            CX.run_chunked(item, t, [], "Write a guide", "AI agent", "A")
            blob = "\n".join(p.read_text(encoding="utf-8")
                             for p in (item / CX.CHUNK_DIR).glob("*.md"))
        self.assertNotIn("super-secret-value", blob)
        self.assertNotIn("hunter2", blob)

    def test_failed_chunk_leaves_partial_evidence_and_no_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            (item / "transcript.md").write_text(long_transcript(), encoding="utf-8")
            real = CX.extract_chunk
            calls = {"n": 0}

            def flaky(chunk, instruction, target, workflow, template=None):
                calls["n"] += 1
                if calls["n"] == 2:
                    raise ValueError("chunk 2 boom")
                return real(chunk, instruction, target, workflow, template=template)

            with patch.object(CX, "extract_chunk", side_effect=flaky):
                with self.assertRaises(ValueError):
                    CX.run_chunked(item, long_transcript(), [], "Write a guide", "AI agent", "A")
            with patch.object(CX, "extract_chunk", side_effect=ValueError("boom")), \
                 patch.object(DB, "ai_available", return_value=False):
                with self.assertRaises(ValueError):
                    DB.build_meta(item, "Write a guide", [], "AI agent", "A", deep=True,
                                  allow_ai=False)
            self.assertEqual(len(list((item / CX.CHUNK_DIR).glob("chunk-*.md"))), 1)
            self.assertFalse((item / "PROMPT.md").exists())

    def test_build_meta_deep_is_complete_single_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            (item / "transcript.md").write_text(long_transcript(), encoding="utf-8")
            with patch.object(DB, "ai_available", return_value=False):
                doc, meta = DB.build_meta(item, "Write a guide", [], "AI agent", "A",
                                          deep=True, allow_ai=False)
        self.assertEqual(meta["extraction_engine"], "chunked")
        self.assertEqual(meta["chunks"]["chunks_total"], meta["chunks"]["chunks_done"])
        self.assertTrue(DB.is_complete(doc))
        self.assertTrue(doc.startswith("---\n"))
        self.assertTrue(doc.endswith("\n"))

    def test_short_transcript_stays_flat(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            (item / "transcript.md").write_text("[00:01] Purpose: demo.\n", encoding="utf-8")
            with patch.object(DB, "ai_available", return_value=False):
                _doc, meta = DB.build_meta(item, "Write a guide", [], "AI agent", "A",
                                           allow_ai=False)
        self.assertEqual(meta["extraction_engine"], "flat")
        self.assertNotIn("chunks", meta)
        self.assertFalse((item / CX.CHUNK_DIR).exists())

    def test_chunk_files_do_not_surface_in_library_or_file_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / "library"
            lib.mkdir()
            item = lib / "item"
            (item / CX.CHUNK_DIR).mkdir(parents=True)
            (item / CX.CHUNK_DIR / "chunk-01.md").write_text("# evidence\n", encoding="utf-8")
            (item / "status.json").write_text(json.dumps({"state": "understanding", "stage": "ready"}),
                                              encoding="utf-8")
            rows = V.list_items(lib)
            self.assertEqual(len(rows), 1)
            names = [f["name"] for f in server.item_files(item)]
            self.assertNotIn("chunk-01.md", names)


if __name__ == "__main__":
    unittest.main()
