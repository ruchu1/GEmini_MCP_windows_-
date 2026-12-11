#!/usr/bin/env python3
"""
cua_automator_win.py — Windows UIA / `cua-driver` State Machine for Gemini Desktop.

Key Windows-specific adaptations over macOS `cua_automator.py`:
  1. Uses `Ctrl+,` (`["control", ","]`) instead of `Cmd+,` to open Settings.
  2. Uses Win32 Common Item Dialog (`文件名 / File name` edit control via UIA `set_value`
     or `Alt+N` + clipboard `Ctrl+V`) instead of macOS `NSOpenPanel` (`Cmd+Shift+G` + `type_text`),
     preventing Chinese IME interception of file paths.
  3. Never silently creates duplicate entries on `UPDATE_NEEDED`; requires locating existing
     server or pauses safely with `paused_manual` instructions.
  4. Replaces fixed sleeps and false-positive success checks with bounded polling loops and
     explicit error/success inspection.
  5. Foreground-friendly activation to work around unsigned `cua-driver-uia.exe` limitations
     on Chromium/Electron targets (trycua/cua#2066).
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol


class CuaTransport(Protocol):
    """Protocol for invoking cua-driver tools (real CLI or mock in unit tests)."""

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]: ...


class SubprocessCuaTransport:
    """Real transport invoking `cua-driver call <tool> <json>` on Windows."""

    def __init__(self, cua_bin: str = "cua-driver", timeout: int = 20) -> None:
        self.cua_bin = cua_bin
        self.timeout = timeout

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(args, ensure_ascii=False)
        proc = subprocess.run(
            [self.cua_bin, "call", tool, payload],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=self.timeout,
        )
        raw = proc.stdout.strip()
        if proc.returncode != 0:
            err = (proc.stderr or raw or f"exit={proc.returncode}").strip()
            raise RuntimeError(f"cua-driver {tool} failed: {err}")
        if not raw:
            return {"ok": True}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"ok": True, "raw": raw}


@dataclass
class AutomationResult:
    target: str
    status: str  # "installed" | "skipped" | "dry_run" | "paused_manual" | "failed"
    detail: str
    steps: list[str] = field(default_factory=list)


def _find_token_in_tree(
    state: dict[str, Any],
    *,
    role_hints: tuple[str, ...] = (),
    text_patterns: tuple[str, ...] = (),
) -> str | None:
    snapshot_id = str(state.get("snapshot_id", "")).strip()
    elements = state.get("elements")
    if isinstance(elements, list) and elements:
        for el in elements:
            role = str(el.get("role", "")).lower()
            blob = " ".join(
                str(el.get(k, "") or "") for k in ("label", "title", "name", "value", "help", "id", "description")
            )
            if role_hints and not any(rh.lower() in role for rh in role_hints):
                continue
            if text_patterns and not any(re.search(pat, blob, re.IGNORECASE) for pat in text_patterns):
                continue
            tok = el.get("element_token")
            if tok:
                return str(tok)

    md = str(state.get("tree_markdown", ""))
    if md and snapshot_id:
        for line in md.splitlines():
            m = re.match(r"^\s*-\s*\[(\d+)\]\s+(\S+)(.*)$", line)
            if not m:
                continue
            row_idx, role_str, rest = m.group(1), m.group(2).lower(), m.group(3)
            if role_hints and not any(rh.lower() in role_str for rh in role_hints):
                continue
            if text_patterns and not any(re.search(pat, rest, re.IGNORECASE) for pat in text_patterns):
                continue
            return f"{snapshot_id}:{row_idx}"
    return None


def _default_cli_approval(prompt: str) -> bool:
    print(f"\n[SAFETY GATE] {prompt}")
    try:
        ans = input("Complete confirmation in Gemini Desktop, then press Enter to continue (or type 'skip'): ").strip().lower()
    except EOFError:
        return False
    return ans not in {"skip", "n", "no", "abort"}


def _set_windows_clipboard(text: str) -> bool:
    """Copy UTF-8/Unicode text to Windows clipboard via PowerShell Set-Clipboard."""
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


class WindowsGeminiCuaAutomator:
    """Windows UIA / CUA Driver state machine for configuring MCP servers & Skills in Gemini Desktop."""

    def __init__(
        self,
        transport: CuaTransport,
        *,
        gemini_exe: str | None = None,
        session: str = "devkit-win-setup",
        dry_run: bool = False,
        auto_approve: bool = False,
        approval_callback: Callable[[str], bool] | None = None,
        clipboard_fn: Callable[[str], bool] | None = None,
        poll_interval: float = 0.4,
        max_poll_attempts: int = 5,
    ) -> None:
        self.transport = transport
        self.gemini_exe = gemini_exe
        self.session = session
        self.dry_run = dry_run
        self.auto_approve = auto_approve
        self.approval_callback = approval_callback or _default_cli_approval
        self.clipboard_fn = clipboard_fn or _set_windows_clipboard
        self.poll_interval = poll_interval
        self.max_poll_attempts = max(1, max_poll_attempts)
        self._session_started = False

    def __enter__(self) -> WindowsGeminiCuaAutomator:
        if not self.dry_run:
            self.transport.call("start_session", {"session": self.session})
            self._session_started = True
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._session_started:
            try:
                self.transport.call("end_session", {"session": self.session})
            finally:
                self._session_started = False

    def _ensure_gemini_pid(self) -> int:
        apps_res = self.transport.call("list_apps", {"session": self.session})
        for app in apps_res.get("apps", []):
            name = str(app.get("name", "")).lower()
            exe = str(app.get("executable", "") or app.get("path", "")).lower()
            if name in {"gemini", "gemini.exe", "google gemini"} or exe.endswith("gemini.exe"):
                return int(app["pid"])
        if self.gemini_exe:
            launched = self.transport.call("launch_app", {"path": self.gemini_exe, "session": self.session})
            if "pid" in launched:
                return int(launched["pid"])
        raise RuntimeError(
            "Could not locate or launch Gemini Desktop on Windows. Open Gemini Desktop first or set GEMINI_WIN_EXE."
        )

    def _find_window(self, pid: int, title_regex: str | None = None, min_width: float = 300.0) -> dict[str, Any] | None:
        res = self.transport.call("list_windows", {"pid": pid, "session": self.session})
        windows = [w for w in res.get("windows", []) if (w.get("bounds", {}).get("width", 0) or 0) >= min_width]
        if title_regex:
            for w in windows:
                if re.search(title_regex, str(w.get("title", "")), re.IGNORECASE):
                    return w
            return None
        on_screen = [w for w in windows if w.get("is_on_screen", True)]
        candidates = on_screen or windows
        if not candidates:
            return None
        candidates.sort(
            key=lambda w: float(w.get("bounds", {}).get("width", 0)) * float(w.get("bounds", {}).get("height", 0)),
            reverse=True,
        )
        return candidates[0]

    def _observe(self, pid: int, window_id: int, query: str | None = None, max_elements: int = 160) -> dict[str, Any]:
        args: dict[str, Any] = {
            "pid": pid,
            "window_id": window_id,
            "include_screenshot": False,
            "max_elements": max_elements,
            "session": self.session,
        }
        if query:
            args["query"] = query
        return self.transport.call("get_window_state", args)

    def _click_token(self, pid: int, window_id: int, token: str) -> None:
        self.transport.call(
            "click",
            {
                "target": {"kind": "window", "pid": pid, "window_id": window_id},
                "element_token": token,
                "session": self.session,
            },
        )

    def _poll_for_token(
        self,
        pid: int,
        window_id: int,
        *,
        query: str,
        role_hints: tuple[str, ...] = (),
        text_patterns: tuple[str, ...] = (),
    ) -> tuple[dict[str, Any], str | None]:
        last_state: dict[str, Any] = {}
        for attempt in range(self.max_poll_attempts):
            last_state = self._observe(pid, window_id, query=query)
            tok = _find_token_in_tree(last_state, role_hints=role_hints, text_patterns=text_patterns)
            if tok:
                return last_state, tok
            if attempt + 1 < self.max_poll_attempts and self.poll_interval > 0:
                time.sleep(self.poll_interval)
        return last_state, None

    def _open_settings_window(self, pid: int) -> dict[str, Any]:
        settings_re = r"设置|Settings|扩展程序|Extensions|常规|General"
        win = self._find_window(pid, title_regex=settings_re, min_width=450.0)
        if win:
            return win
        main_win = self._find_window(pid, min_width=500.0)
        if not main_win:
            raise RuntimeError("No active Gemini Desktop window found to open Settings")
        # Windows uses Ctrl+, to open Settings (or stays inside main window as an in-app view)
        self.transport.call(
            "hotkey",
            {
                "target": {"kind": "window", "pid": pid, "window_id": main_win["window_id"]},
                "keys": ["control", ","],
                "session": self.session,
            },
        )
        for _ in range(self.max_poll_attempts):
            if self.poll_interval > 0:
                time.sleep(self.poll_interval)
            win = self._find_window(pid, title_regex=settings_re, min_width=450.0)
            if win:
                return win
        # Some Windows Electron builds render Settings inside the main window instead of a separate HWND
        return main_win

    def _handle_consent_gate(self, pid: int, window_id: int, server_name: str, allow_full_file: bool) -> str:
        state, consent_btn = self._poll_for_token(
            pid,
            window_id,
            query="授予完整文件访问权限|完整文件|Full file|我了解并接受|关联|连接|Connect|Consent|Allow|确认|Confirm",
            role_hints=("button",),
            text_patterns=(r"关联|连接|Connect|允许|Allow|确认|Confirm|添加|Add|完成|Done",),
        )
        if not consent_btn:
            return "no_dialog"

        if not self.auto_approve:
            approved = self.approval_callback(
                f"Gemini Desktop opened a permission/consent dialog for MCP `{server_name}` "
                f"(full_file_access={allow_full_file}). Please review and confirm in Gemini Desktop."
            )
            return "user_confirmed" if approved else "user_skipped"

        if allow_full_file:
            ff_chk = _find_token_in_tree(
                state,
                role_hints=("checkbox",),
                text_patterns=(r"授予完整文件访问权限|完整文件|Full file",),
            )
            if ff_chk:
                self._click_token(pid, window_id, ff_chk)
        agree_chk = _find_token_in_tree(
            state,
            role_hints=("checkbox",),
            text_patterns=(r"我了解并接受|同意|了解|风险|Understand|Agree|Consent|accept",),
        )
        if agree_chk:
            self._click_token(pid, window_id, agree_chk)
        self._click_token(pid, window_id, consent_btn)
        return "auto_approved"

    def install_mcp_servers(
        self,
        diff_plan: list[dict[str, Any]],
        *,
        update_existing: bool = False,
    ) -> list[AutomationResult]:
        results: list[AutomationResult] = []
        to_add: list[dict[str, Any]] = []

        for item in diff_plan:
            if item["action"] == "ADD":
                to_add.append(item)
            elif item["action"] == "UPDATE_NEEDED":
                if update_existing:
                    # Do NOT click "Add custom app" for UPDATE_NEEDED (would create duplicates)
                    results.append(
                        AutomationResult(
                            target=item["name"],
                            status="paused_manual",
                            detail=(
                                f"Existing entry `{item.get('existing_name') or item['name']}` differs from rendered launcher "
                                f"(`{item['command_masked']}`). Remove or edit the existing entry in Gemini Settings -> Extensions "
                                "to avoid duplicates, or run `manual-guide --interactive --include-existing`."
                            ),
                        )
                    )
                else:
                    results.append(AutomationResult(target=item["name"], status="skipped", detail=item["reason"]))
            else:
                results.append(AutomationResult(target=item["name"], status="skipped", detail=item["reason"]))

        if not to_add:
            return results

        if self.dry_run:
            for item in to_add:
                results.append(
                    AutomationResult(
                        target=item["name"],
                        status="dry_run",
                        detail=f"Would register via Windows Gemini Settings -> Extensions -> Local MCP ({item['command_masked']})",
                        steps=[
                            "Open Gemini Desktop Settings (Ctrl+,)",
                            "Click sidebar item: 扩展程序 / Extensions",
                            "Click Add custom local MCP server",
                            f"Fill Name=`{item['name']}`, Command=`{item['command_masked']}`, Description via UIA set_value",
                            "Pause at consent/permission dialog" if not self.auto_approve else "Auto-approve consent dialog",
                        ],
                    )
                )
            return results

        pid = self._ensure_gemini_pid()
        settings_win = self._open_settings_window(pid)
        wid = int(settings_win["window_id"])

        _, ext_tok = self._poll_for_token(
            pid,
            wid,
            query="扩展程序|Extensions|Connected Apps",
            text_patterns=(r"扩展程序|Extensions|Connected Apps",),
        )
        if not ext_tok:
            raise RuntimeError("Could not locate '扩展程序 / Extensions' tab in Windows Gemini Settings")
        self._click_token(pid, wid, ext_tok)

        for item in to_add:
            steps_log: list[str] = ["Opened Settings -> Extensions"]
            try:
                _, add_tok = self._poll_for_token(
                    pid,
                    wid,
                    query="添加自定义应用|Add custom app|添加|Add|自定义|Custom|MCP|本地 MCP|Local MCP",
                    role_hints=("button",),
                    text_patterns=(r"添加自定义应用|Add custom app|Add.*MCP|添加应用|新建",),
                )
                if not add_tok:
                    raise RuntimeError("Could not locate '添加自定义应用 / Add custom app' button")
                self._click_token(pid, wid, add_tok)
                steps_log.append("Clicked Add custom app button")

                sheet_state, local_tab = self._poll_for_token(
                    pid,
                    wid,
                    query="本地 MCP|Local MCP|本地|Local|名称|Name|命令|Command|说明|描述|Description",
                    text_patterns=(r"本地\s*MCP|Local\s*MCP|^本地$|^Local$",),
                )
                if local_tab:
                    self._click_token(pid, wid, local_tab)
                    steps_log.append("Selected Local MCP tab")
                    sheet_state, _ = self._poll_for_token(
                        pid,
                        wid,
                        query="名称|Name|命令|Command|说明|描述|Description|继续|Next|Continue|关联|Connect",
                        role_hints=("edit", "textfield", "textarea"),
                        text_patterns=(r"名称|Name|命令|Command",),
                    )

                name_tok = _find_token_in_tree(
                    sheet_state,
                    role_hints=("edit", "textfield", "textarea"),
                    text_patterns=(r"名称|Name|为自定义应用命名|Give your custom app a name",),
                )
                cmd_tok = _find_token_in_tree(
                    sheet_state,
                    role_hints=("edit", "textfield", "textarea"),
                    text_patterns=(r"命令|Command|输入命令以启动服务器|Enter command to start server",),
                )
                desc_tok = _find_token_in_tree(
                    sheet_state,
                    role_hints=("edit", "textfield", "textarea"),
                    text_patterns=(r"说明|描述|Description|描述自定义应用的功能|Describe what your custom app does",),
                )
                if not (name_tok and cmd_tok):
                    raise RuntimeError("Could not locate Name/Command input fields in Local MCP form")

                self.transport.call("set_value", {"pid": pid, "element_token": name_tok, "value": item["name"], "session": self.session})
                self.transport.call("set_value", {"pid": pid, "element_token": cmd_tok, "value": item["command"], "session": self.session})
                if desc_tok and item.get("description"):
                    self.transport.call("set_value", {"pid": pid, "element_token": desc_tok, "value": item["description"], "session": self.session})
                steps_log.append("Filled Name, Command, and Description fields")

                submit_tok = _find_token_in_tree(
                    sheet_state,
                    role_hints=("button",),
                    text_patterns=(r"继续|Next|Continue|下一步|关联|连接|Connect|添加|Add|保存|Save",),
                )
                if not submit_tok:
                    raise RuntimeError("Could not locate submit button in Local MCP form")
                self._click_token(pid, wid, submit_tok)
                steps_log.append("Submitted registration form")

                gate_outcome = self._handle_consent_gate(pid, wid, item["name"], bool(item.get("allow_full_file_access")))
                steps_log.append(f"Consent gate: {gate_outcome}")

                if gate_outcome == "user_skipped":
                    results.append(AutomationResult(target=item["name"], status="paused_manual", detail="Skipped at safety confirmation gate", steps=steps_log))
                else:
                    results.append(AutomationResult(target=item["name"], status="installed", detail=f"Registered via Windows Gemini UI ({gate_outcome})", steps=steps_log))
            except Exception as exc:
                results.append(AutomationResult(target=item["name"], status="failed", detail=str(exc), steps=steps_log))

        return results

    def install_skills(
        self,
        skill_manifest: dict[str, Any],
        *,
        mode: str = "ui",
        bootstrap_prompt_path: pathlib.Path | None = None,
    ) -> list[AutomationResult]:
        skills = skill_manifest.get("skills", [])
        results: list[AutomationResult] = []
        if not skills:
            return results

        if self.dry_run:
            for sk in skills:
                results.append(
                    AutomationResult(
                        target=sk["name"],
                        status="dry_run",
                        detail=f"Would import `{sk['name']}` on Windows via mode={mode} ({sk['zip_path']})",
                        steps=(
                            [
                                "Locate Gemini Desktop Skills upload button",
                                "In Win32 Open dialog, set File name box via UIA set_value (or Alt+N + Ctrl+V clipboard, IME-safe) -> Enter",
                                "Poll UIA tree for explicit upload confirmation or already-exists status",
                            ]
                            if mode == "ui"
                            else [
                                "Open Gemini Desktop Task conversation",
                                f"Inject batch skills:save_skill prompt from {bootstrap_prompt_path}",
                            ]
                        ),
                    )
                )
            return results

        pid = self._ensure_gemini_pid()
        main_win = self._find_window(pid, min_width=600.0)
        if not main_win:
            raise RuntimeError("Could not locate Gemini Desktop main window")
        wid = int(main_win["window_id"])

        if mode == "chat-bootstrap":
            prompt_text = (
                bootstrap_prompt_path.read_text("utf-8")
                if bootstrap_prompt_path and bootstrap_prompt_path.is_file()
                else "\n".join(f"- Register skill `{s['name']}` from `{s['skill_md']}` via skills:save_skill" for s in skills)
            )
            _, input_tok = self._poll_for_token(
                pid,
                wid,
                query="输入|Ask|Prompt|消息|对话|Task",
                role_hints=("edit", "textarea", "textfield"),
            )
            if not input_tok:
                raise RuntimeError("Could not locate prompt input box in Gemini Desktop main window")
            self.transport.call("set_value", {"pid": pid, "element_token": input_tok, "value": prompt_text, "session": self.session})
            if self.auto_approve:
                self.transport.call("press_key", {"pid": pid, "key": "return", "session": self.session})
                st = "installed"
                detail = "Injected and submitted chat-bootstrap skill registration prompt"
            else:
                approved = self.approval_callback("Review the pasted skill registration prompt in Gemini Desktop and press Enter to execute.")
                st = "installed" if approved else "paused_manual"
                detail = "Pasted chat-bootstrap prompt into Gemini Desktop"
            for sk in skills:
                results.append(AutomationResult(target=sk["name"], status=st, detail=detail))
            return results

        # Primary mode: Windows native UploadSkill UI + Win32 Common Item Dialog
        initial_state = self._observe(pid, wid, query="上传 skill|Upload skill|上传技能|自定义|Customize")
        if not _find_token_in_tree(
            initial_state,
            role_hints=("button",),
            text_patterns=(r"上传\s*skill|Upload\s*skill|上传技能|导入技能|Add.*Skill",),
        ):
            cust_tok = _find_token_in_tree(initial_state, text_patterns=(r"^自定义$|^Customize$|自定义",))
            if cust_tok:
                self._click_token(pid, wid, cust_tok)

        for sk in skills:
            steps_log: list[str] = []
            try:
                _, upload_tok = self._poll_for_token(
                    pid,
                    wid,
                    query="上传 skill|Upload skill|从文件或文件夹上传|From files or folder|技能|Skills|添加|Add",
                    role_hints=("button", "unknown"),
                    text_patterns=(r"上传\s*skill|Upload\s*skill|从文件或文件夹上传|From files or folder|上传技能|Upload.*Skill|导入技能|Add.*Skill",),
                )
                if not upload_tok:
                    raise RuntimeError(
                        "Upload skill button not visible in Gemini Desktop. Open Customize -> Skills or use `--skill-mode chat-bootstrap`."
                    )
                self._click_token(pid, wid, upload_tok)
                steps_log.append("Clicked UploadSkill button")

                # Locate Win32 Open dialog File name field via UIA first (IME-safe)
                dlg_state, fname_tok = self._poll_for_token(
                    pid,
                    wid,
                    query="文件名|File name|打开|Open",
                    role_hints=("edit", "combobox", "textfield"),
                    text_patterns=(r"文件名|File\s*name",),
                )
                if fname_tok:
                    self.transport.call("set_value", {"pid": pid, "element_token": fname_tok, "value": sk["zip_path"], "session": self.session})
                    open_btn = _find_token_in_tree(dlg_state, role_hints=("button",), text_patterns=(r"^打开$|^Open$|打开\(O\)",))
                    if open_btn:
                        self._click_token(pid, wid, open_btn)
                    else:
                        self.transport.call("press_key", {"pid": pid, "key": "return", "session": self.session})
                    steps_log.append(f"Selected `{sk['zip_path']}` via Win32 UIA File name edit")
                else:
                    # Fallback: Alt+N focuses File name box in Win32 Open dialog; Ctrl+V avoids IME mangling
                    self.clipboard_fn(sk["zip_path"])
                    self.transport.call("hotkey", {"target": {"kind": "window", "pid": pid, "window_id": wid}, "keys": ["alt", "n"], "session": self.session})
                    self.transport.call("hotkey", {"target": {"kind": "window", "pid": pid, "window_id": wid}, "keys": ["control", "v"], "session": self.session})
                    self.transport.call("press_key", {"pid": pid, "key": "return", "session": self.session})
                    steps_log.append(f"Selected `{sk['zip_path']}` via Alt+N + Ctrl+V clipboard fallback")

                # Explicit verification (no false-positive success)
                after_state = self._observe(pid, wid, query=f"已存在|already exists|成功|uploaded|失败|error|invalid|{sk['name']}")
                after_blob = str(after_state.get("tree_markdown", "")) + " " + json.dumps(after_state.get("elements", []), ensure_ascii=False)
                if re.search(r"已存在|already exists", after_blob, re.IGNORECASE):
                    results.append(AutomationResult(target=sk["name"], status="skipped", detail="Skill already exists in Gemini Desktop", steps=steps_log))
                elif re.search(r"失败|error|invalid|无法", after_blob, re.IGNORECASE):
                    results.append(AutomationResult(target=sk["name"], status="failed", detail="Gemini Desktop reported an upload error", steps=steps_log))
                elif re.search(rf"成功|uploaded|{re.escape(sk['name'])}", after_blob, re.IGNORECASE):
                    results.append(AutomationResult(target=sk["name"], status="installed", detail="Uploaded .zip via Windows Gemini UploadSkill UI", steps=steps_log))
                else:
                    results.append(
                        AutomationResult(
                            target=sk["name"],
                            status="paused_manual",
                            detail="Upload submitted but no explicit confirmation detected in UIA tree; verify in Gemini Desktop.",
                            steps=steps_log,
                        )
                    )
            except Exception as exc:
                results.append(AutomationResult(target=sk["name"], status="failed", detail=str(exc), steps=steps_log))

        return results
