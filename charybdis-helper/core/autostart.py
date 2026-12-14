"""Windows Registry Autostart helper for Charybdis Helper.
Manages HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run.
"""

from __future__ import annotations
import sys
import winreg
from pathlib import Path

REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "CharybdisHelper"


def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except Exception:
        return False


def set_autostart(enable: bool, command: str = "") -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                if not command:
                    # Default: pythonw.exe running main.py
                    main_py = Path(__file__).resolve().parent.parent / "main.py"
                    py_dir = Path(sys.executable).parent
                    pythonw = py_dir / "pythonw.exe"
                    exe = str(pythonw) if pythonw.exists() else sys.executable
                    command = f'"{exe}" "{main_py}"'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception as e:
        print(f"[Autostart] Registry error: {e}")
        return False
