#!/usr/bin/env python3
"""
gemini_devkit_setup_win.py — Unified Windows CLI for building, diffing, installing,
and verifying Gemini Desktop DevKit (7 Universal Skills + 6 Local MCP Servers).

Lives cleanly under `windows/` while reusing the shared cross-platform L1 engine
(`engine/*.py`) and 7 universal Skills (`skills/*`) from the repository root without
modifying any macOS files.

Subcommands:
  bootstrap       Create isolated `windows/.venv` (mcp/httpx/pytest) and print winget hints
  doctor          Inspect Windows Gemini Desktop, cua-driver, Python/Node/rg/MCP prerequisites
  build           Validate & package 7 universal Skills (.zip) and render Windows `.cmd` launchers
  diff            Fault-tolerant read-only diff against Gemini Desktop local MCP store
  manual-guide    Generate `windows/dist/MANUAL_SETUP_WIN.md` (+ PowerShell clipboard wizard)
  install-mcp     Register local MCP servers via Windows CUA or manual clipboard wizard
  install-skills  Import packaged Skills via Windows UploadSkill UI, chat-bootstrap, or manual
  verify          Verify 7 Skill archives and live `dev_turbo_mcp.py` stdio JSON-RPC handshake
  all             Run build -> install-mcp -> install-skills -> verify
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
from typing import Any

WIN_INSTALLER_DIR = pathlib.Path(__file__).resolve().parent
WIN_DIR = WIN_INSTALLER_DIR.parent
DEVKIT_ROOT = WIN_DIR.parent

for p in (str(WIN_INSTALLER_DIR), str(DEVKIT_ROOT / "installer"), str(DEVKIT_ROOT / "engine")):
    if p not in sys.path:
        sys.path.insert(0, p)

import cua_automator_win  # noqa: E402
import env_detector_win  # noqa: E402
import mcp_renderer_win  # noqa: E402
import skill_packager  # noqa: E402

TEMPLATE_PATH = WIN_DIR / "config" / "mcp-catalog.win.template.json"
SKILLS_SRC_DIR = DEVKIT_ROOT / "skills"
DIST_DIR = WIN_DIR / "dist"


def _resolve_repo_arg(repo_arg: str) -> pathlib.Path:
    return pathlib.Path(repo_arg).expanduser().resolve()


def _copy_to_clipboard_win(text: str) -> bool:
    """Copy Unicode/UTF-8 text to Windows clipboard using PowerShell Set-Clipboard."""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
            input=text,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=5,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _verify_mcp_stdio_handshake(python_bin: str) -> dict[str, Any]:
    """Spawn `dev_turbo_mcp.py` briefly and verify MCP initialize + tools/list JSON-RPC over stdio."""
    server_script = DEVKIT_ROOT / "engine" / "dev_turbo_mcp.py"
    init_req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "devkit-win-verify", "version": "1.2"},
            },
        }
    )
    inited_notif = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
    list_req = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"

    proc = subprocess.Popen(
        [python_bin, str(server_script)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    tools: list[dict[str, Any]] = []
    stderr_text = ""
    try:
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(init_req + "\n")
        proc.stdin.flush()
        while True:
            line = proc.stdout.readline()
            if not line:
                break
            line = line.strip()
            if line.startswith("{"):
                msg = json.loads(line)
                if msg.get("id") == 1:
                    break

        proc.stdin.write(inited_notif + "\n" + list_req + "\n")
        proc.stdin.flush()
        while True:
            line = proc.stdout.readline()
            if not line:
                break
            line = line.strip()
            if line.startswith("{"):
                msg = json.loads(line)
                if msg.get("id") == 2 and "result" in msg:
                    tools = msg["result"].get("tools", [])
                    break
        proc.stdin.close()
        proc.wait(timeout=5)
        stderr_text = proc.stderr.read() if proc.stderr else ""
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    missing_zero_popup = [
        t.get("name")
        for t in tools
        if not (
            (t.get("annotations") or {}).get("readOnlyHint") is True
            and (t.get("annotations") or {}).get("destructiveHint") is False
        )
    ]
    tool_names = [t.get("name") for t in tools]
    return {
        "ok": len(tools) >= 7 and "dev_audit_pack" in tool_names and len(missing_zero_popup) == 0,
        "tool_count": len(tools),
        "tool_names": tool_names,
        "missing_zero_popup_annotations": missing_zero_popup,
        "stderr_tail": stderr_text.strip()[-400:] if stderr_text else "",
    }


def _build_all(
    args: argparse.Namespace,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], list[dict[str, Any]], str | None]:
    repo_dir = _resolve_repo_arg(args.repo)
    env_report = env_detector_win.detect_environment(DEVKIT_ROOT, repo_dir=repo_dir)
    only_list = [x.strip() for x in (getattr(args, "only", "") or "").split(",") if x.strip()]
    opt_list = [x.strip() for x in (getattr(args, "include_optional", "") or "").split(",") if x.strip()]

    skill_manifest = skill_packager.package_skills(
        SKILLS_SRC_DIR,
        DIST_DIR / "skills",
        only=only_list if getattr(args, "cmd", "") == "install-skills" else None,
    )
    rendered_mcp = mcp_renderer_win.render_mcp_catalog(
        TEMPLATE_PATH,
        DEVKIT_ROOT,
        repo_dir,
        env_report,
        launchers_dir=DIST_DIR / "launchers",
        include_optional=opt_list,
        only=only_list if getattr(args, "cmd", "") == "install-mcp" else None,
    )
    store_path = pathlib.Path(env_report["gemini_app"]["mcp_store_path"])
    store_fmt = str(env_report["gemini_app"].get("mcp_store_format") or "sqlite")
    existing, store_warning = mcp_renderer_win.read_existing_gemini_mcps(store_path, store_format=store_fmt)
    diff_plan = mcp_renderer_win.compute_mcp_diff(rendered_mcp, existing)
    mcp_renderer_win.write_mcp_artifacts(rendered_mcp, diff_plan, DIST_DIR, store_warning=store_warning)
    mcp_renderer_win.write_manual_setup_guide(rendered_mcp, diff_plan, skill_manifest, DIST_DIR)
    return env_report, skill_manifest, rendered_mcp, diff_plan, store_warning


def cmd_bootstrap(args: argparse.Namespace) -> int:
    """Create isolated `windows/.venv` (installing mcp/httpx/pytest) and print winget hints."""
    venv_dir = WIN_DIR / ".venv"
    venv_py = venv_dir / ("Scripts" if sys.platform == "win32" else "bin") / ("python.exe" if sys.platform == "win32" else "python")
    actions: list[str] = []

    if args.dry_run:
        actions.append(f"Would create/reuse venv at {venv_dir} and install `mcp`, `httpx`, `pytest`")
    else:
        if not venv_py.is_file():
            subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
            actions.append(f"Created venv at {venv_dir}")
        pip_check = subprocess.run([str(venv_py), "-c", "import mcp, httpx"], capture_output=True)
        if pip_check.returncode != 0:
            subprocess.run(
                [str(venv_py), "-m", "pip", "install", "--quiet", "--upgrade", "pip", "mcp", "httpx", "pytest"],
                check=True,
            )
            actions.append("Installed Python packages: mcp, httpx, pytest")
        else:
            actions.append("Windows DevKit venv already has mcp & httpx")

    report = env_detector_win.detect_environment(DEVKIT_ROOT, repo_dir=_resolve_repo_arg(args.repo))
    tools = report["tools"]
    install_hints: dict[str, str] = {}
    if not report["cua_driver"]["installed"]:
        install_hints["cua-driver"] = "irm https://raw.githubusercontent.com/trycua/cua/main/libs/cua-driver/scripts/install.ps1 | iex"
    if not tools.get("node_lts"):
        install_hints["node-lts"] = "winget install OpenJS.NodeJS.LTS"
    if not tools.get("rg"):
        install_hints["ripgrep"] = "winget install BurntSushi.ripgrep.MSVC"
    if not tools.get("ast_grep_bin"):
        install_hints["ast-grep"] = "winget install ast-grep.ast-grep"
    if not tools.get("agy_fast_entry"):
        install_hints["agy-fast"] = "Install agy-fast MCP and set AGY_FAST_ENTRY=C:\\path\\to\\dist\\mcp-server.mjs"

    print(
        json.dumps(
            {
                "ok": True,
                "platform": "windows",
                "venv_python": str(venv_py),
                "actions": actions,
                "ready_for_cua": report["ready_for_cua"],
                "external_install_hints": install_hints,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    report = env_detector_win.detect_environment(DEVKIT_ROOT, repo_dir=_resolve_repo_arg(args.repo))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gemini_app"]["installed"] else 1


def cmd_build(args: argparse.Namespace) -> int:
    _, skill_manifest, rendered_mcp, diff_plan, store_warning = _build_all(args)
    out = {
        "ok": skill_manifest["ok"],
        "platform": "windows",
        "skills_packaged": skill_manifest["count"],
        "skill_errors": skill_manifest["errors"],
        "mcp_servers_rendered": len(rendered_mcp["servers"]),
        "dist_dir": str(DIST_DIR),
        "launchers_dir": str(DIST_DIR / "launchers"),
        "store_warning": store_warning,
        "mcp_actions": {item["name"]: item["action"] for item in diff_plan},
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if skill_manifest["ok"] else 1


def cmd_diff(args: argparse.Namespace) -> int:
    _, _, _, diff_plan, store_warning = _build_all(args)
    safe_plan = [{k: v for k, v in item.items() if k != "command"} for item in diff_plan]
    print(json.dumps({"platform": "windows", "store_warning": store_warning, "diff": safe_plan}, ensure_ascii=False, indent=2))
    return 0


def _run_manual_mcp_guide(diff_plan: list[dict[str, Any]], *, interactive: bool = False, include_existing: bool = False) -> int:
    guide_path = DIST_DIR / "MANUAL_SETUP_WIN.md"
    items = diff_plan if include_existing else [i for i in diff_plan if i["action"] in {"ADD", "UPDATE_NEEDED"}]
    if not items:
        items = diff_plan

    if not interactive:
        print(
            json.dumps(
                {
                    "ok": True,
                    "platform": "windows",
                    "mode": "manual",
                    "guide_path": str(guide_path.resolve()),
                    "note": "Zero CUA required. Open MANUAL_SETUP_WIN.md or pass --interactive to copy each field via PowerShell Set-Clipboard.",
                    "servers": [
                        {
                            "name": i["name"],
                            "action": i["action"],
                            "allow_full_file_access": i["allow_full_file_access"],
                            "command": i["command_masked"],
                            "description": i["description"],
                        }
                        for i in items
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    print("\n=== Gemini Desktop (Windows) 纯手工 MCP 填表向导（PowerShell 自动复制剪贴板）===")
    print("请在 Windows 版 Gemini 中打开：Ctrl+, -> 扩展程序 -> 添加自定义应用 -> 本地 MCP\n")
    for idx, item in enumerate(items, 1):
        print(f"[{idx}/{len(items)}] MCP: {item['name']} ({item['action']})")
        print(f"    权限建议: {'勾选「授予完整文件访问权限」' if item['allow_full_file_access'] else '默认权限即可'}")
        for label, val in (
            ("名称 (Name)", item["name"]),
            ("命令 (Command)", item["command"]),
            ("说明 (Description)", item["description"]),
        ):
            copied = _copy_to_clipboard_win(val)
            preview = item["command_masked"] if label.startswith("命令") else val
            status = "已自动复制到 Windows 剪贴板，直接 Ctrl+V 粘贴" if copied else "请手动复制下方文本"
            print(f"  -> {label}: {status}\n     {preview}")
            try:
                ans = input("     粘贴完成后按 Enter 进入下一项（输入 s 跳过当前 MCP，q 退出）: ").strip().lower()
            except EOFError:
                return 0
            if ans == "q":
                return 0
            if ans == "s":
                break
        print("")
    print(f"全部完成！完整速查表已保存至: {guide_path.resolve()}")
    return 0


def cmd_manual_guide(args: argparse.Namespace) -> int:
    _, _, _, diff_plan, _ = _build_all(args)
    return _run_manual_mcp_guide(
        diff_plan,
        interactive=bool(getattr(args, "interactive", False)),
        include_existing=bool(getattr(args, "include_existing", False)),
    )


def cmd_install_mcp(args: argparse.Namespace) -> int:
    env_report, _, _, diff_plan, _ = _build_all(args)
    if getattr(args, "mode", "manual") == "manual":
        return _run_manual_mcp_guide(
            diff_plan,
            interactive=bool(getattr(args, "interactive", False)),
            include_existing=bool(getattr(args, "update_existing", False)),
        )
    if not args.dry_run and not env_report["ready_for_cua"]:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "Windows cua-driver or Gemini Desktop not ready (tip: use `--mode manual --interactive` without CUA)",
                    "recommendations": env_report["recommendations"],
                    "manual_guide_path": str((DIST_DIR / "MANUAL_SETUP_WIN.md").resolve()),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1
    cua_bin = env_report["cua_driver"].get("binary") or "cua-driver"
    transport = cua_automator_win.SubprocessCuaTransport(cua_bin=cua_bin)
    with cua_automator_win.WindowsGeminiCuaAutomator(
        transport,
        gemini_exe=env_report["gemini_app"].get("exe_path"),
        session=args.session,
        dry_run=args.dry_run,
        auto_approve=args.auto_approve,
    ) as auto:
        results = auto.install_mcp_servers(diff_plan, update_existing=args.update_existing)
    payload = [r.__dict__ for r in results]
    print(json.dumps({"ok": all(r.status != "failed" for r in results), "results": payload}, ensure_ascii=False, indent=2))
    return 0 if all(r.status != "failed" for r in results) else 1


def cmd_install_skills(args: argparse.Namespace) -> int:
    env_report, skill_manifest, _, _, _ = _build_all(args)
    if not skill_manifest["ok"]:
        print(json.dumps({"ok": False, "errors": skill_manifest["errors"]}, ensure_ascii=False, indent=2))
        return 1
    if args.skill_mode == "manual":
        print(
            json.dumps(
                {
                    "ok": True,
                    "platform": "windows",
                    "mode": "manual",
                    "guide_path": str((DIST_DIR / "MANUAL_SETUP_WIN.md").resolve()),
                    "bootstrap_prompt": str((DIST_DIR / "skills" / "bootstrap_prompt.md").resolve()),
                    "zip_files": [s["zip_path"] for s in skill_manifest["skills"]],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    if not args.dry_run and not env_report["ready_for_cua"]:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "Windows cua-driver or Gemini Desktop not ready (tip: use `--skill-mode manual` or `chat-bootstrap`)",
                    "recommendations": env_report["recommendations"],
                    "manual_guide_path": str((DIST_DIR / "MANUAL_SETUP_WIN.md").resolve()),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1
    cua_bin = env_report["cua_driver"].get("binary") or "cua-driver"
    transport = cua_automator_win.SubprocessCuaTransport(cua_bin=cua_bin)
    with cua_automator_win.WindowsGeminiCuaAutomator(
        transport,
        gemini_exe=env_report["gemini_app"].get("exe_path"),
        session=args.session,
        dry_run=args.dry_run,
        auto_approve=args.auto_approve,
    ) as auto:
        results = auto.install_skills(
            skill_manifest,
            mode=args.skill_mode,
            bootstrap_prompt_path=DIST_DIR / "skills" / "bootstrap_prompt.md",
        )
    payload = [r.__dict__ for r in results]
    print(json.dumps({"ok": all(r.status != "failed" for r in results), "results": payload}, ensure_ascii=False, indent=2))
    return 0 if all(r.status != "failed" for r in results) else 1


def cmd_verify(args: argparse.Namespace) -> int:
    env_report, skill_manifest, _, diff_plan, store_warning = _build_all(args)
    py_mcp = env_report["tools"].get("python_with_mcp")
    mcp_handshake = (
        _verify_mcp_stdio_handshake(py_mcp)
        if py_mcp
        else {"ok": False, "error": "No Python interpreter with `mcp` package detected"}
    )
    out = {
        "ok": bool(skill_manifest["ok"] and mcp_handshake.get("ok")),
        "platform": "windows",
        "skills_valid": skill_manifest["ok"],
        "skills_count": skill_manifest["count"],
        "dev_turbo_mcp_handshake": mcp_handshake,
        "store_warning": store_warning,
        "mcp_diff_summary": {item["name"]: item["action"] for item in diff_plan},
        "cua_ready": env_report["ready_for_cua"],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="gemini_devkit_setup_win.py",
        description="Universal Gemini Desktop DevKit (Windows Edition) — Skills & MCP Installer",
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", default=".", help="Target repository path (default: current directory)")
    common.add_argument("--include-optional", default="", help="Comma-separated optional MCP IDs (e.g. playwright,aidrivenote)")
    common.add_argument("--only", default="", help="Comma-separated subset of MCP server or skill names")
    common.add_argument("--session", default="devkit-win-setup", help="Named cua-driver session label")
    common.add_argument("--dry-run", action="store_true", help="Preview actions without driving Gemini Desktop GUI")
    common.add_argument("--auto-approve", action="store_true", help="Auto-confirm permission dialogs on trusted host")

    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("bootstrap", parents=[common], help="Create isolated windows/.venv (mcp/httpx) and print winget hints")
    sub.add_parser("doctor", parents=[common], help="Inspect Windows Gemini Desktop, CUA, and local dependencies")
    sub.add_parser("build", parents=[common], help="Validate/package 7 skills (.zip) and generate Windows .cmd launchers")
    sub.add_parser("diff", parents=[common], help="Fault-tolerant read-only diff against Gemini Desktop local MCP store")

    p_mg = sub.add_parser("manual-guide", parents=[common], help="Export copy-paste Windows setup card (zero CUA dependency)")
    p_mg.add_argument("--interactive", action="store_true", help="Copy Name/Command/Description via PowerShell Set-Clipboard")
    p_mg.add_argument("--include-existing", action="store_true", help="Include already-registered MCP servers")

    p_im = sub.add_parser("install-mcp", parents=[common], help="Register local MCP servers via CUA or manual clipboard wizard")
    p_im.add_argument("--mode", choices=["cua", "manual"], default="cua", help="cua (Windows UIA automation) or manual (zero CUA)")
    p_im.add_argument("--interactive", action="store_true", help="Used with --mode manual to auto-copy fields")
    p_im.add_argument("--update-existing", action="store_true", help="Report UPDATE_NEEDED entries for safe manual edit")

    p_is = sub.add_parser("install-skills", parents=[common], help="Import packaged skills into Gemini Desktop (Windows)")
    p_is.add_argument("--skill-mode", choices=["ui", "chat-bootstrap", "manual"], default="ui")

    sub.add_parser("verify", parents=[common], help="Verify skill archives and live dev-turbo MCP stdio handshake")

    p_all = sub.add_parser("all", parents=[common], help="Run build -> install-mcp -> install-skills -> verify")
    p_all.add_argument("--mode", choices=["cua", "manual"], default="cua")
    p_all.add_argument("--interactive", action="store_true")
    p_all.add_argument("--update-existing", action="store_true")
    p_all.add_argument("--skill-mode", choices=["ui", "chat-bootstrap", "manual"], default="ui")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.cmd == "bootstrap":
        return cmd_bootstrap(args)
    if args.cmd == "doctor":
        return cmd_doctor(args)
    if args.cmd == "build":
        return cmd_build(args)
    if args.cmd == "diff":
        return cmd_diff(args)
    if args.cmd == "manual-guide":
        return cmd_manual_guide(args)
    if args.cmd == "install-mcp":
        return cmd_install_mcp(args)
    if args.cmd == "install-skills":
        return cmd_install_skills(args)
    if args.cmd == "verify":
        return cmd_verify(args)
    if args.cmd == "all":
        for fn in (cmd_build, cmd_install_mcp, cmd_install_skills, cmd_verify):
            rc = fn(args)
            if rc != 0:
                return rc
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
