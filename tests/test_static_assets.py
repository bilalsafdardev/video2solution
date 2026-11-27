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

    def test_shell_and_assets_are_not_cached(self):
        for path in ("/", "/static/style.css", "/static/components/shared.js"):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            try:
                conn.request("GET", path)
                response = conn.getresponse()
                self.assertEqual(response.status, 200, path)
                self.assertEqual(response.getheader("Cache-Control"), "no-store", path)
                response.read()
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
                     "/static/components/react-app.js", "/static/components/react-library.js",
                     "/static/components/intake.js", "/static/components/trash.js"):
            self.assertEqual(self.get(path)[0], 200, path)
        self.assertEqual(self.get("/static/components/library.js")[0], 404)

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
        self.assertIn('<meta name="theme-color" content="#101814">', html)
        self.assertIn('<div id="app"></div>', html)

    def test_entire_frontend_is_mounted_under_one_react_root(self):
        source = (ROOT / "components/react-app.js").read_text(encoding="utf-8")
        entry = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("ReactDOM.createRoot(container)", source)
        self.assertIn("mountReactApp(actions)", entry)
        self.assertNotIn("mountLibrary", entry)
        for component in ("LibraryApp", "Drawer", "Intake", "Reader", "Manual",
                          "Trash", "ActionMenu", "ConfirmationDialog"):
            self.assertIn("<${" + component, source)

    def test_theme_uses_dark_native_controls_and_surfaces(self):
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn("color-scheme: dark", css)
        self.assertIn("--color-background:#101814", css)
        self.assertIn("--color-card:#18231d", css)

    def test_react_library_scroll_container_fills_panel(self):
        source = (ROOT / "components/react-library.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn('className="library-content"', source)
        self.assertIn(
            ".library-content { display:flex; flex:1; flex-direction:column; min-height:0 }",
            css,
        )


if __name__ == "__main__":
    unittest.main()
