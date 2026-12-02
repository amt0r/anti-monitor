"""Tails language_server.log for RESOURCE_EXHAUSTED events.

Uses Win32 ReadDirectoryChangesW (event-driven, 0% CPU when idle) with a
2-second burst cooldown, and Win32 sharing flags (via safe_io) so that
Antigravity can keep writing to the log without interference.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from utils.constants import APP_STORAGE_PATH, LOG_PATH, LOG_POLL_INTERVAL
from utils.dir_watcher import (
    CloseHandle,
    CreateEventW,
    ResetEvent,
    SetEvent,
    WAIT_OBJECT_0,
    WaitForSingleObject,
    Win32DirWatchSession,
)
from utils.parsers import parse_log_timestamp, parse_quota_line
from utils.safe_io import safe_read_bytes, safe_read_json


class LogWatcher(threading.Thread):
    """Daemon thread that watches the Antigravity language-server log."""

    def __init__(
        self,
        on_quota_exhausted: Callable[..., None],
        log_path: Optional[Path] = None,
        storage_path: Optional[Path] = None,
        cooldown_secs: float = LOG_POLL_INTERVAL,
    ):
        super().__init__(daemon=True, name='LogWatcher')
        self._on_quota = on_quota_exhausted
        self._running = True
        self._active = False
        self._last_pos: int = 0
        self._last_ctime_ns: Optional[int] = None
        self._log_path = Path(log_path) if log_path is not None else LOG_PATH
        self._storage_path = Path(storage_path) if storage_path is not None else APP_STORAGE_PATH
        self._cooldown_ms = max(50, int(cooldown_secs * 1000))
        self._wake = threading.Event()
        self._ctrl_evt = CreateEventW(None, True, False, None)

    # ── control ────────────────────────────────────────────────────
    def activate(self):
        self._active = True
        if self._ctrl_evt:
            ResetEvent(self._ctrl_evt)
        self._wake.set()

    def deactivate(self):
        self._active = False
        self._wake.clear()
        if self._ctrl_evt:
            SetEvent(self._ctrl_evt)

    def stop(self):
        self._running = False
        self._wake.set()
        if self._ctrl_evt:
            SetEvent(self._ctrl_evt)

    # ── main loop ──────────────────────────────────────────────────
    def run(self):
        try:
            st = os.stat(self._log_path)
            self._last_pos = max(st.st_size, 0)
            self._last_ctime_ns = st.st_ctime_ns
        except OSError:
            self._last_pos = 0
            self._last_ctime_ns = None

        try:
            while self._running:
                if not self._active:
                    self._wake.wait()
                    if not self._running:
                        break
                    continue

                if not self._watch_directory_loop():
                    try:
                        self._poll()
                    except Exception:
                        pass
                    if self._ctrl_evt:
                        WaitForSingleObject(self._ctrl_evt, self._cooldown_ms)
                    else:
                        self._wake.wait(self._cooldown_ms / 1000.0)
        finally:
            if self._ctrl_evt:
                CloseHandle(self._ctrl_evt)
                self._ctrl_evt = None

    def _watch_directory_loop(self) -> bool:
        """Watch log directory with Win32DirWatchSession + burst cooldown."""
        if not self._ctrl_evt:
            return False

        target_name = self._log_path.name.lower()
        session = Win32DirWatchSession(str(self._log_path.parent), self._ctrl_evt)
        if not session.open():
            return False

        need_poll = True
        try:
            while self._running and self._active:
                if not session.arm():
                    return False

                if need_poll:
                    try:
                        self._poll()
                    except Exception:
                        pass
                    need_poll = False

                kind, names = session.wait(self._cooldown_ms)
                if kind == 'ctrl':
                    break
                if kind == 'error':
                    return False
                if kind == 'timeout':
                    # NTFS can buffer directory metadata on open Go handles;
                    # fall back to checking file size every cooldown_ms.
                    need_poll = True
                    continue

                if names is None or target_name in names:
                    try:
                        self._poll()
                    except Exception:
                        pass
                    if WaitForSingleObject(self._ctrl_evt, self._cooldown_ms) == WAIT_OBJECT_0:
                        break
                    need_poll = True
        finally:
            session.close()

        return True

    def _poll(self):
        path_str = str(self._log_path)
        try:
            st = os.stat(path_str)
        except OSError:
            return

        cur = st.st_size
        ctime_ns = st.st_ctime_ns

        # Detect truncation OR file replacement/recreation across restarts
        if cur < self._last_pos or (
            self._last_ctime_ns is not None and ctime_ns != self._last_ctime_ns
        ):
            self._last_pos = 0
        self._last_ctime_ns = ctime_ns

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
        event_time = parse_log_timestamp(line)
        email = self._current_email()
        try:
            self._on_quota(email, cooldown, event_time)
        except TypeError:
            try:
                if email:
                    self._on_quota(email, cooldown)
            except Exception:
                pass
        except Exception:
            pass

    def _current_email(self) -> Optional[str]:
        """Read the current active email freshly, retrying briefly if mid-write."""
        path_str = str(self._storage_path)
        for attempt in range(3):
            data = safe_read_json(path_str)
            if data is not None:
                email = (
                    data.get('agy.onboarding.lastLoginUsername')
                    or data.get('jetski.onboarding.lastLoginUsername')
                )
                if email and isinstance(email, str) and '@' in email:
                    return email.strip()
                return None
            if attempt < 2:
                time.sleep(0.05)
        return None
