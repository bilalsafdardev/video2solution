import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import server  # noqa: E402


class ManualTests(unittest.TestCase):
    def _serve(self):
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return httpd, httpd.server_address[1]

    def _get(self, url):
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_manual_file_exists_and_is_substantive(self):
        text = server.manual_text()
        self.assertIsNotNone(text)
        self.assertIn("video2solution", text)
        self.assertIn("Trash", text)

    def test_manual_is_not_reachable_through_static(self):
        self.assertIsNone(server.static_asset_path("docs/USER-MANUAL.md"))
        self.assertIsNone(server.static_asset_path("../docs/USER-MANUAL.md"))

    def test_manual_route_serves_the_document(self):
        httpd, port = self._serve()
        try:
            code, data = self._get(f"http://127.0.0.1:{port}/api/manual")
            self.assertEqual(code, 200)
            self.assertTrue(data["ok"])
            self.assertEqual(data["path"], "docs/USER-MANUAL.md")
            self.assertIn("video2solution", data["text"])
            code, _ = self._get(f"http://127.0.0.1:{port}/static/docs/USER-MANUAL.md")
            self.assertEqual(code, 404, "manual must not be served from /static")
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_missing_manual_returns_404(self):
        original = server.APP
        with tempfile.TemporaryDirectory() as tmp:
            server.APP = Path(tmp)
            httpd, port = self._serve()
            try:
                code, data = self._get(f"http://127.0.0.1:{port}/api/manual")
                self.assertEqual(code, 404)
                self.assertFalse(data["ok"])
            finally:
                httpd.shutdown()
                httpd.server_close()
        server.APP = original


if __name__ == "__main__":
    unittest.main()
