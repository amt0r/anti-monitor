"""
Detects whether Antigravity.exe is running using lightweight Win32 API.
Uses ReadDirectoryChangesW on the Antigravity config folder for near-instant
launch & account-switch detection, with a 60s fallback check (0% CPU idle).
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
from pathlib import Path
from typing import Callable, Optional

from utils.constants import ANTIGRAVITY_DIR
from utils.dir_watcher import (
    CloseHandle,
    CreateEventW,
    SetEvent,
    WAIT_OBJECT_0,
    WaitForSingleObject,
    Win32DirWatchSession,
)

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = -1

kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)


class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [
        ('dwSize', wt.DWORD),
        ('cntUsage', wt.DWORD),
        ('th32ProcessID', wt.DWORD),
        ('th32DefaultHeapID', ctypes.c_size_t),
        ('th32ModuleID', wt.DWORD),
        ('cntThreads', wt.DWORD),
        ('th32ParentProcessID', wt.DWORD),
        ('pcPriClassBase', wt.LONG),
        ('dwFlags', wt.DWORD),
        ('szExeFile', ctypes.c_char * 260),
    ]


def is_process_running_win32(target_name: str) -> bool:
    """Check running processes via Win32 snapshot. Fast (~10ms), 0% CPU."""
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
    """Watches Antigravity process state and app_storage.json changes."""

    def __init__(
        self,
        process_name: str,
        interval: float,
        on_change: Callable[[bool], None],
        on_storage_change: Optional[Callable[[], None]] = None,
        watch_dir: Optional[Path] = None,
        cooldown_secs: float = 1.0,
    ):
        super().__init__(daemon=True, name='ProcessDetector')
        self._name = process_name
        self._interval_ms = max(500, int(interval * 1000))
        self._cooldown_ms = max(50, int(cooldown_secs * 1000))
        self._on_change = on_change
        self._on_storage_change = on_storage_change
        self._watch_dir = Path(watch_dir) if watch_dir is not None else ANTIGRAVITY_DIR
        self._running = True
        self._is_active: Optional[bool] = None
        self._stop_evt = CreateEventW(None, True, False, None)

    @property
    def is_active(self) -> bool:
        return bool(self._is_active)

    def _check_process(self):
        try:
            current_state = is_process_running_win32(self._name)
            if current_state != self._is_active:
                self._is_active = current_state
                self._on_change(self._is_active)
        except Exception:
            pass

    def _notify_storage(self):
        if self._on_storage_change:
            try:
                self._on_storage_change()
            except Exception:
                pass

    def run(self):
        self._check_process()
        try:
            while self._running:
                if not self._watch_loop():
                    if self._stop_evt:
                        if WaitForSingleObject(self._stop_evt, self._interval_ms) == WAIT_OBJECT_0:
                            break
                    self._check_process()
                    if self._is_active:
                        self._notify_storage()
        finally:
            if self._stop_evt:
                CloseHandle(self._stop_evt)
                self._stop_evt = None

    def _watch_loop(self) -> bool:
        if not self._stop_evt:
            return False

        session = Win32DirWatchSession(str(self._watch_dir), self._stop_evt)
        if not session.open():
            return False

        try:
            while self._running:
                if not session.arm():
                    return False

                kind, names = session.wait(self._interval_ms)
                if kind == 'ctrl':
                    break
                if kind == 'error':
                    return False
                if kind == 'timeout':
                    self._check_process()
                    continue

                # Directory changed: check if relevant file touched
                storage_touched = names is None or 'app_storage.json' in names
                lifecycle_touched = names is None or bool(names & {'lockfile', 'preferences'})
                hint_touched = storage_touched or lifecycle_touched

                if not hint_touched:
                    continue

                # Short settle delay so atomic writes finish before reading
                if WaitForSingleObject(self._stop_evt, 60) == WAIT_OBJECT_0:
                    break

                if not self._is_active or lifecycle_touched:
                    self._check_process()
                if storage_touched:
                    self._notify_storage()

                # Cooldown to batch rapid writes without burning CPU
                if WaitForSingleObject(self._stop_evt, self._cooldown_ms) == WAIT_OBJECT_0:
                    break

                # Trailing check for anything written during cooldown
                if not self._is_active or lifecycle_touched:
                    self._check_process()
                if storage_touched:
                    self._notify_storage()
        finally:
            session.close()

        return True

    def stop(self):
        self._running = False
        if self._stop_evt:
            SetEvent(self._stop_evt)
