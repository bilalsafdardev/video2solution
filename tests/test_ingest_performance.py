import io
import json
import sys
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ai_client  # noqa: E402
import ingest  # noqa: E402


class CaptionDiscoveryTests(unittest.TestCase):
    def test_metadata_without_caption_tracks_skips_ytdlp_probes(self):
        meta = {"language": "ur", "subtitles": {}, "automatic_captions": {}}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(ingest, "fetch_vtt") as fetch, \
             patch.object(ingest, "progress"):
            result = ingest.captions_path("https://example.invalid/video", meta, Path(tmp))
        self.assertEqual(result, (None, None, None))
        fetch.assert_not_called()

    def test_manual_english_uses_only_the_available_track(self):
        lines = [(i * 20, f"Source point {i}: follow the process and check every result.")
                 for i in range(5)]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(ingest, "fetch_vtt", return_value=Path(tmp) / "captions.vtt") as fetch, \
             patch.object(ingest, "vtt_to_lines", return_value=lines), \
             patch.object(ingest, "progress"):
            result = ingest.captions_path(
                "https://example.invalid/video",
                {"language": "en", "subtitles": {"en": [{}]}, "automatic_captions": {}},
                Path(tmp))
        self.assertEqual(result, (lines, "en", "captions-manual-en"))
        fetch.assert_called_once_with(
            "https://example.invalid/video", Path(tmp), "en", auto=False)

    def test_missing_caption_metadata_keeps_legacy_fallback_ladder(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(ingest, "fetch_vtt", return_value=None) as fetch, \
             patch.object(ingest, "progress"):
            ingest.captions_path(
                "https://example.invalid/video", {"language": "ur"}, Path(tmp))
        self.assertEqual(fetch.call_count, 3)


class GroqRequestTests(unittest.TestCase):
    def test_audio_download_uses_parallel_fragments(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def fake_run(args, timeout):
                calls.append(args)
                if args[0] == "yt-dlp":
                    (root / "src.m4a").write_bytes(b"source")
                elif args[0] == "ffmpeg":
                    Path(args[-1]).write_bytes(b"prepared")
                return 0, "", ""

            with patch.object(ingest, "run", side_effect=fake_run), \
                 patch.object(ingest, "progress"):
                result = ingest.download_audio("https://example.invalid/video", root)

        self.assertEqual(result, root / "audio16k.m4a")
        self.assertIn("--concurrent-fragments", calls[0])
        self.assertEqual(calls[0][calls[0].index("--concurrent-fragments") + 1], "4")

    def test_model_is_selected_for_the_endpoint(self):
        requests = []
        response_body = json.dumps({"text": "ok", "segments": []}).encode()

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return response_body

        def fake_open(request, timeout):
            requests.append(request)
            return FakeResponse()

        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(ingest, "_LAST_GROQ", [0.0]), \
             patch.object(ingest.time, "monotonic", return_value=100.0), \
             patch.object(ingest.time, "sleep"), \
             patch.object(ingest.urllib.request, "urlopen", side_effect=fake_open):
            audio = Path(tmp) / "audio.m4a"
            audio.write_bytes(b"audio")
            ingest.groq_post("transcriptions", audio, "key")
            ingest.groq_post("translations", audio, "key")

        self.assertIn(f"\r\n\r\n{ingest.GROQ_TRANSCRIPTION_MODEL}\r\n".encode(),
                      requests[0].data)
        self.assertIn(f"\r\n\r\n{ingest.GROQ_TRANSLATION_MODEL}\r\n".encode(),
                      requests[1].data)

    def test_chunk_loop_has_no_second_delay_after_request_pacing(self):
        responses = [
            {"language": "en", "segments": [
                {"start": 0, "text": "First chunk gives a distinct, complete explanation of the first topic."}]},
            {"language": "en", "segments": [
                {"start": 0, "text": "Second chunk gives another complete and distinct explanation of the next topic."}]},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "audio.m4a"
            audio.write_bytes(b"audio")
            chunks = [(audio, 0.0), (audio, 30.0)]
            with patch.object(ingest, "groq_key", return_value="key"), \
                 patch.object(ingest, "download_audio", return_value=audio), \
                 patch.object(ingest, "split_chunks", return_value=chunks), \
                 patch.object(ingest, "groq_post", side_effect=responses) as post, \
                 patch.object(ingest, "progress"), \
                 patch.object(ingest.time, "sleep") as sleep:
                lines, lang, engine = ingest.groq_path("https://example.invalid/video", Path(tmp))

        self.assertEqual(post.call_count, 2)
        sleep.assert_not_called()
        self.assertEqual(lang, "en")
        self.assertEqual(engine, "groq")
        self.assertEqual(len(lines), 2)

    def test_audio_rate_limit_surfaces_retry_after(self):
        headers = Message()
        headers["Retry-After"] = "9"
        error = urllib.error.HTTPError(
            "https://api.groq.com/audio", 429, "Too Many Requests", headers,
            io.BytesIO(b"slow down"))
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(ingest, "_LAST_GROQ", [0.0]), \
             patch.object(ingest.time, "monotonic", return_value=100.0), \
             patch.object(ingest.time, "sleep"), \
             patch.object(ingest.urllib.request, "urlopen", side_effect=error):
            audio = Path(tmp) / "audio.m4a"
            audio.write_bytes(b"audio")
            with self.assertRaises(ingest.IngestError) as ctx:
                ingest.groq_post("transcriptions", audio, "key")
        self.assertIn("Retry-After: 9", ctx.exception.reason)
        self.assertTrue(ctx.exception.retryable)

    def test_translation_chunks_fit_the_configured_token_budget(self):
        budget = ai_client.TPM_BUDGET
        ai_client.TPM_BUDGET = 3000
        lines = [(i * 10, f"Line {i}: " + ("source evidence and practical steps. " * 8))
                 for i in range(24)]
        prompts = []

        def translate(marked):
            prompts.append(marked)
            input_tokens, max_tokens = ingest._translation_token_limits(marked)
            self.assertLessEqual(input_tokens + max_tokens, ai_client.TPM_BUDGET)
            return marked

        try:
            with patch.object(ingest, "_ai_translate", side_effect=translate), \
                 patch.object(ingest.time, "sleep"):
                result, _, _ = ingest.translate_lines(lines, "ur")
        finally:
            ai_client.TPM_BUDGET = budget

        self.assertEqual(len(result), len(lines))
        self.assertGreater(len(prompts), 1)


if __name__ == "__main__":
    unittest.main()
