"""
Anti Monitor – entry point.

Tray application that monitors Antigravity quota limits.
Read-only: never writes to or blocks Antigravity files.
"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

# ── Make package imports work when running as script ───────────────
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from utils.constants import (
    APP_NAME,
    ANTIGRAVITY_PROCESS,
    DATA_FILE,
    PROCESS_CHECK_INTERVAL,
)
from storage.json_store import JsonStore
from core.controller import Controller
from core.log_watcher import LogWatcher
from core.process_detector import ProcessDetector
from tray_icon import TrayIcon
from ui.main_window import MainWindow


def main():
    store = JsonStore(DATA_FILE)
    controller = Controller(store)

    # ── Background workers ─────────────────────────────────────────
    log_watcher = LogWatcher(on_quota_exhausted=controller.on_quota_exhausted)

    def on_process_change(running: bool):
        controller.antigravity_running = running
        if running:
            controller.check_active_account()
            log_watcher.activate()
        else:
            log_watcher.deactivate()
        try:
            app.after(0, app.refresh)
            tray.request_update()
        except Exception:
            pass

    proc_detector = ProcessDetector(
        ANTIGRAVITY_PROCESS,
        PROCESS_CHECK_INTERVAL,
        on_process_change,
        on_storage_change=controller.check_active_account,
    )

    # ── UI ─────────────────────────────────────────────────────────
    app = MainWindow(controller)

    def ui_update():
        """Thread-safe UI refresh – schedule on main thread."""
        try:
            if threading.current_thread() is not threading.main_thread():
                def _on_main():
                    if app.state() != 'withdrawn':
                        app.refresh()
                    app.ensure_tick_scheduled()
                app.after(0, _on_main)
            tray.request_update()
        except Exception:
            pass

    controller.set_ui_callback(ui_update)

    # ── Tray ───────────────────────────────────────────────────────
    def on_tray_show():
        app.after(0, app.toggle)

    def on_tray_quit():
        log_watcher.stop()
        proc_detector.stop()
        tray.stop()
        app.after(0, app.destroy)

    tray = TrayIcon(controller, on_show=on_tray_show, on_quit=on_tray_quit)
    tray.start()

    # Initial check
    proc_detector.start()
    log_watcher.start()
    tray.request_update()

    try:
        app.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        log_watcher.stop()
        proc_detector.stop()
        tray.stop()


if __name__ == '__main__':
    main()
