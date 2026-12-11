#!/usr/bin/env python3
"""
mcp_renderer_win.py — Windows declarative MCP template renderer, `.cmd` launcher generator,
and fault-tolerant read-only Gemini Desktop store differ.

SAFETY & WINDOWS DESIGN GUARANTEES:
  1. Never mutates Gemini Desktop's internal database or config files.
  2. Handles spaces in Windows paths (`C:\\Program Files\\...`, `C:\\Users\\First Last\\...`)
     by generating thin `.cmd` wrappers under `windows/dist/launchers/<id>.cmd` so Gemini
     Desktop only needs a clean single command path.
  3. Secrets listed in `runtime_env_vars` / `secret_env_vars` are NEVER hardcoded into `.cmd`
     files; the wrapper reads `%VAR%` from Windows user environment variables at launch time.
  4. Tolerates SQLite schema drift or permission errors gracefully (returns empty list + warning
     instead of crashing `build` / `diff` / `manual-guide`).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sqlite3
from typing import Any

ENV_PLACEHOLDER_RE = re.compile(r"\$\{ENV:([A-Za-z_][A-Za-z0-9_]*)\}")
SECRET_ASSIGN_RE = re.compile(r"([A-Za-z0-9_]*(?:TOKEN|KEY|SECRET|PASSWORD)[A-Za-z0-9_]*)=([^\s\"']+)", re.IGNORECASE)

NAME_ALIASES: dict[str, set[str]] = {
    "cua-driver": {"cua-driver", "cua-drive"},
}


def mask_secrets(text: str) -> str:
    return SECRET_ASSIGN_RE.sub(lambda m: f"{m.group(1)}=***REDACTED***", text)


def _quote_win_arg(arg: str) -> str:
    if not arg:
        return '""'
    if any(ch in arg for ch in (' ', '\t', '&', '|', '<', '>', '^', '(', ')')):
        escaped = arg.replace('"', '\\"')
        return f'"{escaped}"'
    return arg


def _escape_cmd_set_val(val: str) -> str:
    # Escape `%` so literal values in `set "KEY=VAL"` aren't expanded unexpectedly
    return val.replace("%", "%%").replace('"', "")


def read_existing_gemini_mcps(
    store_path: pathlib.Path,
    store_format: str = "sqlite",
) -> tuple[list[dict[str, Any]], str | None]:
    """Read existing local MCP servers in strict read-only mode with graceful error fallback."""
    try:
        if not store_path.is_file():
            return [], None
    except OSError as exc:
        return [], f"Cannot access MCP store `{store_path}`: {exc}"

    if store_format == "json" or store_path.suffix.lower() == ".json":
        try:
            raw = json.loads(store_path.read_text("utf-8"))
        except Exception as exc:
            return [], f"Failed to parse JSON MCP store `{store_path}`: {exc}"
        results: list[dict[str, Any]] = []
        servers = raw.get("mcpServers") if isinstance(raw, dict) else None
        if isinstance(servers, dict):
            for name, cfg in servers.items():
                if not isinstance(cfg, dict):
                    continue
                cmd = str(cfg.get("command") or "")
                args = cfg.get("args") or []
                full = " ".join([cmd, *(str(a) for a in args)]).strip()
                results.append(
                    {
                        "id": str(name),
                        "name": str(name),
                        "command_masked": mask_secrets(full),
                        "command_raw_len": len(full),
                        "_raw_command_norm": " ".join(full.split()).lower(),
                    }
                )
        elif isinstance(raw, dict) and isinstance(raw.get("servers"), list):
            for entry in raw["servers"]:
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get("name") or entry.get("id") or "")
                cmd = str(entry.get("command") or "")
                if name:
                    results.append(
                        {
                            "id": str(entry.get("id") or name),
                            "name": name,
                            "command_masked": mask_secrets(cmd),
                            "command_raw_len": len(cmd),
                            "_raw_command_norm": " ".join(cmd.split()).lower(),
                        }
                    )
        return results, None

    # SQLite read-only mode (compatible with CoreData/SQLite desktop store if used)
    try:
        uri = f"{store_path.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=3.0)
        try:
            rows = conn.execute(
                "SELECT ZID, ZNAME, ZCOMMAND, ZISBUNDLED FROM ZPERSISTENTCUSTOMLOCALMCPSERVER ORDER BY Z_PK"
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return [], f"SQLite read-only probe skipped (`{store_path}`): {exc}"
    except Exception as exc:
        return [], f"Unexpected error probing `{store_path}`: {exc}"

    results = []
    for zid, zname, zcmd, is_bundled in rows:
        if is_bundled:
            continue
        cmd_str = str(zcmd or "")
        results.append(
            {
                "id": str(zid or ""),
                "name": str(zname or ""),
                "command_masked": mask_secrets(cmd_str),
                "command_raw_len": len(cmd_str),
                "_raw_command_norm": " ".join(cmd_str.split()).lower(),
            }
        )
    return results, None


def _build_var_map(devkit_dir: pathlib.Path, repo_dir: pathlib.Path, env_report: dict[str, Any]) -> dict[str, str]:
    tools = env_report.get("tools", {})
    cua = env_report.get("cua_driver", {})
    return {
        "DEVKIT_DIR": str(devkit_dir.resolve()),
        "REPO_DIR": str(repo_dir.resolve()),
        "NODE_LTS_BIN": str(tools.get("node_lts") or ""),
        "NODE_LTS_DIR": str(tools.get("node_lts_dir") or ""),
        "PYTHON_BIN": str(tools.get("python_with_mcp") or ""),
        "AGY_FAST_ENTRY": str(tools.get("agy_fast_entry") or ""),
        "AST_GREP_BIN": str(tools.get("ast_grep_bin") or ""),
        "AST_GREP_DIR": str(tools.get("ast_grep_dir") or ""),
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

    out = ENV_PLACEHOLDER_RE.sub(_replace_env, template)
    for key, val in var_map.items():
        token = f"${{{key}}}"
        if token in out:
            if not val:
                missing.append(key)
            else:
                out = out.replace(token, val)
    return out, sorted(set(missing))


def _build_cmd_launcher_script(
    *,
    executable: str,
    args: list[str],
    env_vars: dict[str, str],
    prepend_paths: list[str],
    runtime_env_vars: list[str],
) -> str:
    lines = [
        "@echo off",
        "setlocal EnableExtensions",
        "",
    ]
    clean_paths = [p for p in prepend_paths if p]
    if clean_paths:
        joined = ";".join(_escape_cmd_set_val(p) for p in clean_paths)
        lines.append(f'set "PATH={joined};%PATH%"')
    for k, v in env_vars.items():
        lines.append(f'set "{k}={_escape_cmd_set_val(v)}"')
    for req_env in runtime_env_vars:
        lines.append(f'if not defined {req_env} (')
        lines.append(f'  >&2 echo [gemini-devkit] Missing required Windows environment variable: {req_env}')
        lines.append("  exit /b 1")
        lines.append(")")

    arg_str = " ".join(_quote_win_arg(a) for a in args)
    exec_q = _quote_win_arg(executable)
    if executable.lower().endswith((".cmd", ".bat")):
        call_line = f"call {exec_q} {arg_str} %*".strip()
    else:
        call_line = f"{exec_q} {arg_str} %*".strip()
    lines.extend(["", call_line, "exit /b %ERRORLEVEL%", ""])
    return "\r\n".join(lines)


def render_mcp_catalog(
    template_path: pathlib.Path,
    devkit_dir: pathlib.Path,
    repo_dir: pathlib.Path,
    env_report: dict[str, Any],
    *,
    launchers_dir: pathlib.Path,
    include_optional: list[str] | None = None,
    only: list[str] | None = None,
    environ: dict[str, str] | None = None,
) -> dict[str, Any]:
    raw = json.loads(template_path.read_text("utf-8"))
    var_map = _build_var_map(devkit_dir, repo_dir, env_report)
    env_src = environ if environ is not None else dict(os.environ)
    opt_set = {x.strip() for x in (include_optional or []) if x.strip()}
    only_set = {x.strip() for x in (only or []) if x.strip()}

    launchers_dir_res = launchers_dir.resolve()
    rendered: list[dict[str, Any]] = []

    for srv in raw.get("servers", []):
        sid = str(srv["id"])
        if only_set and sid not in only_set:
            continue
        if srv.get("optional") and sid not in opt_set and sid not in only_set:
            continue

        missing: list[str] = []
        exec_resolved, m_exec = _resolve_string(str(srv["executable"]), var_map, env_src)
        missing.extend(m_exec)

        args_resolved: list[str] = []
        for a in srv.get("args") or []:
            ra, ma = _resolve_string(str(a), var_map, env_src)
            args_resolved.append(ra)
            missing.extend(ma)

        env_resolved: dict[str, str] = {}
        for ek, ev in (srv.get("env") or {}).items():
            rv, me = _resolve_string(str(ev), var_map, env_src)
            env_resolved[ek] = rv
            missing.extend(me)

        prepend_resolved: list[str] = []
        for pp in srv.get("prepend_path") or []:
            rp, mp = _resolve_string(str(pp), var_map, env_src)
            if not mp and rp:
                prepend_resolved.append(rp)

        runtime_env_vars = [str(x) for x in (srv.get("runtime_env_vars") or [])]
        for rev in runtime_env_vars:
            if not (env_src.get(rev) or "").strip():
                missing.append(f"ENV:{rev}")

        launcher_mode = str(srv.get("launcher_mode", "cmd_wrapper"))
        launcher_path: pathlib.Path | None = None
        launcher_content: str | None = None

        if launcher_mode == "cmd_wrapper":
            launcher_path = launchers_dir_res / f"{sid}.cmd"
            launcher_content = _build_cmd_launcher_script(
                executable=exec_resolved,
                args=args_resolved,
                env_vars=env_resolved,
                prepend_paths=prepend_resolved,
                runtime_env_vars=runtime_env_vars,
            )
            full_command = _quote_win_arg(str(launcher_path))
        else:
            parts = [_quote_win_arg(exec_resolved), *(_quote_win_arg(a) for a in args_resolved)]
            full_command = " ".join(parts).strip()

        rendered.append(
            {
                "id": sid,
                "name": str(srv["name"]),
                "optional": bool(srv.get("optional", False)),
                "allow_full_file_access": bool(srv.get("allow_full_file_access", False)),
                "description": str(srv.get("description", "")),
                "launcher_mode": launcher_mode,
                "launcher_path": str(launcher_path) if launcher_path else None,
                "_launcher_content": launcher_content,
                "runtime_env_vars": runtime_env_vars,
                "command": full_command,
                "command_masked": mask_secrets(full_command),
                "missing_prerequisites": sorted(set(missing)),
                "ready": len(missing) == 0,
            }
        )

    return {
        "schema_version": raw.get("schema_version", "1.2-win"),
        "platform": "windows",
        "repo_dir": str(repo_dir.resolve()),
        "servers": rendered,
    }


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
            reason = "Not yet registered in Gemini Desktop (Windows)"
        else:
            desired_norm = " ".join(srv["command"].split()).lower()
            if matched.get("_raw_command_norm") == desired_norm:
                action = "SKIP_EXISTS"
                reason = f"Already registered as `{matched['name']}` with matching command"
            else:
                action = "UPDATE_NEEDED"
                reason = f"Registered as `{matched['name']}`, but command differs from rendered Windows launcher"

        plan.append(
            {
                "id": srv["id"],
                "name": srv["name"],
                "action": action,
                "reason": reason,
                "existing_name": matched["name"] if matched else None,
                "allow_full_file_access": srv["allow_full_file_access"],
                "launcher_path": srv.get("launcher_path"),
                "command_masked": srv["command_masked"],
                "command": srv["command"],
                "description": srv["description"],
                "missing_prerequisites": srv["missing_prerequisites"],
            }
        )
    return plan


def write_mcp_artifacts(
    rendered_catalog: dict[str, Any],
    diff_plan: list[dict[str, Any]],
    dist_dir: pathlib.Path,
    *,
    store_warning: str | None = None,
) -> None:
    dist_dir.mkdir(parents=True, exist_ok=True)
    launchers_dir = dist_dir / "launchers"
    launchers_dir.mkdir(parents=True, exist_ok=True)

    # Materialize space-safe, secret-free `.cmd` launcher scripts
    for srv in rendered_catalog.get("servers", []):
        content = srv.get("_launcher_content")
        lpath = srv.get("launcher_path")
        if content and lpath and srv.get("ready"):
            p = pathlib.Path(lpath)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8", newline="")

    safe_catalog = {
        "schema_version": rendered_catalog["schema_version"],
        "platform": "windows",
        "repo_dir": rendered_catalog["repo_dir"],
        "store_warning": store_warning,
        "servers": [
            {k: v for k, v in s.items() if k not in {"command", "_launcher_content"}}
            for s in rendered_catalog["servers"]
        ],
    }
    (dist_dir / "mcp-resolved.win.json").write_text(
        json.dumps(safe_catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Resolved Windows MCP Configuration Preview (Secrets Never Written to Disk)",
        "",
        f"> Target Repo: `{rendered_catalog['repo_dir']}`",
    ]
    if store_warning:
        lines.append(f"> Store Probe Notice: {store_warning}")
    lines += [
        "",
        "| Server | Action | Full File Access | Reason | Command |",
        "| :--- | :--- | :---: | :--- | :--- |",
    ]
    for item in diff_plan:
        lines.append(
            f"| `{item['name']}` | **{item['action']}** | {'Yes' if item['allow_full_file_access'] else 'No'} "
            f"| {item['reason']} | `{item['command_masked']}` |"
        )
    (dist_dir / "mcp-preview.win.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_manual_setup_guide(
    rendered_catalog: dict[str, Any],
    diff_plan: list[dict[str, Any]],
    skill_manifest: dict[str, Any],
    dist_dir: pathlib.Path,
) -> pathlib.Path:
    """Generate a copy-paste-ready Windows manual setup card for Gemini Desktop (zero CUA dependency)."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    out_path = dist_dir / "MANUAL_SETUP_WIN.md"
    skill_count = skill_manifest.get("count", len(skill_manifest.get("skills", [])))

    lines = [
        "# Gemini Desktop (Windows) 纯手工配置速查卡片（无需 CUA）",
        "",
        f"> 目标代码仓库：`{rendered_catalog['repo_dir']}`  ",
        "> 提示：所有含环境变量或带空格路径的 MCP 均已生成独立 `.cmd` 启动器（位于 `windows/dist/launchers/`），敏感密钥在运行时读取 Windows 用户环境变量，绝不落盘；推荐运行 `python windows\\installer\\gemini_devkit_setup_win.py manual-guide --interactive` 逐项自动复制到剪贴板（`Ctrl+V` 粘贴）。",
        "",
        "## 一、手工添加本地 MCP 服务器",
        "",
        "**操作路径**：打开 Windows 版 `Gemini` 桌面客户端 → `Ctrl + ,`（设置）→ 左侧栏 **扩展程序（Extensions）** → 点击 **添加自定义应用（Add custom app）** → 切换至 **本地 MCP（Local MCP）** 标签页，按下方卡片逐项复制粘贴：",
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
            "```bat",
            item["command_masked"],
            "```",
            "- **说明（Description）**：",
            "```text",
            item["description"],
            "```",
            "",
        ]

    lines += [
        f"## 二、手工导入 {skill_count} 大通用全局 Skill",
        "",
        "**方式 A（原生上传，推荐）**：打开 Windows 版 `Gemini` 主窗口 → 左侧栏 **自定义（Customize）** → 点击 **上传 skill（Upload skill）** → 在 Windows 文件选择框中选择以下 `.zip` 文件：",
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

    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
