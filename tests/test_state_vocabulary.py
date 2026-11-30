"""S6: the state vocabulary must advertise only states the app actually writes."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import vslib as V  # noqa: E402


class StateVocabularyTests(unittest.TestCase):
    def test_dead_blueprint_states_are_not_advertised(self):
        for dead in ("building", "verifying", "done", "archived"):
            self.assertNotIn(dead, V.STATES, dead)
            self.assertNotIn(dead, V.DONE_STATES, dead)

    def test_live_states_remain(self):
        for live in ("queued", "ingesting", "understanding", "blueprint-ready", "failed"):
            self.assertIn(live, V.STATES, live)


if __name__ == "__main__":
    unittest.main()
