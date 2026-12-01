"""Central business-logic coordinator."""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from datetime import datetime, timedelta
from typing import Callable, Deque, Dict, List, Optional, Tuple

from models.account import AccountStatus
from storage.json_store import JsonStore
from utils.constants import APP_STORAGE_PATH
from utils.parsers import parse_cooldown_to_seconds
from utils.safe_io import safe_read_json


def _ns_to_local_datetime(mtime_ns: int) -> datetime:
    sec, nsec = divmod(mtime_ns, 1_000_000_000)
    return datetime.fromtimestamp(sec).replace(microsecond=nsec // 1000)


class Controller:
    def __init__(self, store: JsonStore,
                 on_ui_update: Optional[Callable[[], None]] = None):
        self._store = store
        self._on_ui_update = on_ui_update
        self._accounts: Dict[str, AccountStatus] = {}
        self._order: List[str] = []
        self._lock = threading.Lock()
        self._storage_lock = threading.Lock()
        self._antigravity_running = False
        self._active_email: Optional[str] = None
        self._storage_stat: Optional[tuple[int, int]] = None
        self._account_history: Deque[Tuple[datetime, str]] = deque(maxlen=20)
        self._history_evicted = False
        self._load()
        settings = self._store.load_settings()
        saved_active = settings.get('last_active_email')
        self._prev_saved_active: Optional[str] = (
            saved_active if isinstance(saved_active, str) and '@' in saved_active else None
        )
        self._saved_active_email: Optional[str] = self._prev_saved_active
        self.check_active_account()

    # ── internal ───────────────────────────────────────────────────
    def _load(self):
        self._accounts, saved_order = self._store.load_all()
        # Keep accounts in saved order, append any missing ones
        self._order = [e for e in saved_order if e in self._accounts]
        for e in self._accounts:
            if e not in self._order:
                self._order.append(e)

    def _save(self):
        self._store.save_all(self._accounts, self._order)

    def _notify(self):
        if self._on_ui_update:
            try:
                self._on_ui_update()
            except Exception:
                pass

    def set_ui_callback(self, cb: Callable[[], None]):
        self._on_ui_update = cb

    # ── antigravity state ──────────────────────────────────────────
    @property
    def antigravity_running(self) -> bool:
        return self._antigravity_running

    @antigravity_running.setter
    def antigravity_running(self, val: bool):
        self._antigravity_running = val

    @property
    def active_email(self) -> Optional[str]:
        return self._active_email

    def check_active_account(self) -> Optional[str]:
        """Safely read active account from Antigravity storage (cached by mtime & size)."""
        with self._storage_lock:
            try:
                st = os.stat(APP_STORAGE_PATH)
                sig = (st.st_mtime_ns, st.st_size)
            except OSError:
                return None

            if sig == self._storage_stat:
                return self._active_email

            data = safe_read_json(str(APP_STORAGE_PATH))
            if data is None:
                # Brief retry in case Antigravity is mid-replacement of app_storage.json
                time.sleep(0.05)
                try:
                    st = os.stat(APP_STORAGE_PATH)
                    sig = (st.st_mtime_ns, st.st_size)
                except OSError:
                    return None
                data = safe_read_json(str(APP_STORAGE_PATH))

            if data is not None:
                self._storage_stat = sig
                # Try new key first (agy.*), fallback to old (jetski.*)
                email = data.get('agy.onboarding.lastLoginUsername') or data.get('jetski.onboarding.lastLoginUsername')
                if email and isinstance(email, str) and '@' in email:
                    email = email.strip()
                    file_dt = _ns_to_local_datetime(sig[0])
                    changed = False
                    should_save_active = False
                    with self._lock:
                        if not self._account_history or self._account_history[-1][1] != email:
                            if len(self._account_history) == self._account_history.maxlen:
                                self._history_evicted = True
                            self._account_history.append((file_dt, email))
                        if self._active_email != email:
                            self._active_email = email
                            changed = True
                        if self._saved_active_email != email:
                            self._saved_active_email = email
                            should_save_active = True
                        if email not in self._accounts:
                            self._accounts[email] = AccountStatus(email=email, status='AVAILABLE')
                            if email not in self._order:
                                self._order.append(email)
                            self._save()
                            changed = True
                    if should_save_active:
                        settings = self._store.load_settings()
                        settings['last_active_email'] = email
                        self._store.save_settings(settings)
                    if changed:
                        self._notify()
                    return email
            return None

    def _resolve_account_at_locked(
        self,
        event_time: datetime,
        fallback_email: Optional[str],
    ) -> Optional[str]:
        """Resolve which account was active at *event_time* (must hold self._lock)."""
        if not self._account_history:
            return fallback_email or self._active_email

        matched: Optional[str] = None
        for ts, hist_email in self._account_history:
            if ts <= event_time:
                matched = hist_email
            else:
                break

        if matched is not None:
            return matched

        # Cold-start protection: event_time is older than the earliest recorded switch
        oldest_email = self._account_history[0][1]
        if self._prev_saved_active and not self._history_evicted:
            # If previous session had a different active account, attribute to it;
            # if it was the same account, the file was merely touched later.
            return self._prev_saved_active

        # No prior saved history before oldest_ts -> ignore stale pre-switch error
        # instead of wrongly locking the newly signed-in account.
        if fallback_email and fallback_email != oldest_email:
            return fallback_email
        return None

    # ── quota event (called from LogWatcher thread) ────────────────
    def on_quota_exhausted(
        self,
        email: Optional[str],
        cooldown_raw: str,
        event_time: Optional[datetime] = None,
    ):
        # Sync app_storage.json first so rapid A->B switches are already in _account_history
        self.check_active_account()

        changed = False
        with self._lock:
            if event_time is not None:
                target_email = self._resolve_account_at_locked(event_time, fallback_email=email)
            else:
                target_email = email or self._active_email

            if not target_email:
                return

            if self._active_email is None:
                self._active_email = target_email
                changed = True

            secs = parse_cooldown_to_seconds(cooldown_raw)
            now = datetime.now()
            unblock = now + timedelta(seconds=secs)

            acc = self._accounts.get(target_email)
            if acc:
                if acc.unblock_at and acc.unblock_at >= unblock - timedelta(seconds=10):
                    pass  # already locked for at least this long (dedup <10s jitter)
                else:
                    acc.status = 'LOCKED'
                    acc.cooldown_raw = cooldown_raw
                    acc.locked_at = now
                    acc.unblock_at = unblock
                    self._save()
                    changed = True
            else:
                self._accounts[target_email] = AccountStatus(
                    email=target_email, status='LOCKED',
                    cooldown_raw=cooldown_raw,
                    locked_at=now, unblock_at=unblock,
                )
                if target_email not in self._order:
                    self._order.append(target_email)
                self._save()
                changed = True
        if changed:
            self._notify()

    # ── periodic tick (auto-unlock expired & check storage) ────────
    def tick(self):
        changed = False
        with self._lock:
            now = datetime.now()
            for acc in self._accounts.values():
                if acc.is_locked() and acc.unblock_at and acc.unblock_at <= now:
                    acc.status = 'AVAILABLE'
                    acc.cooldown_raw = None
                    acc.locked_at = None
                    acc.unblock_at = None
                    changed = True
            if changed:
                self._save()
        if changed:
            self._notify()
        if self._antigravity_running:
            self.check_active_account()

    # ── reordering ─────────────────────────────────────────────────
    def move_account_up(self, email: str):
        with self._lock:
            if email in self._order:
                idx = self._order.index(email)
                if idx > 0:
                    self._order[idx], self._order[idx - 1] = self._order[idx - 1], self._order[idx]
                    self._save()
        self._notify()

    def move_account_down(self, email: str):
        with self._lock:
            if email in self._order:
                idx = self._order.index(email)
                if idx < len(self._order) - 1:
                    self._order[idx], self._order[idx + 1] = self._order[idx + 1], self._order[idx]
                    self._save()
        self._notify()

    # ── manual actions ─────────────────────────────────────────────
    def manual_lock(self, email: str, hours: float):
        with self._lock:
            now = datetime.now()
            unblock = now + timedelta(hours=hours)
            raw = f'{int(hours)}h'
            acc = self._accounts.get(email)
            if acc:
                acc.status = 'LOCKED'
                acc.cooldown_raw = raw
                acc.locked_at = now
                acc.unblock_at = unblock
                acc.cooldown_hours = hours
            else:
                self._accounts[email] = AccountStatus(
                    email=email, status='LOCKED',
                    cooldown_raw=raw, locked_at=now,
                    unblock_at=unblock, cooldown_hours=hours,
                )
                if email not in self._order:
                    self._order.append(email)
            self._save()
        self._notify()

    def manual_unlock(self, email: str):
        with self._lock:
            acc = self._accounts.get(email)
            if acc:
                acc.status = 'AVAILABLE'
                acc.cooldown_raw = None
                acc.locked_at = None
                acc.unblock_at = None
                self._save()
        self._notify()

    def update_cooldown(self, email: str, hours: float):
        with self._lock:
            acc = self._accounts.get(email)
            if acc:
                now = datetime.now()
                start = acc.locked_at if acc.locked_at else now
                acc.status = 'LOCKED'
                acc.locked_at = start
                acc.unblock_at = start + timedelta(hours=hours)
                acc.cooldown_hours = hours
                acc.cooldown_raw = f'{int(hours)}h'
                self._save()
        self._notify()

    def add_account(self, email: str):
        with self._lock:
            if email not in self._accounts:
                self._accounts[email] = AccountStatus(email=email)
                if email not in self._order:
                    self._order.append(email)
                self._save()
        self._notify()

    def remove_account(self, email: str):
        with self._lock:
            self._accounts.pop(email, None)
            if email in self._order:
                self._order.remove(email)
            self._save()
        self._notify()

    def ensure_tracked(self, email: str):
        with self._lock:
            if email not in self._accounts:
                self._accounts[email] = AccountStatus(email=email)
                if email not in self._order:
                    self._order.append(email)
                self._save()
                self._notify()

    # ── queries ────────────────────────────────────────────────────
    def get_accounts(self) -> List[AccountStatus]:
        with self._lock:
            res = []
            for e in self._order:
                if e in self._accounts:
                    res.append(self._accounts[e])
            for e, acc in self._accounts.items():
                if e not in self._order:
                    res.append(acc)
            return res

    def tray_status(self) -> str:
        """
        Calculates status icon based on available (unlocked) accounts:
        - available > 1  -> 'all_ok' (Green)
        - available == 1 -> 'some_locked' (Orange)
        - available == 0 -> 'all_locked' (Red)
        """
        with self._lock:
            if not self._accounts:
                return 'empty'
            available = sum(1 for a in self._accounts.values() if not a.is_locked())
            if available > 1:
                return 'all_ok'
            elif available == 1:
                return 'some_locked'
            else:
                return 'all_locked'
