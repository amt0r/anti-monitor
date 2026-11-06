"""
Detects whether Antigravity.exe is running using lightweight Win32 API.
Zero child processes spawned, zero CPU overhead.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import threading
import time
from typing import Callable, Optional

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = -1

kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)


class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [
        ('dwSize', wintypes.DWORD),
        ('cntUsage', wintypes.DWORD),
        ('th32ProcessID', wintypes.DWORD),
        ('th32DefaultHeapID', ctypes.c_size_t),
        ('th32ModuleID', wintypes.DWORD),
        ('cntThreads', wintypes.DWORD),
        ('th32ParentProcessID', wintypes.DWORD),
        ('pcPriClassBase', wintypes.LONG),
        ('dwFlags', wintypes.DWORD),
        ('szExeFile', ctypes.c_char * 260),
    ]


def is_process_running_win32(target_name: str) -> bool:
    """Check running processes via Win32 snapshot. Fast (<15ms), 0% CPU."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return False

    entry = PROCESSENTRY32()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32)
    found = False
    target = target_name.lower().encode('utf-8')

    try:
        if kernel32.Process32First(snap, ctypes.byref(entry)):
            while True:
                if entry.szExeFile.lower() == target:
                    found = True
                    break
                if not kernel32.Process32Next(snap, ctypes.byref(entry)):
                    break
    finally:
        kernel32.CloseHandle(snap)

    return found


class ProcessDetector(threading.Thread):
    """Checks for target process every *interval* seconds without spawning subprocesses."""

    def __init__(
        self,
        process_name: str,
        interval: float,
        on_change: Callable[[bool], None],
    ):
        super().__init__(daemon=True, name='ProcessDetector')
        self._name = process_name
        self._interval = interval
        self._on_change = on_change
        self._running = True
        self._stop_event = threading.Event()
        self._is_active: Optional[bool] = None

    @property
    def is_active(self) -> bool:
        return bool(self._is_active)

    def run(self):
        while self._running:
            try:
                current_state = is_process_running_win32(self._name)
                if current_state != self._is_active:
                    self._is_active = current_state
                    self._on_change(self._is_active)
            except Exception:
                pass

            # True OS-level sleep for exactly interval seconds (no busy wakeups)
            self._stop_event.wait(timeout=self._interval)

    def stop(self):
        self._running = False
        self._stop_event.set()
