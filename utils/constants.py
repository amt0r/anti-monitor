"""Constants and configuration for Anti Monitor."""

import os
import sys
from pathlib import Path

# ── Antigravity paths (READ-ONLY) ──────────────────────────────────
APPDATA = os.environ.get('APPDATA', '')
ANTIGRAVITY_DIR = Path(APPDATA) / 'Antigravity'
APP_STORAGE_PATH = ANTIGRAVITY_DIR / 'app_storage.json'
LOG_PATH = ANTIGRAVITY_DIR / 'logs' / 'language_server.log'

# ── Anti Monitor data directory ────────────────────────────────────
def get_data_dir() -> Path:
    """Return data directory. Uses APPDATA when running as installed exe."""
    if getattr(sys, 'frozen', False):
        d = Path(APPDATA) / 'AntiMonitor'
    else:
        d = Path(__file__).resolve().parent.parent
    d.mkdir(parents=True, exist_ok=True)
    return d

DATA_DIR = get_data_dir()
DATA_FILE = DATA_DIR / 'accounts_status.json'

# ── Process detection ──────────────────────────────────────────────
ANTIGRAVITY_PROCESS = 'Antigravity.exe'

# ── Timing (seconds) ──────────────────────────────────────────────
LOG_POLL_INTERVAL = 2.0
PROCESS_CHECK_INTERVAL = 60.0        # 1 minute fallback between process checks
TIMER_TICK_MS = 60_000               # 1 minute in ms (for UI after())
STORAGE_POLL_INTERVAL = 5.0
BG_BUSY_WAIT_MS = 10_000             # 10 seconds busy-wait interval in background
FG_BUSY_WAIT_MS = 15                 # 15 ms when UI is active

# ── UI Colors (Dark Theme, grey accent) ───────────────────────────
COLORS = {
    'bg_primary':     '#1a1a1a',
    'bg_secondary':   '#2d2d2d',
    'bg_tertiary':    '#252525',
    'bg_hover':       '#3a3a3a',
    'accent':         '#808080',
    'accent_light':   '#a0a0a0',
    'text_primary':   '#e0e0e0',
    'text_secondary': '#999999',
    'text_dim':       '#666666',
    'status_green':   '#4caf50',
    'status_red':     '#f44336',
    'status_yellow':  '#ff9800',
    'status_gray':    '#555555',
    'border':         '#404040',
    'progress_bg':    '#333333',
}

# ── App info ──────────────────────────────────────────────────────
APP_NAME = 'Anti Monitor'
APP_VERSION = '1.0.5'
AUTOSTART_REG_NAME = 'AntiMonitor'
