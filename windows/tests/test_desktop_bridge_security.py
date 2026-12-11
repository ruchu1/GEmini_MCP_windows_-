#!/usr/bin/env python3
"""Offline unit tests for Step 1 desktop security, audit log, config persistence, and localhost-only Control API."""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for p in (str(ROOT / "engine"), str(ROOT / "windows" / "engine")):
    if p not in sys.path:
        sys.path.insert(0, p)

import desktop_config
import dev_turbo_mcp
import remote_mcp_bridge


async def _call_asgi(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    headers: list[tuple[bytes, bytes]] | None = None,
    client: tuple[str, int] = ("127.0.0.1", 51234),
    query_string: bytes = b"",
) -> tuple[int, dict]:
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.request", "body": b"", "more_body": False}

    resp_status = 500
    resp_chunks: list[bytes] = []

    async def send(msg):
        nonlocal resp_status
        if msg["type"] == "http.response.start":
            resp_status = msg["status"]
        elif msg["type"] == "http.response.body":
            resp_chunks.append(msg.get("body") or b"")

    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": query_string,
        "headers": headers or [],
        "client": client,
    }
    await app(scope, receive, send)
    payload = json.loads(b"".join(resp_chunks).decode("utf-8"))
    return resp_status, payload


class DesktopBridgeSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env_backup = dict(os.environ)
        dev_turbo_mcp.clear_audit_events()

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env_backup)

    def test_config_persistence_and_secret_masking(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_file = pathlib.Path(td) / "config.json"
            os.environ["DEVKIT_CONFIG_PATH"] = str(cfg_file)
            cfg, path = desktop_config.load_or_create_config(repo_dir=td)
            self.assertEqual(path, cfg_file.resolve())
            self.assertTrue(cfg_file.is_file())
            self.assertTrue(cfg["security"]["sandbox_lock_to_repo"])
            self.assertFalse(cfg["security"]["readonly_mode"])
            self.assertGreater(len(cfg["secret_path"]), 16)

            sanitized = desktop_config.sanitize_config(cfg, reveal_secrets=False)
            self.assertIn("***", sanitized["secret_path"])

    def test_sandbox_lock_and_readonly_protection(self) -> None:
        with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
            os.environ["DEVKIT_REPO_DIR"] = td1
            os.environ["DEVKIT_SANDBOX_LOCK"] = "1"
            os.environ["DEVKIT_READONLY_MODE"] = "1"

            # Allowed inside repo
            self.assertEqual(dev_turbo_mcp._resolve_repo(td1), pathlib.Path(td1).resolve())

            # Blocked outside repo
            with self.assertRaises(PermissionError):
                dev_turbo_mcp._resolve_repo(td2)

            # Blocked write in readonly mode
            res = dev_turbo_mcp.dev_ast_patch([{"path": "demo.txt", "content": "hi"}], repo_dir=td1, dry_run=False)
            self.assertFalse(res["ok"])
            self.assertTrue(res.get("blocked"))
            self.assertFalse((pathlib.Path(td1) / "demo.txt").exists())

            summary = dev_turbo_mcp.get_audit_summary()
            self.assertGreaterEqual(summary["blocked"], 2)

    def test_desktop_api_rejects_proxied_requests_and_rotates_secret(self) -> None:
        async def dummy_inner(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b'{"ok":true}'})

        with tempfile.TemporaryDirectory() as td:
            cfg_file = pathlib.Path(td) / "config.json"
            cfg = desktop_config.default_config(repo_dir=td)
            wrapper = remote_mcp_bridge.SecretPathAsgiWrapper(
                dummy_inner,
                secret_path="initial_secret_123456",
                config_state=cfg,
                config_path=cfg_file,
            )

            # Proxied request (simulating devtunnel / cloudflare) must be rejected with 403
            st_proxy, _ = asyncio.run(
                _call_asgi(
                    wrapper,
                    "GET",
                    "/_desktop/api/status",
                    headers=[(b"x-forwarded-host", b"demo.devtunnels.ms")],
                )
            )
            self.assertEqual(st_proxy, 403)

            # Direct loopback status succeeds
            st_ok, data = asyncio.run(_call_asgi(wrapper, "GET", "/_desktop/api/status"))
            self.assertEqual(st_ok, 200)
            self.assertTrue(data["ok"])

            # Rotate secret live
            st_rot, rot = asyncio.run(_call_asgi(wrapper, "POST", "/_desktop/api/rotate-secret"))
            self.assertEqual(st_rot, 200)
            self.assertNotEqual(rot["secret_path"], "initial_secret_123456")
            self.assertEqual(wrapper.secret_path, rot["secret_path"])

    def test_tunnel_api_preserves_config_and_uses_live_secret_path(self) -> None:
        from unittest import mock

        async def dummy_inner(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b'{"ok":true}'})

        with tempfile.TemporaryDirectory() as td:
            cfg_file = pathlib.Path(td) / "config.json"
            cfg = desktop_config.default_config(repo_dir=td)
            cfg["secret_path"] = "LiveSecret_ABC123456"
            desktop_config.save_config(cfg, cfg_file)
            wrapper = remote_mcp_bridge.SecretPathAsgiWrapper(
                dummy_inner,
                secret_path="LiveSecret_ABC123456",
                bearer_token="tok_live_999",
                config_state=cfg,
                config_path=cfg_file,
            )

            fake_start = {
                "ok": True,
                "tunnel_id": "demo-tunnel-test.jpe1",
                "status": {
                    "installed": True,
                    "logged_in": True,
                    "running": True,
                    "tunnel_id": "demo-tunnel-test.jpe1",
                    "mcp_url": "https://demo-8765.jpe1.devtunnels.ms/LiveSecret_ABC123456/mcp",
                },
            }
            with mock.patch.object(
                remote_mcp_bridge._desktop_tunnel.TUNNEL_MANAGER,
                "start_tunnel",
                return_value=fake_start,
            ) as start_mock:
                st, payload = asyncio.run(_call_asgi(wrapper, "POST", "/_desktop/api/tunnel/start", body={"port": 8765}))
                self.assertEqual(st, 200)
                self.assertTrue(payload["ok"])
                start_mock.assert_called_once()
                _, kwargs = start_mock.call_args
                self.assertEqual(kwargs["secret_path"], "LiveSecret_ABC123456")
                self.assertEqual(kwargs["bearer_token"], "tok_live_999")

            # Verify config.json was NOT wiped and retains secret_path & repo_dir alongside tunnel_id
            saved = json.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["tunnel_id"], "demo-tunnel-test.jpe1")
            self.assertEqual(saved["secret_path"], "LiveSecret_ABC123456")
            self.assertEqual(saved["repo_dir"], str(pathlib.Path(td).resolve()))
            self.assertIn("security", saved)

            # Update custom Tunnel ID & Secret Path live via /_desktop/api/config
            st_cfg, cfg_resp = asyncio.run(
                _call_asgi(
                    wrapper,
                    "POST",
                    "/_desktop/api/config",
                    body={"tunnel_id": "demo-reused-tunnel.jpe1", "secret_path": "_CustomReusedSecret_"},
                )
            )
            self.assertEqual(st_cfg, 200)
            self.assertTrue(cfg_resp["ok"])
            self.assertEqual(wrapper.secret_path, "_CustomReusedSecret_")
            saved2 = json.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertEqual(saved2["tunnel_id"], "demo-reused-tunnel.jpe1")
            self.assertEqual(saved2["secret_path"], "_CustomReusedSecret_")

    def test_split_concise_logs_and_safe_retention_prune(self) -> None:
        import datetime

        with tempfile.TemporaryDirectory() as td:
            log_dir = pathlib.Path(td) / "custom_logs"
            old_env_dir = os.environ.get("DEVKIT_LOG_DIR")
            old_env_ret = os.environ.get("DEVKIT_LOG_RETENTION_DAYS")
            try:
                os.environ["DEVKIT_LOG_DIR"] = str(log_dir)
                os.environ["DEVKIT_LOG_RETENTION_DAYS"] = "7"

                dev_turbo_mcp.clear_audit_events()
                dev_turbo_mcp.record_audit_event("system", "隧道已启动", tool="tunnel", ms=1, category="app")
                dev_turbo_mcp.record_audit_event(
                    "read",
                    "读取切片：app.js:1-20",
                    tool="dev_pack_slices",
                    ms=12,
                    category="gemini",
                    repo=td,
                )

                today = datetime.date.today().isoformat()
                app_file = log_dir / f"app-{today}.log"
                gemini_file = log_dir / f"gemini-access-{today}.log"
                self.assertTrue(app_file.is_file())
                self.assertTrue(gemini_file.is_file())
                self.assertIn("[APP] 隧道已启动", app_file.read_text(encoding="utf-8"))
                self.assertIn(f"[READ] [{td}] dev_pack_slices | 读取切片：app.js:1-20 (12ms)", gemini_file.read_text(encoding="utf-8"))
                self.assertIn(td, dev_turbo_mcp.get_accessed_folders())

                # Create expired app logs + an unrelated user file to verify safe pruning
                old_day = (datetime.date.today() - datetime.timedelta(days=10)).isoformat()
                expired_app = log_dir / f"app-{old_day}.log"
                expired_gemini = log_dir / f"gemini-access-{old_day}.log"
                unrelated = log_dir / "keep-me-notes.txt"
                expired_app.write_text("old app\n", encoding="utf-8")
                expired_gemini.write_text("old gemini\n", encoding="utf-8")
                unrelated.write_text("user file\n", encoding="utf-8")

                # retention_days=0 must delete nothing
                self.assertEqual(dev_turbo_mcp.prune_old_logs(log_dir, retention_days=0), 0)
                self.assertTrue(expired_app.is_file())

                # retention_days=7 deletes only expired app/gemini logs, never unrelated files
                removed = dev_turbo_mcp.prune_old_logs(log_dir, retention_days=7)
                self.assertEqual(removed, 2)
                self.assertFalse(expired_app.is_file())
                self.assertFalse(expired_gemini.is_file())
                self.assertTrue(app_file.is_file())
                self.assertTrue(gemini_file.is_file())
                self.assertTrue(unrelated.is_file())
            finally:
                if old_env_dir is None:
                    os.environ.pop("DEVKIT_LOG_DIR", None)
                else:
                    os.environ["DEVKIT_LOG_DIR"] = old_env_dir
                if old_env_ret is None:
                    os.environ.pop("DEVKIT_LOG_RETENTION_DAYS", None)
                else:
                    os.environ["DEVKIT_LOG_RETENTION_DAYS"] = old_env_ret


if __name__ == "__main__":
    unittest.main()
