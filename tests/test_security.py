"""S1: local server hardening — host, origin, token, body, URL, headers."""
import http.client
import json
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import server  # noqa: E402

VALID_URL = "https://www.youtube.com/watch?v=abcdefghijk"


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]
        self.host = f"127.0.0.1:{self.port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        with __import__("threading").Lock():
            for jid in [j for j, v in server.JOBS.items() if v.get("state") == "running"]:
                server.JOBS.pop(jid, None)

    def request(self, method, path, body=None, headers=None):
        hdrs = {"X-V2S-Token": server.TOKEN, "Host": self.host}
        hdrs.update(headers or {})
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            if isinstance(body, (dict, list)):
                body = json.dumps(body)
                hdrs["Content-Type"] = "application/json"
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            return resp.status, dict(resp.getheaders()), resp.read()
        finally:
            conn.close()

    def test_evil_host_get_is_403(self):
        status, _, _ = self.request("GET", "/", headers={"Host": "evil.example"})
        self.assertEqual(status, 403)

    def test_evil_host_event_stream_is_403(self):
        status, _, _ = self.request("GET", "/api/events", headers={"Host": "evil.example"})
        self.assertEqual(status, 403)

    def test_evil_origin_post_is_403(self):
        status, _, _ = self.request("POST", "/api/groups", {"name": "x"},
                                    {"Origin": "http://evil.example"})
        self.assertEqual(status, 403)

    def test_post_without_token_is_403(self):
        status, _, _ = self.request("POST", "/api/groups", {"name": "x"},
                                    {"X-V2S-Token": ""})
        self.assertEqual(status, 403)

    def test_delete_without_token_is_403(self):
        status, _, _ = self.request("DELETE", "/api/groups/x",
                                    headers={"X-V2S-Token": ""})
        self.assertEqual(status, 403)

    def test_text_plain_body_is_415(self):
        status, _, payload = self.request("POST", "/api/groups", '{"name":"x"}',
                                          {"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertFalse(json.loads(payload)["ok"])

    def test_oversize_body_is_413(self):
        status, _, _ = self.request("POST", "/api/groups", "x" * (1024 * 1024 + 1),
                                    {"Content-Type": "application/json"})
        self.assertEqual(status, 413)

    def test_malformed_json_is_400_not_a_dropped_connection(self):
        status, _, payload = self.request("POST", "/api/groups", "{not json",
                                          {"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(payload))

    def test_invalid_urls_are_rejected_without_starting_a_job(self):
        for url in ("--exec=touch /tmp/x", "file:///etc/passwd",
                    "https://evil.example/v", "https://youtube.com.evil.example/v"):
            with self.subTest(url=url):
                server.JOBS.clear()
                status, _, payload = self.request("POST", "/api/run",
                                                  {"url": url, "instruction": "x"})
                self.assertEqual(status, 400)
                self.assertFalse(json.loads(payload)["ok"])
                self.assertEqual(server.JOBS, {})

    def test_ingest_argv_puts_separator_before_url(self):
        cmd = server.build_command({"url": VALID_URL, "engine": "auto"}, [], "ingest.py", False)
        self.assertIn("--", cmd)
        self.assertEqual(cmd[cmd.index("--") + 1], VALID_URL)
        self.assertEqual(cmd[-1], VALID_URL)

    def test_index_has_token_meta_and_all_responses_have_security_headers(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b'name="v2s-token"', body)
        self.assertIn(server.TOKEN.encode(), body)
        self.assertIn("default-src 'self'", headers.get("Content-Security-Policy", ""))
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("Referrer-Policy"), "no-referrer")

    def test_uncaught_exception_returns_short_500_json(self):
        with patch.object(server.V, "list_items", side_effect=RuntimeError("boom")):
            status, _, payload = self.request("GET", "/api/library")
        self.assertEqual(status, 500)
        data = json.loads(payload)
        self.assertFalse(data["ok"])
        self.assertNotIn("boom", payload.decode())


if __name__ == "__main__":
    unittest.main()
