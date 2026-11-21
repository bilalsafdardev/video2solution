#!/usr/bin/env python3
"""Unit tests for vslib + ingest helpers (stdlib unittest, no network)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import vslib as V
import ingest as I


class TestVslib(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vs-test-"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_slugify(self):
        self.assertEqual(V.slugify("Bash in 100 Seconds!"), "bash-in-100-seconds")
        self.assertEqual(V.slugify(""), "video")
        self.assertTrue(len(V.slugify("x" * 200)) <= 60)

    def test_trim_meta_size(self):
        raw = {"id": "abc", "title": "T", "description": "d" * 50000,
               "tags": [f"tag{i}" for i in range(100)], "formats": [{"url": "u" * 500}] * 50}
        m = V.trim_meta(raw)
        self.assertLessEqual(len(json.dumps(m)), 10000)
        self.assertNotIn("formats", m)
        self.assertEqual(m["id"], "abc")

    def test_atomic_write_and_state(self):
        item = self.tmp / "item"
        item.mkdir()
        V.set_state(item, "queued", video_id="vid1", title="T")
        V.set_state(item, "ingesting")
        V.set_state(item, "understanding", engine="groq")
        st = V.load_status(item)
        self.assertEqual(st["state"], "understanding")
        self.assertEqual(st["engine"], "groq")
        self.assertEqual(len(st["history"]), 3)
        self.assertEqual(st["video_id"], "vid1")

    def test_find_by_video_id_and_list(self):
        a = self.tmp / "a-video1"
        a.mkdir()
        V.set_state(a, "understanding", video_id="video1", title="A")
        parent = self.tmp / "pl"
        child = parent / "b-video2"
        child.mkdir(parents=True)
        V.set_state(child, "queued", video_id="video2", title="B")
        self.assertEqual(V.find_by_video_id(self.tmp, "video1"), a)
        self.assertEqual(V.find_by_video_id(self.tmp, "video2"), child)
        self.assertIsNone(V.find_by_video_id(self.tmp, "nope"))
        rows = V.list_items(self.tmp)
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["parent"] for r in rows if r["slug"] == "b-video2"], ["pl"])

    def test_playlist_rollup(self):
        parent = self.tmp / "pl"
        c1 = parent / "c1"
        c1.mkdir(parents=True)
        V.set_state(c1, "blueprint-ready", video_id="v1")
        V.atomic_json_write(parent / "playlist.json",
                            {"id": "PL", "title": "T", "children": [{"video_id": "v1", "slug": "c1", "title": "C1"}]})
        V.rollup_playlist(parent)
        pl = V.read_json(parent / "playlist.json")
        self.assertEqual(pl["counts"], {"blueprint-ready": 1})
        self.assertIn("blueprint-ready", (parent / "INDEX.md").read_text())


class TestIngestHelpers(unittest.TestCase):
    def test_vtt_dedupe_and_tags(self):
        vtt = ("WEBVTT\nKind: captions\nLanguage: en\n\n"
               "00:00:01.000 --> 00:00:03.000\n<c.color>hello</c> world\n\n"
               "00:00:03.000 --> 00:00:05.000\nhello world\n\n"
               "00:00:05.000 --> 00:00:07.000\nsecond line\n")
        p = Path(tempfile.mkdtemp()) / "t.vtt"
        p.write_text(vtt)
        lines = I.vtt_to_lines(p)
        self.assertEqual(len(lines), 2)              # rolling duplicate removed
        self.assertEqual(lines[0], (1, "hello world"))  # tags stripped
        self.assertEqual(I.fmt_ts(3661), "1:01:01")
        self.assertEqual(I.fmt_ts(61), "01:01")

    def test_quality_gate(self):
        ok, _ = I.quality_gate([(i, f"unique line number {i} with enough text") for i in range(20)])
        self.assertTrue(ok)
        ok, why = I.quality_gate([])
        self.assertFalse(ok)
        ok, why = I.quality_gate([(i, "same") for i in range(20)])
        self.assertFalse(ok)
        self.assertIn("repeating", why)
        ok, why = I.quality_gate([(0, "short")])
        self.assertFalse(ok)

    def test_is_playlist_url(self):
        self.assertTrue(I.is_playlist_url("https://www.youtube.com/playlist?list=PLx"))
        self.assertFalse(I.is_playlist_url("https://www.youtube.com/watch?v=abc"))
        self.assertFalse(I.is_playlist_url("https://youtu.be/abc"))

    def test_lang_map(self):
        self.assertEqual(I.LANG_MAP.get("urdu"), "ur")
        self.assertEqual(I.LANG_MAP.get("english"), "en")


if __name__ == "__main__":
    unittest.main(verbosity=2)
