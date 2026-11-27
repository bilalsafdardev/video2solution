import http.client
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import server  # noqa: E402


class EventStreamTests(unittest.TestCase):
    def setUp(self):
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def test_events_stream_is_text_event_stream(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", "/api/events")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertIn("text/event-stream", resp.getheader("Content-Type"))
            self.assertEqual(resp.readline().strip(), b"event: hello")
        finally:
            conn.close()

    def test_publish_delivers_an_event_to_the_stream(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", "/api/events")
            resp = conn.getresponse()
            self.assertEqual(resp.readline().strip(), b"event: hello")
            server.publish("job", {"id": "abc", "state": "running"})
            buf = b""
            while b'"id": "abc"' not in buf:
                chunk = resp.read(1)
                if not chunk:
                    break
                buf += chunk
            self.assertIn(b"event: job", buf)
            self.assertIn(b'"id": "abc"', buf)
        finally:
            conn.close()

    def test_publish_without_subscribers_is_a_noop(self):
        server.publish("job", {"id": "nobody"})  # must not raise

    def test_watch_job_publishes_incremental_progress(self):
        jid = "progress-test"

        class FakeProcess:
            stdout = iter(("[progress] Transcribing source\n",
                           '{"ok": true, "slug": "progress-test"}\n'))

            def wait(self):
                return 0

        server.JOBS[jid] = {
            "id": jid, "url": "", "slug": jid, "state": "running",
            "cancelled": False, "started": 0, "finished": None,
            "proc": FakeProcess(), "lines": [], "result": None,
        }
        try:
            with patch.object(server, "publish") as publish:
                server.watch_job(jid)
            events = [call.args for call in publish.call_args_list]
            self.assertIn(("progress", {"id": jid, "message": "Transcribing source"}), events)
        finally:
            server.JOBS.pop(jid, None)


if __name__ == "__main__":
    unittest.main()
