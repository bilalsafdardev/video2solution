"""S3: source-line citations must point at the real file and real line."""
import json
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import chunk_extractor as CX  # noqa: E402
import document_builder as DB  # noqa: E402
import extract_intent as X  # noqa: E402
import server  # noqa: E402
import vslib as V  # noqa: E402

CITATION = re.compile(r"\[([^\]\n,]+),\s*line\s+(\d+)\]")


def normalize(line):
    return " ".join(str(line or "").split())


def citation_rows(text):
    """Yield (source, line number, cited excerpt) for each citation in a brief/doc."""
    for row in str(text or "").splitlines():
        match = CITATION.search(row)
        if not match:
            continue
        excerpt = row.split(" — [", 1)[0].lstrip("- ").strip()
        yield match.group(1).strip(), int(match.group(2)), excerpt.rstrip("…").strip()


def synthetic_sources(tmp):
    """A >20k transcript and one document, with anchors at known real line numbers."""
    item = Path(tmp) / "item"
    item.mkdir()
    lines = ["---", "title: synthetic transcript", "---", ""]
    anchors = {}
    for number in range(1, 7):
        line = f"Purpose: alpha-anchor-{number} must stay traceable to its source line."
        lines.append(line)
        anchors["transcript", len(lines)] = line
        lines.append("padding " + " ".join(["continues"] * 560))
    transcript = "\n".join(lines) + "\n"
    assert len(transcript) > CX.CHUNK_THRESHOLD
    (item / "transcript.md").write_text(transcript, encoding="utf-8")
    doc_lines = ["# Notes", "", "Constraint: beta-anchor must stay traceable.",
                 "", "Extra context about the source."]
    doc = Path(tmp) / "reference.md"
    doc.write_text("\n".join(doc_lines) + "\n", encoding="utf-8")
    anchors["reference.md", 3] = doc_lines[2]
    return item, transcript, [(doc.name, doc.read_text(encoding="utf-8"))], anchors


class GoldenCitationTests(unittest.TestCase):
    def test_chunked_brief_citations_resolve_to_real_files_and_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            item, transcript, pairs, anchors = synthetic_sources(tmp)
            result = CX.run_chunked(item, transcript, pairs, "Write a guide",
                                    "AI agent", "A")
            brief = result["compiled"]
            rows = list(citation_rows(brief))
            self.assertGreater(len(rows), 0)
            sources = {name for name, _, _ in rows}
            self.assertIn("transcript", sources)
            self.assertIn("reference.md", sources)

            for name, number, excerpt in rows:
                path = item / "transcript.md" if name == "transcript" else Path(tmp) / name
                lines = path.read_text(encoding="utf-8").splitlines()
                self.assertGreaterEqual(number, 1)
                self.assertLessEqual(number, len(lines))
                real = normalize(lines[number - 1])
                self.assertTrue(
                    real.startswith(normalize(excerpt)),
                    f"[{name}, line {number}] does not start with the cited excerpt",
                )

            labels = {(name, number) for name, number, _ in rows}
            for expected in anchors:
                self.assertIn(expected, labels)

    def test_extract_lines_accepts_prelabelled_lines_without_renumbering(self):
        labelled = [
            ("transcript", "Purpose: first anchor.", 1, 40),
            ("guide.md", "Constraint: second anchor.", 1, 7),
        ]
        text = X.extract_lines(labelled, "Write a guide", "AI agent", "A")
        self.assertIn("[transcript, line 40]", text)
        self.assertIn("[guide.md, line 7]", text)
        self.assertNotIn("[transcript, line 1]", text)


def ai_note(citation):
    """A structurally complete AI reply carrying one source citation."""
    return ("# Synthesis Note\n\n## Summary\n- A concise supported finding about routing.\n\n"
            "## Key takeaways\n- The finding holds across the listed source.\n\n"
            f"## Source references\n- {citation}\n")


class CitationValidatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.item = Path(self.tmp.name) / "item"
        self.item.mkdir()
        (self.item / "transcript.md").write_text(
            "[00:01] Purpose: alpha routing must stay traceable.\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, replies):
        with patch.object(DB, "ai_available", return_value=True), \
             patch.object(DB.ai_client, "complete", side_effect=replies) as complete:
            document, meta = DB.build_meta(
                self.item, "Write a note", [], "AI agent", "A",
                allow_ai=True, output_type=DB.NOTE)
        return document, meta, complete

    def test_bad_citation_triggers_one_rewrite_naming_it(self):
        document, meta, complete = self.build(
            [ai_note("[transcript, line 99]"), ai_note("[transcript, line 1]")])
        self.assertEqual(complete.call_count, 2)
        self.assertIn("[transcript, line 99]", complete.call_args_list[1].args[0])
        self.assertEqual(meta["citations"], {"total": 1, "valid": 1})
        self.assertIn('citations: {"total": 1, "valid": 1}', document)
        self.assertNotIn("warnings", meta)

    def test_unresolved_citation_is_saved_with_warnings_not_discarded(self):
        document, meta, _complete = self.build(
            [ai_note("[transcript, line 99]"), ai_note("[transcript, line 99]")])
        self.assertEqual(meta["citations"], {"total": 1, "valid": 0})
        self.assertTrue(any("line 99" in warning for warning in meta["warnings"]))
        self.assertIn("[transcript, line 99]", document)
        self.assertTrue(DB.is_complete(document, DB.NOTE))

    def test_pipeline_records_citation_warnings_in_status(self):
        document = (DB._front_matter("Note", DB.NOTE, "AI agent", "B", [])
                    + "# Note\n\n## Summary\n- Claim.\n\n## Key takeaways\n- Claim.\n\n"
                    "## Source references\n- [transcript, line 1]\n\n" + DB.FOOTER + "\n")
        import pipeline
        meta = {"intent": DB.NOTE, "output_type": DB.NOTE, "engine": "ai", "title": "Note",
                "citations": {"total": 1, "valid": 0},
                "warnings": ["Unresolved source citations: [transcript, line 99]"]}
        library = Path(self.tmp.name) / "library"
        with patch.object(pipeline, "RECORDS", Path(self.tmp.name) / "records.json"), \
             patch.object(pipeline.DB, "build_meta", return_value=(document, meta)):
            result = pipeline.process_one(
                "", "Write a note", "B", "auto", [], False, "AI agent", "all",
                True, library, "sequential")
        status = json.loads((library / result["slug"] / "status.json").read_text(encoding="utf-8"))
        self.assertTrue(any("line 99" in w for w in status["warnings"]))


class TimestampStrippingTests(unittest.TestCase):
    def test_bare_clock_times_survive_while_bracketed_timecodes_go(self):
        text = "Schedule the backup for 02:00 daily. [00:12] Review [1:02:03] the notes."
        out = DB._strip_output_timestamps(text)
        self.assertIn("Schedule the backup for 02:00 daily.", out)
        self.assertNotIn("[00:12]", out)
        self.assertNotIn("[1:02:03]", out)

    def test_only_a_timestamp_at_the_start_of_a_line_is_stripped(self):
        out = DB._strip_output_timestamps(
            "[00:12] Step one.\n02:00 Step two.\nAt 02:00 keep this clock time.\n")
        self.assertIn("Step one.", out)
        self.assertIn("Step two.", out)
        self.assertIn("At 02:00 keep this clock time.", out)


class SourceLeafEndpointTests(unittest.TestCase):
    def setUp(self):
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def get(self, path):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", path)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_source_endpoint_returns_cited_document_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / "library"
            item = library / "item"
            item.mkdir(parents=True)
            (item / "transcript.md").write_text(
                "---\ntitle: demo\n---\n[00:01] Purpose: hello.\n", encoding="utf-8")
            converted = item / "inputs" / ".converted" / "abc123.md"
            converted.parent.mkdir(parents=True)
            converted.write_text("Constraint: beta.\n", encoding="utf-8")
            V.set_state(item, "ready", workflow="A", input_files=[
                {"name": "reference.md", "converted": str(converted)}])
            with patch.object(server, "LIB", library):
                status, body = self.get("/api/source?slug=item&name=reference.md")
                transcript_status, transcript_body = self.get("/api/source?slug=item&name=transcript")
        self.assertEqual(status, 200)
        self.assertIn("Constraint: beta.", body.decode())
        self.assertEqual(transcript_status, 200)
        self.assertIn("[00:01] Purpose: hello.", transcript_body.decode())


    def test_relative_converted_path_resolves_inside_the_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / "library"
            item = library / "item"
            converted = item / "inputs" / ".converted" / "abc123.md"
            converted.parent.mkdir(parents=True)
            converted.write_text("Constraint: relative path works.\n", encoding="utf-8")
            V.set_state(item, "ready", workflow="B", input_files=[
                {"name": "reference.md", "converted": "inputs/.converted/abc123.md"}])
            with patch.object(server, "LIB", library):
                status, body = self.get("/api/source?slug=item&name=reference.md")
        self.assertEqual(status, 200)
        self.assertIn("relative path works", body.decode())


if __name__ == "__main__":
    unittest.main()
