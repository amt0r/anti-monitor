"""Tails language_server.log for RESOURCE_EXHAUSTED events.

Uses Win32 sharing flags (via safe_io) so that Antigravity can keep
writing to the log without interference.
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from utils.constants import APP_STORAGE_PATH, LOG_PATH, LOG_POLL_INTERVAL
from utils.parsers import parse_quota_line
from utils.safe_io import safe_file_size, safe_read_bytes, safe_read_json


class LogWatcher(threading.Thread):
    """Daemon thread that tails the Antigravity language-server log."""

    def __init__(self, on_quota_exhausted: Callable[[str, str], None]):
        super().__init__(daemon=True, name='LogWatcher')
        self._on_quota = on_quota_exhausted
        self._running = True
        self._active = False
        self._last_pos: int = 0
        self._log_path = str(LOG_PATH)
        self._wake = threading.Event()

    # ── control ────────────────────────────────────────────────────
    def activate(self):
        self._active = True
        self._wake.set()

    def deactivate(self):
        self._active = False
        self._wake.clear()

    def stop(self):
        self._running = False
        self._wake.set()

    # ── main loop ──────────────────────────────────────────────────
    def run(self):
        sz = safe_file_size(self._log_path)
        self._last_pos = max(sz, 0)

        while self._running:
            if not self._active:
                self._wake.wait()
                if not self._running:
                    break
                continue

            try:
                self._poll()
            except Exception:
                pass

            time.sleep(LOG_POLL_INTERVAL)

    def _poll(self):
        cur = safe_file_size(self._log_path)
        if cur < 0:
            return

        if cur < self._last_pos:
            self._last_pos = 0

        if cur == self._last_pos:
            return

        try:
            raw, new_pos = safe_read_bytes(self._log_path, self._last_pos)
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

    @staticmethod
    def _current_email() -> Optional[str]:
        data = safe_read_json(str(APP_STORAGE_PATH))
        if data:
            return data.get('agy.onboarding.lastLoginUsername') or data.get('jetski.onboarding.lastLoginUsername')
        return None
