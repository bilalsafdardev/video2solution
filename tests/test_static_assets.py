import http.client
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import server  # noqa: E402


class StaticAssetTests(unittest.TestCase):
    def setUp(self):
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return resp.status, resp.getheader("Content-Type"), resp.read()
        finally:
            conn.close()

    def test_vendored_react_builds_are_served(self):
        for path, marker in (
            ("/static/vendor/react/react.production.min.js", b"React"),
            ("/static/vendor/react/react-dom.production.min.js", b"ReactDOM"),
            ("/static/vendor/react/htm.js", b"htm"),
        ):
            status, ctype, body = self.get(path)
            self.assertEqual(status, 200, path)
            self.assertIn("javascript", ctype)
            self.assertIn(marker, body)

    def test_existing_static_assets_still_served(self):
        for path in ("/static/app.js", "/static/style.css",
                     "/static/components/library.js", "/static/components/react-library.js"):
            self.assertEqual(self.get(path)[0], 200, path)

    def test_static_still_rejects_everything_else(self):
        for path in ("/static/server.py", "/static/.env", "/static/../server.py",
                     "/static/vendor/../../server.py", "/static/components/../../server.py",
                     "/static/docs/Design%20Guide.md"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_index_loads_the_vendored_build(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("/static/vendor/react/react.production.min.js", html)
        self.assertIn("/static/vendor/react/react-dom.production.min.js", html)
        self.assertIn("/static/vendor/react/htm.js", html)
        self.assertIn("/static/app.js", html)


if __name__ == "__main__":
    unittest.main()
