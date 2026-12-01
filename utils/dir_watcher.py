"""Shared Win32 ReadDirectoryChangesW directory-watch helper (0% CPU idle)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import struct
from typing import Optional

kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

FILE_LIST_DIRECTORY = 0x0001
FILE_SHARE_ALL = 0x00000001 | 0x00000002 | 0x00000004
OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_FLAG_OVERLAPPED = 0x40000000
INVALID_HANDLE = wt.HANDLE(-1).value
INFINITE = 0xFFFFFFFF
WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102
NOTIFY_FILTER_DEFAULT = (
    0x00000001  # FILE_NOTIFY_CHANGE_FILE_NAME
    | 0x00000008  # FILE_NOTIFY_CHANGE_SIZE
    | 0x00000010  # FILE_NOTIFY_CHANGE_LAST_WRITE
)


class OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ('Internal', ctypes.c_void_p),
        ('InternalHigh', ctypes.c_void_p),
        ('Offset', wt.DWORD),
        ('OffsetHigh', wt.DWORD),
        ('hEvent', wt.HANDLE),
    ]


CreateFileW = kernel32.CreateFileW
CreateFileW.argtypes = [
    wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p,
    wt.DWORD, wt.DWORD, wt.HANDLE,
]
CreateFileW.restype = wt.HANDLE

CreateEventW = kernel32.CreateEventW
CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
CreateEventW.restype = wt.HANDLE

SetEvent = kernel32.SetEvent
SetEvent.argtypes = [wt.HANDLE]
SetEvent.restype = wt.BOOL

ResetEvent = kernel32.ResetEvent
ResetEvent.argtypes = [wt.HANDLE]
ResetEvent.restype = wt.BOOL

WaitForSingleObject = kernel32.WaitForSingleObject
WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
WaitForSingleObject.restype = wt.DWORD

WaitForMultipleObjects = kernel32.WaitForMultipleObjects
WaitForMultipleObjects.argtypes = [wt.DWORD, ctypes.POINTER(wt.HANDLE), wt.BOOL, wt.DWORD]
WaitForMultipleObjects.restype = wt.DWORD

ReadDirectoryChangesW = kernel32.ReadDirectoryChangesW
ReadDirectoryChangesW.argtypes = [
    wt.HANDLE, ctypes.c_void_p, wt.DWORD, wt.BOOL, wt.DWORD,
    ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED), ctypes.c_void_p,
]
ReadDirectoryChangesW.restype = wt.BOOL

GetOverlappedResult = kernel32.GetOverlappedResult
GetOverlappedResult.argtypes = [
    wt.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL,
]
GetOverlappedResult.restype = wt.BOOL

CancelIo = kernel32.CancelIo
CancelIo.argtypes = [wt.HANDLE]
CancelIo.restype = wt.BOOL

CloseHandle = kernel32.CloseHandle
CloseHandle.argtypes = [wt.HANDLE]
CloseHandle.restype = wt.BOOL


def parse_notify_filenames(raw: bytes) -> Optional[set[str]]:
    """Return lowercase filenames from FILE_NOTIFY_INFORMATION, or None on overflow."""
    if not raw:
        return None
    names: set[str] = set()
    offset = 0
    while offset + 12 <= len(raw):
        next_offset, _action, name_len = struct.unpack_from('<III', raw, offset)
        name_end = offset + 12 + name_len
        if name_end > len(raw):
            return None
        names.add(raw[offset + 12:name_end].decode('utf-16-le', errors='replace').lower())
        if next_offset == 0:
            break
        offset += next_offset
    return names


class Win32DirWatchSession:
    """Single-thread overlapped ReadDirectoryChangesW watch session."""

    def __init__(self, directory: str, ctrl_evt: wt.HANDLE, notify_filter: int = NOTIFY_FILTER_DEFAULT):
        self._dir = directory
        self._ctrl_evt = ctrl_evt
        self._filter = notify_filter
        self._hdir: Optional[wt.HANDLE] = None
        self._io_evt: Optional[wt.HANDLE] = None
        self._buf = (ctypes.c_byte * 4096)()
        self._bytes_ret = wt.DWORD(0)
        self._ov: Optional[OVERLAPPED] = None
        self._pending = False

    def open(self) -> bool:
        if not self._ctrl_evt:
            return False
        hdir = CreateFileW(
            self._dir,
            FILE_LIST_DIRECTORY,
            FILE_SHARE_ALL,
            None,
            OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OVERLAPPED,
            None,
        )
        if not hdir or hdir == INVALID_HANDLE:
            return False
        io_evt = CreateEventW(None, True, False, None)
        if not io_evt:
            CloseHandle(hdir)
            return False
        self._hdir = hdir
        self._io_evt = io_evt
        return True

    def arm(self) -> bool:
        if not self._hdir or not self._io_evt:
            return False
        if self._pending:
            return True
        ResetEvent(self._io_evt)
        ov = OVERLAPPED()
        ov.hEvent = self._io_evt
        self._ov = ov
        ok = ReadDirectoryChangesW(
            self._hdir,
            self._buf,
            len(self._buf),
            False,
            self._filter,
            ctypes.byref(self._bytes_ret),
            ctypes.byref(ov),
            None,
        )
        if not ok:
            self._ov = None
            return False
        self._pending = True
        return True

    def wait(self, timeout_ms: int = INFINITE) -> tuple[str, Optional[set[str]]]:
        """Wait for directory change, timeout, or ctrl_evt signal.

        Returns one of:
          ('ctrl', None)    - ctrl_evt signaled
          ('timeout', None) - timeout_ms elapsed (I/O stays armed!)
          ('change', set|None) - directory changed (None = buffer overflow)
          ('error', None)   - unexpected wait/overlapped error
        """
        if not self._hdir or not self._io_evt:
            return ('error', None)
        handles = (wt.HANDLE * 2)(self._ctrl_evt, self._io_evt)
        res = WaitForMultipleObjects(2, handles, False, timeout_ms)
        if res == WAIT_OBJECT_0:
            return ('ctrl', None)
        if res == WAIT_TIMEOUT:
            return ('timeout', None)
        if res != WAIT_OBJECT_0 + 1:
            return ('error', None)

        transferred = wt.DWORD(0)
        self._pending = False
        if not GetOverlappedResult(self._hdir, ctypes.byref(self._ov), ctypes.byref(transferred), False):
            return ('error', None)
        raw = bytes(self._buf[:transferred.value]) if transferred.value > 0 else b''
        return ('change', parse_notify_filenames(raw))

    def close(self):
        if self._hdir:
            if self._pending and self._ov is not None:
                CancelIo(self._hdir)
                tmp = wt.DWORD(0)
                GetOverlappedResult(self._hdir, ctypes.byref(self._ov), ctypes.byref(tmp), True)
                self._pending = False
            CloseHandle(self._hdir)
            self._hdir = None
        if self._io_evt:
            CloseHandle(self._io_evt)
            self._io_evt = None
        self._ov = None
