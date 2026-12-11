#!/usr/bin/env python3
"""
run_desktop_preview.py — Zero-build local launcher for the Celestia Desktop UI.

Serves `desktop/frontend/` + pluggable `desktop/themes/` on http://127.0.0.1:8766,
starts `windows/engine/remote_mcp_bridge.py --use-desktop-config` if port 8765 is
not already running, provides a native OS folder picker endpoint (`/_launcher/pick-folder`),
and opens the UI in the default browser (or Edge app window on Windows).
"""
from __future__ import annotations

import http.server
import json
import pathlib
import socket
import subprocess
import sys
import threading
import time
import webbrowser

DESKTOP_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = DESKTOP_DIR.parent
FRONTEND_DIR = DESKTOP_DIR / "frontend"
THEMES_DIR = DESKTOP_DIR / "themes"
BRIDGE_SCRIPT = REPO_ROOT / "windows" / "engine" / "remote_mcp_bridge.py"


def _port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def _pick_folder_tk() -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder = filedialog.askdirectory(title="选择授权工作目录")
        root.destroy()
        return folder or ""
    except Exception:
        return ""


class DesktopStaticHandler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean.startswith("/themes/"):
            rel = clean[len("/themes/") :].lstrip("/")
            return str((THEMES_DIR / rel).resolve())
        rel = clean.lstrip("/") or "index.html"
        return str((FRONTEND_DIR / rel).resolve())

    def do_POST(self) -> None:
        if self.path == "/_launcher/pick-folder":
            picked = _pick_folder_tk()
            body = json.dumps({"ok": bool(picked), "path": picked}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def log_message(self, format: str, *args) -> None:
        return


def main() -> int:
    bridge_proc = None
    if not _port_open("127.0.0.1", 8765):
        print("[desktop] Starting local MCP bridge on 127.0.0.1:8765 ...", flush=True)
        bridge_proc = subprocess.Popen(
            [sys.executable, str(BRIDGE_SCRIPT), "--use-desktop-config", "--host", "127.0.0.1", "--port", "8765"],
            cwd=str(REPO_ROOT),
        )
        for _ in range(30):
            if _port_open("127.0.0.1", 8765):
                break
            time.sleep(0.2)
    else:
        print("[desktop] Reusing existing local MCP bridge on 127.0.0.1:8765", flush=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 8766), DesktopStaticHandler)
    ui_url = "http://127.0.0.1:8766/?api=http://127.0.0.1:8765"
    print(f"[desktop] Celestia Desktop UI ready at {ui_url}", flush=True)
    threading.Timer(0.4, lambda: webbrowser.open(ui_url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if bridge_proc and bridge_proc.poll() is None:
            bridge_proc.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
