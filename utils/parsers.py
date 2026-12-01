"""Regex parsers for Antigravity log lines."""

import re
from datetime import datetime, timedelta
from typing import Optional

QUOTA_PATTERN = re.compile(
    r'RESOURCE_EXHAUSTED.*?Resets\s+in\s+(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?'
)

GLOG_TS_PATTERN = re.compile(
    r'[IWEF](\d{2})(\d{2})\s+(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?'
)


def parse_log_timestamp(
    line: str,
    reference_now: Optional[datetime] = None,
) -> Optional[datetime]:
    """Extract local glog timestamp (e.g. ``I1201 23:27:47.282369``) as datetime."""
    match = GLOG_TS_PATTERN.search(line)
    if not match:
        return None
    ref = reference_now or datetime.now()
    month = int(match.group(1))
    day = int(match.group(2))
    hour = int(match.group(3))
    minute = int(match.group(4))
    second = int(match.group(5))
    frac = match.group(6) or '0'
    microsecond = int(frac.ljust(6, '0')[:6])

    for year in (ref.year, ref.year - 1, ref.year + 1):
        try:
            candidate = datetime(year, month, day, hour, minute, second, microsecond)
        except ValueError:
            continue
        if abs((candidate - ref).days) <= 180:
            return candidate
    return None


def parse_quota_line(line: str) -> Optional[str]:
    """Extract cooldown string from a RESOURCE_EXHAUSTED log line.

    Returns e.g. ``'116h10m43s'`` or ``None``.
    """
    match = QUOTA_PATTERN.search(line)
    if not match:
        return None
    h, m, s = match.group(1), match.group(2), match.group(3)
    parts: list[str] = []
    if h:
        parts.append(f'{h}h')
    if m:
        parts.append(f'{m}m')
    if s:
        parts.append(f'{s}s')
    return ''.join(parts) if parts else None


def parse_cooldown_to_seconds(cooldown_raw: str) -> int:
    """Parse ``'116h10m43s'`` → total seconds."""
    hours = minutes = seconds = 0
    h_m = re.search(r'(\d+)h', cooldown_raw)
    m_m = re.search(r'(\d+)m', cooldown_raw)
    s_m = re.search(r'(\d+)s', cooldown_raw)
    if h_m:
        hours = int(h_m.group(1))
    if m_m:
        minutes = int(m_m.group(1))
    if s_m:
        seconds = int(s_m.group(1))
    return hours * 3600 + minutes * 60 + seconds


def format_remaining(total_seconds: int) -> str:
    """Format seconds → ``'4d 1h 24m'`` / ``'2h 4m'`` / ``'14m'`` / ``'<1m'`` / ``'Ready'``."""
    if total_seconds <= 0:
        return 'Ready'
    if total_seconds < 60:
        return '<1m'
    days = total_seconds // 86400
    rem = total_seconds % 86400
    hours = rem // 3600
    mins = (rem % 3600) // 60

    parts = []
    if days > 0:
        parts.append(f'{days}d')
    if hours > 0 or days > 0:
        parts.append(f'{hours}h')
    parts.append(f'{mins}m')
    return ' '.join(parts)
