#!/usr/bin/env python3
"""
skill_packager.py — Strict Gemini.app UploadSkill validator & .zip packager.

Validates every skill folder against Gemini.app's real UploadSkill constraints:
  1. Root of skill folder must contain `SKILL.md`
  2. `SKILL.md` must begin with `---` and have a closing `---` YAML frontmatter delimiter
  3. Frontmatter must define `name` (strict kebab-case: ^[a-z0-9]+(?:-[a-z0-9]+)*$)
  4. Folder name must exactly match `name` in `SKILL.md`
  5. Frontmatter must define non-empty `description` (<= 500 chars to avoid DescriptionTooLong)
  6. Instruction body after closing `---` must be non-empty

Outputs standard `.zip` archives under `dist/skills/<name>.zip`, a machine-readable
`manifest.json`, and a fallback `bootstrap_prompt.md` for chat-based `skills:save_skill`.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any

KEBAB_CASE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_DESCRIPTION_LEN = 500


@dataclass
class SkillValidationResult:
    folder_name: str
    skill_dir: pathlib.Path
    ok: bool
    name: str = ""
    description: str = ""
    body_chars: int = 0
    errors: list[str] = field(default_factory=list)


def _parse_frontmatter(raw: str) -> tuple[dict[str, str], str, list[str]]:
    errors: list[str] = []
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, "", ["SKILL.md does not start with opening frontmatter delimiter '---'"]
    close_idx = -1
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            close_idx = i
            break
    if close_idx == -1:
        return {}, "", ["SKILL.md frontmatter does not have a closing delimiter '---'"]

    meta: dict[str, str] = {}
    for ln in lines[1:close_idx]:
        stripped = ln.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in stripped:
            errors.append(f"Malformed frontmatter line: {ln!r}")
            continue
        k, v = stripped.split(":", 1)
        meta[k.strip()] = v.strip().strip("'\"")

    body = "\n".join(lines[close_idx + 1 :]).strip()
    return meta, body, errors


def validate_skill_dir(skill_dir: pathlib.Path) -> SkillValidationResult:
    folder_name = skill_dir.name
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return SkillValidationResult(
            folder_name=folder_name,
            skill_dir=skill_dir,
            ok=False,
            errors=["SKILL.md file is not found in the root of the folder"],
        )

    raw = skill_md.read_text("utf-8")
    meta, body, errors = _parse_frontmatter(raw)

    name = meta.get("name", "").strip()
    desc = meta.get("description", "").strip()

    if not name:
        errors.append("SKILL.md frontmatter is missing the required 'name' field")
    else:
        if not KEBAB_CASE_RE.match(name):
            errors.append(f"Skill name {name!r} is not formatted in kebab-case")
        if name != folder_name:
            errors.append(f"Folder name {folder_name!r} does not match SKILL.md name {name!r}")

    if not desc:
        errors.append("SKILL.md frontmatter is missing the required 'description' field")
    elif len(desc) > MAX_DESCRIPTION_LEN:
        errors.append(f"Skill description is too long ({len(desc)} > {MAX_DESCRIPTION_LEN} chars)")

    if not body:
        errors.append("SKILL.md has no instruction content after the frontmatter")

    return SkillValidationResult(
        folder_name=folder_name,
        skill_dir=skill_dir,
        ok=len(errors) == 0,
        name=name,
        description=desc,
        body_chars=len(body),
        errors=errors,
    )


def package_skills(
    skills_root: pathlib.Path,
    output_dir: pathlib.Path,
    only: list[str] | None = None,
) -> dict[str, Any]:
    """Validate and package all (or filtered) skills into Gemini.app-ready `.zip` files."""
    if not skills_root.is_dir():
        raise FileNotFoundError(f"Skills directory not found: {skills_root}")

    only_set = {s.strip() for s in (only or []) if s.strip()}
    output_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    skill_dirs = sorted(d for d in skills_root.iterdir() if d.is_dir() and not d.name.startswith("."))
    for sdir in skill_dirs:
        if only_set and sdir.name not in only_set:
            continue
        res = validate_skill_dir(sdir)
        if not res.ok:
            errors.append({"folder": res.folder_name, "errors": res.errors})
            continue

        zip_path = output_dir / f"{res.name}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(sdir.rglob("*")):
                if item.is_file() and not item.name.startswith(".DS_Store"):
                    arcname = f"{res.name}/{item.relative_to(sdir).as_posix()}"
                    zf.write(item, arcname=arcname)

        sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()[:16]
        entries.append(
            {
                "name": res.name,
                "description": res.description,
                "source_dir": str(sdir.resolve()),
                "skill_md": str((sdir / "SKILL.md").resolve()),
                "zip_path": str(zip_path.resolve()),
                "body_chars": res.body_chars,
                "sha256": sha256,
            }
        )

    manifest = {"ok": len(errors) == 0, "count": len(entries), "skills": entries, "errors": errors}
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")

    # Generate fallback chat-bootstrap prompt for `skills:save_skill`
    if entries:
        prompt_lines = [
            "# Gemini Desktop Skill Batch Registration Prompt (Fallback Channel)",
            "",
            "Please save or update the following global skills using `skills:save_skill` / `skills:update_skill`, "
            "reading each `SKILL.md` verbatim from disk:",
            "",
        ]
        for ent in entries:
            prompt_lines.append(f"- `{ent['name']}`: read `{ent['skill_md']}` and register it as a global skill.")
        prompt_lines += [
            "",
            "After registering all skills, verify with `lookup_skills` and report a concise status table.",
        ]
        (output_dir / "bootstrap_prompt.md").write_text("\n".join(prompt_lines) + "\n", "utf-8")

    return manifest
