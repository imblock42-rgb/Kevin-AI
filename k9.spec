# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules


customtkinter_data, customtkinter_binaries, customtkinter_hidden = collect_all("customtkinter")
piper_data, piper_binaries, piper_hidden = collect_all("piper_tts")
onnxruntime_data, onnxruntime_binaries, onnxruntime_hidden = collect_all("onnxruntime")

datas = (
    customtkinter_data
    + piper_data
    + onnxruntime_data
    + [
        ("commands.default.json", "."),
        ("PRIVACY_POLICY.md", "."),
        ("LICENSE", "."),
        ("THIRD_PARTY_NOTICES.md", "."),
        ("assets/kevin.ico", "assets"),
    ]
    + [(str(path), "licenses") for path in Path("licenses").glob("*.txt")]
)
binaries = customtkinter_binaries + piper_binaries + onnxruntime_binaries
hiddenimports = (
    customtkinter_hidden
    + piper_hidden
    + onnxruntime_hidden
    + collect_submodules("sounddevice")
    + collect_submodules("scipy")
    + collect_submodules("pyttsx3")
    + collect_submodules("pyttsx3.drivers")
    + collect_submodules("win32com")
    + collect_submodules("speech_recognition")
    + collect_submodules("psutil")
    + collect_submodules("pyautogui")
    + collect_submodules("pyperclip")
    + ["pythoncom", "pywintypes"]
)

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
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
    [],
    name="Kevin",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    exclude_binaries=True,
    icon="assets/kevin.ico",
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Kevin",
)
