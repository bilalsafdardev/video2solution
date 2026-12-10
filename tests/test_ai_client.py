import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ai_client  # noqa: E402


def env_without(*names):
    return {k: v for k, v in os.environ.items() if k not in names}


class AIClientFallbackTests(unittest.TestCase):
    def setUp(self):
        # Client-side TPM pacing is for production; keep the suite fast.
        self._budget = ai_client.TPM_BUDGET
        ai_client.TPM_BUDGET = 10 ** 9
        ai_client._rate_window.clear()

    def tearDown(self):
        ai_client.TPM_BUDGET = self._budget
        ai_client._rate_window.clear()

    def test_complete_falls_back_to_openrouter_on_groq_429(self):
        err = ai_client.AIError("rate limit", retryable=True, provider="groq", status=429)
        with patch.object(ai_client, "groq_complete", side_effect=err), \
             patch.object(ai_client, "openrouter_complete", return_value="fallback-ok") as orb, \
             patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            self.assertEqual(ai_client.complete("p"), "fallback-ok")
            orb.assert_called_once()

    def test_complete_raises_without_openrouter_key(self):
        err = ai_client.AIError("rate limit", retryable=True, provider="groq", status=429)
        with patch.object(ai_client, "groq_complete", side_effect=err), \
             patch.dict(os.environ, env_without("OPENROUTER_API_KEY"), clear=True):
            with self.assertRaises(ai_client.AIError):
                ai_client.complete("p")

    def test_complete_falls_back_when_groq_key_missing(self):
        err = ai_client.AIError("no GROQ_API_KEY in the app's own .env", retryable=False, provider="groq")
        with patch.object(ai_client, "groq_complete", side_effect=err), \
             patch.object(ai_client, "openrouter_complete", return_value="fallback-ok"), \
             patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            self.assertEqual(ai_client.complete("p"), "fallback-ok")

    def test_fallback_not_used_for_groq_auth_failure(self):
        err = ai_client.AIError("auth failed", retryable=False, provider="groq", status=401)
        with patch.object(ai_client, "groq_complete", side_effect=err), \
             patch.object(ai_client, "openrouter_complete") as orb, \
             patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            with self.assertRaises(ai_client.AIError):
                ai_client.complete("p")
            orb.assert_not_called()

    def test_groq_missing_key_raises_cleanly(self):
        with patch.dict(os.environ, env_without("GROQ_API_KEY"), clear=True):
            with self.assertRaises(ai_client.AIError):
                ai_client.groq_complete("p")

    def test_impossible_reservation_fails_without_waiting(self):
        ai_client.TPM_BUDGET = 10
        with patch.object(ai_client.time, "sleep") as sleep:
            with self.assertRaisesRegex(ai_client.AIError, "exceeds configured TPM_BUDGET"):
                ai_client._reserve("prompt", None, max_tokens=20)
        sleep.assert_not_called()

    def test_reserve_waits_for_cooldown_instead_of_failing_fast(self):
        import rate_limit
        state_dir = tempfile.mkdtemp()
        env = patch.dict(os.environ, {
            "V2S_SHARED_RATE": "1", "V2S_RATE_STATE": str(Path(state_dir) / "state.json")})
        env.start()
        try:
            rate_limit.reset()
            rate_limit.note_rate_limit("groq_text", "5")
            with patch.object(ai_client.rate_limit, "reserve", return_value=True) as reserve:
                ai_client._reserve("p", None, max_tokens=10)
            reserve.assert_called_once()
        finally:
            env.stop()

    def test_groq_rate_limit_preserves_retry_after(self):
        with patch.object(ai_client, "_key", return_value="test-key"), \
             patch.object(ai_client, "_post_json",
                          return_value=(429, {"error": "slow down", "retry_after": "7"}, 1)), \
             patch.object(ai_client, "_log"):
            with self.assertRaises(ai_client.AIError) as ctx:
                ai_client.groq_complete("p")
        self.assertEqual(ctx.exception.retry_after, "7")
        self.assertIn("Retry-After: 7", ctx.exception.reason)


if __name__ == "__main__":
    unittest.main()
