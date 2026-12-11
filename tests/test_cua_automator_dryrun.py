from __future__ import annotations

import pathlib
import sys
from typing import Any

DEVKIT_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DEVKIT_DIR / "installer"))

import cua_automator  # noqa: E402


class MockCuaTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.stage = "settings_home"

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool, args))
        if tool == "list_apps":
            return {"apps": [{"bundle_id": cua_automator.GEMINI_BUNDLE_ID, "name": "Gemini", "pid": 4242}]}
        if tool == "list_windows":
            return {
                "windows": [
                    {"window_id": 100, "title": "用量限额", "is_on_screen": True, "bounds": {"width": 700, "height": 600}},
                    {"window_id": 200, "title": "Gemini", "is_on_screen": True, "bounds": {"width": 1440, "height": 900}},
                ]
            }
        if tool == "get_window_state":
            q = str(args.get("query", ""))
            if "扩展程序" in q and self.stage == "settings_home":
                return {"snapshot_id": "s1", "tree_markdown": "- [23] AXUnknown (扩展程序) [actions=[press]]"}
            if "添加" in q and self.stage == "extensions":
                return {"snapshot_id": "s2", "tree_markdown": "- [10] AXButton (添加自定义应用) [actions=[press]]"}
            if "名称" in q and self.stage == "sheet":
                return {
                    "snapshot_id": "s3",
                    "tree_markdown": "\n".join(
                        [
                            "- [2] AXButton (本地 MCP) [actions=[press]]",
                            "- [3] AXTextField (名称)",
                            "- [4] AXTextField (命令)",
                            "- [5] AXTextField (说明)",
                            "- [6] AXButton (继续) [actions=[press]]",
                        ]
                    ),
                }
            if "授予完整文件访问权限" in q and self.stage == "consent":
                return {
                    "snapshot_id": "s4",
                    "tree_markdown": "\n".join(
                        [
                            "- [7] AXCheckBox (授予完整文件访问权限)",
                            "- [8] AXCheckBox (我了解并接受关联此自定义应用所带来的安全和隐私风险。)",
                            "- [9] AXButton (关联) [actions=[press]]",
                        ]
                    ),
                }
            if "上传 skill" in q:
                return {"snapshot_id": "s5", "tree_markdown": "- [12] AXButton (上传 skill) [actions=[press]]"}
            if "已存在" in q:
                return {"snapshot_id": "s6", "tree_markdown": "- [1] AXStaticText = \"上传成功\""}
            return {"snapshot_id": "s9", "tree_markdown": ""}

        if tool == "click":
            tok = str(args.get("element_token", ""))
            if tok == "s1:23":
                self.stage = "extensions"
            elif tok == "s2:10":
                self.stage = "sheet"
            elif tok == "s3:6":
                self.stage = "consent"
            elif tok == "s4:9":
                self.stage = "extensions"
        return {"ok": True}


def _sample_diff_plan() -> list[dict[str, Any]]:
    return [
        {
            "id": "dev-turbo",
            "name": "dev-turbo",
            "action": "ADD",
            "reason": "Not yet registered",
            "allow_full_file_access": True,
            "command": "/usr/bin/env DEVKIT_REPO_DIR=/tmp/r /tmp/run.sh",
            "command_masked": "/usr/bin/env DEVKIT_REPO_DIR=/tmp/r /tmp/run.sh",
            "description": "Universal dev engine",
        },
        {
            "id": "agy-fast",
            "name": "agy-fast",
            "action": "SKIP_EXISTS",
            "reason": "Already registered",
            "allow_full_file_access": True,
            "command": "node agy.mjs",
            "command_masked": "node agy.mjs",
            "description": "Fast search",
        },
    ]


def test_dry_run_makes_zero_transport_calls() -> None:
    tr = MockCuaTransport()
    with cua_automator.GeminiCuaAutomator(tr, dry_run=True) as auto:
        res = auto.install_mcp_servers(_sample_diff_plan())
    assert tr.calls == []
    by_name = {r.target: r for r in res}
    assert by_name["dev-turbo"].status == "dry_run"
    assert by_name["agy-fast"].status == "skipped"


def test_semi_auto_pauses_at_consent_dialog_and_cleans_up_session() -> None:
    tr = MockCuaTransport()
    prompts: list[str] = []

    def _approve(msg: str) -> bool:
        prompts.append(msg)
        return True

    with cua_automator.GeminiCuaAutomator(tr, dry_run=False, auto_approve=False, approval_callback=_approve, poll_interval=0.0) as auto:
        res = auto.install_mcp_servers(_sample_diff_plan())

    by_name = {r.target: r for r in res}
    assert by_name["dev-turbo"].status == "installed"
    assert "user_confirmed" in by_name["dev-turbo"].detail
    assert by_name["agy-fast"].status == "skipped"
    assert len(prompts) == 1
    assert tr.calls[0][0] == "start_session"
    assert tr.calls[-1][0] == "end_session"


def test_auto_approve_clicks_checkboxes_and_connect() -> None:
    tr = MockCuaTransport()
    with cua_automator.GeminiCuaAutomator(tr, dry_run=False, auto_approve=True, poll_interval=0.0) as auto:
        res = auto.install_mcp_servers(_sample_diff_plan())

    by_name = {r.target: r for r in res}
    assert by_name["dev-turbo"].status == "installed"
    assert "auto_approved" in by_name["dev-turbo"].detail
    clicked_tokens = [args["element_token"] for tool, args in tr.calls if tool == "click"]
    assert "s4:7" in clicked_tokens  # full file access checkbox
    assert "s4:8" in clicked_tokens  # consent checkbox
    assert "s4:9" in clicked_tokens  # connect button


def test_skill_ui_upload_drives_nsopenpanel() -> None:
    tr = MockCuaTransport()
    manifest = {"skills": [{"name": "fast-file-ops", "zip_path": "/tmp/fast-file-ops.zip", "skill_md": "/tmp/SKILL.md"}]}
    with cua_automator.GeminiCuaAutomator(tr, dry_run=False, poll_interval=0.0) as auto:
        res = auto.install_skills(manifest, mode="ui")
    assert len(res) == 1
    assert res[0].status == "installed"
    tools_called = [t for t, _ in tr.calls]
    assert "hotkey" in tools_called
    assert "type_text" in tools_called
    assert tools_called[-1] == "end_session"
