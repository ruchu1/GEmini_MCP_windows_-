from __future__ import annotations

import pathlib
import sys
import zipfile

DEVKIT_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DEVKIT_DIR / "installer"))

import skill_packager  # noqa: E402


def test_all_seven_universal_skills_validate_and_package(tmp_path: pathlib.Path) -> None:
    manifest = skill_packager.package_skills(DEVKIT_DIR / "skills", tmp_path / "dist_skills")
    assert manifest["ok"] is True, manifest["errors"]
    assert manifest["count"] == 7
    expected = {
        "antigravity-dev-engine",
        "fast-file-ops",
        "ponytail-audit",
        "repo-skill-router",
        "antigravity-swarm",
        "gemini-frontend-design",
        "deep-research",
    }
    assert {s["name"] for s in manifest["skills"]} == expected

    for ent in manifest["skills"]:
        zpath = pathlib.Path(ent["zip_path"])
        assert zpath.is_file()
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            assert f"{ent['name']}/SKILL.md" in names

    assert (tmp_path / "dist_skills" / "manifest.json").is_file()
    assert (tmp_path / "dist_skills" / "bootstrap_prompt.md").is_file()


def test_skill_validator_rejects_invalid_skills(tmp_path: pathlib.Path) -> None:
    # 1. Missing SKILL.md
    d1 = tmp_path / "missing-md"
    d1.mkdir()
    r1 = skill_packager.validate_skill_dir(d1)
    assert not r1.ok
    assert any("not found" in e for e in r1.errors)

    # 2. Folder mismatch + non-kebab name
    d2 = tmp_path / "bad-folder"
    d2.mkdir()
    (d2 / "SKILL.md").write_text("---\nname: Bad_Name\ndescription: ok\n---\n\nBody text\n", "utf-8")
    r2 = skill_packager.validate_skill_dir(d2)
    assert not r2.ok
    assert any("kebab-case" in e for e in r2.errors)
    assert any("does not match" in e for e in r2.errors)

    # 3. Missing closing frontmatter delimiter
    d3 = tmp_path / "unclosed-fm"
    d3.mkdir()
    (d3 / "SKILL.md").write_text("---\nname: unclosed-fm\ndescription: hi\n", "utf-8")
    r3 = skill_packager.validate_skill_dir(d3)
    assert not r3.ok
    assert any("closing delimiter" in e for e in r3.errors)

    # 4. Empty body + overly long description
    d4 = tmp_path / "empty-body"
    d4.mkdir()
    (d4 / "SKILL.md").write_text(f"---\nname: empty-body\ndescription: {'x' * 520}\n---\n   \n", "utf-8")
    r4 = skill_packager.validate_skill_dir(d4)
    assert not r4.ok
    assert any("too long" in e for e in r4.errors)
    assert any("no instruction content" in e for e in r4.errors)
