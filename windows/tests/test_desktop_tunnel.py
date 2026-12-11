"""Unit tests for silent Microsoft Dev Tunnels manager and official MCP catalog."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "windows" / "engine"))

import desktop_tunnel  # noqa: E402


class DesktopTunnelTests(unittest.TestCase):
    def test_extract_tunnel_url_ignores_inspect(self) -> None:
        inspect_line = "Inspect via browser: https://vz1xz62c-8765-inspect.asse.devtunnels.ms"
        self.assertEqual(desktop_tunnel.extract_tunnel_url(inspect_line), "")

        public_line = "Connect via browser: https://vz1xz62c-8765.asse.devtunnels.ms/ ready"
        self.assertEqual(
            desktop_tunnel.extract_tunnel_url(public_line),
            "https://vz1xz62c-8765.asse.devtunnels.ms",
        )

    def test_cached_login_skips_reauth_unless_forced(self) -> None:
        mgr = desktop_tunnel.SilentTunnelManager()
        with mock.patch.object(desktop_tunnel, "find_devtunnel_exe", return_value="devtunnel.exe"), \
             mock.patch.object(
                 mgr,
                 "get_auth_status",
                 return_value={"installed": True, "logged_in": True, "account": "user@example.com", "message": "ok"},
             ), \
             mock.patch("subprocess.Popen") as popen_mock:
            res = mgr.start_browser_login(provider="microsoft", mode="browser", force=False)
            self.assertTrue(res["ok"])
            self.assertTrue(res["already_logged_in"])
            popen_mock.assert_not_called()

    def test_get_status_secret_path_fallback(self) -> None:
        mgr = desktop_tunnel.SilentTunnelManager()
        mgr._base_url = "https://vz1xz62c-8765.asse.devtunnels.ms"
        with tempfile.TemporaryDirectory() as tmp:
            cfg_dir = Path(tmp) / "gemini-desktop-devkit"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            (cfg_dir / "config.json").write_text(json.dumps({"secret_path": "SecRet123"}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"APPDATA": tmp}), \
                 mock.patch.object(
                     mgr,
                     "get_auth_status",
                     return_value={"installed": True, "logged_in": True, "account": "user@example.com", "message": "ok"},
                 ):
                st = mgr.get_status(secret_path="", bearer_token="")
                self.assertEqual(
                    st["mcp_url"],
                    "https://vz1xz62c-8765.asse.devtunnels.ms/SecRet123/mcp",
                )

    def test_mcp_catalog_and_gemini_snippet(self) -> None:
        cfg = {
            "enabled_mcps": ["dev-turbo-mcp", "playwright", "my-custom"],
            "custom_mcps": [
                {
                    "id": "my-custom",
                    "name": "Custom Tool",
                    "command": "npx -y @example/mcp-server",
                }
            ],
        }
        items = desktop_tunnel.build_mcp_catalog_state(cfg)
        by_id = {item["id"]: item for item in items}
        self.assertTrue(by_id["dev-turbo-mcp"]["enabled"])
        self.assertTrue(by_id["playwright"]["enabled"])
        self.assertFalse(by_id["github"]["enabled"])
        self.assertTrue(by_id["my-custom"]["enabled"])

        snippet = desktop_tunnel.build_gemini_import_snippet(
            "https://abc123-8765.asse.devtunnels.ms/secret/mcp",
            "tok_123",
            items,
        )
        self.assertIn("dev-turbo-mcp", snippet["mcpServers"])
        self.assertIn("playwright", snippet["mcpServers"])
        self.assertIn("my-custom", snippet["mcpServers"])
        self.assertEqual(
            snippet["mcpServers"]["dev-turbo-mcp"]["headers"]["Authorization"],
            "Bearer tok_123",
        )

    def test_start_tunnel_uses_anonymous_flag_and_clears_stale_url(self) -> None:
        mgr = desktop_tunnel.SilentTunnelManager()
        mgr._base_url = "https://stale-old-8765.jpe1.devtunnels.ms"

        class _FakeProc:
            def __init__(self) -> None:
                self.stdout = iter(["Connect via browser: https://fresh-8765.jpe1.devtunnels.ms\n"])
                self.returncode = None

            def poll(self):
                return None

            def wait(self, timeout=None):
                return 0

        with mock.patch.object(desktop_tunnel, "find_devtunnel_exe", return_value="devtunnel.exe"), \
             mock.patch.object(
                 mgr,
                 "get_auth_status",
                 return_value={"installed": True, "logged_in": True, "account": "u@example.com", "message": "ok"},
             ), \
             mock.patch.object(mgr, "_ensure_tunnel_id", return_value="demo-tid.jpe1"), \
             mock.patch("subprocess.Popen", return_value=_FakeProc()) as popen_mock:
            res = mgr.start_tunnel(port=8765, preferred_tunnel_id="demo-tid.jpe1", secret_path="Sec123")
            self.assertTrue(res["ok"])
            cmd_arg = popen_mock.call_args[0][0]
            self.assertEqual(cmd_arg, ["devtunnel.exe", "host", "demo-tid.jpe1", "-a"])
            self.assertEqual(
                res["status"]["mcp_url"],
                "https://fresh-8765.jpe1.devtunnels.ms/Sec123/mcp",
            )

    def test_ensure_tunnel_id_skips_redundant_calls_on_reused_tunnel(self) -> None:
        mgr = desktop_tunnel.SilentTunnelManager()
        show_res = mock.Mock(
            returncode=0,
            stdout="Tunnel ID : demo-tunnel-0001.asse\nPorts : 8765\nAccess control : +Anonymous [connect]\n",
        )
        with mock.patch("subprocess.run", return_value=show_res) as run_mock:
            tid = mgr._ensure_tunnel_id("devtunnel.exe", "demo-tunnel-0001.asse", 8765)
            self.assertEqual(tid, "demo-tunnel-0001.asse")
            self.assertEqual(run_mock.call_count, 1)
            self.assertEqual(run_mock.call_args[0][0], ["devtunnel.exe", "show", "demo-tunnel-0001.asse"])

    def test_ensure_tunnel_id_tolerates_show_or_access_timeout(self) -> None:
        mgr = desktop_tunnel.SilentTunnelManager()
        with mock.patch(
            "subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["devtunnel.exe", "show"], timeout=20),
        ):
            tid = mgr._ensure_tunnel_id("devtunnel.exe", "demo-tunnel-0001.asse", 8765)
            self.assertEqual(tid, "demo-tunnel-0001.asse")

        show_no_acl = mock.Mock(returncode=0, stdout="Tunnel ID : demo-tunnel-0001.asse\nPorts : 8765\n")
        with mock.patch(
            "subprocess.run",
            side_effect=[
                show_no_acl,
                subprocess.TimeoutExpired(cmd=["devtunnel.exe", "access", "create"], timeout=25),
            ],
        ):
            tid2 = mgr._ensure_tunnel_id("devtunnel.exe", "demo-tunnel-0001.asse", 8765)
            self.assertEqual(tid2, "demo-tunnel-0001.asse")


if __name__ == "__main__":
    unittest.main()
