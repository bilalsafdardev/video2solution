"""S2: Workflow B integrity, safe overwrites, silent failures."""
import http.client
import json
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bundles as U  # noqa: E402
import pipeline as P  # noqa: E402
import server  # noqa: E402
import vslib as V  # noqa: E402

VALID_URL = "https://www.youtube.com/watch?v=abcdefghijk"


def prompt_result():
    return {"prompt": "GUIDE.md", "output_file": "GUIDE.md", "output_type": "guide",
            "engine": "rule"}


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.library = self.root / "library"
        self.library.mkdir()
        self.item = self.library / "demo-direct"
        self.item.mkdir()
        self.converted = self.item / "inputs" / ".converted" / "abc123.md"
        self.converted.parent.mkdir(parents=True)
        self.converted.write_text("Constraint: beta stays traceable.\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def b_status(self, **extra):
        data = {"state": "ready", "workflow": "B", "title": "Saved title", "group": None,
                "input_files": [{"id": "abc123", "name": "reference.md", "type": "Text",
                                 "converted": "inputs/.converted/abc123.md"}],
                "outputs": ["GUIDE.md"]}
        data.update(extra)
        V.atomic_json_write(self.item / "status.json", data)
        return data

    def test_overwrite_keeps_previous_version(self):
        target = self.item / "GUIDE.md"
        target.write_text("first version\n", encoding="utf-8")
        V.backup_before_overwrite(target)
        target.write_text("second version\n", encoding="utf-8")
        copies = sorted((self.item / "history").glob("*/GUIDE.md"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_text(encoding="utf-8"), "first version\n")

    def test_b_prompt_rerun_reuses_stored_converted_input(self):
        self.b_status()
        (self.item / "instruction.txt").write_text("Saved instruction", encoding="utf-8")
        (self.item / "GUIDE.md").write_text("good guide\n", encoding="utf-8")
        with patch.object(P, "run_prompt_master", return_value=prompt_result()) as pm:
            result = P.process_one("", "Saved instruction", "B", "auto", [], False,
                                   "AI agent", "prompt", False, self.library, "sequential", slug="demo-direct")
        self.assertTrue(result["ok"])
        converted = pm.call_args.args[2]
        self.assertEqual(len(converted), 1)
        self.assertTrue(converted[0].endswith("abc123.md"))
        status = V.load_status(self.item)
        self.assertEqual(len(status["input_files"]), 1)
        self.assertEqual(status["outputs"], ["GUIDE.md"])

    def test_output_overwrite_keeps_previous_version(self):
        (self.item / "GUIDE.md").write_text("good guide\n", encoding="utf-8")
        meta = {"intent": "guide", "output_type": "guide", "engine": "rule", "title": "x"}
        with patch.object(P.DB, "build_meta", return_value=("# New guide\n", meta)), \
             patch.object(P.DB, "is_complete", return_value=True):
            P.run_prompt_master(self.item, "Instruction", [], "AI agent", False, "B")
        copies = sorted((self.item / "history").glob("*/GUIDE.md"))
        self.assertTrue(any(p.read_text(encoding="utf-8") == "good guide\n" for p in copies))

    def test_b_all_rerun_without_uploads_keeps_inputs(self):
        self.b_status()
        with patch.object(P, "run_prompt_master", return_value=prompt_result()) as pm:
            P.process_one("", "Saved instruction", "B", "auto", [], False,
                          "AI agent", "all", False, self.library, "sequential", slug="demo-direct")
        self.assertEqual(pm.call_args.args[2][0].endswith("abc123.md"), True)
        self.assertEqual(len(V.load_status(self.item)["input_files"]), 1)

    def test_prompt_only_rerun_is_local_when_slug_is_given(self):
        item = self.library / "video-item"
        item.mkdir()
        (item / "transcript.md").write_text("[00:01] Purpose: local.\n", encoding="utf-8")
        V.atomic_json_write(item / "status.json",
                            {"state": "ready", "workflow": "A", "video_id": "abc"})
        (item / "instruction.txt").write_text("Make a guide", encoding="utf-8")
        with patch.object(P.I, "yt_meta", side_effect=AssertionError("network called")), \
             patch.object(P, "run_prompt_master", return_value=prompt_result()):
            P.process_one(VALID_URL, "Make a guide", "A", "auto", [], False, "AI agent",
                          "prompt", False, self.library, "sequential", slug=item.name)
        self.assertEqual((item / "status.json").is_file(), True)

    def test_convert_status_is_recorded_and_all_failures_fail_the_run(self):
        doc = self.root / "paper.pdf"
        doc.write_bytes(b"not a real pdf")
        with patch.object(U.D, "to_markdown", side_effect=RuntimeError("no tool")):
            entries = U.store(self.item, [doc])
        self.assertEqual(entries[0]["convert_status"], "error")
        with patch.object(U, "store", return_value=[
                {"id": "bad", "name": "paper.pdf", "type": "PDF", "converted": None,
                 "convert_status": "error", "reason": "no tool"}]):
            with self.assertRaisesRegex(RuntimeError, "no tool"):
                P.process_one("", "Only a bad file", "B", "auto", [doc], False,
                              "AI agent", "all", False, self.library, "sequential", slug="demo-direct")

    def test_partial_conversion_warns_but_continues(self):
        self.b_status(input_files=[
            {"name": "reference.md", "converted": "inputs/.converted/abc123.md"},
            {"name": "bad.pdf", "converted": None, "convert_status": "error",
             "reason": "no tool"}])
        with patch.object(P, "run_prompt_master", return_value=prompt_result()):
            P.process_one("", "Instruction", "B", "auto", [], False,
                          "AI agent", "prompt", False, self.library, "sequential", slug="demo-direct")
        status = V.load_status(self.item)
        self.assertTrue(any("bad.pdf" in w or "1 of 2" in w for w in status.get("warnings", [])))


class ServerIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        server.JOBS.clear()
        self.httpd.shutdown()
        self.httpd.server_close()

    def post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("POST", path, body=json.dumps(body), headers={
                "Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json",
                "X-V2S-Token": server.TOKEN})
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read())
        finally:
            conn.close()

    def test_remove_rejects_a_running_job(self):
        server.JOBS["jid"] = {"id": "jid", "slug": "busy", "state": "running"}
        status, body = self.post("/api/remove", {"slug": "busy"})
        self.assertEqual(status, 409)
        self.assertFalse(body["ok"])

    def test_item_route_exposes_status_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / "library"
            item = library / "item"
            item.mkdir(parents=True)
            V.set_state(item, "ready", workflow="B", warnings=["1 of 2 files unreadable"])
            with patch.object(server, "LIB", library):
                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
                try:
                    conn.request("GET", "/api/item?slug=item", headers={
                        "Host": f"127.0.0.1:{self.port}"})
                    resp = conn.getresponse()
                    data = json.loads(resp.read())
                finally:
                    conn.close()
        self.assertEqual(resp.status, 200)
        self.assertEqual(data["warnings"], ["1 of 2 files unreadable"])


class LockTests(unittest.TestCase):
    def test_concurrent_record_writes_are_all_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp) / "data" / "records.json"
            with patch.object(V, "RECORDS", records):
                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(lambda i: V.record(f"item-{i}", stage="ready"), range(32)))
                rows = V.load_records(records)["records"] if hasattr(V, "load_records") else \
                    json.loads(records.read_text(encoding="utf-8"))["records"]
        self.assertEqual(len({r["slug"] for r in rows}), 32)

    def test_concurrent_update_status_writes_are_all_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            V.atomic_json_write(item / "status.json", {"n": 0})
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(lambda _: V.update_status(
                    item, lambda st: {**st, "n": int(st.get("n", 0)) + 1}), range(32)))
            self.assertEqual(V.load_status(item)["n"], 32)


if __name__ == "__main__":
    unittest.main()
