"""
Windows Task Manager / Registry autostart management.

Controls entries in:
  - HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
  - HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run

This allows the application to appear in Windows Task Manager -> Startup tab
(Диспетчер завдань -> Автозавантаження) and be toggled either from the app UI
or directly from Task Manager.
"""

from __future__ import annotations

import os
import subprocess
import sys
import winreg
from pathlib import Path
from typing import Optional

from utils.constants import AUTOSTART_REG_NAME

RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
STARTUP_APPROVED_KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run'


def get_command_line() -> str:
    """Return the exact command line to launch this application in background."""
    if getattr(sys, 'frozen', False):
        exe_path = sys.executable
        return f'"{exe_path}"'
    else:
        # Non-frozen: use pythonw.exe to prevent cmd window
        python_dir = Path(sys.executable).parent
        pythonw = python_dir / 'pythonw.exe'
        if not pythonw.exists():
            pythonw = Path(sys.executable)
        main_py = Path(__file__).resolve().parent.parent / 'main.py'
        return f'"{pythonw}" "{main_py}"'


def is_registered() -> bool:
    """Check if AntiMonitor is registered in Windows Run registry key."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, AUTOSTART_REG_NAME)
            return True
    except (FileNotFoundError, OSError):
        return False


def is_enabled_in_task_manager() -> bool:
    """
    Check if the entry is actually enabled according to Task Manager.
    Returns:
      True  -> Registered and enabled
      False -> Not registered or disabled in Task Manager
    """
    if not is_registered():
        return False

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_APPROVED_KEY, 0, winreg.KEY_READ) as key:
            val, val_type = winreg.QueryValueEx(key, AUTOSTART_REG_NAME)
            # In Windows StartupApproved:
            # First byte: 0x02 = enabled, 0x03 (or odd) = disabled by user in Task Manager
            if isinstance(val, (bytes, bytearray)) and len(val) > 0:
                return (val[0] % 2) == 0  # Even = enabled, Odd = disabled
            return True
    except (FileNotFoundError, OSError):
        # If no StartupApproved entry exists, Windows defaults to Enabled
        return True


def set_autostart(enable: bool) -> bool:
    """Register or unregister the app in HKCU Run key and update StartupApproved."""
    cmd = get_command_line()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                winreg.SetValueEx(key, AUTOSTART_REG_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_REG_NAME)
                except FileNotFoundError:
                    pass

        # Also reset StartupApproved if enabling so Task Manager doesn't show it disabled
        if enable:
            try:
                with winreg.CreateKeyEx(
                    winreg.HKEY_CURRENT_USER,
                    STARTUP_APPROVED_KEY,
                    0,
                    winreg.KEY_SET_VALUE,
                ) as key:
                    # 12-byte binary starting with 0x02 means Enabled
                    val = b'\x02\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00'
                    winreg.SetValueEx(key, AUTOSTART_REG_NAME, 0, winreg.REG_BINARY, val)
            except OSError:
                pass
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, AUTOSTART_REG_NAME)
            except (FileNotFoundError, OSError):
                pass

        return True
    except OSError:
        return False


def open_task_manager():
    """Launch Windows Task Manager to the Startup tab or standard."""
    try:
        subprocess.Popen(['taskmgr.exe'], shell=False)
    except Exception:
        pass


def open_windows_startup_settings():
    """Open Windows Settings -> Apps -> Startup."""
    try:
        os.system('start ms-settings:startupapps')
    except Exception:
        pass
