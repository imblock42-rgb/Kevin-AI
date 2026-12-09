import os
import subprocess
import sys
from pathlib import Path

from config import APP_NAME


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def startup_command():
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([sys.executable, "--minimized"])
    return subprocess.list2cmdline(
        [sys.executable, str(Path(sys.argv[0]).resolve()), "--minimized"]
    )


def set_startup_enabled(enabled):
    if not isinstance(enabled, bool):
        raise ValueError("Параметр автозапуска должен быть логическим.")
    if os.name != "nt":
        raise OSError("Автозапуск Kevin поддерживается только в Windows.")

    import winreg

    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        RUN_KEY,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            winreg.SetValueEx(
                key,
                APP_NAME,
                0,
                winreg.REG_SZ,
                startup_command(),
            )
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
