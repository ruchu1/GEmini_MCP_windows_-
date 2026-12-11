#!/usr/bin/env python3
"""
env_detector_win.py — Windows environment & dependency detector for gemini-desktop-devkit.

Pure cross-platform Python (zero POSIX `pwd` / `os.getuid()` dependencies) so it can be
executed on Windows 10/11 and unit-tested on Linux/macOS CI.

Detects:
  - Google Gemini Desktop client on Windows (`%LOCALAPPDATA%\\Google\\Gemini\\...`,
    `%LOCALAPPDATA%\\Programs\\Gemini\\...`, `%ProgramFiles%\\Google\\Gemini\\...`,
    or `GEMINI_WIN_EXE` override), running PID, and local MCP store (if present)
  - `cua-driver.exe` CLI, daemon status, and Windows UIA readiness
  - Local tool binaries: Python (with `mcp` package), Node 22/20 LTS, `rg.exe`,
    `ast-grep.exe`, `agy-fast` entry, `ast-grep-mcp` entry, `playwright` MCP entry,
    and optional `aidrivenote-mcp.exe`
"""
from __future__ import annotations

import csv
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
from typing import Any


def user_home(env: dict[str, str] | None = None) -> pathlib.Path:
    src = env if env is not None else os.environ
    for key in ("USERPROFILE", "HOME"):
        val = (src.get(key) or "").strip()
        if val:
            return pathlib.Path(val)
    return pathlib.Path.home()


def local_app_data(env: dict[str, str] | None = None) -> pathlib.Path:
    src = env if env is not None else os.environ
    val = (src.get("LOCALAPPDATA") or "").strip()
    if val:
        return pathlib.Path(val)
    return user_home(src) / "AppData" / "Local"


def roaming_app_data(env: dict[str, str] | None = None) -> pathlib.Path:
    src = env if env is not None else os.environ
    val = (src.get("APPDATA") or "").strip()
    if val:
        return pathlib.Path(val)
    return user_home(src) / "AppData" / "Roaming"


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


def _find_first_file(candidates: list[str | pathlib.Path]) -> str | None:
    for item in candidates:
        if not item:
            continue
        p = pathlib.Path(str(item)).expanduser()
        if _safe_is_file(p):
            return str(p)
    return None


def _run_json(cmd: list[str], timeout: int = 8) -> tuple[bool, Any]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        if r.returncode != 0:
            return False, (r.stderr or r.stdout).strip()
        return True, json.loads(r.stdout)
    except Exception as exc:
        return False, str(exc)


def _find_gemini_windows_exe(env: dict[str, str] | None = None) -> str | None:
    src = env if env is not None else os.environ
    override = (src.get("GEMINI_WIN_EXE") or "").strip()
    candidates: list[str | pathlib.Path] = []
    if override:
        candidates.append(override)

    lad = local_app_data(src)
    pf = pathlib.Path(src.get("ProgramFiles") or r"C:\Program Files")

    # Standard Squirrel / Electron / MSIX-unpacked install layouts
    gemini_dir = lad / "Google" / "Gemini"
    candidates.append(gemini_dir / "Gemini.exe")
    if _safe_is_dir(gemini_dir):
        try:
            app_dirs = sorted(
                (d for d in gemini_dir.iterdir() if d.is_dir() and d.name.lower().startswith("app-")),
                reverse=True,
            )
            for d in app_dirs:
                candidates.append(d / "Gemini.exe")
        except OSError:
            pass

    candidates.extend(
        [
            lad / "Programs" / "Gemini" / "Gemini.exe",
            lad / "Programs" / "Google Gemini" / "Gemini.exe",
            pf / "Google" / "Gemini" / "Gemini.exe",
        ]
    )
    return _find_first_file(candidates)


def _find_gemini_mcp_store(env: dict[str, str] | None = None) -> tuple[str, bool, str]:
    """Locate Windows Gemini Desktop local MCP store (SQLite or JSON) if present."""
    src = env if env is not None else os.environ
    override = (src.get("GEMINI_WIN_MCP_STORE") or "").strip()
    lad = local_app_data(src)
    rad = roaming_app_data(src)

    candidates: list[tuple[pathlib.Path, str]] = []
    if override:
        p = pathlib.Path(override)
        fmt = "json" if p.suffix.lower() == ".json" else "sqlite"
        candidates.append((p, fmt))

    candidates.extend(
        [
            (lad / "Google" / "Gemini" / "Data" / "custom-local-mcp-servers.store", "sqlite"),
            (rad / "Google" / "Gemini" / "Data" / "custom-local-mcp-servers.store", "sqlite"),
            (lad / "Google" / "Gemini" / "mcp_servers.json", "json"),
            (rad / "Google" / "Gemini" / "mcp_servers.json", "json"),
            (rad / "Gemini" / "mcp_servers.json", "json"),
        ]
    )

    for path, fmt in candidates:
        if _safe_is_file(path):
            return str(path), True, fmt

    default_path, default_fmt = candidates[0]
    return str(default_path), False, default_fmt


def _detect_gemini_running_pid() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        r = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Gemini.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        for row in csv.reader(io.StringIO(r.stdout)):
            if len(row) >= 2 and row[0].lower() == "gemini.exe" and row[1].isdigit():
                return int(row[1])
    except Exception:
        pass
    return None


def _find_python_with_mcp(devkit_dir: pathlib.Path, repo_dir: pathlib.Path | None, env: dict[str, str] | None = None) -> str | None:
    src = env if env is not None else os.environ
    candidates: list[pathlib.Path] = []
    if src.get("DEVKIT_PYTHON"):
        candidates.append(pathlib.Path(src["DEVKIT_PYTHON"]).expanduser())
    if repo_dir:
        candidates.extend(
            [
                repo_dir / ".venv" / "Scripts" / "python.exe",
                repo_dir / "backend" / ".venv" / "Scripts" / "python.exe",
                repo_dir / ".venv" / "bin" / "python",
            ]
        )
    candidates.extend(
        [
            devkit_dir / "windows" / ".venv" / "Scripts" / "python.exe",
            devkit_dir / ".venv" / "Scripts" / "python.exe",
            devkit_dir / ".venv" / "bin" / "python",
            pathlib.Path(sys.executable),
        ]
    )
    for name in ("python.exe", "python3", "python"):
        found = shutil.which(name)
        if found:
            candidates.append(pathlib.Path(found))

    seen: set[str] = set()
    for py in candidates:
        key = str(py)
        if key in seen or not _safe_is_file(py):
            continue
        seen.add(key)
        try:
            r = subprocess.run([key, "-c", "import mcp"], capture_output=True, timeout=5)
            if r.returncode == 0:
                return key
        except Exception:
            continue
    return None


def _find_node_lts(env: dict[str, str] | None = None) -> str | None:
    src = env if env is not None else os.environ
    home = user_home(src)
    lad = local_app_data(src)
    pf = pathlib.Path(src.get("ProgramFiles") or r"C:\Program Files")
    candidates: list[str | pathlib.Path] = [
        src.get("NODE_LTS_BIN", ""),
        shutil.which("node.exe") or "",
        shutil.which("node") or "",
        pf / "nodejs" / "node.exe",
        lad / "Programs" / "nodejs" / "node.exe",
        home / "scoop" / "apps" / "nodejs-lts" / "current" / "node.exe",
        home / ".volta" / "bin" / "node.exe",
    ]
    return _find_first_file(candidates)


def _find_agy_fast_entry(env: dict[str, str] | None = None) -> str | None:
    src = env if env is not None else os.environ
    home = user_home(src)
    return _find_first_file(
        [
            src.get("AGY_FAST_ENTRY", ""),
            home / ".gemini" / "mcp" / "agy-fast" / "dist" / "mcp-server.mjs",
            home / ".gemini" / "config" / "plugins" / "agy-fast" / "dist" / "mcp-server.mjs",
        ]
    )


def _find_ast_grep_mcp(env: dict[str, str] | None = None) -> tuple[str | None, str | None]:
    src = env if env is not None else os.environ
    home = user_home(src)
    lad = local_app_data(src)
    entry = _find_first_file(
        [
            src.get("AST_GREP_MCP_ENTRY", ""),
            home / "mcp-servers" / "ast-grep-mcp" / "main.py",
            lad / "ast-grep-mcp" / "main.py",
        ]
    )
    py: str | None = None
    if entry:
        base = pathlib.Path(entry).parent
        py = _find_first_file(
            [
                base / ".venv" / "Scripts" / "python.exe",
                base / ".venv" / "bin" / "python",
                shutil.which("python.exe") or "",
                shutil.which("python") or "",
                shutil.which("python3") or "",
            ]
        )
    return py, entry


def _find_playwright_mcp_entry(repo_dir: pathlib.Path | None, env: dict[str, str] | None = None) -> str | None:
    src = env if env is not None else os.environ
    home = user_home(src)
    candidates: list[str | pathlib.Path] = [src.get("PLAYWRIGHT_MCP_ENTRY", "")]
    if repo_dir:
        candidates.extend(
            [
                repo_dir / "frontend" / "node_modules" / "@playwright" / "mcp" / "cli.js",
                repo_dir / "node_modules" / "@playwright" / "mcp" / "cli.js",
                repo_dir / "frontend" / "node_modules" / "playwright-core" / "lib" / "entry" / "mcp.js",
                repo_dir / "node_modules" / "playwright-core" / "lib" / "entry" / "mcp.js",
            ]
        )
    candidates.append(home / ".gemini" / "mcp" / "playwright" / "cli.js")
    return _find_first_file(candidates)


def _detect_cua_status(cua_bin: str | None) -> dict[str, Any]:
    if not cua_bin:
        return {
            "installed": False,
            "binary": None,
            "version": None,
            "daemon_running": False,
            "uia_ready": False,
            "uiaccess_warning": (
                "On Windows, unsigned cua-driver-uia.exe cannot elevate to UIAccess; "
                "keep Gemini window focused in foreground or use `--mode manual --interactive`."
            ),
        }
    ver = None
    try:
        rv = subprocess.run([cua_bin, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        if rv.returncode == 0:
            ver = rv.stdout.strip()
    except Exception:
        pass

    ok, data = _run_json([cua_bin, "status", "--json"], timeout=8)
    if not ok:
        ok, data = _run_json([cua_bin, "permissions", "status", "--json"], timeout=8)

    if ok and isinstance(data, dict):
        daemon_ok = bool(data.get("daemon_running") or data.get("running") or data.get("ok"))
        uia_ok = bool(data.get("uia_ready", data.get("accessibility", daemon_ok)))
        return {
            "installed": True,
            "binary": cua_bin,
            "version": ver,
            "daemon_running": daemon_ok,
            "uia_ready": uia_ok,
            "uiaccess_warning": (
                "Keep Gemini window in foreground if Electron/Chromium UIA drops background input."
            ),
        }
    return {
        "installed": True,
        "binary": cua_bin,
        "version": ver,
        "daemon_running": False,
        "uia_ready": False,
        "error": str(data),
    }


def detect_environment(
    devkit_dir: pathlib.Path,
    repo_dir: pathlib.Path | None = None,
    *,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    src = env if env is not None else os.environ
    home = user_home(src)
    lad = local_app_data(src)

    gemini_exe = _find_gemini_windows_exe(src)
    store_path, store_exists, store_format = _find_gemini_mcp_store(src)
    gemini_pid = _detect_gemini_running_pid() if gemini_exe else None

    cua_bin = _find_first_file(
        [
            src.get("CUA_DRIVER_BIN", ""),
            shutil.which("cua-driver.exe") or "",
            shutil.which("cua-driver") or "",
            lad / "Programs" / "Cua" / "cua-driver" / "bin" / "cua-driver.exe",
            lad / "Programs" / "trycua" / "cua-driver-rs" / "bin" / "cua-driver.exe",
            home / ".local" / "bin" / "cua-driver.exe",
        ]
    )
    node_bin = _find_node_lts(src)
    py_mcp = _find_python_with_mcp(devkit_dir, repo_dir, src)
    rg_bin = _find_first_file(
        [
            shutil.which("rg.exe") or "",
            shutil.which("rg") or "",
            home / "scoop" / "shims" / "rg.exe",
            lad / "Microsoft" / "WinGet" / "Links" / "rg.exe",
        ]
    )
    ast_grep_bin = _find_first_file(
        [
            shutil.which("ast-grep.exe") or "",
            shutil.which("sg.exe") or "",
            shutil.which("ast-grep") or "",
            home / ".cargo" / "bin" / "ast-grep.exe",
            home / "scoop" / "shims" / "ast-grep.exe",
            lad / "Microsoft" / "WinGet" / "Links" / "ast-grep.exe",
        ]
    )
    ast_grep_mcp_py, ast_grep_mcp_entry = _find_ast_grep_mcp(src)
    agy_fast_entry = _find_agy_fast_entry(src)
    aidrivenote_bin = _find_first_file(
        [
            src.get("AIDRIVENOTE_BIN", ""),
            shutil.which("aidrivenote-mcp.exe") or "",
            shutil.which("aidrivenote-mcp") or "",
            home / ".local" / "bin" / "aidrivenote-mcp.exe",
        ]
    )
    playwright_mcp_entry = _find_playwright_mcp_entry(repo_dir, src)
    cua = _detect_cua_status(cua_bin)

    checks: dict[str, Any] = {
        "platform": "windows",
        "gemini_app": {
            "installed": bool(gemini_exe),
            "exe_path": gemini_exe,
            "running_pid": gemini_pid,
            "mcp_store_exists": store_exists,
            "mcp_store_path": store_path,
            "mcp_store_format": store_format,
        },
        "cua_driver": cua,
        "tools": {
            "python_with_mcp": py_mcp,
            "node_lts": node_bin,
            "node_lts_dir": str(pathlib.Path(node_bin).parent) if node_bin else None,
            "rg": rg_bin,
            "ast_grep_bin": ast_grep_bin,
            "ast_grep_dir": str(pathlib.Path(ast_grep_bin).parent) if ast_grep_bin else None,
            "ast_grep_mcp_py": ast_grep_mcp_py,
            "ast_grep_mcp_entry": ast_grep_mcp_entry,
            "agy_fast_entry": agy_fast_entry,
            "aidrivenote_bin": aidrivenote_bin,
            "playwright_mcp_entry": playwright_mcp_entry,
        },
    }

    recommendations: list[str] = []
    if not gemini_exe:
        recommendations.append(
            "Install Google Gemini Desktop for Windows (or set GEMINI_WIN_EXE to your Gemini.exe path)."
        )
    if not cua["installed"]:
        recommendations.append(
            "Optional for GUI automation: install cua-driver via PowerShell "
            "`irm https://raw.githubusercontent.com/trycua/cua/main/libs/cua-driver/scripts/install.ps1 | iex` "
            "(or use `--mode manual --interactive` with zero CUA dependency)."
        )
    elif not cua["daemon_running"]:
        recommendations.append("Start cua-driver daemon (`cua-driver doctor && cua-driver status`).")
    if not py_mcp:
        recommendations.append("Run `python windows\\installer\\gemini_devkit_setup_win.py bootstrap` to install `mcp` and `httpx`.")
    if not node_bin:
        recommendations.append("Install Node.js 22 LTS (`winget install OpenJS.NodeJS.LTS`) for agy-fast / playwright MCP.")
    if not rg_bin:
        recommendations.append("Install ripgrep (`winget install BurntSushi.ripgrep.MSVC`) for ultra-fast code search.")
    if not agy_fast_entry:
        recommendations.append("Install agy-fast MCP server or set `AGY_FAST_ENTRY` to its `dist\\mcp-server.mjs`.")
    if not (ast_grep_bin and ast_grep_mcp_entry):
        recommendations.append("Install `ast-grep` (`winget install ast-grep.ast-grep` or `cargo install ast-grep`) and `ast-grep-mcp`.")

    checks["ready_for_cua"] = bool(gemini_exe and cua["installed"] and cua["daemon_running"] and cua["uia_ready"])
    checks["recommendations"] = recommendations
    return checks
