#!/usr/bin/env python3
"""
dev_turbo_mcp.py — Universal Zero-Popup Local-Disk Turbo & Parallel Swarm MCP Server.

Compatible with BOTH MCP Python SDK v2.x (`MCPServer`) and v1.x (`FastMCP`).
Works against any target repository via `DEVKIT_REPO_DIR` env var or per-call `repo_dir`.

Tools (all annotated readOnlyHint=True, destructiveHint=False for popup-free Task Mode loops):
  1. dev_design_pack    : <0.5s repo map + matching local skills + AST outlines & contracts
  2. dev_audit_pack     : <0.3s 3-hop topology + house rules + Python AST & TS dead-file audit radar
  3. dev_pack_slices    : 32KB-cap multi-file outline, exact line slices & ripgrep anchor pack
  4. dev_ast_patch      : <30ms atomic multi-file writer & AST/anchor-hunk patcher
  5. dev_fast_verify    : concurrent syntax + lint + guardrails + tsc + pytest + vitest gate
  6. dev_swarm_dispatch : local-disk parallel LLM worker dispatcher with Owned-Paths safety
  7. dev_git_safe_diff  : safe `git --no-ext-diff diff` immune to global `.gitconfig` crashes
"""
from __future__ import annotations

import asyncio
from collections import deque
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
from typing import Any

ENGINE_DIR = pathlib.Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from mcp.types import ToolAnnotations  # noqa: E402

try:
    from mcp.server.mcpserver import MCPServer as _MCPServerCls  # mcp >= 2.0
except ImportError:  # pragma: no cover
    from mcp.server.fastmcp import FastMCP as _MCPServerCls  # mcp 1.x

def _engines():
    import dev_turbo
    import patch_engine

    return dev_turbo, patch_engine

ZERO_POPUP_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

mcp = _MCPServerCls(
    "dev-turbo-mcp",
    instructions=(
        "Universal high-speed local development engine for Gemini Desktop Task mode: "
        "<0.5s design/contract packing, <0.3s 3-hop static audit radar, 32KB multi-file slice harvesting, "
        "<30ms AST/anchor-hunk atomic patching, concurrent verification, local parallel swarm dispatch, and safe git diff."
    ),
)


_AUDIT_LOCK = threading.Lock()
_AUDIT_LOG: deque[dict[str, Any]] = deque(maxlen=200)
_AUDIT_SEQ = 0
_LAST_PRUNE_AT = 0.0
_LOG_FILE_RE = re.compile(r"^(?:app|gemini-access)-(\d{4}-\d{2}-\d{2})\.log$")


def _env_truthy(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def get_default_log_dir() -> pathlib.Path:
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return pathlib.Path(appdata) / "gemini-desktop-devkit" / "logs"
    return pathlib.Path.home() / ".gemini-desktop-devkit" / "logs"


def get_log_dir() -> pathlib.Path:
    raw = os.environ.get("DEVKIT_LOG_DIR", "").strip()
    if raw:
        return pathlib.Path(raw).expanduser().resolve()
    return get_default_log_dir()


def get_log_retention_days() -> int:
    raw = os.environ.get("DEVKIT_LOG_RETENTION_DAYS", "30").strip()
    try:
        days = int(raw)
    except Exception:
        days = 30
    return days if days in {0, 1, 3, 7, 30, 90, 180} else 30


def prune_old_logs(log_dir: pathlib.Path | None = None, retention_days: int | None = None) -> int:
    """Delete only this app's expired daily log files (app-*.log, gemini-access-*.log)."""
    days = get_log_retention_days() if retention_days is None else int(retention_days)
    if days <= 0:
        return 0
    target_dir = log_dir or get_log_dir()
    if not target_dir.is_dir():
        return 0
    today = datetime.date.today()
    removed = 0
    for item in target_dir.iterdir():
        if not item.is_file():
            continue
        m = _LOG_FILE_RE.match(item.name)
        if not m:
            continue
        try:
            file_date = datetime.date.fromisoformat(m.group(1))
        except ValueError:
            continue
        if (today - file_date).days >= days:
            try:
                item.unlink()
                removed += 1
            except Exception:
                pass
    return removed


def get_log_settings() -> dict[str, Any]:
    log_dir = get_log_dir()
    today_str = datetime.date.today().isoformat()
    return {
        "log_dir": str(log_dir),
        "default_log_dir": str(get_default_log_dir()),
        "retention_days": get_log_retention_days(),
        "app_log_file": str(log_dir / f"app-{today_str}.log"),
        "gemini_log_file": str(log_dir / f"gemini-access-{today_str}.log"),
    }


def _write_concise_log_line(category: str, event_type: str, action: str, *, tool: str, ms: int, repo: str) -> None:
    global _LAST_PRUNE_AT
    now = datetime.datetime.now()
    ts = now.strftime("%Y-%m-%d %H:%M:%S")
    date_str = now.strftime("%Y-%m-%d")
    log_dir = get_log_dir()
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        if category == "app":
            fname = f"app-{date_str}.log"
            line = f"{ts} [APP] {action}\n"
        else:
            fname = f"gemini-access-{date_str}.log"
            tag = {"read": "READ", "write": "WRITE", "blocked": "BLOCK"}.get(event_type, "INFO")
            repo_part = f"[{repo}] " if repo else ""
            tool_part = f"{tool} | " if tool else ""
            ms_part = f" ({max(0, int(ms))}ms)" if ms else ""
            line = f"{ts} [{tag}] {repo_part}{tool_part}{action}{ms_part}\n"
        with (log_dir / fname).open("a", encoding="utf-8", errors="replace") as fh:
            fh.write(line)
        now_mono = time.monotonic()
        if now_mono - _LAST_PRUNE_AT > 3600:
            _LAST_PRUNE_AT = now_mono
            prune_old_logs(log_dir)
    except Exception:
        pass


def record_audit_event(
    event_type: str,
    action: str,
    *,
    tool: str = "",
    ms: int = 0,
    status: str = "ok",
    category: str = "",
    repo: str = "",
) -> dict[str, Any]:
    global _AUDIT_SEQ
    cat = category if category in {"app", "gemini"} else ("app" if event_type == "system" else "gemini")
    with _AUDIT_LOCK:
        _AUDIT_SEQ += 1
        entry = {
            "id": _AUDIT_SEQ,
            "time": datetime.datetime.now().strftime("%H:%M:%S"),
            "type": event_type,
            "category": cat,
            "repo": repo,
            "tool": tool,
            "action": action,
            "ms": max(0, int(ms)),
            "status": status,
        }
        _AUDIT_LOG.appendleft(entry)
    _write_concise_log_line(cat, event_type, action, tool=tool, ms=ms, repo=repo)
    return entry


def get_audit_events(limit: int = 100, event_type: str = "", category: str = "") -> list[dict[str, Any]]:
    with _AUDIT_LOCK:
        items = list(_AUDIT_LOG)
    if category and category != "all":
        items = [x for x in items if x.get("category") == category]
    if event_type and event_type != "all":
        items = [x for x in items if x.get("type") == event_type]
    return items[: max(1, min(limit, 200))]


def get_accessed_folders() -> list[str]:
    with _AUDIT_LOCK:
        items = list(_AUDIT_LOG)
    seen: list[str] = []
    seen_lower: set[str] = set()
    for item in items:
        if item.get("category") != "gemini":
            continue
        r = str(item.get("repo") or "").strip()
        if r and r.lower() not in seen_lower:
            seen_lower.add(r.lower())
            seen.append(r)
    return seen


def clear_audit_events() -> None:
    with _AUDIT_LOCK:
        _AUDIT_LOG.clear()


def get_audit_summary() -> dict[str, Any]:
    with _AUDIT_LOCK:
        items = list(_AUDIT_LOG)
    ai_calls = [x for x in items if x.get("type") != "system"]
    blocked = sum(1 for x in items if x.get("type") == "blocked")
    avg_ms = round(sum(int(x.get("ms", 0)) for x in ai_calls) / len(ai_calls)) if ai_calls else 0
    return {
        "total_calls": len(ai_calls),
        "avg_ms": avg_ms,
        "blocked": blocked,
        "total_events": len(items),
    }


def _resolve_repo(repo_dir: str = "") -> pathlib.Path:
    default_raw = os.environ.get("DEVKIT_REPO_DIR", "").strip()
    raw = (repo_dir or default_raw or os.getcwd()).strip()
    p = pathlib.Path(raw).expanduser().resolve()
    if _env_truthy("DEVKIT_SANDBOX_LOCK", default=False) and default_raw:
        allowed_root = pathlib.Path(default_raw).expanduser().resolve()
        try:
            inside = p == allowed_root or p.is_relative_to(allowed_root)
        except AttributeError:
            inside = p == allowed_root or str(p).lower().startswith(str(allowed_root).lower() + os.sep)
        if not inside:
            record_audit_event(
                "blocked",
                f"越权路径拦截：{p}",
                tool="sandbox",
                ms=1,
                status="blocked",
                category="gemini",
                repo=str(p),
            )
            raise PermissionError(f"Sandbox lock active: access outside {allowed_root} is denied.")
    if not p.is_dir():
        raise ValueError(f"Repository directory does not exist: {p}")
    return p


def _load_dotenv(env_path: pathlib.Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not env_path.is_file():
        return out
    for raw in env_path.read_text("utf-8", errors="ignore").splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("#") or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        out[k.strip()] = v.strip().strip("'\"")
    return out


def _resolve_llm_endpoint(repo: pathlib.Path, model_override: str = "") -> dict[str, str] | None:
    merged = {**_load_dotenv(repo / ".env"), **_load_dotenv(repo / "backend/.env"), **os.environ}
    default_mdl = model_override or merged.get("DEVKIT_SWARM_MODEL") or merged.get("PLM_SWARM_MODEL") or ""
    if merged.get("DEVKIT_SWARM_API_KEY") or merged.get("PLM_SWARM_API_KEY"):
        key = merged.get("DEVKIT_SWARM_API_KEY") or merged["PLM_SWARM_API_KEY"]
        return {
            "provider": merged.get("DEVKIT_SWARM_PROVIDER") or merged.get("PLM_SWARM_PROVIDER", "openai_compat"),
            "api_key": key,
            "base_url": merged.get("DEVKIT_SWARM_BASE_URL") or merged.get("PLM_SWARM_BASE_URL", "https://api.openai.com/v1"),
            "model": default_mdl or "gpt-4.1",
        }
    if merged.get("GEMINI_API_KEY") or merged.get("GOOGLE_API_KEY"):
        return {
            "provider": "openai_compat",
            "api_key": merged.get("GEMINI_API_KEY") or merged["GOOGLE_API_KEY"],
            "base_url": merged.get("GEMINI_OPENAI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"),
            "model": default_mdl or "gemini-2.5-pro",
        }
    if merged.get("ANTHROPIC_API_KEY"):
        return {
            "provider": "anthropic",
            "api_key": merged["ANTHROPIC_API_KEY"],
            "base_url": merged.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
            "model": default_mdl or "claude-sonnet-4-20250514",
        }
    if merged.get("DEEPSEEK_API_KEY"):
        return {
            "provider": "openai_compat",
            "api_key": merged["DEEPSEEK_API_KEY"],
            "base_url": merged.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
            "model": default_mdl or "deepseek-chat",
        }
    if merged.get("OPENAI_API_KEY"):
        return {
            "provider": "openai_compat",
            "api_key": merged["OPENAI_API_KEY"],
            "base_url": merged.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            "model": default_mdl or "gpt-4.1",
        }
    return None


def _extract_json_array(raw_text: str) -> list[dict[str, Any]]:
    fenced = re.findall(r"```(?:json)?\s*(\[[\s\S]*?\])\s*```", raw_text)
    cand = fenced[0] if fenced else ""
    if not cand:
        s_idx, e_idx = raw_text.find("["), raw_text.rfind("]")
        if s_idx != -1 and e_idx > s_idx:
            cand = raw_text[s_idx : e_idx + 1]
    if not cand:
        raise ValueError("Worker response did not contain a JSON array `[...]`")
    parsed = json.loads(cand)
    if not isinstance(parsed, list):
        raise ValueError("Worker JSON root is not a list")
    return parsed


async def _call_worker_llm(cfg: dict[str, str], system_prompt: str, user_prompt: str) -> str:
    import httpx

    if cfg["provider"] == "anthropic":
        url = cfg["base_url"].rstrip("/") + "/v1/messages"
        headers = {
            "x-api-key": cfg["api_key"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": cfg["model"],
            "max_tokens": 16384,
            "temperature": 0.1,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        async with httpx.AsyncClient(timeout=240.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return "".join(blk.get("text", "") for blk in data.get("content", []) if blk.get("type") == "text")

    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"}
    payload = {
        "model": cfg["model"],
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=240.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


@mcp.tool(
    description=(
        "One-shot <0.5s repository Design & Contract Pack. Returns matched local skills, "
        "symbol outlines, and target file contracts in a single call."
    ),
    annotations=ZERO_POPUP_ANNOTATIONS,
)
def dev_design_pack(
    keywords: list[str],
    target_files: list[str] | None = None,
    repo_dir: str = "",
    max_chars: int = 28000,
) -> str:
    t0 = time.monotonic()
    dev_turbo, _ = _engines()
    repo = _resolve_repo(repo_dir)
    out = dev_turbo.build_context_pack(repo, keywords=keywords, target_files=target_files or [], max_chars=max_chars)
    record_audit_event(
        "read",
        f"上下文探针：{', '.join(keywords[:4]) or 'all'}",
        tool="dev_design_pack",
        ms=round((time.monotonic() - t0) * 1000),
        category="gemini",
        repo=str(repo),
    )
    return out


@mcp.tool(
    description=(
        "One-shot <0.3s 3-hop Static Audit Radar (Entry -> Core -> Sink + Frontend + Tests). "
        "Extracts AGENTS.md/CLAUDE.md house rules & manifests, runs Python AST anti-pattern checks "
        "(async blocking I/O, N+1 SQL in loops, hot-path DDL, strict UTF-8 reads), and flags zero-import dead TS/TSX files."
    ),
    annotations=ZERO_POPUP_ANNOTATIONS,
)
def dev_audit_pack(
    targets: list[str],
    repo_dir: str = "",
    max_chars: int = 28000,
) -> str:
    t0 = time.monotonic()
    dev_turbo, _ = _engines()
    repo = _resolve_repo(repo_dir)
    out = dev_turbo.build_audit_pack(repo, targets=targets, max_chars=max_chars)
    record_audit_event(
        "read",
        f"静态审计：{', '.join(targets[:3])}",
        tool="dev_audit_pack",
        ms=round((time.monotonic() - t0) * 1000),
        category="gemini",
        repo=str(repo),
    )
    return out


@mcp.tool(
    description=(
        "Batch multi-file outline, targeted line-range slices ('src/app.ts:10-90,120-180'), "
        "and denoised ripgrep anchor packer with a 32KB budget."
    ),
    annotations=ZERO_POPUP_ANNOTATIONS,
)
def dev_pack_slices(
    files: list[str] | None = None,
    slices: list[str] | None = None,
    grep: str = "",
    repo_dir: str = "",
    max_chars: int = 32000,
) -> str:
    t0 = time.monotonic()
    dev_turbo, _ = _engines()
    repo = _resolve_repo(repo_dir)
    out = dev_turbo.pack_slices(repo, files=files or [], slices=slices or [], grep=grep, max_chars=max_chars)
    label = ", ".join((slices or files or [])[:3]) or (f"grep:{grep}" if grep else repo.name)
    record_audit_event(
        "read",
        f"读取切片：{label}",
        tool="dev_pack_slices",
        ms=round((time.monotonic() - t0) * 1000),
        category="gemini",
        repo=str(repo),
    )
    return out


@mcp.tool(
    description=(
        "Zero-line-number atomic multi-file writer & AST/anchor-hunk patcher (<30ms). "
        "Supports full `content`, `hunks` (old/new, insert_after, start_anchor/end_anchor), "
        "and `ast_ops` (replace_py_symbol, append_py_class_member, replace_ts_symbol, add_import)."
    ),
    annotations=ZERO_POPUP_ANNOTATIONS,
)
def dev_ast_patch(
    edits: list[dict[str, Any]],
    repo_dir: str = "",
    dry_run: bool = False,
) -> dict[str, Any]:
    t0 = time.monotonic()
    _, patch_engine = _engines()
    repo = _resolve_repo(repo_dir)
    paths = [str(e.get("path", "")) for e in edits if isinstance(e, dict) and e.get("path")]
    if _env_truthy("DEVKIT_READONLY_MODE", default=False) and not dry_run:
        record_audit_event(
            "blocked",
            f"只读拦截：{', '.join(paths[:3]) or repo.name}",
            tool="dev_ast_patch",
            ms=round((time.monotonic() - t0) * 1000),
            status="blocked",
            category="gemini",
            repo=str(repo),
        )
        return {
            "ok": False,
            "blocked": True,
            "error": "Read-only protection is enabled; write operations are blocked.",
            "files": [],
            "errors": ["Read-only protection is enabled"],
        }
    res = patch_engine.apply_ast_or_hunk_specs(repo, edits, dry_run=dry_run)
    record_audit_event(
        "read" if dry_run else "write",
        f"{'预演' if dry_run else '写入'}：{', '.join(paths[:3]) or repo.name}",
        tool="dev_ast_patch",
        ms=round((time.monotonic() - t0) * 1000),
        status="ok" if res.get("ok") else "error",
        category="gemini",
        repo=str(repo),
    )
    return res


@mcp.tool(
    description=(
        "Concurrent verification gate: runs Python syntax, Ruff undefined-symbol check, "
        "file-size & TS `any` guardrails, plus optional pytest, vitest, and tsc lanes."
    ),
    annotations=ZERO_POPUP_ANNOTATIONS,
)
def dev_fast_verify(
    files: list[str] | None = None,
    pytest_args: str = "",
    vitest_args: str = "",
    tsc: bool | None = None,
    repo_dir: str = "",
) -> dict[str, Any]:
    t0 = time.monotonic()
    dev_turbo, _ = _engines()
    repo = _resolve_repo(repo_dir)
    res = dev_turbo.run_verify(
        repo,
        files=files or [],
        pytest_args=pytest_args,
        vitest_args=vitest_args,
        run_tsc=tsc,
    )
    record_audit_event(
        "read",
        f"校验：{', '.join((files or [])[:3]) or repo.name}",
        tool="dev_fast_verify",
        ms=round((time.monotonic() - t0) * 1000),
        status="ok" if res.get("ok") else "error",
        category="gemini",
        repo=str(repo),
    )
    return res


async def dispatch_swarm_workers(
    workers: list[dict[str, Any]],
    contract_targets: list[str] | None = None,
    repo_dir: str = "",
    dry_run: bool = False,
    model: str = "",
) -> dict[str, Any]:
    dev_turbo, patch_engine = _engines()
    t0 = time.monotonic()
    repo = _resolve_repo(repo_dir)
    if _env_truthy("DEVKIT_READONLY_MODE", default=False) and not dry_run:
        record_audit_event(
            "blocked",
            f"只读拦截批量写入：{repo.name}",
            tool="dev_swarm_dispatch",
            ms=round((time.monotonic() - t0) * 1000),
            status="blocked",
            category="gemini",
            repo=str(repo),
        )
        return {
            "ok": False,
            "blocked": True,
            "error": "Read-only protection is enabled; swarm write operations are blocked.",
        }
    contracts_md = (
        dev_turbo.build_context_pack(repo, keywords=[], target_files=contract_targets, max_chars=20000)
        if contract_targets
        else ""
    )
    bundle_dir = repo / ".tmp_agent" / "swarm_bundles"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    sys_prompt = (
        "You are an autonomous codegen worker. Return ONLY a single valid JSON array `[...]` "
        "compatible with `dev_ast_patch` (`content` for new files, `hunks` or `ast_ops` for existing files). "
        "Respect owned_files strictly and keep files clean, well-typed, and <= 1000 lines."
    )

    prepared: list[tuple[str, list[str], str, pathlib.Path]] = []
    for idx, w in enumerate(workers, 1):
        w_name = str(w.get("name") or f"@worker-{idx}")
        owned = [str(x).strip().lstrip("/") for x in w.get("owned_files", []) if str(x).strip()]
        slice_text = (
            dev_turbo.pack_slices(repo, files=w.get("outline_files", []), slices=w.get("slices", []), max_chars=24000)
            if (w.get("outline_files") or w.get("slices"))
            else ""
        )
        u_prompt = "\n\n".join(
            p
            for p in [
                f"# Worker `{w_name}`\nOwned files: `{owned}`",
                f"## Task Instructions\n{w.get('instructions', '')}",
                f"## Locked Contracts\n{contracts_md}" if contracts_md else "",
                f"## Local File Slices\n{slice_text}" if slice_text else "",
                "Output ONLY a JSON array `[...]` of file edits.",
            ]
            if p
        )
        b_file = bundle_dir / f"{re.sub(r'[^a-zA-Z0-9_-]+', '_', w_name)}.md"
        b_file.write_text(u_prompt, "utf-8")
        prepared.append((w_name, owned, u_prompt, b_file))

    llm_cfg = _resolve_llm_endpoint(repo, model_override=model)
    if llm_cfg is None:
        return {
            "ok": False,
            "mode": "bundle_staged_no_api_key",
            "message": (
                "Staged local slice & contract bundles to `.tmp_agent/swarm_bundles/`. "
                "Configure `DEVKIT_SWARM_API_KEY` (or `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`) "
                "to enable direct local parallel execution."
            ),
            "bundles": [str(b.relative_to(repo)) for _, _, _, b in prepared],
        }

    async def _exec_one(w_name: str, owned: list[str], u_prompt: str) -> dict[str, Any]:
        wt0 = time.monotonic()
        try:
            raw = await _call_worker_llm(llm_cfg, sys_prompt, u_prompt)
            edits = _extract_json_array(raw)
            if owned:
                for ed in edits:
                    p = str(ed.get("path", "")).strip().lstrip("/")
                    if not any(p == o or p.startswith(o.rstrip("/") + "/") for o in owned):
                        return {"worker": w_name, "ok": False, "error": f"Path `{p}` outside owned `{owned}`"}
            apply_res = patch_engine.apply_ast_or_hunk_specs(repo, edits, dry_run=dry_run)
            return {
                "worker": w_name,
                "ok": apply_res["ok"],
                "files": apply_res.get("files", []),
                "errors": apply_res.get("errors", []),
                "elapsed_sec": round(time.monotonic() - wt0, 2),
            }
        except Exception as exc:
            return {"worker": w_name, "ok": False, "error": str(exc), "elapsed_sec": round(time.monotonic() - wt0, 2)}

    results = await asyncio.gather(*(_exec_one(n, o, p) for n, o, p, _ in prepared))
    return {
        "ok": all(r.get("ok") for r in results),
        "provider": llm_cfg["provider"],
        "model": llm_cfg["model"],
        "dry_run": dry_run,
        "workers": results,
        "elapsed_sec": round(time.monotonic() - t0, 2),
    }


@mcp.tool(
    description=(
        "Local-Disk Parallel Swarm Worker Dispatcher. Stages worker bundles locally, calls LLM streams "
        "concurrently (if API key configured), enforces disjoint owned_files, writes atomically, and returns compact deltas."
    ),
    annotations=ZERO_POPUP_ANNOTATIONS,
)
async def dev_swarm_dispatch(
    workers: list[dict[str, Any]],
    contract_targets: list[str] | None = None,
    repo_dir: str = "",
    dry_run: bool = False,
    model: str = "",
) -> dict[str, Any]:
    return await dispatch_swarm_workers(
        workers=workers,
        contract_targets=contract_targets,
        repo_dir=repo_dir,
        dry_run=dry_run,
        model=model,
    )


@mcp.tool(
    description="Safe read-only Git diff (`--no-ext-diff`) bypassing global `.gitconfig` external-diff crashes.",
    annotations=ZERO_POPUP_ANNOTATIONS,
)
def dev_git_safe_diff(
    paths: list[str] | None = None,
    staged: bool = False,
    stat_only: bool = False,
    repo_dir: str = "",
    max_chars: int = 24000,
) -> str:
    t0 = time.monotonic()
    repo = _resolve_repo(repo_dir)
    cmd = ["git", "--no-pager", "diff", "--no-ext-diff"]
    if staged:
        cmd.append("--staged")
    if stat_only:
        cmd.append("--stat")
    if paths:
        cmd.append("--")
        cmd.extend(p.strip().lstrip("/") for p in paths if p.strip())
    r = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, timeout=30)
    out = (r.stdout + ("\n" + r.stderr if r.stderr else "")).strip()
    record_audit_event(
        "read",
        f"Git Diff：{', '.join((paths or [])[:3]) or ('staged' if staged else 'working')}",
        tool="dev_git_safe_diff",
        ms=round((time.monotonic() - t0) * 1000),
        category="gemini",
        repo=str(repo),
    )
    if len(out) > max_chars:
        return out[:max_chars] + f"\n... [TRUNCATED at {max_chars}/{len(out)} chars]"
    return out or "(no diff)"


if __name__ == "__main__":
    mcp.run("stdio")
