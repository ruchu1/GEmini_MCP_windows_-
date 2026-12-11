---
name: ponytail-audit
description: Quality audit of a module or whole repo covering bugs, security holes, what breaks under real load, missing tests, slow paths, and dead or duplicate code to delete. Runs 3-hop topology and static AST radar first, then outputs ranked plain-language findings without modifying code.
---

# ponytail-audit

Audit the target module or whole repo like the senior developer who just inherited it and will be paged when it breaks. Order of importance: correct, safe, holds under load, tested, fast, lean. Lean still matters: every extra line must be read, tested and fixed later. This is a report the user asked for, so give it in full.

## 1. Map first

- Audit what the user names: a folder, a package, a feature, or the whole repo. Nothing named: the whole repo.
- **House rules & real deps first:** Read `AGENTS.md` / `CLAUDE.md` (if present) alongside `README`, deploy/build config, and the true dependency manifests (`requirements.txt`, `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`) so repo-wide invariants (time zone, soft-delete, exception types, hot-path DDL bans, file-size caps) are enforced from step one.
- **Run static radar first (<0.3s):** Call `dev-turbo:dev_audit_pack` (or offline CLI `dev_turbo.py audit-pack <targets...>` / `scripts/plm_turbo.py audit-pack <targets...>`) in Turn 1 to discover the 3-hop file closure and pre-scan AST anti-patterns and zero-import dead files.
- **Enforce 3-Hop Closure (Entry -> Core -> Sink + All UI Surfaces + Tests):** Never audit an isolated service file in a vacuum. Always trace:
  1. **1 hop upstream (Entry):** HTTP routers/controllers, auth/permission checks, request-time init/DDL, input validation.
  2. **Core domain:** business logic, state transitions, transactions, shared mutating state, monolith duplication.
  3. **1 hop downstream (Sinks):** external provider/adapter payloads (API format limits), file/Office parsers, tool-subset pruners, token or memory accounting.
  4. **All UI surfaces & existing tests:** check parity across every surface mounting the flow (e.g. drawer vs full-page workspace), narrow-width flex shrink/nowrap behavior, internal SPA links/custom events, and existing `.test.*` / `test_*.py` files.
- **Dual-track sweep on large scopes (>= 5,000 LOC):** Sweep Track A (backend protocols, DB loops/N+1, async blocking I/O, multi-user write safety) and Track B (frontend narrow-viewport layout, upload races, button/link/event validity, tool pruning) separately so one track never crowds out the other.
- Find the expected load: one person running a script, or many users and processes at once. Judge scale against that, and say which load you assumed.
- Big repo: go deep where a mistake costs the most, not file by file. Say which parts you did not read.

## 2. Look for

1. **Bug:** wrong result, crash, missed edge case (empty, zero, last item, rounding, time zones, encodings, merged/malformed sheets), callers or external APIs that disagree with what a function sends or returns, the same rule or UI flow applied differently in two places.
2. **Risk:** security holes (injection, weak randomness, secrets in code, missing checks or unreviewed global writes from user input), data loss (errors swallowed, upload/navigation races, writes in the wrong order, no transaction, hard deletes where soft delete is required).
3. **Scale:** fine for one user, wrong for many: blocking sync I/O inside `async def` event loops, hot-path DDL (`create_all` / `ensure_tables`), SQL queries inside loops (N+1), unbounded payloads/base64 resent every turn, check-then-write races, memory or lists that only grow.
4. **Missing test:** risky logic (a branch, a parser, money, security, data writes, regression-prone UI layout/parsing) with no test in the existing test suite that fails when it breaks. One good test, not coverage.
5. **Speed:** big slowdowns are problems (serial file/image loops, full-document scans before truncation, repeated per-keystroke full-history scans). Small wins are suggestions.
6. **Lean:** code that should not exist or should be smaller (`delete` 0-import dead files/orphan events, `reuse` duplicate helpers/shells, `stdlib`/installed fast libs, `yagni` single-impl wrappers, `merge` near-copies, `split` multi-job monoliths).

## 3. Check before you report

- Every finding needs a concrete case: "this input or situation leads to this wrong result". No case, no finding. Never report static radar hits blindly without reading the surrounding slice.
- Before calling code unused, grep the whole tree for it, including tests, fixtures, config, barrel exports, and string or dynamic references.
- A shortcut marked with a `shortcut:` (or older `ponytail:`) comment naming its limit is a decision, not a finding, unless expected load already crosses it.
- Propose the smallest fix that works. Prefer fixes that delete code. Never add layers, frameworks or config the problem does not need.
- No style taste, no "consider", no vague worries.

## 4. Output

Very simple language (matching the user's query language): short sentences, everyday words. Explain a technical term the first time you use it.

Start with what the audited module/repo does in two or three sentences, and the load you assumed.

Group findings into **Must fix**, **Should fix**, and **Nice to have** (skip empty groups), numbered continuously across all groups (`1.` to at most `20.`). Every finding has four short parts: **What this is**, **Problem**, **Fix**, and **If we skip it** (with `path:Lstart-end`).

End with:
- Overall judgment: one line — healthy, or what to fix first.
- Lean savings: `-<N> lines, -<M> dependencies possible.` when lean findings exist.
- Not checked: the parts you did not read or could not run.

One-shot report, changes no code.
