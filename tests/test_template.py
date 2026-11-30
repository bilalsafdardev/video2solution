"""S5: Hermes-vault contract lives in a template, selected explicitly."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import extract_intent as X  # noqa: E402
import template as T  # noqa: E402


class TemplateTests(unittest.TestCase):
    def test_template_file_loads_without_pyyaml(self):
        data = T.load_template("hermes-vault")
        self.assertIsNotNone(data)
        self.assertEqual(len(data["required_result"]), 4)
        self.assertTrue(re.compile(data["evidence"], re.I).search("obsidian vault"))

    def test_unknown_template_is_none(self):
        self.assertIsNone(T.load_template("does-not-exist"))

    def test_explicit_template_adds_required_result(self):
        text = X.agent_instructions("Write a guide", "AI agent",
                                    template="hermes-vault")
        self.assertIn("## Required Result", text)

    def test_no_template_keeps_plain_agent_instructions(self):
        text = X.agent_instructions("Write a guide", "AI agent", template="")
        self.assertNotIn("## Required Result", text)

    def test_ui_offers_explicit_template_choice(self):
        source = (ROOT / "components" / "intake.js").read_text(encoding="utf-8")
        self.assertIn('id="template"', source)
        self.assertIn("hermes-vault", source)

    def test_server_has_no_vault_auto_detection(self):
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertNotIn("_hermes_vault_setup", source)


if __name__ == "__main__":
    unittest.main()
