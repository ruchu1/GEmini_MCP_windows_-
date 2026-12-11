# Changelog (`gemini-desktop-devkit`)

All notable changes to `gemini-desktop-devkit` are documented in this file.

## [1.2.0] - 2026-12-08

### Added — Universal `<0.3s` 3-Hop Static Audit Radar & `ponytail-audit` Skill
- **`engine/audit_engine.py`, `dev_turbo.py audit-pack` & `dev_turbo_mcp.py` (`dev_audit_pack`)**:
  - Universal zero-popup static audit radar (`readOnlyHint=True, destructiveHint=False`) requiring zero project configuration, with optional `.gemini-devkit.json` `hooks.audit_pack_cmd` delegation (wired in `examples/aiignite-plm/.gemini-devkit.json` to `scripts/plm_turbo.py audit-pack {targets}`).
  - Dynamically extracts repository house rules from `AGENTS.md` / `CLAUDE.md` and real installed library versions from `requirements.txt` / `package.json` / `pyproject.toml`.
  - Automatically closes **3-Hop Topology**: Upstream Entry (`routers`/`routes`/`controllers`/`api`) ← Core (`services`/`models`/`domain`) → Downstream Sinks (`providers`/`tools`/`adapters` + `+1` hop local Python imports) + Frontend (`pages`/`components`) + Existing Automated Tests.
  - Zero-token Python AST anti-pattern scanner (`ASYNC_BLOCKING_IO`, `SQL_IN_LOOP_N_PLUS_1`, `HOT_PATH_DDL`, `STRICT_UTF8_READ`, plus `AGENTS.md`-driven `HOUSE_RULE` / `TIMEZONE_UTC` / `HARD_DELETE` checks) and single-pass `ripgrep`/Python Frontend dead-file (`DEAD_FRONTEND_FILE`), SPA `<a target="_blank">` (`SPA_LINK_BLANK_TAB`), and sparse `CustomEvent` listener (`SPARSE_CUSTOM_EVENT`) scanner.
- **7th Built-in Universal Skill (`skills/ponytail-audit/SKILL.md`)**:
  - One-shot read-only senior-dev quality audit skill integrating `dev-turbo:dev_audit_pack` / `dev_turbo.py audit-pack`, `AGENTS.md` house-rule alignment, 3-hop boundary verification, dual-track splitting (`>= 5,000` LOC), and plain-English ranked `Must fix` / `Fix soon` / `Leave alone` reporting.

## [1.1.0] - 2026-12-08

### Added — Zero-Rework Context & Verification Guardrails (Skill & Engine Protocol v1.1)
- **Slice +1 Layer Discipline (`antigravity-dev-engine`, `antigravity-swarm`, `fast-file-ops`)**:
  - Enforces expanding target slices within the existing 2-round read budget (`+0.02s~0.05s`, zero extra LLM turns) to always include: (1) all sibling state transitions (e.g., `start/pause/resume/stop` exits together, preventing background thread leaks), (2) adjacent config entries (e.g., `image-cache` next to `api-cache`), (3) all callers of modified shared helpers or shell functions (`trace`), and (4) cross-file runtime topology (`network_mode: host`, Nginx proxy rules, observability subnets, IPv4/IPv6 dual-stack inputs).
- **Worker Repository Guardrail Header (`antigravity-swarm`)**:
  - Injects repo-specific exception/import/module structure constraints into parallel worker specs up front: respect custom domain exception wrappers over raw `HTTPException` when antipattern ratchets exist, keep Ruff `I001` imports sorted, test HTTP/WebSocket routes end-to-end via `TestClient`/ASGI handshake, and keep frontend non-component helpers in `services/` or `utils/` (never mid-`import` blocks or exported inside `.tsx` components, eliminating `react-refresh/only-export-components` regressions).
- **Pre-Ship Ratchet Triad + Independent Adversarial `@verifier`**:
  - Complements the `~2s` 5-lane `dev_fast_verify` gate with a single-turn pre-ship ratchet check (`+1.2s~2.8s`): repo antipattern script + full `ruff check` on modified `.py` files, `eslint` on modified `.ts/.tsx` files, and `git diff --summary` / `git ls-files -s` file-mode verification (`100755` executable bit preservation on `.sh` scripts).
  - Reserves a dedicated read-only `@verifier` diff review pass on `4+` file Swarm waves (`+6%~12%` overhead on `/fast`, `+18%~22%` on `/swarm`, eliminating `100%` full-round rework cycles).

### Changed — Turbo Engine, Local Swarm Dispatch & MCP Rendering
- **`engine/dev_turbo.py` & `dev_turbo_mcp.py`**: Added `<5ms` TypeScript relative-import resolution check (`BROKEN_RELATIVE_IMPORT`), `strict_lines` monolith line-cap enforcement, ORM `[REQUIRED]` / `[PK != id]` / `[STR-UUID-TRAP]` deep contract flags, and `<60ms` lazy-import MCP startup with `DEVKIT_PYTHON` injection.
- **`engine/swarm_ctl.py`**: Enhanced local-disk parallel worker bundle staging and atomic multi-file patch application.
- **`installer/env_detector.py` & `mcp_renderer.py` & `config/mcp-catalog.template.json`**: Hardened Node 20/22 LTS & venv auto-detection and added optional headless `playwright` MCP (`--headless --isolated`) catalog template.

## [1.0.0] - 2026-12-07

### Added
- Initial standalone release of `gemini-desktop-devkit` for macOS `Gemini.app` Task mode:
  - L1 Local Turbo Engine (`dev_turbo.py`, `patch_engine.py`, `swarm_ctl.py`, `dev_turbo_mcp.py`).
  - L2 Zero-Popup MCP Matrix (`dev-turbo`, `agy-fast`, `ast-grep`, `cua-driver`, optional `aidrivenote`).
  - L3 6 Universal Global Skills (`antigravity-dev-engine`, `fast-file-ops`, `repo-skill-router`, `antigravity-swarm`, `gemini-frontend-design`, `deep-research`).
  - L4 CUA-powered automated installer & manual clipboard wizard (`gemini_devkit_setup.py`, `cua_automator.py`, `skill_packager.py`).
