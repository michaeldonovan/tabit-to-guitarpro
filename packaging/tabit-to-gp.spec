# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import os
import sys


ROOT = Path(SPECPATH).resolve()
while not (ROOT / "pyproject.toml").is_file():
    if ROOT.parent == ROOT:
        raise FileNotFoundError("could not locate repository root from SPECPATH")
    ROOT = ROOT.parent
EXE_NAME = os.environ.get("tabit_TO_GP_EXE_NAME", "tabit-to-gp")
ADAPTER_NAME = "tabit-to-json.exe" if sys.platform == "win32" else "tabit-to-json"
ADAPTER_PATH = ROOT / "src" / "native" / "build" / ADAPTER_NAME
if not ADAPTER_PATH.is_file():
    raise FileNotFoundError(f"native adapter not found: {ADAPTER_PATH}")


a = Analysis(
    [str(ROOT / "src" / "tabit_to_gp" / "cli.py")],
    pathex=[str(ROOT / "src")],
    binaries=[(str(ADAPTER_PATH), ".")],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=EXE_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
