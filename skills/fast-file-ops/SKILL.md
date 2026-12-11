---
name: fast-file-ops
description: Progressive high-speed multi-file reading, indexing, AST search, and zero-line-number atomic batch editing for large codebases in Gemini Desktop Task mode. Minimizes cloud round-trips and approval popups by combining dev-turbo (<80ms lazy MCP or CLI), agy-fast, ast-grep, and parallel client file tools with <5ms relative-import and monolith line-cap guardrails.
---

# fast-file-ops

A zero-popup, round-trip-minimizing operating guide for searching, inspecting, and safely editing multiple files in large or complex repositories.

## Tool Selection Matrix

| Operation | First Choice (Fastest / Zero-Popup) | Offline CLI Parity (When MCP Cold) | Anti-Pattern to Avoid |
| :--- | :--- | :--- | :--- |
| **First-turn module & contract discovery** | `dev-turbo:dev_design_pack` | `dev_turbo.py ctx` or `.gemini-devkit.json` `design_pack_cmd` | Serial `list_dir` walks or cold-reading 50KB+ docs |
| **Module / repo quality & security audit** | `dev-turbo:dev_audit_pack` | `dev_turbo.py audit-pack` or `.gemini-devkit.json` `audit_pack_cmd` | Auditing core services alone without upstream entry & downstream provider sinks |
| **Multi-pattern text/regex search** | `agy-fast:batch_search` (2–20 queries in 1 call) | Parallel `client:grep_search` scoped to target subtree | Unscoped repo-root searches hitting `node_modules` / logs |
| **Structural AST code search** | `ast-grep:find_code` / `find_code_by_rule` | `dev_turbo.py trace` | Fragile multi-line regexes for decorators/JSX/generics |
| **Reading large files (>300 lines)** | `dev-turbo:dev_pack_slices` or `agy-fast:quick_outline` | `dev_turbo.py pack --slices` or `client:view_file(StartLine, EndLine)` | Reading entire `>1000`-line files or multi-MB JSON/logs |
| **Editing 1–6 files (Zero Line Numbers)** | `dev-turbo:dev_ast_patch` or parallel `client:replace_file_content` | `swarm_ctl.py apply-batch` / `plm_turbo.py patch` | Serial 1-file-per-turn edits or `nl`/`sed` line probes |
| **Parallel multi-worker codegen (7+ files)** | `dev-turbo:dev_swarm_dispatch` | `swarm_ctl.py dispatch` (`RequiresNetworkAccess: false` staging) | Creating throwaway `patch_*.py` scripts in repo root |
| **Concurrent full-stack verification** | `dev-turbo:dev_fast_verify` | `dev_turbo.py verify` (checks imports, `any`, 1000L cap, tests) | Separate serial shell runs for `pytest`, `tsc`, `vitest` |
| **Git diff & commit** | Built-in `git` MCP (`ServerName="git"`) or `dev-turbo:dev_git_safe_diff` | — | Running raw shell `git` commands |

## Core 4-Step Discipline

1. **Enforce 2-Round Read Budget + Slice +1 Layer**: Run 1 `dev_design_pack` / `quick_outline` probe first, then at most 1 `dev_pack_slices` batch expanding beyond the target line to include sibling state transitions (`start/pause/resume/stop`), adjacent config rules, and all callers of shared helpers/scripts.
2. **Verify Nested Relative Imports & Line Budgets Up Front**: When adding files in nested subdirectories (e.g., `src/pages/a/b/c/`), prefer `@/` path aliases when configured or let `dev_fast_verify` validate `./` and `../` resolution in `<5ms`; keep all unlisted new files `<= 1000` lines.
3. **Cross-Layer Contract Safety**: Trace all callers (`ast-grep` or `batch_search`) before changing DTO fields, ORM primary keys (`[PK!=id]`), or exported interfaces, and update producer, consumer, and tests in one wave.
4. **Atomic Patch + Two-Step Verify**: Use AST symbol ops (`replace_py_symbol`, `replace_ts_symbol`, `add_import`) or anchor hunks (`start_anchor`/`end_anchor`, `insert_after` — never mid-`import` blocks or adding non-component exports inside `.tsx`), run `dev_fast_verify`, and finish with repo antipattern/linter ratchets (`ruff check`, `eslint`, and `100755` executable mode check on scripts).
