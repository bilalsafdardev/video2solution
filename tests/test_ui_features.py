"""Tests for grouped documents, custom titles, downloads and category routing."""
import http.client
import io
import json
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import documents as D  # noqa: E402
import document_builder as DB  # noqa: E402
import groups as G     # noqa: E402
import server          # noqa: E402
import vslib as V      # noqa: E402


class GroupRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.registry = Path(self.tmp.name) / "groups.json"
        self.patch = mock.patch.object(G, "REGISTRY", self.registry)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_group_is_created_once_and_can_be_renamed(self):
        first = G.ensure("React basics", "documents")
        again = G.ensure("React basics", "courses")
        self.assertEqual(first["id"], again["id"])
        self.assertEqual(first["kind"], "documents", "existing kind must be preserved")
        renamed = G.rename(first["id"], "Frontend basics")
        self.assertEqual(renamed["name"], "Frontend basics")
        self.assertEqual(len(G.list_groups()), 1)

    def test_group_can_be_removed_and_stops_resolving(self):
        group = G.ensure("React basics", "documents")
        removed = G.remove(group["id"])
        self.assertTrue(removed["removed"])
        self.assertEqual(G.list_groups(), [])
        self.assertIsNone(G.find("React basics"))
        self.assertIsNone(G.find(group["id"]))
        self.assertIsNone(G.remove(group["id"]))

    def test_old_group_name_resolves_after_rename(self):
        group = G.ensure("React basics", "documents")
        G.rename(group["id"], "Frontend basics")
        self.assertEqual(G.find("React basics")["id"], group["id"])
        self.assertEqual(G.find("frontend basics")["id"], group["id"])


class DocumentGroupingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.registry = Path(self.tmp.name) / "documents.json"
        self.dir = Path(self.tmp.name) / "files"
        self.dir.mkdir()
        self.patches = [
            mock.patch.object(D, "REGISTRY", self.registry),
            mock.patch.object(D, "DOCS_DIR", self.dir),
            mock.patch.object(D, "APP_ROOT", Path(self.tmp.name)),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        self.tmp.cleanup()

    def test_topic_is_stored_and_document_can_be_renamed(self):
        source = self.dir / "upload.txt"
        source.write_text("hello world", encoding="utf-8")
        with mock.patch.object(D, "to_markdown", return_value=None):
            entry, _ = D.register(source, owner="item", topic="React basics")
        self.assertEqual(entry["topic"], "React basics")
        renamed = D.rename(entry["id"], "Study notes")
        self.assertEqual(renamed["name"], "Study notes")
        self.assertEqual(renamed["topic"], "React basics")


class ApiUiFeatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Path(self.tmp.name) / "library"
        self.item = self.lib / "demo-direct"
        self.item.mkdir(parents=True)
        V.set_state(self.item, "ready", stage="ready", workflow="B",
                    title="Old title", group="React basics")
        (self.item / "GUIDE.md").write_text("# Demo\n", encoding="utf-8")
        self.group_registry = Path(self.tmp.name) / "groups.json"
        self.doc_registry = Path(self.tmp.name) / "documents.json"
        self.doc_dir = Path(self.tmp.name) / "docs"
        self.doc_dir.mkdir()
        self.patches = [
            mock.patch.object(server, "LIB", self.lib),
            mock.patch.object(G, "REGISTRY", self.group_registry),
            mock.patch.object(D, "REGISTRY", self.doc_registry),
            mock.patch.object(D, "DOCS_DIR", self.doc_dir),
        ]
        for patch in self.patches:
            patch.start()
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        for patch in reversed(self.patches):
            patch.stop()
        self.tmp.cleanup()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"X-V2S-Token": server.TOKEN}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            conn.request(method, path,
                         body=json.dumps(body) if body is not None else None,
                         headers=headers)
            resp = conn.getresponse()
            return resp.status, resp.getheader("Content-Disposition"), resp.read()
        finally:
            conn.close()

    def test_delete_group_endpoint_removes_group(self):
        group = G.ensure("React basics", "documents")
        status, _, body = self.request("DELETE", "/api/groups/" + group["id"])
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["group"]["removed"])
        status, _, body = self.request("GET", "/api/groups")
        self.assertEqual(json.loads(body)["groups"], [])
        status, _, _ = self.request("DELETE", "/api/groups/missing")
        self.assertEqual(status, 404)

    def test_group_rename_updates_member_documents_and_items(self):
        group = G.ensure("React basics", "documents")
        V.set_state(self.item, V.load_status(self.item).get("state", "ready"),
                    group=group["name"])
        D.save_registry({"documents": [{
            "id": "d1", "name": "note.txt", "type": "Text", "bytes": 4,
            "path": "data/documents/d1.txt", "topic": group["name"], "removed": False,
        }]})
        status, _, _ = self.request("POST", "/api/rename", {
            "kind": "group", "id": group["id"], "title": "Frontend basics"})
        self.assertEqual(status, 200)
        self.assertEqual(D.list_documents()[0]["topic"], "Frontend basics")
        self.assertEqual(V.load_status(self.item)["group"], "Frontend basics")

    def test_unregistered_topic_rename_cascades_without_junk_group(self):
        V.set_state(self.item, V.load_status(self.item).get("state", "ready"),
                    group="Legacy Topic")
        D.save_registry({"documents": [{
            "id": "legacy", "name": "legacy.txt", "type": "Text", "bytes": 4,
            "path": "data/documents/legacy.txt", "topic": "Legacy Topic", "removed": False,
        }]})
        status, _, _ = self.request("POST", "/api/rename", {
            "kind": "group", "id": "Legacy Topic", "title": "New Topic"})
        self.assertEqual(status, 200)
        self.assertEqual(V.load_status(self.item)["group"], "New Topic")
        self.assertEqual(D.list_documents()[0]["topic"], "New Topic")
        self.assertFalse([g for g in G.list_groups() if g["id"] == "legacy-topic"])

    def test_document_download_header_uses_renamed_display_name(self):
        source = self.doc_dir / "stored.bin"
        source.write_bytes(b"body")
        D.save_registry({"documents": [{
            "id": "d2", "name": "old.txt", "type": "Text", "bytes": 4,
            "path": str(source), "removed": False,
        }]})
        self.request("POST", "/api/rename", {"kind": "document", "id": "d2",
                                             "title": "new name.txt"})
        status, disposition, _ = self.request("GET", "/api/document-file?id=d2")
        self.assertEqual(status, 200)
        self.assertIn("new name.txt", disposition or "")

    def test_group_create_and_rename_round_trip(self):
        status, _, body = self.request("POST", "/api/groups",
                                       {"name": "React basics", "kind": "documents"})
        self.assertEqual(status, 200)
        group_id = json.loads(body)["group"]["id"]
        status, _, body = self.request("POST", "/api/rename",
                                       {"kind": "group", "id": group_id,
                                        "title": "Frontend basics"})
        self.assertEqual(status, 200)
        self.assertIn("Frontend basics", json.loads(body)["item"]["name"])

    def test_item_title_rename_persists_and_reaches_library_rows(self):
        status, _, _ = self.request("POST", "/api/rename",
                                    {"kind": "item", "id": "demo-direct",
                                     "title": "My custom title"})
        self.assertEqual(status, 200)
        self.assertEqual(V.load_status(self.item)["title"], "My custom title")
        status, _, body = self.request("GET", "/api/library")
        row = next(r for r in json.loads(body)["items"] if r["slug"] == "demo-direct")
        self.assertEqual(row["title"], "My custom title")
        self.assertEqual(row["group"], "React basics")

    def test_file_download_sets_attachment_and_zip_works(self):
        status, disposition, body = self.request(
            "GET", "/api/file?slug=demo-direct&path=GUIDE.md&download=1")
        self.assertEqual(status, 200)
        self.assertIn("attachment", disposition or "")
        self.assertEqual(body, b"# Demo\n")
        status, disposition, body = self.request("GET", "/api/files.zip?slug=demo-direct")
        self.assertEqual(status, 200)
        self.assertIn("attachment", disposition or "")
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            self.assertIn("GUIDE.md", archive.namelist())

    def test_document_file_download_and_group_zip(self):
        source = self.doc_dir / "note.txt"
        source.write_text("note body", encoding="utf-8")
        D.save_registry({"documents": [{"id": "n1", "name": "note.txt", "type": "Text",
                                        "bytes": 9, "path": str(source),
                                        "topic": "React basics", "removed": False}]})
        status, disposition, body = self.request("GET", "/api/document-file?id=n1")
        self.assertEqual(status, 200)
        self.assertIn("attachment", disposition or "")
        self.assertEqual(body, b"note body")


class FrontendFeatureTests(unittest.TestCase):
    def test_workflow_b_is_not_categorized_as_video(self):
        source = (ROOT / "components" / "shared.js").read_text(encoding="utf-8")
        self.assertIn("if (i.workflow === 'B') return 'documents'", source)
        self.assertIn("const group = groupFor(i.group)", source)

    def test_reader_has_download_controls(self):
        source = (ROOT / "components" / "reader.js").read_text(encoding="utf-8")
        self.assertIn("Download all (.zip)", source)
        self.assertIn("download=1", source)
        self.assertIn(">Download</a>", source)

    def test_every_library_section_has_add_run_control(self):
        source = (ROOT / "components" / "react-library.js").read_text(encoding="utf-8")
        self.assertIn('className="btn small section-add"', source)
        self.assertIn("workflow: c[0] === 'documents' ? 'B' : 'A'", source)
        self.assertNotIn("empty-add", source)

    def test_section_add_control_sets_intake_workflow(self):
        actions = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("if (options.workflow) S.intakeWorkflow = options.workflow", actions)
        intake = (ROOT / "components" / "intake.js").read_text(encoding="utf-8")
        self.assertIn("useState(S.intakeWorkflow || 'A')", intake)

    def test_documents_section_shows_bundle_rows_not_input_files(self):
        source = (ROOT / "components" / "react-library.js").read_text(encoding="utf-8")
        self.assertIn("i.bundle === 'documents'", source)
        self.assertIn("inputs in 1 bundle", source)
        self.assertIn("1 collective output", source)
        self.assertNotIn("docTopics", source)

    def test_intake_has_only_the_playlist_choice(self):
        source = (ROOT / "components" / "intake.js").read_text(encoding="utf-8")
        self.assertIn('id="isPlaylist"', source)
        self.assertNotIn("hermesFlavor", source)
        self.assertNotIn('id="deep"', source)
        self.assertNotIn("opt-in", source)

    def test_smallest_type_is_readable(self):
        css = (ROOT / "style.scss").read_text(encoding="utf-8")
        self.assertIn("--fs-xs:14px", css)
        self.assertNotIn("--fs-xs:13px", css)
        self.assertIn("min-height:var(--space-7); font-size:var(--fs-xs)", css)

    def test_library_copy_is_plain_language(self):
        source = (ROOT / "components" / "react-library.js").read_text(encoding="utf-8")
        self.assertIn("i.workflow === 'B' ? 'Files only' : 'Video link'", source)
        self.assertNotIn("`workflow ${i.workflow}`", source)
        self.assertIn("Nothing here yet.", source)

    def test_danger_menu_item_uses_readable_class(self):
        source = (ROOT / "components" / "dialogs.js").read_text(encoding="utf-8")
        self.assertNotIn("style=${entry.danger", source)
        self.assertIn("className=${entry.danger ? 'danger' : ''}", source)
        css = (ROOT / "style.scss").read_text(encoding="utf-8")
        self.assertIn(".menu button.danger { color:var(--color-failed); background:var(--color-board) }", css)

    def test_drawers_have_no_kicker_eyebrows(self):
        for name in ("manual", "trash"):
            source = (ROOT / "components" / f"{name}.js").read_text(encoding="utf-8")
            self.assertNotIn('className="eyebrow"', source)

    def test_group_management_lives_in_library_not_intake(self):
        intake = (ROOT / "components" / "intake.js").read_text(encoding="utf-8")
        self.assertNotIn('id="group"', intake)
        self.assertNotIn("group_kind", intake)
        library = (ROOT / "components" / "react-library.js").read_text(encoding="utf-8")
        self.assertIn("group-manager", library)
        self.assertIn("actions.deleteGroup(group.id)", library)
        self.assertIn('id="newGroupKind"', library)
        self.assertIn("actions.rename('group', group.id, group.name)", library)

    def test_reader_splits_bundle_files_from_collective_output(self):
        source = (ROOT / "components" / "reader.js").read_text(encoding="utf-8")
        self.assertIn("Input bundle", source)
        self.assertIn("Collective output", source)
        self.assertIn("inputFiles", source)


class CustomTitleTests(unittest.TestCase):
    def test_custom_title_wins_over_meta_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "item"
            item.mkdir()
            (item / "transcript.md").write_text("[00:01] Demo line.\n", encoding="utf-8")
            (item / "meta.json").write_text(json.dumps({"title": "Original title"}),
                                            encoding="utf-8")
            V.set_state(item, "ready", title="My custom name", custom_title=True)
            doc, _ = DB.build_meta(item, "Write a guide", [], "AI agent", "A")
        self.assertIn("My custom name", doc)
        self.assertNotIn("Original title", doc)


if __name__ == "__main__":
    unittest.main()
