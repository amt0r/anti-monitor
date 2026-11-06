"""Account data model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class AccountStatus:
    email: str
    status: str = 'AVAILABLE'            # LOCKED | AVAILABLE
    cooldown_raw: Optional[str] = None
    locked_at: Optional[datetime] = None
    unblock_at: Optional[datetime] = None
    cooldown_hours: float = 120.0
    notes: str = ''

    # ── helpers ────────────────────────────────────────────────────
    def is_locked(self) -> bool:
        return self.status == 'LOCKED'

    def remaining_seconds(self) -> int:
        if not self.unblock_at or not self.is_locked():
            return 0
        unblock = self.unblock_at.replace(tzinfo=None) if self.unblock_at.tzinfo else self.unblock_at
        delta = (unblock - datetime.now()).total_seconds()
        return max(0, int(delta))

    def recovery_percent(self) -> float:
        if not self.locked_at or not self.unblock_at or not self.is_locked():
            return 100.0
        now_ts = datetime.now().timestamp()
        locked = self.locked_at.replace(tzinfo=None) if self.locked_at.tzinfo else self.locked_at
        unblock = self.unblock_at.replace(tzinfo=None) if self.unblock_at.tzinfo else self.unblock_at
        total = unblock.timestamp() - locked.timestamp()
        if total <= 0:
            return 100.0
        elapsed = now_ts - locked.timestamp()
        return max(0.0, min(100.0, (elapsed / total) * 100))

    # ── serialisation ──────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            'status': self.status,
            'cooldown_raw': self.cooldown_raw,
            'locked_at': self.locked_at.isoformat() if self.locked_at else None,
            'unblock_at': self.unblock_at.isoformat() if self.unblock_at else None,
            'cooldown_hours': self.cooldown_hours,
            'notes': self.notes,
        }

    @classmethod
    def from_dict(cls, email: str, data: dict) -> AccountStatus:
        def _dt(val: Optional[str]) -> Optional[datetime]:
            if not val:
                return None
            try:
                dt = datetime.fromisoformat(val)
                return dt.replace(tzinfo=None) if dt.tzinfo else dt
            except (ValueError, TypeError):
                return None

        return cls(
            email=email,
            status=data.get('status', 'AVAILABLE'),
            cooldown_raw=data.get('cooldown_raw'),
            locked_at=_dt(data.get('locked_at')),
            unblock_at=_dt(data.get('unblock_at')),
            cooldown_hours=data.get('cooldown_hours', 120.0),
            notes=data.get('notes', ''),
        )
