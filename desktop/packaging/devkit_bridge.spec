# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building the self-contained devkit-bridge sidecar executable."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

SPEC_DIR = Path(SPECPATH).resolve()
REPO_ROOT = SPEC_DIR.parents[1]

datas = []
skills_dir = REPO_ROOT / "skills"
if skills_dir.is_dir():
    datas.append((str(skills_dir), "skills"))

hiddenimports = (
    [
        "dev_turbo_mcp",
        "remote_mcp_bridge",
        "desktop_config",
        "desktop_skills",
        "desktop_tunnel",
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
    ]
    + collect_submodules("mcp", filter=lambda n: not n.startswith("mcp.cli"))
    + collect_submodules("starlette")
    + collect_submodules("anyio")
    + collect_submodules("pydantic")
)

a = Analysis(
    [str(SPEC_DIR / "bridge_entry.py")],
    pathex=[
        str(REPO_ROOT),
        str(REPO_ROOT / "engine"),
        str(REPO_ROOT / "windows" / "engine"),
    ],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "unittest", "tkinter"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="devkit-bridge",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

