#!/usr/bin/env python3
"""
mcp_renderer.py — Declarative MCP template renderer & read-only Gemini.app store differ.

CRITICAL SAFETY CONTRACT:
  - NEVER writes to `custom-local-mcp-servers.store`.
  - Queries `custom-local-mcp-servers.store` strictly with SQLite `mode=ro` to compute
    idempotent ADD / UPDATE_NEEDED / SKIP_EXISTS plans.
  - Masks any secret/token values when writing preview files or printing to stdout.
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import sqlite3
from typing import Any


def _real_home_str() -> str:
    try:
        pw = pwd.getpwuid(os.getuid()).pw_dir
        if pw:
            return str(pathlib.Path(pw))
    except Exception:
        pass
    return str(pathlib.Path.home())

ENV_PLACEHOLDER_RE = re.compile(r"\$\{ENV:([A-Za-z_][A-Za-z0-9_]*)\}")
SECRET_ASSIGN_RE = re.compile(r"([A-Za-z0-9_]*(?:TOKEN|KEY|SECRET|PASSWORD)[A-Za-z0-9_]*)=([^\s]+)", re.IGNORECASE)

# Known historical alias pairs so idempotent diff recognizes existing user setups
NAME_ALIASES: dict[str, set[str]] = {
    "cua-driver": {"cua-driver", "cua-drive"},
}


def mask_secrets(text: str) -> str:
    return SECRET_ASSIGN_RE.sub(lambda m: f"{m.group(1)}=***REDACTED***", text)


def read_existing_gemini_mcps(store_path: pathlib.Path) -> list[dict[str, Any]]:
    """Read custom local MCP servers from Gemini.app's store in STRICT READ-ONLY mode."""
    try:
        if not store_path.is_file():
            return []
    except PermissionError:
        return []
    uri = f"file:{store_path.resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=3.0)
    try:
        rows = conn.execute(
            "SELECT ZID, ZNAME, ZCOMMAND, ZISBUNDLED FROM ZPERSISTENTCUSTOMLOCALMCPSERVER ORDER BY Z_PK"
        ).fetchall()
    finally:
        conn.close()

    results: list[dict[str, Any]] = []
    for zid, zname, zcmd, is_bundled in rows:
        if is_bundled:
            continue
        results.append(
            {
                "id": str(zid or ""),
                "name": str(zname or ""),
                "command_masked": mask_secrets(str(zcmd or "")),
                "command_raw_len": len(str(zcmd or "")),
                "_raw_command_norm": " ".join(str(zcmd or "").split()),
            }
        )
    return results


def _build_var_map(devkit_dir: pathlib.Path, repo_dir: pathlib.Path, env_report: dict[str, Any]) -> dict[str, str]:
    tools = env_report.get("tools", {})
    cua = env_report.get("cua_driver", {})
    return {
        "DEVKIT_DIR": str(devkit_dir.resolve()),
        "REPO_DIR": str(repo_dir.resolve()),
        "HOME": _real_home_str(),
        "NODE_LTS_BIN": str(tools.get("node_lts") or ""),
        "NODE_LTS_DIR": str(tools.get("node_lts_dir") or ""),
        "PYTHON_BIN": str(tools.get("python_with_mcp") or ""),
        "AGY_FAST_ENTRY": str(tools.get("agy_fast_entry") or ""),
        "AST_GREP_BIN": str(tools.get("ast_grep_bin") or ""),
        "AST_GREP_MCP_PY": str(tools.get("ast_grep_mcp_py") or ""),
        "AST_GREP_MCP_ENTRY": str(tools.get("ast_grep_mcp_entry") or ""),
        "CUA_DRIVER_BIN": str(cua.get("binary") or ""),
        "AIDRIVENOTE_BIN": str(tools.get("aidrivenote_bin") or ""),
        "PLAYWRIGHT_MCP_ENTRY": str(tools.get("playwright_mcp_entry") or ""),
    }


def _resolve_string(template: str, var_map: dict[str, str], environ: dict[str, str]) -> tuple[str, list[str]]:
    missing: list[str] = []

    def _replace_env(match: re.Match[str]) -> str:
        env_key = match.group(1)
        val = environ.get(env_key, "").strip()
        if not val:
            missing.append(f"ENV:{env_key}")
            return match.group(0)
        return val

    step1 = ENV_PLACEHOLDER_RE.sub(_replace_env, template)
    out = step1
    for key, val in var_map.items():
        token = f"${{{key}}}"
        if token in out:
            if not val:
                missing.append(key)
            else:
                out = out.replace(token, val)
    return out, sorted(set(missing))


def render_mcp_catalog(
    template_path: pathlib.Path,
    devkit_dir: pathlib.Path,
    repo_dir: pathlib.Path,
    env_report: dict[str, Any],
    *,
    include_optional: list[str] | None = None,
    only: list[str] | None = None,
    environ: dict[str, str] | None = None,
) -> dict[str, Any]:
    raw = json.loads(template_path.read_text("utf-8"))
    var_map = _build_var_map(devkit_dir, repo_dir, env_report)
    env_src = environ if environ is not None else dict(os.environ)
    opt_set = {x.strip() for x in (include_optional or []) if x.strip()}
    only_set = {x.strip() for x in (only or []) if x.strip()}

    rendered: list[dict[str, Any]] = []
    for srv in raw.get("servers", []):
        sid = str(srv["id"])
        if only_set and sid not in only_set:
            continue
        if srv.get("optional") and sid not in opt_set and sid not in only_set:
            continue

        cmd_resolved, missing = _resolve_string(str(srv["command"]), var_map, env_src)
        env_resolved: dict[str, str] = {}
        for ek, ev in (srv.get("env") or {}).items():
            rv, em = _resolve_string(str(ev), var_map, env_src)
            env_resolved[ek] = rv
            missing.extend(em)

        # Prefix inline env vars for Gemini.app single-line local MCP command field
        full_command = cmd_resolved
        if env_resolved and not cmd_resolved.startswith("/usr/bin/env "):
            prefix = " ".join(f"{k}={v}" for k, v in env_resolved.items())
            full_command = f"/usr/bin/env {prefix} {cmd_resolved}"

        rendered.append(
            {
                "id": sid,
                "name": str(srv["name"]),
                "optional": bool(srv.get("optional", False)),
                "allow_full_file_access": bool(srv.get("allow_full_file_access", False)),
                "description": str(srv.get("description", "")),
                "command": full_command,
                "command_masked": mask_secrets(full_command),
                "missing_prerequisites": sorted(set(missing)),
                "ready": len(missing) == 0,
            }
        )

    return {"schema_version": raw.get("schema_version", "1.0"), "repo_dir": str(repo_dir.resolve()), "servers": rendered}


def compute_mcp_diff(rendered_catalog: dict[str, Any], existing_mcps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_name = {m["name"].lower(): m for m in existing_mcps}
    plan: list[dict[str, Any]] = []

    for srv in rendered_catalog.get("servers", []):
        name_low = srv["name"].lower()
        aliases = NAME_ALIASES.get(name_low, {name_low})
        matched = next((by_name[a] for a in aliases if a in by_name), None)

        if not srv["ready"]:
            action = "SKIP_MISSING_PREREQ"
            reason = f"Missing prerequisites: {', '.join(srv['missing_prerequisites'])}"
        elif matched is None:
            action = "ADD"
            reason = "Not yet registered in Gemini.app"
        else:
            desired_norm = " ".join(srv["command"].split())
            if matched.get("_raw_command_norm") == desired_norm:
                action = "SKIP_EXISTS"
                reason = f"Already registered as `{matched['name']}` with matching command"
            else:
                action = "UPDATE_NEEDED"
                reason = f"Registered as `{matched['name']}`, but command differs from rendered template"

        plan.append(
            {
                "id": srv["id"],
                "name": srv["name"],
                "action": action,
                "reason": reason,
                "existing_name": matched["name"] if matched else None,
                "allow_full_file_access": srv["allow_full_file_access"],
                "command_masked": srv["command_masked"],
                "command": srv["command"],
                "description": srv["description"],
                "missing_prerequisites": srv["missing_prerequisites"],
            }
        )
    return plan


def write_mcp_artifacts(rendered_catalog: dict[str, Any], diff_plan: list[dict[str, Any]], dist_dir: pathlib.Path) -> None:
    dist_dir.mkdir(parents=True, exist_ok=True)
    # Write masked JSON to avoid leaking secrets to disk artifacts
    safe_catalog = {
        "schema_version": rendered_catalog["schema_version"],
        "repo_dir": rendered_catalog["repo_dir"],
        "servers": [{k: v for k, v in s.items() if k != "command"} for s in rendered_catalog["servers"]],
    }
    (dist_dir / "mcp-resolved.json").write_text(json.dumps(safe_catalog, ensure_ascii=False, indent=2) + "\n", "utf-8")

    lines = [
        "# Resolved MCP Configuration Preview (Secrets Masked)",
        "",
        f"> Target Repo: `{rendered_catalog['repo_dir']}`",
        "",
        "| Server | Action | Full File Access | Reason | Command (Masked) |",
        "| :--- | :--- | :---: | :--- | :--- |",
    ]
    for item in diff_plan:
        lines.append(
            f"| `{item['name']}` | **{item['action']}** | {'Yes' if item['allow_full_file_access'] else 'No'} "
            f"| {item['reason']} | `{item['command_masked']}` |"
        )
    (dist_dir / "mcp-preview.md").write_text("\n".join(lines) + "\n", "utf-8")


def write_manual_setup_guide(
    rendered_catalog: dict[str, Any],
    diff_plan: list[dict[str, Any]],
    skill_manifest: dict[str, Any],
    dist_dir: pathlib.Path,
) -> pathlib.Path:
    """Generate a copy-paste-ready manual setup card for Gemini.app (zero CUA dependency)."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    out_path = dist_dir / "MANUAL_SETUP.md"

    lines = [
        "# Gemini.app 纯手工配置速查卡片（无需 CUA）",
        "",
        f"> 目标代码仓库：`{rendered_catalog['repo_dir']}`  ",
        "> 提示：命令中的敏感密钥已自动脱敏（`***REDACTED***`），如配置可选服务请替换为真实 Token；或运行 `python3 installer/gemini_devkit_setup.py manual-guide --interactive` 逐项自动复制到剪贴板。",
        "",
        "---",
        "",
        "## 一、手工添加本地 MCP 服务器",
        "",
        "**操作路径**：打开 `Gemini.app` → `Cmd + ,`（设置）→ 左侧栏 **扩展程序（Extensions）** → 点击 **添加自定义应用（Add custom app）** → 切换至 **本地 MCP（Local MCP）** 标签页，按下方卡片逐项复制粘贴：",
        "",
    ]

    for idx, item in enumerate(diff_plan, 1):
        status_badge = item["action"]
        access_hint = "建议勾选「授予完整文件访问权限」" if item["allow_full_file_access"] else "保持默认权限即可"
        lines += [
            f"### {idx}. `{item['name']}`（状态：`{status_badge}`）",
            "",
            f"- **判定说明**：{item['reason']}",
            f"- **权限建议**：{access_hint}",
            "- **名称（Name）**：",
            "```text",
            item["name"],
            "```",
            "- **命令（Command）**：",
            "```bash",
            item["command_masked"],
            "```",
            "- **说明（Description）**：",
            "```text",
            item["description"],
            "```",
            "",
        ]

    lines += [
        "---",
        "",
        "## 二、手工导入 6 大通用全局 Skill",
        "",
        "**方式 A（原生上传，推荐）**：打开 `Gemini.app` 主窗口 → 左侧栏 **自定义（Customize）** → 点击 **上传 skill（Upload skill）** → 选择以下任意 `.zip` 文件（或对应源目录）：",
        "",
        "| Skill 名称 | 可直接上传的 `.zip` 路径 | 源目录 `SKILL.md` |",
        "| :--- | :--- | :--- |",
    ]
    for sk in skill_manifest.get("skills", []):
        lines.append(f"| `{sk['name']}` | `{sk['zip_path']}` | `{sk['skill_md']}` |")

    lines += [
        "",
        "**方式 B（对话一键注册兜底）**：新建一个 Gemini Task 对话，直接复制粘贴以下文件内容发送即可：",
        f"- 批量注册提示词：`{(dist_dir / 'skills' / 'bootstrap_prompt.md').resolve()}`",
        "",
    ]

    out_path.write_text("\n".join(lines), "utf-8")
    return out_path
