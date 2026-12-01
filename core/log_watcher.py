"""Tails language_server.log for RESOURCE_EXHAUSTED events.

Uses Win32 ReadDirectoryChangesW (event-driven, 0% CPU when idle) with a
2-second burst cooldown, and Win32 sharing flags (via safe_io) so that
Antigravity can keep writing to the log without interference.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import struct
import threading
from pathlib import Path
from typing import Callable, Optional

from utils.constants import APP_STORAGE_PATH, LOG_PATH, LOG_POLL_INTERVAL
from utils.parsers import parse_quota_line
from utils.safe_io import safe_file_size, safe_read_bytes, safe_read_json

# ── Win32 directory-watch primitives ───────────────────────────────
_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

_FILE_LIST_DIRECTORY = 0x0001
_FILE_SHARE_ALL = 0x00000001 | 0x00000002 | 0x00000004
_OPEN_EXISTING = 3
_FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
_FILE_FLAG_OVERLAPPED = 0x40000000
_INVALID_HANDLE = wt.HANDLE(-1).value
_INFINITE = 0xFFFFFFFF
_WAIT_OBJECT_0 = 0x00000000
_NOTIFY_FILTER = (
    0x00000001  # FILE_NOTIFY_CHANGE_FILE_NAME (rotation/create/delete)
    | 0x00000008  # FILE_NOTIFY_CHANGE_SIZE
    | 0x00000010  # FILE_NOTIFY_CHANGE_LAST_WRITE
)


class _OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ('Internal', ctypes.c_void_p),
        ('InternalHigh', ctypes.c_void_p),
        ('Offset', wt.DWORD),
        ('OffsetHigh', wt.DWORD),
        ('hEvent', wt.HANDLE),
    ]


_CreateFileW = _kernel32.CreateFileW
_CreateFileW.argtypes = [
    wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p,
    wt.DWORD, wt.DWORD, wt.HANDLE,
]
_CreateFileW.restype = wt.HANDLE

_CreateEventW = _kernel32.CreateEventW
_CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
_CreateEventW.restype = wt.HANDLE

_SetEvent = _kernel32.SetEvent
_SetEvent.argtypes = [wt.HANDLE]
_SetEvent.restype = wt.BOOL

_ResetEvent = _kernel32.ResetEvent
_ResetEvent.argtypes = [wt.HANDLE]
_ResetEvent.restype = wt.BOOL

_WaitForSingleObject = _kernel32.WaitForSingleObject
_WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
_WaitForSingleObject.restype = wt.DWORD

_WaitForMultipleObjects = _kernel32.WaitForMultipleObjects
_WaitForMultipleObjects.argtypes = [wt.DWORD, ctypes.POINTER(wt.HANDLE), wt.BOOL, wt.DWORD]
_WaitForMultipleObjects.restype = wt.DWORD

_ReadDirectoryChangesW = _kernel32.ReadDirectoryChangesW
_ReadDirectoryChangesW.argtypes = [
    wt.HANDLE, ctypes.c_void_p, wt.DWORD, wt.BOOL, wt.DWORD,
    ctypes.POINTER(wt.DWORD), ctypes.POINTER(_OVERLAPPED), ctypes.c_void_p,
]
_ReadDirectoryChangesW.restype = wt.BOOL

_GetOverlappedResult = _kernel32.GetOverlappedResult
_GetOverlappedResult.argtypes = [
    wt.HANDLE, ctypes.POINTER(_OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL,
]
_GetOverlappedResult.restype = wt.BOOL

_CancelIo = _kernel32.CancelIo
_CancelIo.argtypes = [wt.HANDLE]
_CancelIo.restype = wt.BOOL

_CloseHandle = _kernel32.CloseHandle
_CloseHandle.argtypes = [wt.HANDLE]
_CloseHandle.restype = wt.BOOL


def _target_in_notify_buffer(raw: bytes, target_name_lower: str) -> bool:
    """Return True if *target_name_lower* appears in FILE_NOTIFY_INFORMATION or buffer overflowed."""
    if not raw:
        return True  # overflow -> poll defensively
    offset = 0
    while offset + 12 <= len(raw):
        next_offset, _action, name_len = struct.unpack_from('<III', raw, offset)
        name_end = offset + 12 + name_len
        if name_end > len(raw):
            return True
        filename = raw[offset + 12:name_end].decode('utf-16-le', errors='replace')
        if filename.lower() == target_name_lower:
            return True
        if next_offset == 0:
            break
        offset += next_offset
    return False


class LogWatcher(threading.Thread):
    """Daemon thread that watches the Antigravity language-server log."""

    def __init__(
        self,
        on_quota_exhausted: Callable[[str, str], None],
        log_path: Optional[Path] = None,
        storage_path: Optional[Path] = None,
        cooldown_secs: float = LOG_POLL_INTERVAL,
    ):
        super().__init__(daemon=True, name='LogWatcher')
        self._on_quota = on_quota_exhausted
        self._running = True
        self._active = False
        self._last_pos: int = 0
        self._log_path = Path(log_path) if log_path is not None else LOG_PATH
        self._storage_path = Path(storage_path) if storage_path is not None else APP_STORAGE_PATH
        self._cooldown_ms = max(50, int(cooldown_secs * 1000))
        self._wake = threading.Event()
        # Manual-reset Win32 event to interrupt WaitForMultipleObjects on deactivate/stop
        self._ctrl_evt = _CreateEventW(None, True, False, None)

    # ── control ────────────────────────────────────────────────────
    def activate(self):
        self._active = True
        if self._ctrl_evt:
            _ResetEvent(self._ctrl_evt)
        self._wake.set()

    def deactivate(self):
        self._active = False
        self._wake.clear()
        if self._ctrl_evt:
            _SetEvent(self._ctrl_evt)

    def stop(self):
        self._running = False
        self._wake.set()
        if self._ctrl_evt:
            _SetEvent(self._ctrl_evt)

    # ── main loop ──────────────────────────────────────────────────
    def run(self):
        sz = safe_file_size(str(self._log_path))
        self._last_pos = max(sz, 0)

        try:
            while self._running:
                if not self._active:
                    self._wake.wait()
                    if not self._running:
                        break
                    continue

                if not self._watch_directory_loop():
                    # Directory missing or inaccessible: wait cooldown and retry
                    try:
                        self._poll()
                    except Exception:
                        pass
                    if self._ctrl_evt:
                        _WaitForSingleObject(self._ctrl_evt, self._cooldown_ms)
                    else:
                        self._wake.wait(self._cooldown_ms / 1000.0)
        finally:
            if self._ctrl_evt:
                _CloseHandle(self._ctrl_evt)
                self._ctrl_evt = None

    def _watch_directory_loop(self) -> bool:
        """Watch log directory with ReadDirectoryChangesW + burst cooldown.

        Returns False if the directory handle could not be opened.
        """
        if not self._ctrl_evt:
            return False

        log_dir = str(self._log_path.parent)
        target_name_lower = self._log_path.name.lower()

        hdir = _CreateFileW(
            log_dir,
            _FILE_LIST_DIRECTORY,
            _FILE_SHARE_ALL,
            None,
            _OPEN_EXISTING,
            _FILE_FLAG_BACKUP_SEMANTICS | _FILE_FLAG_OVERLAPPED,
            None,
        )
        if not hdir or hdir == _INVALID_HANDLE:
            return False

        io_evt = _CreateEventW(None, True, False, None)
        if not io_evt:
            _CloseHandle(hdir)
            return False

        buf = (ctypes.c_byte * 4096)()
        bytes_ret = wt.DWORD(0)
        handles = (wt.HANDLE * 2)(self._ctrl_evt, io_evt)
        need_poll = True
        ov: Optional[_OVERLAPPED] = None
        pending_io = False

        try:
            while self._running and self._active:
                _ResetEvent(io_evt)
                ov = _OVERLAPPED()
                ov.hEvent = io_evt

                armed = _ReadDirectoryChangesW(
                    hdir,
                    buf,
                    len(buf),
                    False,
                    _NOTIFY_FILTER,
                    ctypes.byref(bytes_ret),
                    ctypes.byref(ov),
                    None,
                )
                if not armed:
                    return False
                pending_io = True

                if need_poll:
                    try:
                        self._poll()
                    except Exception:
                        pass
                    need_poll = False

                wait_res = _WaitForMultipleObjects(2, handles, False, _INFINITE)
                if wait_res == _WAIT_OBJECT_0:
                    # Control event signaled (deactivate or stop)
                    break
                if wait_res != _WAIT_OBJECT_0 + 1:
                    return False

                transferred = wt.DWORD(0)
                pending_io = False
                if not _GetOverlappedResult(hdir, ctypes.byref(ov), ctypes.byref(transferred), False):
                    continue

                raw_notify = bytes(buf[:transferred.value]) if transferred.value > 0 else b''
                if _target_in_notify_buffer(raw_notify, target_name_lower):
                    try:
                        self._poll()
                    except Exception:
                        pass
                    # Rate-limit bursts so we don't spin faster than cooldown_ms
                    if _WaitForSingleObject(self._ctrl_evt, self._cooldown_ms) == _WAIT_OBJECT_0:
                        break
                    # Catch any extra lines appended during the cooldown window
                    need_poll = True
        finally:
            if pending_io and ov is not None:
                _CancelIo(hdir)
                _tmp = wt.DWORD(0)
                _GetOverlappedResult(hdir, ctypes.byref(ov), ctypes.byref(_tmp), True)
            _CloseHandle(io_evt)
            _CloseHandle(hdir)

        return True

    def _poll(self):
        path_str = str(self._log_path)
        cur = safe_file_size(path_str)
        if cur < 0:
            return

        if cur < self._last_pos:
            self._last_pos = 0

        if cur == self._last_pos:
            return

        try:
            raw, new_pos = safe_read_bytes(path_str, self._last_pos)
            self._last_pos = new_pos
        except OSError:
            return

        for line in raw.decode('utf-8', errors='replace').splitlines():
            if 'RESOURCE_EXHAUSTED' in line and 'Resets in' in line:
                self._handle(line)

    # ── event handling ─────────────────────────────────────────────
    def _handle(self, line: str):
        cooldown = parse_quota_line(line)
        if not cooldown:
            return
        email = self._current_email()
        if not email:
            return
        try:
            self._on_quota(email, cooldown)
        except Exception:
            pass

    def _current_email(self) -> Optional[str]:
        data = safe_read_json(str(self._storage_path))
        if data:
            return data.get('agy.onboarding.lastLoginUsername') or data.get('jetski.onboarding.lastLoginUsername')
        return None
