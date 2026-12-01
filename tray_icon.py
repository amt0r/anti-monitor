"""System-tray icon using pystray + Pillow."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Callable

from PIL import Image, ImageDraw
import pystray

from utils import autostart
from utils.constants import APP_NAME, COLORS
from utils.parsers import format_remaining

if TYPE_CHECKING:
    from core.controller import Controller


def _make_icon(color: str, size: int = 64) -> Image.Image:
    """Draw a clean solid square status badge icon."""
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    c = color.lstrip('#')
    r, g, b = int(c[:2], 16), int(c[2:4], 16), int(c[4:6], 16)

    # Sharp squared background & border (corner_radius=0)
    draw.rectangle([0, 0, size - 1, size - 1], fill=(26, 26, 26, 255), outline=(90, 90, 90, 255), width=2)
    pad = 8
    draw.rectangle([pad, pad, size - pad - 1, size - pad - 1], fill=(r, g, b, 255))
    return img


ICONS = {
    'all_ok':      _make_icon(COLORS['status_green']),
    'some_locked': _make_icon(COLORS['status_yellow']),
    'all_locked':  _make_icon(COLORS['status_red']),
    'empty':       _make_icon(COLORS['status_gray']),
    'inactive':    _make_icon('#7e7e7e'),
}


class TrayIcon:
    """Runs pystray in a dedicated daemon thread with non-blocking updates."""

    def __init__(self, controller: 'Controller',
                 on_show: Callable[[], None],
                 on_quit: Callable[[], None]):
        self._ctrl = controller
        self._on_show = on_show
        self._on_quit = on_quit
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None
        self._update_thread: threading.Thread | None = None
        self._update_event = threading.Event()
        self._running = False
        self._last_icon_key: str | None = None
        self._last_title: str | None = None
        self._last_menu_sig = None

    def _build_menu(self):
        items = [
            pystray.MenuItem('Show / Hide', self._on_show, default=True),
            pystray.Menu.SEPARATOR,
        ]

        # Accounts submenu
        accs = self._ctrl.get_accounts()
        if accs:
            acc_items = []
            for a in accs:
                if a.is_locked():
                    rem = format_remaining(a.remaining_seconds())
                    label = f'[Locked] {a.email} ({rem})'
                else:
                    label = f'[Free] {a.email}'
                if a.email == self._ctrl.active_email:
                    label += ' [Active]'
                acc_items.append(pystray.MenuItem(label, lambda: None, enabled=False))
            items.append(pystray.MenuItem('Accounts', pystray.Menu(*acc_items)))
            items.append(pystray.Menu.SEPARATOR)

        def _toggle_autostart(icon, item):
            curr = autostart.is_enabled_in_task_manager()
            autostart.set_autostart(not curr)

        def _is_autostart_checked(item):
            return autostart.is_enabled_in_task_manager()

        items.append(
            pystray.MenuItem(
                'Autostart with Windows',
                _toggle_autostart,
                checked=_is_autostart_checked,
            )
        )
        items.append(pystray.Menu.SEPARATOR)
        items.append(pystray.MenuItem('Quit', self._on_quit))

        return pystray.Menu(*items)

    def start(self):
        self._running = True
        self._icon = pystray.Icon(
            APP_NAME,
            icon=ICONS['empty'],
            title=APP_NAME,
            menu=self._build_menu(),
        )
        self._thread = threading.Thread(
            target=self._icon.run, daemon=True, name='TrayIcon')
        self._thread.start()

        self._update_thread = threading.Thread(
            target=self._update_loop, daemon=True, name='TrayUpdater')
        self._update_thread.start()

    def request_update(self):
        """Non-blocking signal to refresh the tray icon in the background."""
        self._update_event.set()

    def _update_loop(self):
        while self._running:
            self._update_event.wait()
            self._update_event.clear()
            if not self._running:
                break
            try:
                self.update()
            except Exception:
                pass

    def update(self):
        if not self._icon:
            return

        if not self._ctrl.antigravity_running:
            key = 'inactive'
        else:
            key = self._ctrl.tray_status()

        if key != self._last_icon_key:
            self._icon.icon = ICONS.get(key, ICONS['empty'])
            self._last_icon_key = key

        accs = self._ctrl.get_accounts()
        locked = sum(1 for a in accs if a.is_locked())
        free = len(accs) - locked
        ag = 'Running' if self._ctrl.antigravity_running else 'Not running'
        active_email = self._ctrl.active_email
        active = f' | {active_email}' if active_email else ''
        title = f'{APP_NAME} ({ag}{active})\nAvailable: {free} | Locked: {locked}'
        if title != self._last_title:
            self._icon.title = title
            self._last_title = title

        menu_sig = (
            tuple(
                (a.email, a.status, format_remaining(a.remaining_seconds()) if a.is_locked() else '', a.email == active_email)
                for a in accs
            ),
            autostart.is_enabled_in_task_manager(),
        )
        if menu_sig != self._last_menu_sig:
            self._last_menu_sig = menu_sig
            try:
                self._icon.menu = self._build_menu()
            except Exception:
                pass

    def stop(self):
        self._running = False
        self._update_event.set()
        if self._icon:
            try:
                self._icon.stop()
            except Exception:
                pass
