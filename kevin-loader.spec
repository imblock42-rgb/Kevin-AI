# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_submodules


a = Analysis(
    ["kevin_loader.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=(
        collect_submodules("win32com.client")
        + ["pythoncom", "pywintypes", "psutil"]
    ),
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
    name="Kevin-Downloader",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon="assets/kevin.ico",
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
