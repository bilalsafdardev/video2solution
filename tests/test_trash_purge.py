import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import vslib as V  # noqa: E402
import trash as T  # noqa: E402
import server  # noqa: E402

ENV_KEYS = ("V2S_TRASH_PURGE_ENABLED", "V2S_TRASH_PURGE_HOURS",
            "V2S_TRASH_PURGE_MIN_BYTES", "V2S_TRASH_PURGE_INTERVAL_MIN",
            "V2S_TRASH_PURGE_DRY_RUN")


def sparse(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.truncate(size)


def age(path, hours):
    t = time.time() - hours * 3600
    os.utime(path, (t, t), follow_symlinks=False)


class IsolatedTrashCase(unittest.TestCase):
    """Every test points vslib.APP_ROOT at a temp dir, so the real trash/ and
    data/trash_purge.jsonl are never touched."""

    def setUp(self):
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "trash").mkdir()
        (self.root / "library").mkdir()
        (self.root / "data").mkdir()
        self._orig = V.APP_ROOT
        V.APP_ROOT = self.root

    def tearDown(self):
        V.APP_ROOT = self._orig
        self.tmp.cleanup()

    def audit_rows(self):
        path = self.root / "data" / "trash_purge.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


class TrashPurgeTests(IsolatedTrashCase):
    def test_big_file_aged_over_24h_is_purged_and_logged(self):
        big = self.root / "trash" / "20260101-000000-item" / "clip.mp4"
        sparse(big, 60 * 1024 * 1024)
        age(big, 25)
        age(big.parent, 25)
        self.assertEqual(len(T.candidates()), 1)
        rows = T.sweep(dry_run=False)
        self.assertEqual(len(rows), 1)
        self.assertFalse(big.exists())
        self.assertEqual(self.audit_rows()[-1]["action"], "purge")

    def test_dry_run_deletes_nothing_but_logs(self):
        big = self.root / "trash" / "a.mp4"
        sparse(big, 60 * 1024 * 1024)
        age(big, 25)
        rows = T.sweep(dry_run=True)
        self.assertEqual(len(rows), 1)
        self.assertTrue(big.exists())
        self.assertEqual(self.audit_rows()[-1]["action"], "dry-run")

    def test_small_md_survives(self):
        md = self.root / "trash" / "20260101-000000-item" / "PROMPT.md"
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text("# hi\n")
        age(md, 25)
        age(md.parent, 25)
        self.assertEqual(T.candidates(), [])
        T.sweep(dry_run=False)
        self.assertTrue(md.exists())

    def test_fresh_big_file_survives_the_age_gate(self):
        big = self.root / "trash" / "fresh.mp4"
        sparse(big, 60 * 1024 * 1024)
        self.assertEqual(T.candidates(), [])
        T.sweep(dry_run=False)
        self.assertTrue(big.exists())

    def test_small_media_is_eligible_by_extension(self):
        tiny = self.root / "trash" / "tiny.mp4"
        tiny.write_bytes(b"x")
        age(tiny, 25)
        self.assertIn(str(tiny), [c["path"] for c in T.candidates()])

    def test_clock_is_time_in_trash_not_source_mtime(self):
        # Source mtime is ancient, but the item only just entered trash.
        big = self.root / "trash" / "20260101-000000-item" / "clip.mp4"
        sparse(big, 60 * 1024 * 1024)
        age(big, 96)
        os.utime(big.parent, None)  # entered trash just now
        self.assertEqual(T.candidates(), [])

    def test_symlink_into_library_is_skipped(self):
        lib = self.root / "library" / "precious.mp4"
        sparse(lib, 60 * 1024 * 1024)
        age(lib, 25)
        link = self.root / "trash" / "link.mp4"
        link.symlink_to(lib)
        age(link, 25)
        self.assertEqual(T.candidates(), [])
        T.sweep(dry_run=False)
        self.assertTrue(lib.exists())
        self.assertTrue(link.is_symlink())

    def test_library_and_project_assets_untouched(self):
        lib = self.root / "library" / "precious.mp4"
        sparse(lib, 60 * 1024 * 1024)
        age(lib, 25)
        env = self.root / ".env"
        env.write_text("GROQ_API_KEY=secret\n")
        T.sweep(dry_run=False)
        self.assertTrue(lib.exists())
        self.assertTrue(env.exists())
        self.assertTrue(env.read_text().startswith("GROQ_API_KEY"))

    def test_listing_reports_totals(self):
        item = self.root / "trash" / "20260101-000000-item"
        sparse(item / "a.mp4", 1000)
        (item / "PROMPT.md").write_text("x")
        data = T.listing()
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["total_bytes"], 1001)

    def test_settings_defaults(self):
        cfg = T.settings()
        self.assertTrue(cfg["enabled"])
        self.assertEqual(cfg["max_age_hours"], 24)
        self.assertEqual(cfg["min_bytes"], 50 * 1024 * 1024)


class TrashRouteTests(unittest.TestCase):
    def setUp(self):
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "trash").mkdir()
        (self.root / "library").mkdir()
        (self.root / "data").mkdir()
        self._orig = V.APP_ROOT
        V.APP_ROOT = self.root
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        V.APP_ROOT = self._orig
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def _req(self, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data,
                                     headers={"Content-Type": "application/json",
                                              "X-V2S-Token": server.TOKEN})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode())

    def test_get_trash_reports_candidates_and_settings(self):
        big = self.root / "trash" / "a.mp4"
        sparse(big, 60 * 1024 * 1024)
        age(big, 25)
        code, data = self._req("/api/trash")
        self.assertEqual(code, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["candidates"]), 1)
        self.assertEqual(data["settings"]["max_age_hours"], 24)

    def test_purge_requires_confirm(self):
        code, data = self._req("/api/trash/purge", {"dry_run": False})
        self.assertEqual(code, 400)
        self.assertFalse(data["ok"])

    def test_purge_dry_run_does_not_delete(self):
        big = self.root / "trash" / "a.mp4"
        sparse(big, 60 * 1024 * 1024)
        age(big, 25)
        code, data = self._req("/api/trash/purge", {"confirm": False, "dry_run": True})
        self.assertEqual(code, 200)
        self.assertTrue(big.exists())

    def test_purge_confirmed_deletes(self):
        big = self.root / "trash" / "a.mp4"
        sparse(big, 60 * 1024 * 1024)
        age(big, 25)
        code, data = self._req("/api/trash/purge", {"confirm": True, "dry_run": False})
        self.assertEqual(code, 200)
        self.assertEqual(data["count"], 1)
        self.assertFalse(big.exists())


class ManualSelectionTests(IsolatedTrashCase):
    """The drawer's tick-boxes delete exactly what was ticked."""

    def test_all_files_lists_every_regular_file_with_eligibility(self):
        item = self.root / "trash" / "20260101-000000-item"
        sparse(item / "clip.mp4", 60 * 1024 * 1024)
        (item / "PROMPT.md").write_text("# hi\n")
        age(item, 25)
        age(item / "clip.mp4", 25)
        files = T.all_files()
        self.assertEqual(len(files), 2)
        by_name = {Path(f["path"]).name: f for f in files}
        self.assertEqual(by_name["PROMPT.md"]["bytes"], 5)
        self.assertFalse(by_name["PROMPT.md"]["eligible"])
        self.assertTrue(by_name["clip.mp4"]["eligible"])

    def test_purge_paths_deletes_a_small_selected_file(self):
        md = self.root / "trash" / "20260101-000000-item" / "PROMPT.md"
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text("# hi\n")
        rows = T.purge_paths([str(md)])
        self.assertEqual(len(rows), 1)
        self.assertNotIn("error", rows[0])
        self.assertFalse(md.exists())

    def test_purge_paths_dry_run_deletes_nothing(self):
        md = self.root / "trash" / "note.md"
        md.write_text("# hi\n")
        rows = T.purge_paths([str(md)], dry_run=True)
        self.assertEqual(rows[0]["action"], "dry-run")
        self.assertTrue(md.exists())

    def test_purge_paths_refuses_outside_trash(self):
        outside = self.root / "library" / "precious.md"
        outside.write_text("x")
        rows = T.purge_paths([str(outside)])
        self.assertIn("outside trash", rows[0]["error"])
        self.assertTrue(outside.exists())

    def test_purge_paths_refuses_traversal(self):
        rows = T.purge_paths(["../../etc/passwd"])
        self.assertIn("outside trash", rows[0]["error"])

    def test_purge_paths_refuses_a_symlink(self):
        target = self.root / "library" / "precious.mp4"
        target.write_bytes(b"x")
        link = self.root / "trash" / "link.mp4"
        link.symlink_to(target)
        rows = T.purge_paths([str(link)])
        self.assertIn("symlink", rows[0]["error"])
        self.assertTrue(target.exists())

    def test_purge_paths_logs_each_action(self):
        md = self.root / "trash" / "note.md"
        md.write_text("x")
        T.purge_paths([str(md)])
        self.assertEqual(self.audit_rows()[-1]["action"], "purge")
        self.assertEqual(self.audit_rows()[-1]["reason"], "selected")

    def test_selected_item_directory_deletes_its_contents(self):
        item = self.root / "trash" / "20260101-000000-item"
        (item / "nested").mkdir(parents=True)
        (item / "nested" / "note.md").write_text("recoverable")
        rows = T.purge_paths([str(item)])
        self.assertEqual(len(rows), 1)
        self.assertNotIn("error", rows[0])
        self.assertEqual(rows[0]["bytes"], len("recoverable"))
        self.assertFalse(item.exists())

    def test_selected_item_with_symlink_is_refused_without_deleting_target(self):
        item = self.root / "trash" / "item"
        item.mkdir()
        target = self.root / "library" / "precious.md"
        target.write_text("keep")
        (item / "link.md").symlink_to(target)
        rows = T.purge_paths([str(item)])
        self.assertIn("contains symlink", rows[0]["error"])
        self.assertTrue(item.is_dir())
        self.assertTrue(target.is_file())


class ManualSelectionRouteTests(TrashRouteTests):
    def test_get_trash_reports_files(self):
        md = self.root / "trash" / "note.md"
        md.write_text("x")
        code, data = self._req("/api/trash")
        self.assertEqual(code, 200)
        self.assertEqual(len(data["files"]), 1)

    def test_purge_selected_paths(self):
        small = self.root / "trash" / "note.md"
        small.write_text("x")
        big = self.root / "trash" / "a.mp4"
        sparse(big, 60 * 1024 * 1024)
        age(big, 25)
        code, data = self._req("/api/trash/purge",
                               {"confirm": True, "dry_run": False, "paths": [str(small)]})
        self.assertEqual(code, 200)
        self.assertEqual(data["count"], 1)
        self.assertFalse(small.exists())
        self.assertTrue(big.exists(), "a non-selected big file must survive")

    def test_purge_selected_item_directory(self):
        item = self.root / "trash" / "20260101-000000-item"
        (item / "folder").mkdir(parents=True)
        (item / "folder" / "small.md").write_text("x")
        code, data = self._req("/api/trash/purge",
                               {"confirm": True, "dry_run": False, "paths": [str(item)]})
        self.assertEqual(code, 200)
        self.assertEqual(data["count"], 1)
        self.assertFalse(item.exists())

    def test_purge_paths_still_requires_confirm(self):
        small = self.root / "trash" / "note.md"
        small.write_text("x")
        code, data = self._req("/api/trash/purge", {"paths": [str(small)]})
        self.assertEqual(code, 400)
        self.assertTrue(small.exists())

    def test_empty_paths_is_treated_as_the_auto_sweep(self):
        # Documented fallback: an empty selection means "use the 24 h rule",
        # never "delete everything".
        small = self.root / "trash" / "note.md"
        small.write_text("x")
        code, data = self._req("/api/trash/purge",
                               {"confirm": True, "dry_run": False, "paths": []})
        self.assertEqual(code, 200)
        self.assertEqual(data["count"], 0)
        self.assertTrue(small.exists())


if __name__ == "__main__":
    unittest.main()
