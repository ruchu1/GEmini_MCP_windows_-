"""Standalone PyInstaller entrypoint for devkit-bridge sidecar executable.

Bundles Python runtime, MCP engine, localhost Control API, and the 7 core skills
into a single executable so end users do not need Python installed.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path


def _ensure_stdio() -> None:
    """Prevent uvicorn/print crashes when running under PyInstaller console=False (sys.stdout/stderr is None)."""
    if sys.stdout is not None and sys.stderr is not None:
        return

    appdata = os.environ.get("APPDATA") or str(Path.home())
    log_dir = Path(appdata) / "gemini-desktop-devkit"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = open(log_dir / "bridge.log", "a", encoding="utf-8", buffering=1)
    except Exception:
        log_file = io.StringIO()

    if sys.stdout is None:
        sys.stdout = log_file  # type: ignore[assignment]
    if sys.stderr is None:
        sys.stderr = log_file  # type: ignore[assignment]


def _bootstrap_paths() -> None:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parents[2]

    for rel in (base, base / "engine", base / "windows" / "engine"):
        text = str(rel)
        if text not in sys.path:
            sys.path.insert(0, text)

    skills_dir = base / "skills"
    if skills_dir.is_dir() and not os.environ.get("DEVKIT_SKILLS_DIR"):
        os.environ["DEVKIT_SKILLS_DIR"] = str(skills_dir)


def main() -> int:
    _ensure_stdio()
    _bootstrap_paths()

    # Subcommand: `devkit-bridge.exe skills list` or `devkit-bridge.exe skills export [dir]`
    if len(sys.argv) >= 2 and sys.argv[1] == "skills":
        import desktop_skills

        sys.argv = [sys.argv[0], *sys.argv[2:]]
        return desktop_skills.main()

    # Default: launch the local MCP bridge + Desktop Control API with persistent config
    if len(sys.argv) == 1:
        sys.argv.extend(["--use-desktop-config", "--host", "127.0.0.1", "--port", "8765"])

    import remote_mcp_bridge

    remote_mcp_bridge.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
