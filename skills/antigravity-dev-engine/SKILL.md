---
name: antigravity-dev-engine
description: High-speed Antigravity-style software design and coding engine for Gemini Desktop Task mode across any codebase. Compresses multi-round exploration into a <0.5s dev-turbo probe, enforces compact contract blueprints and Benchmark-First TDD for numerical kernels, clarifies bounded trade-offs via ask_question, and runs zero-popup parallel edits or swarms with <10s concurrent verification.
---

# antigravity-dev-engine

Replicate Google Antigravity IDE's `/plan -> /fast -> /swarm` velocity inside Gemini Desktop Task mode for **any repository** by collapsing cloud-to-local round-trips, eliminating approval popups, and routing dynamically to repository-local SSOT skills via `.gemini-devkit.json` hooks.

## When to Use

- Feature analysis, architecture evaluation, or drafting/updating design specs (`docs/`)
- Implementing new modules, APIs, data models, UI pages, or cross-stack refactors
- Debugging complex issues across multiple files or packages
- User requests `/plan`, `/fast`, `/swarm`, or faster engineering workflows

## Sidebar Task Checklist Discipline

Track every multi-step run in `$GEMINI_WORKSPACE_DIR/artifacts/planner/task.md` (`IsArtifact: true`):
1. **Turn 1 Complete Skeleton**: Write all top-level phases (`- [ ]`) immediately; mark only the active item `- [/]`.
2. **Dynamic Subtasks**: Before executing a complex phase, nest 2-space indented subtasks (`  - [ ]` / `  - [/]` / `  - [x]`).
3. **Real-Time Checkoffs**: Update `task.md` in parallel with each substantive wave—never batch-check everything at the end.

## Core 4-Step Workflow

### 1. Turn-1 One-Shot Local Probe (<0.5s, Zero Popups, 2-Round Read Budget)

In Turn 1, run ONE probe (prefer MCP `dev-turbo:dev_design_pack`, or offline `python3 dev_turbo.py ctx` / `.gemini-devkit.json` `design_pack_cmd` with `RequiresNetworkAccess: false`):

```text
dev-turbo:dev_design_pack(keywords=["<module_or_topic>"], target_files=["<known_paths>"])
```

- Honor ORM contract flags (`[REQUIRED]`, `[PK != id]`, `[STR-UUID-TRAP]`), TypeScript full interfaces, and monolith line caps.
- Load matched repository-local SSOT skills (`.claude/skills/`, `.cursor/skills/`, `.agents/skills/`) via `repo-skill-router` before designing or coding.
- **Slice +1 Layer**: Expand slices to cover all sibling state transitions (`start/pause/resume/stop`), adjacent config blocks, all callers of modified shared functions/scripts, and cross-file runtime topology (Compose/Nginx/ports/IPv4+IPv6).

### 2. `/plan` Gate — Compact Contract Blueprints & Benchmark-First TDD

1. When 2–4 bounded architectural trade-offs exist, call `ask_question` with recommended defaults before editing code.
2. Keep design specs compact (`<= 350` lines): focus on decisions, schema/API/TS contract deltas, disjoint `owned_files`, and verification gates.
3. For mathematical, statistical, scheduling, or simulation engines, establish **Benchmark-First TDD** vectors (e.g., NIST StRD / ISO certified reference datasets with summary assertions) in Wave 0.

### 3. Speed-Tiered Execution (`/fast` vs. `/swarm`)

- **Tier 1 — Direct Parallel `/fast` (`1–6` files, `< 800` lines)**:
  - Harvest slices in 1 batch (`dev-turbo:dev_pack_slices` or parallel `client:view_file(StartLine, EndLine)`).
  - Apply edits atomically using `dev-turbo:dev_ast_patch` (or project `plm_turbo.py patch`), `agy-fast:apply_edits`, or parallel `client:replace_file_content`.
- **Tier 2 — Multi-Agent `/swarm` (`7+` files or `800+` new lines across disjoint modules)**:
  - Activate `antigravity-swarm`: lock Wave 0.5 cross-shard method/Props signatures first, prefer local `dev_swarm_dispatch` / `swarm_ctl.py dispatch`, and cap any cloud `invoke_subagent` output to `<= 10 KB`.

### 4. Synchronous Concurrent Verification Gate (<10s)

Run one unified verification call covering all modified files and targeted tests:

```text
dev-turbo:dev_fast_verify(files=["<changed_files...>" ], pytest_args="tests/...", vitest_args="...")
```

- Automatically enforces Python syntax, Ruff `F821`, `<5ms` TypeScript relative-import resolution (`BROKEN_RELATIVE_IMPORT`), zero `: any` / `as any`, monolith baseline & `<= 1000`-line caps, plus concurrent `pytest`, incremental `tsc`, and `vitest` (and optional headless `playwright` MCP UI verification).
- Follow up with repository pre-ship ratchets on touched files: repo antipattern script + full `ruff check` (sorted `I001` imports, custom exception classes), `eslint` (no non-component exports in `.tsx` or mid-`import` helpers), and `git diff --summary` executable bit (`100755`) verification.
