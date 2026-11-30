"""S6 regression tests: small backend bugs fixed in this slice."""
import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import pipeline  # noqa: E402
import server  # noqa: E402
import vslib as V  # noqa: E402


class ParallelStopTests(unittest.TestCase):
    def test_keyboard_interrupt_cancels_every_parallel_item(self):
        items = [Path(f"/tmp/item-{n}") for n in range(3)]
        original = dict(pipeline.CURRENT)
        try:
            pipeline.CURRENT.clear()
            pipeline.CURRENT.update({"item": items[-1], "library": None,
                                     "items": items, "lock": original["lock"]})
            argv = ["pipeline.py", "--instruction", "x"]
            with patch.object(sys, "argv", argv), \
                 patch.object(pipeline, "run", side_effect=KeyboardInterrupt), \
                 patch.object(pipeline.V, "set_state") as set_state:
                pipeline.main()
            cancelled = {call.args[0] for call in set_state.call_args_list
                         if call.args[1] == "cancelled"}
            self.assertEqual(cancelled, set(items))
        finally:
            pipeline.CURRENT.clear()
            pipeline.CURRENT.update(original)


class WorkflowATests(unittest.TestCase):
    def test_workflow_a_without_url_is_rejected_not_silently_b(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / "library"
            library.mkdir()
            records = Path(tmp) / "records.json"
            with patch.object(pipeline, "RECORDS", records), \
                 patch.object(pipeline.V, "RECORDS", records):
                result = pipeline.process_one(
                    "", "Make notes without a video", "A", "auto", [],
                    "AI agent", "all", False, library, "sequential")
            self.assertFalse(result.get("ok"))
            self.assertIn("URL", str(result.get("error", "")))
            self.assertEqual(list(library.iterdir()), [], "no B-style item was created")


class JobsListTests(unittest.TestCase):
    def test_jobs_list_never_contains_null_entries(self):
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        port = httpd.server_address[1]
        try:
            with patch.object(server, "JOBS", {"stale": None}):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    conn.request("GET", "/api/jobs", headers={
                        "X-V2S-Token": server.TOKEN,
                        "Host": f"127.0.0.1:{port}",
                    })
                    resp = conn.getresponse()
                    self.assertEqual(resp.status, 200)
                    payload = json.loads(resp.read())
                finally:
                    conn.close()
            self.assertEqual(payload["jobs"], [])
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
