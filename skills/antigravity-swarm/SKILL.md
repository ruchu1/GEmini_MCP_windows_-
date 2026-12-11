---
name: antigravity-swarm
description: Orchestrate autonomous, zero-approval parallel multi-agent swarms in Gemini Desktop Task mode with a Coordinator, disjoint Named Workers, an independent Adversarial Verifier, Wave 0.5 AST/DTO Contract Locking, <=10KB cloud subagent output caps, local parallel swarm-dispatch, and atomic batch writing. Use when invoked via /swarm or for 7+ file cross-module implementations and multi-angle audits.
---

# antigravity-swarm

Run an autonomous team of named parallel workers (`@backend`, `@frontend`, `@tests`, etc.), an independent read-only quality gate (`@verifier`), and a deterministic stall checker (`@monitor`) backed by a shared board (`BOARD.md` + `CONTRACTS.md`).

## Critical Runtime Topology & 10KB Cloud Output Ceiling

- Local disk tools (`client:*`, `dev-turbo:*`, local file paths) exist **only in the main Desktop conversation**.
- Cloud `invoke_subagent` containers run in isolated Linux sandboxes with **no access to local host paths**, AND `conversations:read` truncates transcripts exceeding `~15 KB`.
- **Hard Sharding Rule**:
  1. **Prefer Local Direct Dispatch (`dev-turbo:dev_swarm_dispatch`, `swarm_ctl.py dispatch`, or project hook `plm_turbo.py swarm-dispatch`)** whenever a local API key is configured in `.env` / `backend/.env`—workers write directly to disk with zero transcript truncation.
  2. When using **Cloud `invoke_subagent` (Mode A+)**, cap each subagent's expected output at **`<= 10 KB` (~250 lines)** (e.g., compact `ast_ops`/`hunks`, focused mathematical kernels, test-vector synthesis, or read-only adversarial audits)—never ask a single cloud subagent to emit 3–7 full-file dumps.

## Wave 0.5 Cross-Shard Signature & ORM Trap Lock (`CONTRACTS.md`)

Before dispatching parallel workers, lock these contracts in `CONTRACTS.md`:
1. **Exact Cross-Shard Method & Props Stubs**: Lock exact backend service method names/parameters, API query/body keys (`snake_case <-> camelCase` client conversion rules), and exported TypeScript `interface Props` so parallel BE/FE shards compile on the first pass.
2. **ORM Primary Key & String-UUID Traps**: Honor `[REQUIRED]`, `[PK != id]` (e.g. non-`id` primary keys), and `[STR-UUID-TRAP]` (`*_id` columns typed as `String` where `str(uuid_val)` is required instead of `uuid.UUID`).
3. **Benchmark-First TDD for Numerical Kernels**: For statistical, optimization, or physics engines, lock authoritative reference vectors (e.g., NIST StRD / ISO certified inputs & expected outputs with summary assertions) in Wave 0 before kernel generation.
4. **Slice +1 Layer & Repository Ratchet Guardrails**:
   - Pack **all sibling state transitions** (e.g., `start/pause/resume/stop` exits together) and **all callers** of modified shared helpers/scripts, plus cross-file runtime topology (`network_mode: host`, Nginx, Compose env defaults, IPv4/IPv6 dual-stack inputs).
   - Inject repo guardrails into worker specs: respect backend exception wrappers (no raw `HTTPException` when repo antipattern ratchets apply; keep Ruff `I001` sorted imports; test routes via `TestClient` end-to-end), place frontend non-component helpers in `services/` or `utils/` (never mid-`import` or inside `.tsx` component files), and verify script `100755` executable modes via `git diff --summary`.

## Execution Modes

| Mode | Scope | Mechanism |
| :--- | :--- | :--- |
| **Mode A (Local Parallel)** | `<= 6` files | Main turn locks AST contracts -> single-turn parallel edits -> `@verifier` runs `dev_fast_verify`. |
| **Mode A++ (Local Direct Dispatch)** | `7+` files with local API key | Single call to `dev-turbo:dev_swarm_dispatch` or offline `swarm_ctl.py dispatch`: reads slices locally, streams 2–6 LLM workers in parallel, enforces `owned_files`, writes atomically, returns compact line deltas. |
| **Mode A+ (Bounded Cloud Fan-Out)** | `7+` files (`<= 10 KB` output/worker) | Turn 1: `swarm_ctl.py init` + `register` (disjoint `owned_files`) + `inspect-contracts` -> dispatch concurrent cloud `invoke_subagent` workers returning compact JSON `hunks`/`ast_ops`. Turn 2: `swarm_ctl.py apply-batch` -> `@verifier` -> `close`. |
| **Mode B (Parallel Read-Only Audit)** | Multi-angle codebase review | Main turn harvests slices once -> dispatches parallel read-only audit subagents (security, perf, types, tests) -> synthesizes `file:line` findings. |

## Role Contracts

1. **`@coordinator`**: Partition work into strictly **disjoint `owned_files`** (never let two workers edit the same file or generate DB migrations concurrently). Lock `CONTRACTS.md` up front, mirror progress to `$GEMINI_WORKSPACE_DIR/artifacts/swarm/BOARD.md` and `artifacts/planner/task.md`, and run `swarm_ctl.py close` only after `@verifier` approves.
2. **`@<domain>` Worker**: Stay strictly inside `owned_files`, follow locked contracts verbatim, keep files `<= 1000` lines, and return clean JSON edits compatible with `dev_ast_patch`.
3. **`@verifier` (Independent Read-Only Gate)**: Never modify production code. Always reserve an independent diff review pass for `4+` file waves: run `dev-turbo:dev_fast_verify` (or project `.gemini-devkit.json` `verify_cmd`) + repo antipattern/linter ratchets (`ruff check`, `eslint`, executable file-mode check via `dev_git_safe_diff`), audit state-machine exit leaks and caller side effects, and issue `[approved]` or `[changes-requested]` with exact `file:line` evidence.
