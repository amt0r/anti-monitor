"""Thread-safe JSON storage for account data."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Dict, List, Optional

from models.account import AccountStatus


class JsonStore:
    """Atomic read/write of ``accounts_status.json``."""

    def __init__(self, path: Path):
        self._path = path
        self._lock = threading.Lock()
        self._ensure()

    # ── private ────────────────────────────────────────────────────
    def _ensure(self):
        if not self._path.exists():
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._write_raw({'accounts': {}, 'account_order': [], 'settings': {}})

    def _read_raw(self) -> dict:
        try:
            with open(self._path, 'r', encoding='utf-8') as fh:
                return json.load(fh)
        except (json.JSONDecodeError, FileNotFoundError, OSError):
            return {'accounts': {}, 'account_order': [], 'settings': {}}

    def _write_raw(self, data: dict):
        dir_path = str(self._path.parent)
        fd, tmp = tempfile.mkstemp(dir=dir_path, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
            os.replace(tmp, str(self._path))
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    # ── public API ─────────────────────────────────────────────────
    def load_all(self) -> tuple[Dict[str, AccountStatus], List[str]]:
        """Return (accounts_dict, ordered_emails_list)."""
        with self._lock:
            raw = self._read_raw()
            accounts = {
                email: AccountStatus.from_dict(email, d)
                for email, d in raw.get('accounts', {}).items()
            }
            order = raw.get('account_order', [])
            return accounts, order

    def save_all(self, accounts: Dict[str, AccountStatus], order: Optional[List[str]] = None):
        with self._lock:
            data = self._read_raw()
            data['accounts'] = {e: a.to_dict() for e, a in accounts.items()}
            if order is not None:
                data['account_order'] = order
            self._write_raw(data)

    def remove_account(self, email: str):
        with self._lock:
            data = self._read_raw()
            data.get('accounts', {}).pop(email, None)
            order = data.get('account_order', [])
            if email in order:
                order.remove(email)
                data['account_order'] = order
            self._write_raw(data)

    def load_settings(self) -> dict:
        with self._lock:
            return self._read_raw().get('settings', {})

    def save_settings(self, settings: dict):
        with self._lock:
            data = self._read_raw()
            data['settings'] = settings
            self._write_raw(data)
