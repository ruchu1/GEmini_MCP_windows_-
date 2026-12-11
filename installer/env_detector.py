#!/usr/bin/env python3
"""
env_detector.py — Cross-machine environment & dependency detector for gemini-desktop-devkit.

Detects:
  - macOS Gemini.app installation, bundle ID, running PID, and read-only MCP store path
  - cua-driver CLI, daemon status, Accessibility & Screen Recording TCC permissions
  - Local tool binaries: Python (with `mcp` package), Node 22/20 LTS, rg, ast-grep,
    agy-fast MCP entry, ast-grep-mcp entry, aidrivenote-mcp binary
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import shutil
import subprocess
import sys
from typing import Any


def real_user_home() -> pathlib.Path:
    try:
        pw = pwd.getpwuid(os.getuid()).pw_dir
        if pw:
            return pathlib.Path(pw)
    except Exception:
        pass
    return pathlib.Path.home()

GEMINI_BUNDLE_ID = "com.google.GeminiMacOS"
GEMINI_APP_PATH = pathlib.Path("/Applications/Gemini.app")
GEMINI_MCP_STORE_PATH = (
    real_user_home()
    / "Library"
    / "Application Support"
    / GEMINI_BUNDLE_ID
    / "Data"
    / "custom-local-mcp-servers.store"
)


def _run_json(cmd: list[str], timeout: int = 8) -> tuple[bool, Any]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            return False, (r.stderr or r.stdout).strip()
        return True, json.loads(r.stdout)
    except Exception as exc:
        return False, str(exc)


def _safe_is_file(p: pathlib.Path) -> bool:
    try:
        return p.is_file()
    except OSError:
        return False


def _safe_is_dir(p: pathlib.Path) -> bool:
    try:
        return p.is_dir()
    except OSError:
        return False


def _find_first_executable(candidates: list[str | pathlib.Path]) -> str | None:
    for item in candidates:
        if not item:
            continue
        p = pathlib.Path(str(item)).expanduser()
        try:
            if _safe_is_file(p) and os.access(p, os.X_OK):
                return str(p)
        except OSError:
            continue
    return None


def _find_python_with_mcp(devkit_dir: pathlib.Path, repo_dir: pathlib.Path | None) -> str | None:
    candidates: list[pathlib.Path] = []
    if os.environ.get("DEVKIT_PYTHON"):
        candidates.append(pathlib.Path(os.environ["DEVKIT_PYTHON"]).expanduser())
    if repo_dir:
        candidates.extend([repo_dir / ".venv/bin/python", repo_dir / "backend/.venv/bin/python"])
    candidates.append(devkit_dir / ".venv/bin/python")
    candidates.append(pathlib.Path(sys.executable))
    py3 = shutil.which("python3")
    if py3:
        candidates.append(pathlib.Path(py3))

    seen: set[str] = set()
    for py in candidates:
        key = str(py)
        try:
            ok_exec = _safe_is_file(py) and os.access(py, os.X_OK)
        except OSError:
            ok_exec = False
        if key in seen or not ok_exec:
            continue
        seen.add(key)
        try:
            r = subprocess.run([key, "-c", "import mcp"], capture_output=True, timeout=5)
            if r.returncode == 0:
                return key
        except Exception:
            continue
    return None


def _find_node_lts() -> str | None:
    return _find_first_executable(
        [
            "/opt/homebrew/opt/node@22/bin/node",
            "/opt/homebrew/opt/node@20/bin/node",
            "/usr/local/opt/node@22/bin/node",
            "/usr/local/opt/node@20/bin/node",
            "/opt/homebrew/bin/node",
            shutil.which("node") or "",
        ]
    )


def _find_playwright_mcp_entry(repo_dir: pathlib.Path | None) -> str | None:
    candidates: list[str | pathlib.Path] = [os.environ.get("PLAYWRIGHT_MCP_ENTRY", "")]
    if repo_dir:
        candidates.extend(
            [
                repo_dir / "frontend/node_modules/@playwright/mcp/cli.js",
                repo_dir / "node_modules/@playwright/mcp/cli.js",
                repo_dir / "frontend/node_modules/playwright-core/lib/entry/mcp.js",
                repo_dir / "node_modules/playwright-core/lib/entry/mcp.js",
            ]
        )
    for h in dict.fromkeys([real_user_home(), pathlib.Path.home()]):
        candidates.append(h / ".gemini/mcp/playwright/cli.js")
    for c in candidates:
        if c and _safe_is_file(pathlib.Path(str(c)).expanduser()):
            return str(pathlib.Path(str(c)).expanduser().resolve())
    return None


def _find_agy_fast_entry() -> str | None:
    homes = list(dict.fromkeys([real_user_home(), pathlib.Path.home()]))
    candidates: list[str | pathlib.Path] = [os.environ.get("AGY_FAST_ENTRY", "")]
    for h in homes:
        candidates.extend([
            h / ".gemini/mcp/agy-fast/dist/mcp-server.mjs",
            h / ".gemini/config/plugins/agy-fast/dist/mcp-server.mjs",
        ])
    for c in candidates:
        if not c:
            continue
        p = pathlib.Path(str(c)).expanduser()
        if _safe_is_file(p):
            return str(p)
    return None


def _find_ast_grep_mcp() -> tuple[str | None, str | None]:
    homes = list(dict.fromkeys([real_user_home(), pathlib.Path.home()]))
    entry_candidates: list[str | pathlib.Path] = [os.environ.get("AST_GREP_MCP_ENTRY", "")]
    for h in homes:
        entry_candidates.extend([
            h / "mcp-servers/ast-grep-mcp/main.py",
            h / ".local/share/ast-grep-mcp/main.py",
        ])
    entry: str | None = None
    for c in entry_candidates:
        if c and _safe_is_file(pathlib.Path(str(c)).expanduser()):
            entry = str(pathlib.Path(str(c)).expanduser())
            break
    py: str | None = None
    if entry:
        venv_py = pathlib.Path(entry).parent / ".venv/bin/python"
        if _safe_is_file(venv_py) and os.access(venv_py, os.X_OK):
            py = str(venv_py)
        else:
            py = shutil.which("python3")
    return py, entry


def _detect_cua_status(cua_bin: str | None) -> dict[str, Any]:
    if not cua_bin:
        return {
            "installed": False,
            "binary": None,
            "version": None,
            "daemon_running": False,
            "accessibility": False,
            "screen_recording": False,
        }
    ver = None
    try:
        rv = subprocess.run([cua_bin, "--version"], capture_output=True, text=True, timeout=5)
        if rv.returncode == 0:
            ver = rv.stdout.strip()
    except Exception:
        pass
    ok, data = _run_json([cua_bin, "permissions", "status", "--json"], timeout=8)
    if ok and isinstance(data, dict):
        return {
            "installed": True,
            "binary": cua_bin,
            "version": ver,
            "daemon_running": bool(data.get("daemon_running")),
            "accessibility": bool(data.get("accessibility")),
            "screen_recording": bool(data.get("screen_recording")),
        }
    return {
        "installed": True,
        "binary": cua_bin,
        "version": ver,
        "daemon_running": False,
        "accessibility": False,
        "screen_recording": False,
        "error": str(data),
    }


def _detect_gemini_running_pid() -> int | None:
    try:
        r = subprocess.run(["pgrep", "-f", "/Applications/Gemini.app/Contents/MacOS/Gemini"], capture_output=True, text=True, timeout=5)
        for ln in r.stdout.splitlines():
            ln = ln.strip()
            if ln.isdigit():
                return int(ln)
    except Exception:
        pass
    return None


def detect_environment(devkit_dir: pathlib.Path, repo_dir: pathlib.Path | None = None) -> dict[str, Any]:
    home = real_user_home()
    cua_bin = _find_first_executable([shutil.which("cua-driver") or "", home / ".local/bin/cua-driver"])
    node_bin = _find_node_lts()
    py_mcp = _find_python_with_mcp(devkit_dir, repo_dir)
    rg_bin = _find_first_executable([shutil.which("rg") or "", "/opt/homebrew/bin/rg", "/usr/local/bin/rg"])
    ast_grep_bin = _find_first_executable(
        [shutil.which("ast-grep") or "", home / ".local/bin/ast-grep", "/opt/homebrew/bin/ast-grep"]
    )
    ast_grep_mcp_py, ast_grep_mcp_entry = _find_ast_grep_mcp()
    agy_fast_entry = _find_agy_fast_entry()
    aidrivenote_bin = _find_first_executable(
        [shutil.which("aidrivenote-mcp") or "", home / ".local/bin/aidrivenote-mcp"]
    )
    playwright_mcp_entry = _find_playwright_mcp_entry(repo_dir)

    cua = _detect_cua_status(cua_bin)
    gemini_installed = _safe_is_dir(GEMINI_APP_PATH)
    gemini_pid = _detect_gemini_running_pid() if gemini_installed else None

    checks = {
        "gemini_app": {
            "installed": gemini_installed,
            "path": str(GEMINI_APP_PATH),
            "bundle_id": GEMINI_BUNDLE_ID,
            "running_pid": gemini_pid,
            "mcp_store_exists": _safe_is_file(GEMINI_MCP_STORE_PATH),
            "mcp_store_path": str(GEMINI_MCP_STORE_PATH),
        },
        "cua_driver": cua,
        "tools": {
            "python_with_mcp": py_mcp,
            "node_lts": node_bin,
            "node_lts_dir": str(pathlib.Path(node_bin).parent) if node_bin else None,
            "rg": rg_bin,
            "ast_grep_bin": ast_grep_bin,
            "ast_grep_mcp_py": ast_grep_mcp_py,
            "ast_grep_mcp_entry": ast_grep_mcp_entry,
            "agy_fast_entry": agy_fast_entry,
            "aidrivenote_bin": aidrivenote_bin,
            "playwright_mcp_entry": playwright_mcp_entry,
        },
    }

    recommendations: list[str] = []
    if not gemini_installed:
        recommendations.append("Install Google Gemini.app in /Applications/Gemini.app.")
    if not cua["installed"]:
        recommendations.append("Install cua-driver (https://cua.ai/docs/cua-driver) before running GUI automation.")
    elif not (cua["accessibility"] and cua["screen_recording"]):
        recommendations.append("Run `cua-driver permissions grant` to approve macOS Accessibility & Screen Recording.")
    if not py_mcp:
        recommendations.append("Install the `mcp` Python package in your virtualenv (`pip install mcp httpx`).")
    if not node_bin:
        recommendations.append("Install Node.js 22 LTS (`brew install node@22`) for agy-fast MCP.")
    if not agy_fast_entry:
        recommendations.append("Install agy-fast MCP server or set `AGY_FAST_ENTRY` to its `dist/mcp-server.mjs`.")
    if not (ast_grep_bin and ast_grep_mcp_entry):
        recommendations.append("Install `ast-grep` and `ast-grep-mcp` (or set `AST_GREP_MCP_ENTRY`).")

    checks["ready_for_cua"] = bool(
        gemini_installed and cua["installed"] and cua["daemon_running"] and cua["accessibility"]
    )
    checks["recommendations"] = recommendations
    return checks
