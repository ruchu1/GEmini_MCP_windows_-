"""[DEPRECATED] Tunnel & MCP API routes are now natively implemented inside windows/engine/remote_mcp_bridge.py.

See docs/ARCHITECTURE_AUDIT_AND_FIX_PLAN.md for details.
This stub is intentionally a no-op to prevent legacy string-patching from corrupting the refactored bridge.
"""

from __future__ import annotations


def patch_bridge() -> None:
    print("[DEPRECATED] patch_bridge_tunnel_api.py is no longer needed; remote_mcp_bridge.py includes native tunnel API.")


if __name__ == "__main__":
    patch_bridge()
