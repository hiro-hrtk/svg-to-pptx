"""Codex / Claude Codeのプロジェクト入口とライセンスを検証する。"""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parent.parent


class AgentCompatibilityTests(unittest.TestCase):
    def test_codex_and_claude_skill_entries_are_available(self):
        canonical = ROOT / ".agents/skills/svg-to-pptx/SKILL.md"
        claude = ROOT / ".claude/skills/svg-to-pptx/SKILL.md"
        self.assertTrue(canonical.is_file())
        self.assertTrue(claude.is_file())
        content = claude.read_text(encoding="utf-8")
        self.assertIn("name: svg-to-pptx", content)
        self.assertIn("../../../.agents/skills/svg-to-pptx/SKILL.md", content)
        self.assertTrue((claude.parent / "../../../.agents/skills/svg-to-pptx/SKILL.md").resolve().is_file())

    def test_mit_license_is_present(self):
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(license_text.startswith("MIT License\n"))
        self.assertIn("Copyright (c) 2026 hiro-hrtk", license_text)


if __name__ == "__main__":
    unittest.main()
