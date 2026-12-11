#!/usr/bin/env python3
"""
remote_mcp_bridge.py — Secure Streamable-HTTP bridge & Desktop Control API for `dev_turbo_mcp.py`.

Exposes the local `dev-turbo` MCP tools over localhost Streamable HTTP so a
HTTPS reverse proxy or tunnel (e.g., Cloudflare Quick Tunnel or Microsoft Dev Tunnels)
can connect Gemini Desktop ("连接到 MCP 服务器" -> `https://.../<secret>/mcp`).

Security model:
  1. Binds strictly to `127.0.0.1` (loopback only).
  2. Requires a high-entropy URL secret prefix (`/<secret>/mcp`) generated per run
     or loaded from `%APPDATA%\\gemini-desktop-devkit\\config.json`.
  3. Optional `Authorization: Bearer <token>` check via `--bearer-token` /
     `DEVKIT_HTTP_BEARER_TOKEN`.
  4. Desktop Control API (`/_desktop/api/*`) strictly rejects any request carrying
     tunnel/proxy forwarding headers (`x-forwarded-for`, `x-forwarded-host`, `cf-connecting-ip`)
     or non-loopback client addresses, so only the local desktop GUI can control the bridge.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import inspect
import json
import os
import pathlib
import secrets
import sys
import time
from typing import Any, Callable
import urllib.parse

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

WIN_ENGINE_DIR = pathlib.Path(__file__).resolve().parent
DEVKIT_ROOT = WIN_ENGINE_DIR.parent.parent
for p in (str(DEVKIT_ROOT / "engine"), str(WIN_ENGINE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import desktop_config
import desktop_tunnel as _desktop_tunnel


_PROXY_HEADERS = {
    b"x-forwarded-for",
    b"x-forwarded-host",
    b"x-forwarded-proto",
    b"cf-connecting-ip",
    b"cf-ray",
    b"x-ms-original-url",
}


class SecretPathAsgiWrapper:
    """ASGI middleware enforcing secret URL prefix, optional Bearer token, and localhost-only Desktop Control API."""

    def __init__(
        self,
        inner_app: Any,
        *,
        secret_path: str,
        bearer_token: str = "",
        lifespan_factory: Callable[[], Any] | None = None,
        config_state: dict[str, Any] | None = None,
        config_path: pathlib.Path | None = None,
        listen_host: str = "127.0.0.1",
        listen_port: int = 8765,
    ) -> None:
        self.inner_app = inner_app
        self.secret_path = secret_path.strip("/")
        self.bearer_token = bearer_token.strip()
        self.lifespan_factory = lifespan_factory
        self.config_state = config_state if config_state is not None else desktop_config.default_config()
        self.config_state["secret_path"] = self.secret_path
        self.config_path = config_path
        self.listen_host = listen_host
        self.listen_port = listen_port
        self.started_at = time.monotonic()

    async def _send_json(self, send: Any, status: int, payload: dict[str, Any], *, cors_local: bool = False) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode("ascii")),
        ]
        if cors_local:
            headers.extend([
                (b"access-control-allow-origin", b"*"),
                (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
                (b"access-control-allow-headers", b"Content-Type"),
            ])
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def _read_json_body(self, receive: Any) -> dict[str, Any]:
        chunks: list[bytes] = []
        while True:
            msg = await receive()
            if msg.get("type") != "http.request":
                break
            chunks.append(msg.get("body") or b"")
            if not msg.get("more_body"):
                break
        raw = b"".join(chunks).decode("utf-8", errors="ignore").strip()
        if not raw:
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}

    def _is_direct_loopback(self, scope: dict[str, Any]) -> bool:
        headers = {k.lower(): v for k, v in (scope.get("headers") or [])}
        if any(h in headers for h in _PROXY_HEADERS):
            return False
        client = scope.get("client")
        if client and isinstance(client, (list, tuple)) and client[0]:
            host = str(client[0]).strip().lower()
            if host not in {"127.0.0.1", "::1", "localhost"}:
                return False
        return True

    async def _handle_desktop_api(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if not self._is_direct_loopback(scope):
            await self._send_json(send, 403, {"error": "Desktop control API is strictly localhost-only"})
            return

        method = str(scope.get("method") or "GET").upper()
        if method == "OPTIONS":
            await self._send_json(send, 200, {"ok": True}, cors_local=True)
            return

        import dev_turbo_mcp

        path = str(scope.get("path") or "")
        qs = urllib.parse.parse_qs((scope.get("query_string") or b"").decode("latin-1"))

        if path.startswith("/_desktop/api/tunnel/") or path in ("/_desktop/api/mcps", "/_desktop/api/open-url"):
            await self._handle_tunnel_and_mcp_api(scope, receive, send)
            return
        if path == "/_desktop/api/status" and method == "GET":
            sec = self.config_state.get("security") or {}
            payload = {
                "ok": True,
                "uptime_sec": int(time.monotonic() - self.started_at),
                "repo_dir": os.environ.get("DEVKIT_REPO_DIR", self.config_state.get("repo_dir", "")),
                "host": self.listen_host,
                "port": self.listen_port,
                "secret_path_masked": desktop_config.mask_secret(self.secret_path),
                "local_mcp_url": f"http://{self.listen_host}:{self.listen_port}/{self.secret_path}/mcp",
                "sandbox_lock": bool(sec.get("sandbox_lock_to_repo", True)),
                "readonly_mode": bool(sec.get("readonly_mode", False)),
                "bearer_required": bool(self.bearer_token),
                "theme_dir": self.config_state.get("theme_dir", desktop_config.DEFAULT_THEME_DIR),
                "tunnel_mode": self.config_state.get("tunnel_mode", "quick"),
                "audit_summary": dev_turbo_mcp.get_audit_summary(),
            }
            await self._send_json(send, 200, payload, cors_local=True)
            return

        if path == "/_desktop/api/logs" and method == "GET":
            event_type = (qs.get("type") or [""])[0]
            category = (qs.get("category") or [""])[0]
            limit = int((qs.get("limit") or ["100"])[0] or "100")
            await self._send_json(
                send,
                200,
                {
                    "ok": True,
                    "events": dev_turbo_mcp.get_audit_events(limit=limit, event_type=event_type, category=category),
                    "app_events": dev_turbo_mcp.get_audit_events(limit=limit, category="app"),
                    "gemini_events": dev_turbo_mcp.get_audit_events(limit=limit, category="gemini"),
                    "accessed_folders": dev_turbo_mcp.get_accessed_folders(),
                    "log_settings": dev_turbo_mcp.get_log_settings(),
                    "summary": dev_turbo_mcp.get_audit_summary(),
                },
                cors_local=True,
            )
            return

        if path == "/_desktop/api/logs/clear" and method == "POST":
            dev_turbo_mcp.clear_audit_events()
            await self._send_json(send, 200, {"ok": True}, cors_local=True)
            return

        if path == "/_desktop/api/config" and method == "GET":
            reveal = (qs.get("reveal") or ["0"])[0] in {"1", "true", "yes"}
            await self._send_json(
                send,
                200,
                {"ok": True, "config": desktop_config.sanitize_config(self.config_state, reveal_secrets=reveal)},
                cors_local=True,
            )
            return

        if path == "/_desktop/api/config" and method == "POST":
            try:
                body = await self._read_json_body(receive)
            except Exception as exc:
                await self._send_json(send, 400, {"ok": False, "error": f"Invalid JSON: {exc}"}, cors_local=True)
                return

            if "repo_dir" in body:
                raw_repo = str(body["repo_dir"] or "").strip()
                if raw_repo:
                    resolved = pathlib.Path(raw_repo).expanduser().resolve()
                    if not resolved.is_dir():
                        await self._send_json(
                            send, 400, {"ok": False, "error": f"Directory does not exist: {resolved}"}, cors_local=True
                        )
                        return
                    repo_str = str(resolved)
                    self.config_state["repo_dir"] = repo_str
                    recent = [r for r in self.config_state.get("recent_repos", []) if r.lower() != repo_str.lower()]
                    self.config_state["recent_repos"] = [repo_str, *recent][:8]
                    dev_turbo_mcp.record_audit_event("system", f"授权目录更新为 {repo_str}", tool="desktop", ms=2)

            for key in ("theme_dir", "tunnel_mode", "tunnel_id", "minimize_to_tray", "listen_port"):
                if key in body:
                    self.config_state[key] = body[key]

            if "secret_path" in body:
                custom_secret = str(body.get("secret_path") or "").strip().strip("/")
                if custom_secret:
                    self.secret_path = custom_secret
                    self.config_state["secret_path"] = custom_secret
                    dev_turbo_mcp.record_audit_event("system", "已更新自定义高熵密钥路径并持久化保存", tool="desktop", ms=2)

            if isinstance(body.get("security"), dict):
                sec = self.config_state.setdefault("security", {})
                sec.update(body["security"])
                if sec.get("require_bearer_token"):
                    self.bearer_token = str(sec.get("bearer_token") or "").strip()
                else:
                    self.bearer_token = ""
                dev_turbo_mcp.record_audit_event("system", "更新安全权限开关", tool="desktop", ms=1, category="app")

            pruned_files = 0
            if isinstance(body.get("logging"), dict):
                log_in = body["logging"]
                log_cfg = self.config_state.setdefault("logging", {"log_dir": "", "retention_days": 30})
                if "log_dir" in log_in:
                    raw_log_dir = str(log_in.get("log_dir") or "").strip()
                    if raw_log_dir:
                        resolved_log = pathlib.Path(raw_log_dir).expanduser().resolve()
                        try:
                            resolved_log.mkdir(parents=True, exist_ok=True)
                        except Exception as exc:
                            await self._send_json(
                                send,
                                400,
                                {"ok": False, "error": f"日志目录不可用: {exc}"},
                                cors_local=True,
                            )
                            return
                        log_cfg["log_dir"] = str(resolved_log)
                    else:
                        log_cfg["log_dir"] = ""
                if "retention_days" in log_in:
                    try:
                        days = int(log_in.get("retention_days"))
                    except Exception:
                        days = -1
                    if days not in desktop_config.VALID_RETENTION_DAYS:
                        await self._send_json(
                            send,
                            400,
                            {"ok": False, "error": "不支持的日志保留周期"},
                            cors_local=True,
                        )
                        return
                    log_cfg["retention_days"] = days

            desktop_config.apply_config_to_env(self.config_state)
            if self.config_path is not None:
                desktop_config.save_config(self.config_state, self.config_path)

            if isinstance(body.get("logging"), dict):
                pruned_files = dev_turbo_mcp.prune_old_logs()
                ls = dev_turbo_mcp.get_log_settings()
                ret_label = "不删除" if ls["retention_days"] == 0 else f"{ls['retention_days']}天"
                dev_turbo_mcp.record_audit_event(
                    "system",
                    f"日志设置更新：{ls['log_dir']}（保留：{ret_label}）",
                    tool="desktop",
                    ms=1,
                    category="app",
                )

            await self._send_json(
                send,
                200,
                {
                    "ok": True,
                    "config": desktop_config.sanitize_config(self.config_state, reveal_secrets=False),
                    "log_settings": dev_turbo_mcp.get_log_settings(),
                    "pruned_files": pruned_files,
                },
                cors_local=True,
            )
            return

        if path == "/_desktop/api/rotate-secret" and method == "POST":
            self.secret_path = secrets.token_urlsafe(24)
            self.config_state["secret_path"] = self.secret_path
            desktop_config.apply_config_to_env(self.config_state)
            if self.config_path is not None:
                desktop_config.save_config(self.config_state, self.config_path)
            dev_turbo_mcp.record_audit_event("system", "已轮换高熵密钥路径，旧链接立即失效", tool="desktop", ms=2)
            await self._send_json(
                send,
                200,
                {
                    "ok": True,
                    "secret_path": self.secret_path,
                    "secret_path_masked": desktop_config.mask_secret(self.secret_path),
                    "local_mcp_url": f"http://{self.listen_host}:{self.listen_port}/{self.secret_path}/mcp",
                },
                cors_local=True,
            )
            return

        await self._send_json(send, 404, {"error": "Unknown desktop API route"}, cors_local=True)

    def _persist_config(self) -> None:
        if self.config_path is not None:
            desktop_config.save_config(self.config_state, self.config_path)

    async def _handle_tunnel_and_mcp_api(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        path = str(scope.get("path") or "")
        method = str(scope.get("method") or "GET").upper()
        secret_path = self.secret_path
        bearer_token = self.bearer_token

        try:
            if path == "/_desktop/api/open-url" and method == "POST":
                body = await self._read_json_body(receive)
                res = _desktop_tunnel.open_safe_url(str(body.get("url") or ""))
                await self._send_json(send, 200, res, cors_local=True)
                return

            if path == "/_desktop/api/tunnel/status" and method == "GET":
                st = await asyncio.to_thread(
                    _desktop_tunnel.TUNNEL_MANAGER.get_status,
                    secret_path=secret_path,
                    bearer_token=bearer_token,
                )
                if not st["tunnel_id"] and self.config_state.get("tunnel_id"):
                    st["tunnel_id"] = str(self.config_state.get("tunnel_id"))
                st["secret_path"] = secret_path
                await self._send_json(send, 200, st, cors_local=True)
                return

            if path == "/_desktop/api/tunnel/install" and method == "POST":
                res = await asyncio.to_thread(_desktop_tunnel.TUNNEL_MANAGER.install_devtunnel)
                await self._send_json(send, 200, res, cors_local=True)
                return

            if path == "/_desktop/api/tunnel/login" and method == "POST":
                body = await self._read_json_body(receive)
                provider = str(body.get("provider") or "microsoft")
                mode = str(body.get("mode") or "device")
                force = bool(body.get("force"))
                res = await asyncio.to_thread(
                    _desktop_tunnel.TUNNEL_MANAGER.start_browser_login,
                    provider=provider,
                    mode=mode,
                    force=force,
                )
                await self._send_json(send, 200, res, cors_local=True)
                return

            if path == "/_desktop/api/tunnel/start" and method == "POST":
                body = await self._read_json_body(receive)
                custom_secret = str(body.get("secret_path") or "").strip().strip("/")
                if custom_secret and custom_secret != self.secret_path:
                    self.secret_path = custom_secret
                    self.config_state["secret_path"] = custom_secret
                    desktop_config.apply_config_to_env(self.config_state)
                    self._persist_config()
                    secret_path = self.secret_path
                port = int(body.get("port") or self.listen_port or self.config_state.get("listen_port") or 8765)
                preferred_id = str(body.get("tunnel_id") or self.config_state.get("tunnel_id") or "").strip()
                res = await asyncio.to_thread(
                    _desktop_tunnel.TUNNEL_MANAGER.start_tunnel,
                    port=port,
                    preferred_tunnel_id=preferred_id,
                    secret_path=secret_path,
                    bearer_token=bearer_token,
                )
                if res.get("ok") and res.get("tunnel_id"):
                    self.config_state["tunnel_id"] = str(res["tunnel_id"])
                    self._persist_config()
                    import dev_turbo_mcp

                    dev_turbo_mcp.record_audit_event(
                        "system",
                        f"隧道已启动：{res['tunnel_id']}",
                        tool="tunnel",
                        ms=1,
                        category="app",
                    )
                if isinstance(res.get("status"), dict):
                    res["status"]["secret_path"] = secret_path
                await self._send_json(send, 200 if res.get("ok") else 400, res, cors_local=True)
                return

            if path == "/_desktop/api/tunnel/stop" and method == "POST":
                body = {}
                try:
                    body = await self._read_json_body(receive)
                except Exception:
                    body = {}
                shutdown_port = bool(body.get("shutdown_port", False))
                res = await asyncio.to_thread(_desktop_tunnel.TUNNEL_MANAGER.stop_tunnel)
                import dev_turbo_mcp

                dev_turbo_mcp.record_audit_event(
                    "system",
                    "停止隧道并关闭端口" if shutdown_port else "停止隧道",
                    tool="tunnel",
                    ms=1,
                    category="app",
                )
                if shutdown_port:
                    res = dict(res)
                    res["port_closed"] = True
                    res["message"] = f"已停止隧道并正在关闭 {self.listen_port} 端口"
                    await self._send_json(send, 200, res, cors_local=True)

                    def _deferred_exit() -> None:
                        time.sleep(0.25)
                        os._exit(0)

                    import threading as _threading

                    _threading.Thread(target=_deferred_exit, daemon=True).start()
                    return
                await self._send_json(send, 200, res, cors_local=True)
                return

            if path == "/_desktop/api/mcps" and method == "GET":
                mcps = _desktop_tunnel.build_mcp_catalog_state(self.config_state)
                st = await asyncio.to_thread(
                    _desktop_tunnel.TUNNEL_MANAGER.get_status,
                    secret_path=secret_path,
                    bearer_token=bearer_token,
                )
                if not st["tunnel_id"] and self.config_state.get("tunnel_id"):
                    st["tunnel_id"] = str(self.config_state.get("tunnel_id"))
                st["secret_path"] = secret_path
                snippet = _desktop_tunnel.build_gemini_import_snippet(
                    st.get("mcp_url", ""),
                    bearer_token,
                    mcps,
                )
                await self._send_json(
                    send,
                    200,
                    {"mcps": mcps, "gemini_snippet": snippet, "tunnel": st},
                    cors_local=True,
                )
                return

            if path == "/_desktop/api/mcps" and method == "POST":
                body = await self._read_json_body(receive)
                action = str(body.get("action") or "toggle")
                enabled = set(self.config_state.get("enabled_mcps") or ["dev-turbo-mcp"])
                custom_mcps = list(self.config_state.get("custom_mcps") or [])
                if action == "toggle":
                    mid = str(body.get("id") or "").strip()
                    if mid and mid != "dev-turbo-mcp":
                        if body.get("enabled"):
                            enabled.add(mid)
                        else:
                            enabled.discard(mid)
                elif action == "add":
                    name = str(body.get("name") or "").strip()
                    command = str(body.get("command") or "").strip()
                    desc = str(body.get("description") or "").strip()
                    mid = str(body.get("id") or name.lower().replace(" ", "-")).strip()
                    if mid and command:
                        custom_mcps = [m for m in custom_mcps if m.get("id") != mid]
                        custom_mcps.append(
                            {"id": mid, "name": name or mid, "command": command, "description": desc}
                        )
                        enabled.add(mid)
                self.config_state["enabled_mcps"] = sorted(enabled)
                self.config_state["custom_mcps"] = custom_mcps
                self._persist_config()
                mcps = _desktop_tunnel.build_mcp_catalog_state(self.config_state)
                st = _desktop_tunnel.TUNNEL_MANAGER.get_status(
                    secret_path=secret_path,
                    bearer_token=bearer_token,
                )
                snippet = _desktop_tunnel.build_gemini_import_snippet(
                    st.get("mcp_url", ""),
                    bearer_token,
                    mcps,
                )
                await self._send_json(
                    send,
                    200,
                    {"ok": True, "mcps": mcps, "gemini_snippet": snippet},
                    cors_local=True,
                )
                return

            await self._send_json(send, 404, {"error": "Unknown desktop API route"}, cors_local=True)
        except Exception as exc:
            await self._send_json(send, 500, {"ok": False, "error": str(exc)}, cors_local=True)

    async def _handle_lifespan(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        while True:
            msg = await receive()
            mtype = msg.get("type")
            if mtype == "lifespan.startup":
                try:
                    self._lifespan_cm = self.lifespan_factory() if self.lifespan_factory else None
                    if self._lifespan_cm is not None:
                        await self._lifespan_cm.__aenter__()
                    await send({"type": "lifespan.startup.complete"})
                except Exception as exc:
                    await send({"type": "lifespan.startup.failed", "message": str(exc)})
                    return
            elif mtype == "lifespan.shutdown":
                try:
                    _desktop_tunnel.TUNNEL_MANAGER.stop_tunnel()
                except Exception:
                    pass
                try:
                    if getattr(self, "_lifespan_cm", None) is not None:
                        await self._lifespan_cm.__aexit__(None, None, None)
                    await send({"type": "lifespan.shutdown.complete"})
                except Exception as exc:
                    await send({"type": "lifespan.shutdown.failed", "message": str(exc)})
                return

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        stype = scope.get("type")
        if stype == "lifespan":
            await self._handle_lifespan(scope, receive, send)
            return
        if stype != "http":
            await self.inner_app(scope, receive, send)
            return

        path = str(scope.get("path") or "/")
        if path == "/health":
            await self._send_json(send, 200, {"ok": True, "service": "dev-turbo-remote-mcp"})
            return

        if path.startswith("/_desktop/api/"):
            await self._handle_desktop_api(scope, receive, send)
            return

        expected_prefix = f"/{self.secret_path}/mcp" if self.secret_path else "/mcp"
        if path != expected_prefix and not path.startswith(expected_prefix + "/"):
            await self._send_json(send, 404, {"error": "Not found"})
            return

        if self.bearer_token:
            headers = {k.lower(): v for k, v in (scope.get("headers") or [])}
            auth = headers.get(b"authorization", b"").decode("latin-1").strip()
            if auth != f"Bearer {self.bearer_token}":
                await self._send_json(send, 401, {"error": "Unauthorized"})
                return

        rewritten = dict(scope)
        suffix = path[len(f"/{self.secret_path}") :] if self.secret_path else path
        rewritten["path"] = suffix or "/mcp"
        raw_path = rewritten.get("raw_path")
        if isinstance(raw_path, (bytes, bytearray)) and self.secret_path:
            prefix_bytes = f"/{self.secret_path}".encode("utf-8")
            if bytes(raw_path).startswith(prefix_bytes):
                rewritten["raw_path"] = bytes(raw_path)[len(prefix_bytes) :] or b"/mcp"

        await self.inner_app(rewritten, receive, send)


def build_bridge_app(
    *,
    secret_path: str,
    bearer_token: str = "",
    config_state: dict[str, Any] | None = None,
    config_path: pathlib.Path | None = None,
    listen_host: str = "127.0.0.1",
    listen_port: int = 8765,
) -> tuple[Any, Any]:
    """Import `dev_turbo_mcp.mcp` and wrap its Streamable-HTTP ASGI app."""
    import dev_turbo_mcp

    mcp_srv = dev_turbo_mcp.mcp

    transport_security = None
    try:
        from mcp.server.transport_security import TransportSecuritySettings

        transport_security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    except Exception:
        transport_security = None

    if hasattr(mcp_srv, "settings"):
        settings = mcp_srv.settings
        if hasattr(settings, "stateless_http"):
            settings.stateless_http = True
        if hasattr(settings, "streamable_http_path"):
            settings.streamable_http_path = "/mcp"
        if transport_security is not None and hasattr(settings, "transport_security"):
            settings.transport_security = transport_security

    fn = mcp_srv.streamable_http_app
    sig = inspect.signature(fn)
    kwargs: dict[str, Any] = {}
    if "stateless_http" in sig.parameters:
        kwargs["stateless_http"] = True
    if "transport_security" in sig.parameters and transport_security is not None:
        kwargs["transport_security"] = transport_security
    if "streamable_http_path" in sig.parameters:
        kwargs["streamable_http_path"] = "/mcp"

    inner_app = fn(**kwargs)

    def _lifespan_factory() -> Any:
        @contextlib.asynccontextmanager
        async def _cm():
            sm = getattr(mcp_srv, "session_manager", None)
            if sm is not None and hasattr(sm, "run"):
                async with sm.run():
                    yield
            else:
                yield

        return _cm()

    wrapped = SecretPathAsgiWrapper(
        inner_app,
        secret_path=secret_path,
        bearer_token=bearer_token,
        lifespan_factory=_lifespan_factory,
        config_state=config_state,
        config_path=config_path,
        listen_host=listen_host,
        listen_port=listen_port,
    )
    return wrapped, mcp_srv



def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run dev-turbo MCP over localhost Streamable HTTP for HTTPS tunnel bridging.")
    ap.add_argument("--repo", default="", help="Default target repository path (sets DEVKIT_REPO_DIR)")
    ap.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1 loopback only)")
    ap.add_argument("--port", type=int, default=8765, help="Local listen port (default: 8765)")
    ap.add_argument("--secret-path", default="", help="High-entropy URL path prefix (auto-generated if omitted)")
    ap.add_argument("--bearer-token", default="", help="Optional Bearer token required in Authorization header")
    ap.add_argument("--use-desktop-config", action="store_true", help="Load & persist settings in %APPDATA%\\gemini-desktop-devkit\\config.json")
    ap.add_argument("--sandbox-lock", action="store_true", help="Lock MCP file access strictly to the configured repo directory")
    ap.add_argument("--readonly", action="store_true", help="Enable global read-only protection (blocks file writes)")
    args = ap.parse_args(argv)

    cfg_state: dict[str, Any] | None = None
    cfg_path: pathlib.Path | None = None

    if args.use_desktop_config:
        cfg_state, cfg_path = desktop_config.load_or_create_config(repo_dir=args.repo)
        if args.repo:
            cfg_state["repo_dir"] = str(pathlib.Path(args.repo).expanduser().resolve())
        if args.sandbox_lock:
            cfg_state["security"]["sandbox_lock_to_repo"] = True
        if args.readonly:
            cfg_state["security"]["readonly_mode"] = True
        desktop_config.apply_config_to_env(cfg_state)
        secret_path = (args.secret_path or cfg_state.get("secret_path") or "").strip("/")
        bearer_token = (
            args.bearer_token
            or (cfg_state["security"]["bearer_token"] if cfg_state["security"].get("require_bearer_token") else "")
        ).strip()
        port = args.port or int(cfg_state.get("listen_port", 8765))
    else:
        if args.repo:
            os.environ["DEVKIT_REPO_DIR"] = str(pathlib.Path(args.repo).expanduser().resolve())
        if args.sandbox_lock:
            os.environ["DEVKIT_SANDBOX_LOCK"] = "1"
        if args.readonly:
            os.environ["DEVKIT_READONLY_MODE"] = "1"
        secret_path = (args.secret_path or os.environ.get("DEVKIT_HTTP_SECRET") or "").strip("/")
        if not secret_path:
            secret_path = secrets.token_urlsafe(24)
        bearer_token = (args.bearer_token or os.environ.get("DEVKIT_HTTP_BEARER_TOKEN") or "").strip()
        port = args.port
        cfg_state = desktop_config.default_config(repo_dir=os.environ.get("DEVKIT_REPO_DIR", ""))
        cfg_state["secret_path"] = secret_path
        cfg_state["listen_port"] = port

    import dev_turbo_mcp
    import uvicorn

    dev_turbo_mcp.prune_old_logs()
    dev_turbo_mcp.record_audit_event("system", f"本地引擎启动于 {args.host}:{port}", tool="bridge", ms=12, category="app")

    app, _ = build_bridge_app(
        secret_path=secret_path,
        bearer_token=bearer_token,
        config_state=cfg_state,
        config_path=cfg_path,
        listen_host=args.host,
        listen_port=port,
    )
    local_url = f"http://{args.host}:{port}/{secret_path}/mcp"
    print(
        json.dumps(
            {
                "ok": True,
                "local_mcp_url": local_url,
                "secret_path": secret_path,
                "bearer_required": bool(bearer_token),
                "desktop_api": f"http://{args.host}:{port}/_desktop/api/status",
            }
        ),
        flush=True,
    )
    uvicorn.run(app, host=args.host, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
