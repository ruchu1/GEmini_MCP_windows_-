"""Ensure /_desktop/api/tunnel/login forwards provider, mode, and force flags."""

from __future__ import annotations

import py_compile
from pathlib import Path

BRIDGE = Path(__file__).resolve().parents[2] / "windows" / "engine" / "remote_mcp_bridge.py"
txt = BRIDGE.read_text(encoding="utf-8")

replacements = [
    (
        'mode = str(body.get("mode") or "browser")\n            return JSONResponse(_desktop_tunnel.TUNNEL_MANAGER.start_browser_login(provider=provider, mode=mode), headers=_CORS_HEADERS)',
        'mode = str(body.get("mode") or "browser")\n            force = bool(body.get("force"))\n            return JSONResponse(_desktop_tunnel.TUNNEL_MANAGER.start_browser_login(provider=provider, mode=mode, force=force), headers=_CORS_HEADERS)',
    ),
    (
        'return JSONResponse(_desktop_tunnel.TUNNEL_MANAGER.start_browser_login(provider=provider), headers=_CORS_HEADERS)',
        'mode = str(body.get("mode") or "browser")\n            force = bool(body.get("force"))\n            return JSONResponse(_desktop_tunnel.TUNNEL_MANAGER.start_browser_login(provider=provider, mode=mode, force=force), headers=_CORS_HEADERS)',
    ),
]

changed = False
for old, new in replacements:
    if old in txt:
        txt = txt.replace(old, new, 1)
        changed = True
        break

if changed:
    BRIDGE.write_text(txt, encoding="utf-8")
py_compile.compile(str(BRIDGE), doraise=True)
print("Verified remote_mcp_bridge.py OK (changed=%s)" % changed)
