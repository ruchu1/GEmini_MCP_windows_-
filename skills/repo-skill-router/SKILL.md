---
name: repo-skill-router
description: Zero-bloat router to repository-local SSOT skills (.claude/skills, .cursor/skills, .agents/skills) and project guidebooks (AGENTS.md, CLAUDE.md). Automatically discovers and loads only the exact local SKILL.md needed for the current task without bloating global context.
---

# repo-skill-router

Bridge Gemini Desktop Task mode to any repository's authoritative local skills and developer rules without copying project-specific manuals into global prompts.

## When to Use

- Starting a task in a repository that defines local conventions, domain skills, or architecture rules
- Checking whether a project already provides an official workflow for adding modules, UI design systems, database migrations, deployment, or release management

## Discovery & Loading Steps

1. **Discover Local Skills in One Call**:
   - Call `dev-turbo:dev_design_pack(keywords=["<topic>"])` or run `dev_turbo.py skills <keyword>` to enumerate matching `SKILL.md` files across `.claude/skills/`, `.cursor/skills/`, and `.agents/skills/` (or custom `skill_roots` in `.gemini-devkit.json`).
   - Check whether the repository root contains `AGENTS.md`, `CLAUDE.md`, or `docs/spec-design-index.md`.
2. **Load Selectively (Zero Bloat)**:
   - Read ONLY the 1–2 matched `SKILL.md` files and the specific `references/` or `templates/` files relevant to the current task.
   - Never preload unrelated domain skills into the active conversation.
3. **Honor Single Source of Truth (SSOT)**:
   - Repository-local `SKILL.md` and `AGENTS.md` rules always override generic defaults for naming conventions, layout baselines, testing frameworks, migrations, and commit formats.
   - Never duplicate full local manuals into global skills or persistent memory; always read live from disk.
