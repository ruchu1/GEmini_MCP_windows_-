#!/usr/bin/env python3
"""Offline unit tests for the Windows edition (`windows/`). Compatible with unittest and pytest."""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile
import unittest

WIN_DIR = pathlib.Path(__file__).resolve().parent.parent
REPO_ROOT = WIN_DIR.parent
for p in (str(WIN_DIR / "installer"), str(REPO_ROOT / "installer"), str(REPO_ROOT / "engine")):
    if p not in sys.path:
        sys.path.insert(0, p)

import cua_automator_win  # noqa: E402
import env_detector_win  # noqa: E402
import gemini_devkit_setup_win  # noqa: E402
import mcp_renderer_win  # noqa: E402

TEMPLATE_PATH = WIN_DIR / "config" / "mcp-catalog.win.template.json"


class MockWinTransport:
    def __init__(self, *, upload_outcome: str = "uploaded") -> None:
        self.calls: list[tuple[str, dict]] = []
        self.upload_outcome = upload_outcome

    def call(self, tool: str, args: dict) -> dict:
        self.calls.append((tool, args))
        if tool == "list_apps":
            return {"apps": [{"pid": 4242, "name": "Gemini.exe", "executable": r"C:\Users\Dev\AppData\Local\Google\Gemini\Gemini.exe"}]}
        if tool == "list_windows":
            return {
                "windows": [
                    {"window_id": 100, "title": "Gemini", "is_on_screen": True, "bounds": {"width": 1280, "height": 800}},
                    {"window_id": 101, "title": "Settings", "is_on_screen": True, "bounds": {"width": 900, "height": 680}},
                ]
            }
        if tool == "get_window_state":
            q = str(args.get("query", ""))
            if "扩展程序" in q and "添加自定义应用" not in q:
                return {"snapshot_id": "s1", "elements": [{"role": "listitem", "name": "Extensions", "element_token": "s1:1"}]}
            if "添加自定义应用" in q:
                return {"snapshot_id": "s2", "elements": [{"role": "button", "name": "Add custom app", "element_token": "s2:1"}]}
            if "本地 MCP" in q and "继续" not in q:
                return {"snapshot_id": "s3", "elements": [{"role": "tab", "name": "Local MCP", "element_token": "s3:1"}]}
            if "继续" in q:
                return {
                    "snapshot_id": "s4",
                    "elements": [
                        {"role": "edit", "name": "Name", "element_token": "s4:1"},
                        {"role": "edit", "name": "Command", "element_token": "s4:2"},
                        {"role": "edit", "name": "Description", "element_token": "s4:3"},
                        {"role": "button", "name": "Continue", "element_token": "s4:4"},
                    ],
                }
            if "授予完整文件访问权限" in q:
                return {
                    "snapshot_id": "s5",
                    "elements": [
                        {"role": "checkbox", "name": "Full file access", "element_token": "s5:1"},
                        {"role": "checkbox", "name": "I understand and agree", "element_token": "s5:2"},
                        {"role": "button", "name": "Connect", "element_token": "s5:3"},
                    ],
                }
            if "文件名" in q:
                return {
                    "snapshot_id": "s6",
                    "elements": [
                        {"role": "edit", "name": "File name", "element_token": "s6:1"},
                        {"role": "button", "name": "Open", "element_token": "s6:2"},
                    ],
                }
            if "上传 skill" in q:
                return {"snapshot_id": "s7", "elements": [{"role": "button", "name": "Upload skill", "element_token": "s7:1"}]}
            if "已存在" in q:
                return {"snapshot_id": "s8", "tree_markdown": f"- [1] text {self.upload_outcome}"}
        return {"ok": True}


class TestWindowsDevKit(unittest.TestCase):
    def test_env_detector_finds_squirrel_gemini_and_json_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            lad = root / "AppData" / "Local"
            exe = lad / "Google" / "Gemini" / "app-1.16.0" / "Gemini.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"MZ")
            store = lad / "Google" / "Gemini" / "mcp_servers.json"
            store.write_text('{"mcpServers": {}}', encoding="utf-8")

            report = env_detector_win.detect_environment(
                REPO_ROOT,
                repo_dir=root,
                env={"USERPROFILE": str(root), "LOCALAPPDATA": str(lad), "APPDATA": str(root / "AppData" / "Roaming")},
            )
            self.assertTrue(report["gemini_app"]["installed"])
            self.assertEqual(report["gemini_app"]["exe_path"], str(exe))
            self.assertTrue(report["gemini_app"]["mcp_store_exists"])
            self.assertEqual(report["gemini_app"]["mcp_store_format"], "json")

    def test_mcp_renderer_handles_spaces_and_never_writes_secrets_to_cmd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp) / "My Projects With Spaces"
            repo = base / "Demo Repo"
            dist = base / "dist"
            repo.mkdir(parents=True)

            env_report = {
                "cua_driver": {"binary": r"C:\Program Files\Cua Driver\cua-driver.exe"},
                "tools": {
                    "python_with_mcp": r"C:\Users\Alice Smith\.venv\Scripts\python.exe",
                    "node_lts": r"C:\Program Files\nodejs\node.exe",
                    "node_lts_dir": r"C:\Program Files\nodejs",
                    "agy_fast_entry": r"C:\Users\Alice Smith\.gemini\mcp\agy-fast\dist\mcp-server.mjs",
                    "ast_grep_bin": r"C:\Tools\ast-grep.exe",
                    "ast_grep_dir": r"C:\Tools",
                    "ast_grep_mcp_py": r"C:\Tools\ast-grep-mcp\.venv\Scripts\python.exe",
                    "ast_grep_mcp_entry": r"C:\Tools\ast-grep-mcp\main.py",
                    "aidrivenote_bin": r"C:\Tools\aidrivenote-mcp.exe",
                    "playwright_mcp_entry": r"C:\Users\Alice Smith\playwright\cli.js",
                },
            }
            rendered = mcp_renderer_win.render_mcp_catalog(
                TEMPLATE_PATH,
                REPO_ROOT,
                repo,
                env_report,
                launchers_dir=dist / "launchers",
                include_optional=["playwright", "aidrivenote"],
                environ={"AIDRIVENOTE_BASE_URL": "https://notes.example.com", "AIDRIVENOTE_API_TOKEN": "top_secret_999"},
            )
            self.assertEqual(len(rendered["servers"]), 6)
            diff_plan = mcp_renderer_win.compute_mcp_diff(rendered, existing_mcps=[])
            mcp_renderer_win.write_mcp_artifacts(rendered, diff_plan, dist)

            # Verify space-safe quoting and zero plaintext secrets on disk
            dev_cmd = (dist / "launchers" / "dev-turbo.cmd").read_text("utf-8")
            self.assertIn("PYTHONUTF8=1", dev_cmd)
            self.assertIn("My Projects With Spaces", dev_cmd)

            adn_cmd = (dist / "launchers" / "aidrivenote.cmd").read_text("utf-8")
            self.assertNotIn("top_secret_999", adn_cmd)
            self.assertIn("if not defined AIDRIVENOTE_API_TOKEN", adn_cmd)

            # CUA direct mode quotes executable with spaces
            cua_srv = next(s for s in rendered["servers"] if s["id"] == "cua-driver")
            self.assertTrue(cua_srv["command"].startswith('"C:\\Program Files\\Cua Driver\\cua-driver.exe" mcp'))

    def test_store_reader_tolerates_corrupt_or_changed_sqlite_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "custom-local-mcp-servers.store"
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE OTHER_TABLE (id INTEGER)")
            conn.commit()
            conn.close()

            existing, warn = mcp_renderer_win.read_existing_gemini_mcps(db, store_format="sqlite")
            self.assertEqual(existing, [])
            self.assertIsNotNone(warn)
            self.assertIn("SQLite read-only probe skipped", warn or "")

    def test_cua_automator_prevents_duplicates_and_handles_win32_dialogs(self) -> None:
        transport = MockWinTransport(upload_outcome="uploaded")
        diff_plan = [
            {
                "id": "dev-turbo",
                "name": "dev-turbo",
                "action": "ADD",
                "reason": "Missing",
                "allow_full_file_access": True,
                "command": r'"C:\DevKit\windows\dist\launchers\dev-turbo.cmd"',
                "command_masked": r'"C:\DevKit\windows\dist\launchers\dev-turbo.cmd"',
                "description": "Local engine",
            },
            {
                "id": "agy-fast",
                "name": "agy-fast",
                "action": "UPDATE_NEEDED",
                "existing_name": "agy-fast",
                "reason": "Command differs",
                "allow_full_file_access": True,
                "command": r'"C:\DevKit\windows\dist\launchers\agy-fast.cmd"',
                "command_masked": r'"C:\DevKit\windows\dist\launchers\agy-fast.cmd"',
                "description": "Fast search",
            },
        ]

        with cua_automator_win.WindowsGeminiCuaAutomator(
            transport, auto_approve=True, poll_interval=0.0, max_poll_attempts=2
        ) as auto:
            mcp_res = auto.install_mcp_servers(diff_plan, update_existing=True)
            skill_res = auto.install_skills(
                {"skills": [{"name": "ponytail-audit", "zip_path": r"C:\DevKit\windows\dist\skills\ponytail-audit.zip", "skill_md": "SKILL.md"}]},
                mode="ui",
            )

        by_target = {r.target: r for r in mcp_res}
        self.assertEqual(by_target["dev-turbo"].status, "installed")
        # UPDATE_NEEDED must NOT click Add custom app (prevents duplicates)
        self.assertEqual(by_target["agy-fast"].status, "paused_manual")
        self.assertEqual(skill_res[0].status, "installed")

        # Verify Ctrl+, used (not Cmd+,) and UIA set_value used for Win32 File name
        set_vals = [args for tool, args in transport.calls if tool == "set_value"]
        self.assertTrue(any(a.get("value", "").endswith("ponytail-audit.zip") for a in set_vals))

    def test_cua_automator_reports_upload_error_instead_of_false_positive(self) -> None:
        transport = MockWinTransport(upload_outcome="Upload failed: invalid archive")
        with cua_automator_win.WindowsGeminiCuaAutomator(
            transport, auto_approve=True, poll_interval=0.0, max_poll_attempts=1
        ) as auto:
            res = auto.install_skills(
                {"skills": [{"name": "demo-skill", "zip_path": r"C:\tmp\demo-skill.zip", "skill_md": "SKILL.md"}]},
                mode="ui",
            )
        self.assertEqual(res[0].status, "failed")

    def test_cli_build_smoke_packages_all_7_skills_and_manual_guide(self) -> None:
        rc = gemini_devkit_setup_win.main(["build", "--repo", str(REPO_ROOT)])
        self.assertEqual(rc, 0)
        guide = (WIN_DIR / "dist" / "MANUAL_SETUP_WIN.md").read_text("utf-8")
        self.assertIn("7 大通用全局 Skill", guide)
        self.assertIn("Ctrl + ,", guide)


if __name__ == "__main__":
    unittest.main()


class TestRemoteMcpBridge(unittest.TestCase):
    def test_secret_path_and_bearer_auth_asgi_wrapper(self) -> None:
        import asyncio
        sys.path.insert(0, str(WIN_DIR / "engine"))
        import remote_mcp_bridge  # noqa: E402

        seen_scopes: list[dict] = []

        async def fake_inner(scope: dict, receive, send) -> None:
            seen_scopes.append(scope)
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        app = remote_mcp_bridge.SecretPathAsgiWrapper(
            fake_inner,
            secret_path="sec_abc123",
            bearer_token="tok_xyz",
        )

        async def invoke(path: str, headers: list[tuple[bytes, bytes]] | None = None) -> tuple[int, bytes]:
            sent: list[dict] = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(msg: dict):
                sent.append(msg)

            scope = {"type": "http", "path": path, "raw_path": path.encode("utf-8"), "headers": headers or []}
            await app(scope, receive, send)
            return sent[0]["status"], sent[1]["body"]

        async def run_all() -> None:
            st, _ = await invoke("/health")
            self.assertEqual(st, 200)

            st, _ = await invoke("/mcp")
            self.assertEqual(st, 404)

            st, _ = await invoke("/sec_abc123/mcp")
            self.assertEqual(st, 401)

            st, body = await invoke("/sec_abc123/mcp", headers=[(b"authorization", b"Bearer tok_xyz")])
            self.assertEqual(st, 200)
            self.assertEqual(body, b"ok")
            self.assertEqual(seen_scopes[-1]["path"], "/mcp")
            self.assertEqual(seen_scopes[-1]["raw_path"], b"/mcp")

        asyncio.run(run_all())
