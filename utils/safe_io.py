"""
Safe read-only file I/O for Windows.

Opens files with FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE
so that Antigravity can continue writing to its logs without any
interference.  This module NEVER writes to Antigravity files.
"""

import ctypes
import ctypes.wintypes as wt
import json
import msvcrt
import os
from typing import Optional

# ── Win32 constants ────────────────────────────────────────────────
_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

_GENERIC_READ          = 0x80000000
_FILE_SHARE_READ       = 0x00000001
_FILE_SHARE_WRITE      = 0x00000002
_FILE_SHARE_DELETE     = 0x00000004
_OPEN_EXISTING         = 3
_FILE_ATTRIBUTE_NORMAL = 0x00000080
_INVALID_HANDLE        = wt.HANDLE(-1).value

_CreateFileW = _kernel32.CreateFileW
_CreateFileW.argtypes = [
    wt.LPCWSTR, wt.DWORD, wt.DWORD,
    ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE,
]
_CreateFileW.restype = wt.HANDLE


def safe_read_bytes(path: str, offset: int = 0) -> tuple[bytes, int]:
    """Read *path* from *offset* using Win32 sharing flags.

    Returns ``(data, new_offset)``.  Never blocks other processes from
    reading **or writing** the same file.
    """
    handle = _CreateFileW(
        str(path),
        _GENERIC_READ,
        _FILE_SHARE_READ | _FILE_SHARE_WRITE | _FILE_SHARE_DELETE,
        None,
        _OPEN_EXISTING,
        _FILE_ATTRIBUTE_NORMAL,
        None,
    )
    if handle == _INVALID_HANDLE:
        raise OSError(f'CreateFileW failed: error {ctypes.get_last_error()}')

    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        _kernel32.CloseHandle(handle)
        raise

    # fd ownership transfers to the Python file object
    with open(fd, 'rb', closefd=True) as f:
        f.seek(offset)
        data = f.read()
    return data, offset + len(data)


def safe_read_json(path: str) -> Optional[dict]:
    """Read and parse a JSON file with full sharing flags."""
    try:
        data, _ = safe_read_bytes(path, 0)
        return json.loads(data.decode('utf-8', errors='replace'))
    except Exception:
        return None


def safe_file_size(path: str) -> int:
    """Return file size or ``-1`` if the file does not exist."""
    try:
        return os.path.getsize(path)
    except OSError:
        return -1
