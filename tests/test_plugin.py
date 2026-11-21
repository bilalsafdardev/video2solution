#!/usr/bin/env python3
"""Unit tests for plugin handlers + REST routes (no network; live ingest proven in Step 2)."""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "dashboard"))

SEED = ROOT / "library-seed"


class TestTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["VS_LIBRARY"] = str(SEED)
        import tools
        cls.T = tools

    def test_library_counts(self):
        r = json.loads(self.T.vs_library({}))
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 19)
        r = json.loads(self.T.vs_library({"state": "blueprint-ready"}))
        self.assertEqual(r["count"], 17)
        r = json.loads(self.T.vs_library({"q": "bash in 100"}))
        self.assertEqual(r["count"], 1)

    def test_status_and_traversal(self):
        r = json.loads(self.T.vs_status({"slug": "bash-in-100-seconds-I4EWvMFj37g"}))
        self.assertTrue(r["ok"])
        self.assertTrue(r["has_blueprint"])
        self.assertTrue(r["has_transcript"])
        self.assertEqual(r["status"]["engine"], "groq")
        for bad in ("../../etc", "..", "a/b", ""):
            r = json.loads(self.T.vs_status({"slug": bad}))
            self.assertFalse(r["ok"])

    def test_set_track(self):
        tmp = Path(tempfile.mkdtemp(prefix="vs-track-"))
        try:
            os.environ["VS_LIBRARY"] = str(tmp)
            item = tmp / "x-vid123"
            item.mkdir()
            import vslib as V
            V.set_state(item, "understanding", video_id="vid123", title="X")
            r = json.loads(self.T.vs_set_track({"slug": "x-vid123", "track": "playbook"}))
            self.assertTrue(r["ok"])
            self.assertEqual(V.load_status(item)["track"], "playbook")
            self.assertEqual(V.load_status(item)["state"], "understanding")  # state preserved
            r = json.loads(self.T.vs_set_track({"slug": "x-vid123", "track": "bogus"}))
            self.assertFalse(r["ok"])
        finally:
            os.environ["VS_LIBRARY"] = str(SEED)
            shutil.rmtree(tmp, ignore_errors=True)

    def test_ingest_requires_url(self):
        r = json.loads(self.T.vs_ingest({}))
        self.assertFalse(r["ok"])

    def test_register_wires_tools(self):
        import importlib
        spec = importlib.util.spec_from_file_location("vs_plugin_init", ROOT / "__init__.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        calls = {"tools": [], "skills": []}

        class Ctx:
            def register_tool(self, name, toolset, schema, handler):
                calls["tools"].append((name, toolset))
            def register_skill(self, name, path):
                calls["skills"].append(name)

        mod.register(Ctx())
        names = {n for n, _ in calls["tools"]}
        self.assertEqual(names, {"vs_ingest", "vs_library", "vs_status", "vs_set_track"})
        self.assertTrue(all(t == "video2solution" for _, t in calls["tools"]))


class TestRest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["VS_LIBRARY"] = str(SEED)
        import plugin_api
        cls.API = plugin_api

    def test_library_route(self):
        r = asyncio.run(self.API.library(state="blueprint-ready"))
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 17)

    def test_blueprint_route(self):
        r = asyncio.run(self.API.blueprint(slug="bash-in-100-seconds-I4EWvMFj37g"))
        self.assertTrue(r["ok"])
        self.assertIn("#", r["markdown"])
        r = asyncio.run(self.API.blueprint(slug="nope"))
        self.assertFalse(r["ok"])

    def test_transcript_route(self):
        r = asyncio.run(self.API.transcript(slug="bash-in-100-seconds-I4EWvMFj37g"))
        self.assertTrue(r["ok"])
        self.assertIn("[00:00]", r["markdown"])

    def test_intake_queue(self):
        tmp = Path(tempfile.mkdtemp(prefix="vs-q-"))
        try:
            os.environ["VS_LIBRARY"] = str(tmp)
            body = self.API.IntakeBody(url="https://youtu.be/test", instructions="focus on X")
            r = asyncio.run(self.API.intake(body))
            self.assertTrue(r["ok"])
            q = asyncio.run(self.API.queue())
            self.assertEqual(len(q["queue"]), 1)
            self.assertEqual(q["queue"][0]["instructions"], "focus on X")
        finally:
            os.environ["VS_LIBRARY"] = str(SEED)
            shutil.rmtree(tmp, ignore_errors=True)

    def test_track_route(self):
        r = asyncio.run(self.API.track(self.API.TrackBody(slug="nope", track="briefing")))
        self.assertFalse(r["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
