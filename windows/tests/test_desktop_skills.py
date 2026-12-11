"""Unit tests for bundled skills discovery and export."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "windows" / "engine"))

import desktop_skills  # noqa: E402


class DesktopSkillsTests(unittest.TestCase):
    def test_list_and_export_bundled_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_skills = Path(tmp) / "skills"
            s1 = fake_skills / "demo-skill"
            s1.mkdir(parents=True)
            (s1 / "SKILL.md").write_text(
                "---\nname: demo-skill\ndescription: Demo skill desc\n---\n# Body\n",
                encoding="utf-8",
            )
            dest = Path(tmp) / "exported"

            prev = os.environ.get("DEVKIT_SKILLS_DIR")
            os.environ["DEVKIT_SKILLS_DIR"] = str(fake_skills)
            try:
                listed = desktop_skills.list_bundled_skills()
                self.assertEqual(len(listed), 1)
                self.assertEqual(listed[0]["name"], "demo-skill")

                res = desktop_skills.export_bundled_skills(dest)
                self.assertTrue(res["ok"])
                self.assertEqual(res["count"], 1)
                self.assertTrue((dest / "demo-skill" / "SKILL.md").is_file())
            finally:
                if prev is None:
                    os.environ.pop("DEVKIT_SKILLS_DIR", None)
                else:
                    os.environ["DEVKIT_SKILLS_DIR"] = prev


if __name__ == "__main__":
    unittest.main()
