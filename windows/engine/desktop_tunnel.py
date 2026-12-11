"""Silent Microsoft Dev Tunnels controller and official MCP registry for DevKit Desktop."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0

_URL_RE = re.compile(r"https://[a-zA-Z0-9._-]+devtunnels\.ms(?::\d+)?", re.IGNORECASE)
_DEVICE_CODE_RE = re.compile(
    r"(?:enter the code|use code|code|输入代码|授权码|代码)\s*[:：]?\s*([A-Z0-9]{4,12}(?:-[A-Z0-9]{4,12})?)",
    re.IGNORECASE,
)

ALLOWED_EXTERNAL_HOSTS = {
    "microsoft.com",
    "www.microsoft.com",
    "learn.microsoft.com",
    "login.microsoft.com",
    "login.microsoftonline.com",
    "github.com",
}

OFFICIAL_MCP_CATALOG: list[dict[str, Any]] = [
    {
        "id": "dev-turbo-mcp",
        "name": "Dev Turbo Mcp（内置高速代码引擎）",
        "category": "内置核心",
        "description": "本机高速读写、AST 补丁与并发静态校验引擎，随软件内置免配置。",
        "transport": "streamable-http",
        "command": "builtin",
        "default_enabled": True,
        "builtin": True,
    },
    {
        "id": "filesystem",
        "name": "Filesystem（官方本地文件系统 MCP）",
        "category": "官方 MCP",
        "description": "Anthropic / MCP 官方文件读写与目录检索服务。",
        "transport": "stdio",
        "command": "npx -y @modelcontextprotocol/server-filesystem <repo_dir>",
        "default_enabled": False,
        "builtin": False,
    },
    {
        "id": "github",
        "name": "GitHub（官方仓库与 PR 管理 MCP）",
        "category": "官方 MCP",
        "description": "官方 GitHub Issues、PR、代码检索与 Release 管理工具。",
        "transport": "stdio",
        "command": "npx -y @modelcontextprotocol/server-github",
        "default_enabled": False,
        "builtin": False,
    },
    {
        "id": "playwright",
        "name": "Playwright（微软官方浏览器自动化 MCP）",
        "category": "官方 MCP",
        "description": "微软官方 Playwright MCP，用于网页操作、截图与前端测试。",
        "transport": "stdio",
        "command": "npx -y @playwright/mcp@latest",
        "default_enabled": False,
        "builtin": False,
    },
    {
        "id": "fetch",
        "name": "Fetch（官方网页内容抓取 MCP）",
        "category": "官方 MCP",
        "description": "官方网页抓取与 Markdown 转换服务。",
        "transport": "stdio",
        "command": "uvx mcp-server-fetch",
        "default_enabled": False,
        "builtin": False,
    },
    {
        "id": "memory",
        "name": "Memory（官方知识图谱记忆 MCP）",
        "category": "官方 MCP",
        "description": "基于本地 JSON 的持久化实体与关系记忆服务。",
        "transport": "stdio",
        "command": "npx -y @modelcontextprotocol/server-memory",
        "default_enabled": False,
        "builtin": False,
    },
]


def open_safe_url(url: str) -> dict[str, Any]:
    """Open an allowlisted https:// URL in the user's OS default browser."""
    raw = (url or "").strip()
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in ALLOWED_EXTERNAL_HOSTS:
        return {"ok": False, "error": "仅允许打开受信任的官方 HTTPS 链接"}
    try:
        if os.name == "nt" and hasattr(os, "startfile"):
            os.startfile(raw)  # type: ignore[attr-defined]
        else:
            webbrowser.open(raw)
        return {"ok": True, "url": raw}
    except Exception as exc:
        return {"ok": False, "error": f"打开默认浏览器失败: {exc}"}


def _hidden_popen_kwargs(*, binary: bool = False) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
    }
    if not binary:
        kwargs["text"] = True
        kwargs["encoding"] = "utf-8"
        kwargs["errors"] = "replace"
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        kwargs["startupinfo"] = si
        kwargs["creationflags"] = CREATE_NO_WINDOW
    return kwargs


def _minimized_popen_kwargs(*, binary: bool = False) -> dict[str, Any]:
    """Run with a real minimized window handle (SW_SHOWMINNOACTIVE) so MSAL/WAM works without stealing focus."""
    kwargs: dict[str, Any] = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
    }
    if not binary:
        kwargs["text"] = True
        kwargs["encoding"] = "utf-8"
        kwargs["errors"] = "replace"
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 7  # SW_SHOWMINNOACTIVE
        kwargs["startupinfo"] = si
    return kwargs


def find_devtunnel_exe() -> str | None:
    """Locate Microsoft devtunnel CLI executable on Windows/macOS/Linux."""
    found = shutil.which("devtunnel")
    if found:
        return found
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        user_profile = os.environ.get("USERPROFILE", "")
        candidates = [
            Path(local_app) / "Microsoft" / "WinGet" / "Links" / "devtunnel.exe",
            Path(user_profile) / ".devtunnels" / "devtunnel.exe",
            Path(local_app) / "Programs" / "devtunnel" / "devtunnel.exe",
        ]
        for path in candidates:
            if path.is_file():
                return str(path)
        winget_pkgs = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.is_dir():
            for pkg_exe in sorted(winget_pkgs.glob("Microsoft.devtunnel*/devtunnel.exe")):
                if pkg_exe.is_file():
                    return str(pkg_exe)
    return None


def extract_tunnel_url(text: str) -> str:
    """Extract public https://*.devtunnels.ms URL (ignoring -inspect. debug URLs)."""
    for match in _URL_RE.finditer(text or ""):
        url = match.group(0).rstrip("/")
        if "-inspect." in url.lower():
            continue
        return url
    return ""


def extract_device_code(text: str) -> str:
    """Extract Microsoft/GitHub device login code from CLI output."""
    match = _DEVICE_CODE_RE.search(text or "")
    if not match:
        return ""
    candidate = match.group(1).strip().upper()
    if candidate in {"HTTPS", "HTTP", "LOGIN", "DEVICE", "OPEN", "PAGE"}:
        return ""
    return candidate


def _load_desktop_secret_path() -> str:
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return ""
    base_dir = Path(appdata) / "gemini-desktop-devkit"
    for fname in ("config.json", "desktop_config.json"):
        try:
            cfg_file = base_dir / fname
            if cfg_file.is_file():
                data = json.loads(cfg_file.read_text(encoding="utf-8"))
                for key in ("secret_path", "mcp_secret_path"):
                    val = str(data.get(key) or "").strip()
                    if val:
                        return val
                if isinstance(data.get("bridge"), dict):
                    val = str(data["bridge"].get("secret_path") or "").strip()
                    if val:
                        return val
        except Exception:
            pass
    try:
        log_file = base_dir / "bridge.log"
        if log_file.is_file():
            tail = log_file.read_text(encoding="utf-8", errors="ignore")[-4000:]
            matches = re.findall(r'"secret_path"\s*:\s*"([^"]+)"', tail)
            if matches:
                return matches[-1].strip()
    except Exception:
        pass
    return ""


class SilentTunnelManager:
    """Manages Microsoft Dev Tunnels login and silent hosting."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._login_proc: subprocess.Popen[Any] | None = None
        self._logs: deque[str] = deque(maxlen=120)
        self._base_url: str = ""
        self._tunnel_id: str = ""
        self._started_at: float | None = None
        self._last_error: str = ""
        self._device_code: str = ""
        self._login_url: str = ""
        self._login_output: str = ""
        self._auth_cache: dict[str, Any] | None = None
        self._auth_checked_at: float = 0.0
        self._auth_refreshing: bool = False

    def _append_log(self, line: str) -> None:
        cleaned = (line or "").strip()
        if not cleaned:
            return
        try:
            print(cleaned, flush=True)
        except UnicodeEncodeError:
            try:
                sys.stdout.buffer.write((cleaned + "\n").encode("utf-8", errors="replace"))
                sys.stdout.buffer.flush()
            except Exception:
                pass
        except Exception:
            pass
        with self._lock:
            self._logs.append(cleaned)
            url = extract_tunnel_url(cleaned)
            if url:
                self._base_url = url

    def _probe_auth_status_sync(self) -> dict[str, Any]:
        exe = find_devtunnel_exe()
        if not exe:
            return {
                "installed": False,
                "logged_in": False,
                "account": "",
                "message": "未检测到 Microsoft devtunnel CLI，请先点击“一键安装 devtunnel”。",
            }
        try:
            res = subprocess.run(
                [exe, "user", "show"],
                timeout=8,
                **_hidden_popen_kwargs(),
            )
            out = (res.stdout or "").strip()
            out_lower = out.lower()
            logged_in = (
                res.returncode == 0
                and bool(out)
                and "not logged in" not in out_lower
                and ("logged in" in out_lower or "已登录" in out or "@" in out)
            )
            account = ""
            if logged_in:
                for line in out.splitlines():
                    if "Logged in as" in line:
                        account = line.split("Logged in as", 1)[1].strip().rstrip(".")
                        break
                if not account:
                    account = out.splitlines()[0][:80]
                with self._lock:
                    self._device_code = ""
            return {
                "installed": True,
                "logged_in": logged_in,
                "account": account,
                "message": out[:200] if out else ("已登录 Microsoft 授权" if logged_in else "尚未登录 Microsoft 账户"),
            }
        except Exception as exc:
            return {
                "installed": True,
                "logged_in": False,
                "account": "",
                "message": f"检查登录状态失败: {exc}",
            }

    def _refresh_auth_in_background(self) -> None:
        with self._lock:
            if self._auth_refreshing:
                return
            self._auth_refreshing = True

        def _worker() -> None:
            try:
                res = self._probe_auth_status_sync()
                with self._lock:
                    self._auth_cache = res
                    self._auth_checked_at = time.time()
            finally:
                with self._lock:
                    self._auth_refreshing = False

        threading.Thread(target=_worker, daemon=True).start()

    def get_auth_status(self, *, blocking: bool = False) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            cached = dict(self._auth_cache) if self._auth_cache is not None else None
            age = now - self._auth_checked_at

        if blocking:
            res = self._probe_auth_status_sync()
            with self._lock:
                self._auth_cache = res
                self._auth_checked_at = time.time()
            return res

        if cached is not None:
            ttl = 60.0 if cached.get("logged_in") else 5.0
            if age > ttl:
                self._refresh_auth_in_background()
            return cached

        # First call: kick off background probe and return lightweight state immediately (0ms)
        self._refresh_auth_in_background()
        installed = find_devtunnel_exe() is not None
        return {
            "installed": installed,
            "logged_in": False,
            "account": "",
            "message": "正在后台检测 Microsoft 授权状态..." if installed else "未检测到 Microsoft devtunnel CLI，请先点击“一键安装 devtunnel”。",
        }

    def start_browser_login(
        self,
        provider: str = "microsoft",
        mode: str = "browser",
        force: bool = False,
    ) -> dict[str, Any]:
        """Launch devtunnel OAuth login only when not already authenticated (or when force=True).

        Uses plain `devtunnel user login` (without `-e`) for Microsoft so both personal Microsoft
        accounts and work/school accounts authenticate cleanly, matching CLI behavior.
        """
        exe = find_devtunnel_exe()
        if not exe:
            return {"ok": False, "error": "未安装 Microsoft devtunnel，请先点击“一键安装 devtunnel”。"}

        if not force:
            auth = self.get_auth_status(blocking=True)
            if auth["logged_in"]:
                return {
                    "ok": True,
                    "already_logged_in": True,
                    "account": auth["account"],
                    "mode": "cached",
                    "device_code": "",
                    "login_url": "",
                    "message": f"已复用本机持久化授权（{auth['account']}），无需重复登录。",
                }

        if provider == "github":
            cmd = [exe, "user", "login", "-g", "-d"] if mode == "device" else [exe, "user", "login", "-g"]
            default_url = "https://github.com/login/device"
        else:
            cmd = [exe, "user", "login", "-e", "-d"] if mode == "device" else [exe, "user", "login"]
            default_url = "https://login.microsoft.com/device"

        with self._lock:
            if self._login_proc and self._login_proc.poll() is None:
                try:
                    self._login_proc.terminate()
                except Exception:
                    pass
            self._device_code = ""
            self._login_url = default_url if mode == "device" else ""
            self._login_output = ""

        popen_kw = _hidden_popen_kwargs(binary=True) if mode == "device" else _minimized_popen_kwargs(binary=True)
        try:
            proc = subprocess.Popen(cmd, **popen_kw)
        except Exception as exc:
            return {"ok": False, "error": f"启动授权进程失败: {exc}"}

        with self._lock:
            self._login_proc = proc

        def _watch_login() -> None:
            buf = ""
            opened_device_page = False
            if proc.stdout:
                while True:
                    chunk = proc.stdout.read(256)
                    if not chunk:
                        break
                    text_part = chunk.decode("utf-8", errors="replace")
                    buf += text_part
                    self._append_log(f"[login] {text_part}")
                    code = extract_device_code(buf)
                    with self._lock:
                        self._login_output = buf[-400:]
                        if code:
                            self._device_code = code
                            self._login_url = default_url
                    if code and not opened_device_page:
                        opened_device_page = True
                        open_safe_url(default_url)
            rc = proc.wait()
            self._append_log(f"[login] 授权进程结束 (code={rc})")
            self._refresh_auth_in_background()

        threading.Thread(target=_watch_login, daemon=True).start()

        deadline = time.time() + (4.5 if mode == "device" else 2.5)
        while time.time() < deadline:
            with self._lock:
                if self._device_code:
                    break
            time.sleep(0.2)

        with self._lock:
            code_now = self._device_code
            out_now = self._login_output

        if code_now:
            return {
                "ok": True,
                "mode": "device",
                "device_code": code_now,
                "login_url": default_url,
                "login_output": out_now,
                "message": f"已获取权限代码 {code_now} 并打开默认浏览器，请在网页中粘贴代码完成登录（完成后本机将持久化保存）。",
            }

        if mode == "device":
            open_safe_url(default_url)

        return {
            "ok": True,
            "mode": mode,
            "device_code": "",
            "login_url": "",
            "message": "已唤起系统默认浏览器进行一次性授权，请在浏览器中确认登录后等待 2 秒自动识别。",
        }

    def install_devtunnel(self) -> dict[str, Any]:
        """Install Microsoft.devtunnel silently via winget on Windows."""
        winget = shutil.which("winget")
        if not winget:
            return {"ok": False, "error": "未检测到 winget，请手动安装 Microsoft.devtunnel。"}

        def _run_install() -> None:
            self._append_log("[install] 正在后台安装 Microsoft.devtunnel ...")
            try:
                res = subprocess.run(
                    [
                        winget,
                        "install",
                        "--id",
                        "Microsoft.devtunnel",
                        "--source",
                        "winget",
                        "--accept-package-agreements",
                        "--accept-source-agreements",
                        "--silent",
                    ],
                    timeout=180,
                    **_hidden_popen_kwargs(),
                )
                self._append_log(res.stdout or f"[install] winget exit={res.returncode}")
            except Exception as exc:
                self._append_log(f"[install] 安装失败: {exc}")

        threading.Thread(target=_run_install, daemon=True).start()
        return {"ok": True, "message": "已在后台静默安装 Microsoft devtunnel，请稍候 15-30 秒后刷新状态。"}

    def _ensure_tunnel_id(self, exe: str, preferred_id: str, port: int) -> str:
        tid = (preferred_id or "").strip()
        need_port_create = True
        need_access_create = True

        if tid:
            try:
                chk = subprocess.run(
                    [exe, "show", tid],
                    timeout=20,
                    **_hidden_popen_kwargs(),
                )
                show_out = chk.stdout or ""
                if chk.returncode != 0:
                    self._append_log(f"[tunnel] 已有隧道 {tid} 已失效或不存在，正在重新创建 30 天固定隧道...")
                    tid = ""
                else:
                    show_lower = show_out.lower()
                    if str(port) in show_out:
                        need_port_create = False
                    if "anonymous" in show_lower:
                        need_access_create = False
                    if not need_port_create and not need_access_create:
                        self._append_log(
                            f"[tunnel] 复用已有隧道 {tid}（端口 {port} 与匿名权限已就绪，跳过重复配置）"
                        )
            except subprocess.TimeoutExpired:
                self._append_log(f"[tunnel] 检查已有隧道 {tid} 超时，跳过预检并直接尝试启动 host")
                return tid

        if not tid:
            res = subprocess.run(
                [exe, "create", "--allow-anonymous", "--expiration", "30d"],
                timeout=30,
                **_hidden_popen_kwargs(),
            )
            out = res.stdout or ""
            self._append_log(out)
            m = re.search(r"Tunnel ID\s*:\s*([a-zA-Z0-9._-]+)", out, re.IGNORECASE)
            if not m:
                raise RuntimeError(f"创建 30 天固定域名隧道失败: {out[:240]}")
            tid = m.group(1).strip()
            need_port_create = True
            need_access_create = False  # --allow-anonymous already configured on create

        if need_port_create:
            try:
                port_res = subprocess.run(
                    [exe, "port", "create", tid, "-p", str(port), "--protocol", "http"],
                    timeout=25,
                    **_hidden_popen_kwargs(),
                )
                if port_res.stdout:
                    self._append_log(port_res.stdout)
            except subprocess.TimeoutExpired:
                self._append_log(f"[tunnel] 配置端口 {port} 超时（若端口已存在可忽略），继续启动 host")

        if need_access_create:
            try:
                acc_res = subprocess.run(
                    [exe, "access", "create", tid, "--anonymous"],
                    timeout=25,
                    **_hidden_popen_kwargs(),
                )
                if acc_res.stdout and "already" not in acc_res.stdout.lower():
                    self._append_log(acc_res.stdout)
            except subprocess.TimeoutExpired:
                self._append_log("[tunnel] 配置匿名访问超时（host -a 会自动保障匿名访问），继续启动 host")

        return tid

    def start_tunnel(
        self,
        port: int = 8765,
        preferred_tunnel_id: str = "",
        secret_path: str = "",
        bearer_token: str = "",
    ) -> dict[str, Any]:
        exe = find_devtunnel_exe()
        if not exe:
            return {"ok": False, "error": "未检测到 Microsoft devtunnel，请先安装并登录。"}

        auth = self.get_auth_status(blocking=False)
        if not auth["logged_in"]:
            auth = self.get_auth_status(blocking=True)
        if not auth["logged_in"]:
            return {"ok": False, "error": "尚未完成 Microsoft 账户授权，请先点击“浏览器授权登录”。"}

        with self._lock:
            if self._proc and self._proc.poll() is None:
                return {
                    "ok": True,
                    "already_running": True,
                    "status": self.get_status(secret_path=secret_path, bearer_token=bearer_token),
                }

        try:
            tid = self._ensure_tunnel_id(exe, preferred_tunnel_id, port)
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
            return {"ok": False, "error": str(exc)}

        with self._lock:
            self._base_url = ""
            self._last_error = ""

        try:
            proc = subprocess.Popen([exe, "host", tid, "-a"], **_hidden_popen_kwargs())
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
            return {"ok": False, "error": f"静默启动隧道失败: {exc}"}

        with self._lock:
            self._proc = proc
            self._tunnel_id = tid
            self._started_at = time.time()
            self._last_error = ""

        def _pump() -> None:
            if proc.stdout:
                for line in proc.stdout:
                    self._append_log(line)
            code = proc.wait()
            self._append_log(f"[tunnel] 隧道进程已退出 (code={code})")

        threading.Thread(target=_pump, daemon=True).start()

        deadline = time.time() + 25.0
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            with self._lock:
                if self._base_url:
                    break
            time.sleep(0.25)

        if proc.poll() is not None and not self._base_url:
            with self._lock:
                tail = " | ".join(list(self._logs)[-5:])
                self._last_error = f"devtunnel 进程提前退出 (code={proc.returncode}): {tail}"
                err_msg = self._last_error
            return {"ok": False, "error": err_msg, "tunnel_id": tid}

        return {
            "ok": True,
            "tunnel_id": tid,
            "status": self.get_status(secret_path=secret_path, bearer_token=bearer_token),
        }

    def stop_tunnel(self) -> dict[str, Any]:
        with self._lock:
            proc = self._proc
            self._proc = None
            self._started_at = None
            self._base_url = ""
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=4)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/IM", "devtunnel.exe"],
                    timeout=5,
                    **_hidden_popen_kwargs(),
                )
            except Exception:
                pass
        self._append_log("[tunnel] 已停止后台隧道服务")
        return {"ok": True}

    def get_status(self, secret_path: str = "", bearer_token: str = "") -> dict[str, Any]:
        auth = self.get_auth_status()
        with self._lock:
            running = bool(self._proc and self._proc.poll() is None)
            base_url = self._base_url
            tid = self._tunnel_id
            uptime_sec = int(time.time() - self._started_at) if (running and self._started_at) else 0
            logs = list(self._logs)[-25:]
            last_error = self._last_error
            device_code = self._device_code
            login_url = self._login_url
            login_output = self._login_output

        if not secret_path:
            secret_path = _load_desktop_secret_path()

        mcp_url = ""
        if base_url:
            clean_secret = secret_path.strip("/")
            mcp_url = f"{base_url}/{clean_secret}/mcp" if clean_secret else f"{base_url}/mcp"

        return {
            "installed": auth["installed"],
            "logged_in": auth["logged_in"],
            "account": auth["account"],
            "auth_message": auth["message"],
            "device_code": device_code,
            "login_url": login_url,
            "login_output": login_output,
            "running": running,
            "tunnel_id": tid,
            "base_url": base_url,
            "mcp_url": mcp_url,
            "bearer_token": bearer_token,
            "uptime_sec": uptime_sec,
            "last_error": last_error,
            "logs": logs,
        }


def build_mcp_catalog_state(config: dict[str, Any]) -> list[dict[str, Any]]:
    enabled_ids = set(config.get("enabled_mcps") or ["dev-turbo-mcp"])
    custom_list = list(config.get("custom_mcps") or [])
    items: list[dict[str, Any]] = []
    for entry in OFFICIAL_MCP_CATALOG:
        copied = dict(entry)
        copied["enabled"] = True if copied.get("builtin") else (copied["id"] in enabled_ids)
        items.append(copied)
    for custom in custom_list:
        cid = str(custom.get("id") or "").strip()
        if not cid:
            continue
        items.append(
            {
                "id": cid,
                "name": str(custom.get("name") or cid),
                "category": "自定义 MCP",
                "description": str(custom.get("description") or custom.get("command") or ""),
                "transport": str(custom.get("transport") or "stdio"),
                "command": str(custom.get("command") or ""),
                "enabled": cid in enabled_ids,
                "builtin": False,
            }
        )
    return items


def build_gemini_import_snippet(mcp_url: str, bearer_token: str, mcps: list[dict[str, Any]]) -> dict[str, Any]:
    servers: dict[str, Any] = {}
    if mcp_url:
        entry: dict[str, Any] = {"url": mcp_url}
        if bearer_token:
            entry["headers"] = {"Authorization": f"Bearer {bearer_token}"}
        servers["dev-turbo-mcp"] = entry
    for item in mcps:
        if item.get("builtin") or not item.get("enabled"):
            continue
        cmd = str(item.get("command") or "").strip()
        if not cmd:
            continue
        parts = cmd.split()
        servers[item["id"]] = {"command": parts[0], "args": parts[1:]}
    return {"mcpServers": servers}


TUNNEL_MANAGER = SilentTunnelManager()
