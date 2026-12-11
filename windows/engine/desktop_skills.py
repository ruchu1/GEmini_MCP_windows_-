"""Bundled skills discovery and export helpers for standalone DevKit packaging."""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any


def resolve_skills_dir() -> Path | None:
    """Locate the bundled skills directory across dev, portable, and PyInstaller builds."""
    candidates: list[Path] = []
    env_dir = os.environ.get("DEVKIT_SKILLS_DIR", "").strip()
    if env_dir:
        candidates.append(Path(env_dir))

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "skills")

    exe_dir = Path(sys.executable).resolve().parent
    candidates.append(exe_dir / "skills")
    candidates.append(exe_dir.parent / "skills")

    repo_root = Path(__file__).resolve().parents[2]
    candidates.append(repo_root / "skills")

    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def _parse_frontmatter(markdown_text: str) -> tuple[str, str]:
    """Extract name and description from YAML frontmatter without external deps."""
    match = re.match(r"^---\s*\n(.*?)\n---\s*", markdown_text, flags=re.DOTALL)
    if not match:
        return "", ""
    block = match.group(1)
    name = ""
    description = ""
    for line in block.splitlines():
        if line.startswith("name:"):
            name = line.split(":", 1)[1].strip().strip("\"'")
        elif line.startswith("description:"):
            description = line.split(":", 1)[1].strip().strip("\"'")
    return name, description


def list_bundled_skills() -> list[dict[str, Any]]:
    """Return metadata for all bundled skills (the 7 core DevKit skills)."""
    skills_dir = resolve_skills_dir()
    if not skills_dir:
        return []

    items: list[dict[str, Any]] = []
    for child in sorted(skills_dir.iterdir()):
        if not child.is_dir():
            continue
        skill_md = child / "SKILL.md"
        if not skill_md.is_file():
            continue
        text = skill_md.read_text(encoding="utf-8", errors="replace")
        fm_name, fm_desc = _parse_frontmatter(text)
        items.append(
            {
                "id": child.name,
                "name": fm_name or child.name,
                "description": fm_desc,
                "path": str(child),
                "size_bytes": skill_md.stat().st_size,
            }
        )
    return items


def export_bundled_skills(target_dir: str | Path) -> dict[str, Any]:
    """Copy all bundled skill folders into target_dir (e.g. ~/.gemini/skills)."""
    skills_dir = resolve_skills_dir()
    if not skills_dir:
        return {"ok": False, "error": "Bundled skills directory not found", "exported": []}

    dest_root = Path(target_dir).expanduser().resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    exported: list[str] = []
    for child in sorted(skills_dir.iterdir()):
        if not child.is_dir() or not (child / "SKILL.md").is_file():
            continue
        dest_skill = dest_root / child.name
        if dest_skill.exists():
            shutil.rmtree(dest_skill)
        shutil.copytree(child, dest_skill)
        exported.append(child.name)

    return {
        "ok": True,
        "source": str(skills_dir),
        "target": str(dest_root),
        "count": len(exported),
        "exported": exported,
    }


def main() -> int:
    """CLI helper: list or export bundled skills without needing a separate Python install."""
    args = sys.argv[1:]
    if not args or args[0] == "list":
        skills = list_bundled_skills()
        print(f"Bundled skills ({len(skills)}):")
        for item in skills:
            print(f"  - {item['id']}: {item['description'][:90]}")
        return 0
    if args[0] == "export":
        target = args[1] if len(args) > 1 else str(Path.home() / ".gemini" / "skills")
        result = export_bundled_skills(target)
        if result["ok"]:
            print(f"Exported {result['count']} skills to {result['target']}")
            return 0
        print(f"Export failed: {result.get('error')}")
        return 1
    print("Usage: desktop_skills.py [list | export <target_dir>]")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
