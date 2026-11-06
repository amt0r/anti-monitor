"""Main application window – squared dark theme with grey accent."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from typing import TYPE_CHECKING, Callable, Dict, List, Optional

import customtkinter as ctk

from models.account import AccountStatus
from utils import autostart
from utils.constants import APP_NAME, APP_VERSION, BG_BUSY_WAIT_MS, COLORS, FG_BUSY_WAIT_MS, TIMER_TICK_MS
from utils.parsers import format_remaining

if TYPE_CHECKING:
    from core.controller import Controller

ctk.set_appearance_mode('dark')
ctk.set_default_color_theme('dark-blue')

# Suppress CustomTkinter's internal 30ms and 100ms background polling loops
try:
    from customtkinter.windows.widgets.appearance_mode.appearance_mode_tracker import AppearanceModeTracker
    from customtkinter.windows.widgets.scaling.scaling_tracker import ScalingTracker
    AppearanceModeTracker.update_loop_running = True
    ScalingTracker.update_loop_running = True
except Exception:
    pass


class AccountRow(ctk.CTkFrame):
    """Single account row inside the scrollable list (squared theme)."""

    def __init__(self, master, account: AccountStatus, *,
                 is_active_in_antigravity: bool,
                 on_toggle: Callable[[str], None],
                 on_edit: Callable[[str], None],
                 on_remove: Callable[[str], None],
                 on_move_up: Callable[[str], None],
                 on_move_down: Callable[[str], None]):
        super().__init__(master, fg_color=COLORS['bg_secondary'],
                         corner_radius=0, height=56)
        self.pack_propagate(False)
        self._email = account.email
        self._on_toggle = on_toggle
        self._on_edit = on_edit
        self._on_remove = on_remove
        self._on_move_up = on_move_up
        self._on_move_down = on_move_down

        # ── vertical status strip ──────────────────────────────────
        self._strip = ctk.CTkFrame(self, width=5, corner_radius=0, fg_color=COLORS['status_green'])
        self._strip.pack(side='left', fill='y')

        # ── info block ─────────────────────────────────────────────
        self._info = ctk.CTkFrame(self, fg_color='transparent', corner_radius=0)
        self._info.pack(side='left', fill='both', expand=True, padx=(12, 4), pady=4)

        self._title_row = ctk.CTkFrame(self._info, fg_color='transparent', corner_radius=0)
        self._title_row.pack(fill='x', anchor='w')

        self._lbl_email = ctk.CTkLabel(
            self._title_row, text=account.email,
            font=('Segoe UI', 13, 'bold'),
            text_color=COLORS['text_primary'], anchor='w')
        self._lbl_email.pack(side='left')

        self._badge_active = ctk.CTkLabel(
            self._title_row, text=' ACTIVE ',
            font=('Segoe UI', 9, 'bold'),
            fg_color='#383838', text_color='#90caf9',
            corner_radius=0)

        self._lbl_sub = ctk.CTkLabel(
            self._info, text='',
            font=('Segoe UI', 11),
            text_color='#ff8a80', anchor='w')

        # ── action buttons ─────────────────────────────────────────
        self._btn_frame = ctk.CTkFrame(self, fg_color='transparent', corner_radius=0)
        self._btn_frame.pack(side='right', padx=(4, 10))

        # Reorder buttons
        self._btn_up = ctk.CTkButton(
            self._btn_frame, text='▲', width=26, height=26,
            font=('Segoe UI', 9),
            fg_color='#383838', hover_color='#505050',
            corner_radius=0,
            command=lambda: self._on_move_up(self._email),
        )
        self._btn_up.pack(side='left', padx=1)

        self._btn_down = ctk.CTkButton(
            self._btn_frame, text='▼', width=26, height=26,
            font=('Segoe UI', 9),
            fg_color='#383838', hover_color='#505050',
            corner_radius=0,
            command=lambda: self._on_move_down(self._email),
        )
        self._btn_down.pack(side='left', padx=1)

        self._btn_toggle = ctk.CTkButton(
            self._btn_frame, text='Lock', width=58, height=26,
            font=('Segoe UI', 11, 'bold'),
            corner_radius=0,
            command=lambda: self._on_toggle(self._email),
        )
        self._btn_toggle.pack(side='left', padx=(6, 2))

        self._btn_edit = ctk.CTkButton(
            self._btn_frame, text='Hours', width=58, height=26,
            font=('Segoe UI', 11),
            fg_color='#404040', hover_color='#555555',
            corner_radius=0,
            command=lambda: self._on_edit(self._email),
        )
        self._btn_edit.pack(side='left', padx=2)

        self._btn_remove = ctk.CTkButton(
            self._btn_frame, text='✕', width=26, height=26,
            font=('Segoe UI', 11),
            fg_color='#333333', hover_color='#b71c1c',
            corner_radius=0,
            command=lambda: self._on_remove(self._email),
        )
        self._btn_remove.pack(side='left', padx=(4, 0))

        self.update_data(account, is_active_in_antigravity)

    def update_data(self, account: AccountStatus, is_active: bool):
        """Update row contents in-place without rebuilding widgets."""
        self._email = account.email
        self._lbl_email.configure(text=account.email)

        # Active badge
        if is_active:
            if not self._badge_active.winfo_ismapped():
                self._badge_active.pack(side='left', padx=8)
        else:
            if self._badge_active.winfo_ismapped():
                self._badge_active.pack_forget()

        # Status strip & action button & sub-text
        if account.is_locked():
            rem = account.remaining_seconds()
            color = COLORS['status_yellow'] if rem < 7200 else COLORS['status_red']
            self._strip.configure(fg_color=color)

            sub = f'{format_remaining(rem)} left'
            if account.unblock_at:
                sub += f'  ·  resets {account.unblock_at.strftime("%b %d, %H:%M")}'
            self._lbl_sub.configure(text=sub, text_color='#ff8a80' if rem >= 7200 else COLORS['status_yellow'])
            if not self._lbl_sub.winfo_ismapped():
                self._lbl_sub.pack(fill='x', pady=(1, 0))

            self._btn_toggle.configure(
                text='Free',
                fg_color=COLORS['status_green'],
                hover_color='#2e7d32',
            )
        else:
            self._strip.configure(fg_color=COLORS['status_green'])
            if self._lbl_sub.winfo_ismapped():
                self._lbl_sub.pack_forget()

            self._btn_toggle.configure(
                text='Lock',
                fg_color='#c62828',
                hover_color='#b71c1c',
            )


class MainWindow(ctk.CTk):
    """Top-level window shown/hidden from the tray icon."""

    def __init__(self, controller: 'Controller'):
        super().__init__()
        self._ctrl = controller
        self._rows: Dict[str, AccountRow] = {}

        # ── window setup ───────────────────────────────────────────
        self.title(f'{APP_NAME} v{APP_VERSION}')
        self.geometry('700x500')
        self.minsize(540, 360)
        self.configure(fg_color=COLORS['bg_primary'], corner_radius=0)
        self.protocol('WM_DELETE_WINDOW', self._on_close)

        self._build_ui()
        self._schedule_tick()

        # Start hidden in tray
        self.withdraw()
        try:
            import _tkinter
            _tkinter.setbusywaitinterval(BG_BUSY_WAIT_MS)
        except Exception:
            pass

    # ── UI construction ────────────────────────────────────
    def _build_ui(self):
        # Header (corner_radius=0)
        hdr = ctk.CTkFrame(self, fg_color=COLORS['bg_tertiary'],
                           corner_radius=0, height=48)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)

        title_lbl = ctk.CTkLabel(
            hdr, text=APP_NAME,
            font=('Segoe UI', 15, 'bold'),
            text_color=COLORS['text_primary'],
        )
        title_lbl.pack(side='left', padx=16)

        # Autostart switch in header (corner_radius=0)
        self._autostart_var = ctk.BooleanVar(value=autostart.is_enabled_in_task_manager())
        self._sw_autostart = ctk.CTkSwitch(
            hdr, text='Autostart',
            variable=self._autostart_var,
            font=('Segoe UI', 11),
            command=self._on_autostart_toggle,
            progress_color='#4caf50',
            button_color='#b0bec5',
            corner_radius=0,
        )
        self._sw_autostart.pack(side='right', padx=16)

        # Scrollable account list (corner_radius=0)
        self._scroll = ctk.CTkScrollableFrame(
            self, fg_color=COLORS['bg_primary'],
            corner_radius=0,
            scrollbar_button_color='#404040',
            scrollbar_button_hover_color='#555555',
        )
        self._scroll.pack(fill='both', expand=True, padx=4, pady=4)

        # Footer / status bar (corner_radius=0, no task manager link)
        self._footer = ctk.CTkFrame(self, fg_color=COLORS['bg_tertiary'],
                                    corner_radius=0, height=32)
        self._footer.pack(fill='x')
        self._footer.pack_propagate(False)

        self._lbl_status = ctk.CTkLabel(
            self._footer, text='',
            font=('Segoe UI', 10),
            text_color=COLORS['text_dim'],
        )
        self._lbl_status.pack(side='left', padx=12)

        self._lbl_time = ctk.CTkLabel(
            self._footer, text='',
            font=('Segoe UI', 10),
            text_color=COLORS['text_dim'],
        )
        self._lbl_time.pack(side='right', padx=12)

        self.refresh()

    # ── autostart toggle ───────────────────────────────────────────
    def _on_autostart_toggle(self):
        new_val = self._autostart_var.get()
        autostart.set_autostart(new_val)
        self._autostart_var.set(autostart.is_enabled_in_task_manager())

    # ── refresh (smart in-place update) ────────────────────────────
    def refresh(self):
        """Update existing rows in-place; only add/remove/reorder when needed."""
        if not self.winfo_ismapped() and not self.winfo_viewable() and self.state() == 'withdrawn':
            return
        accounts = self._ctrl.get_accounts()
        active_email = self._ctrl.active_email

        current_emails = [a.email for a in accounts]
        existing_emails = list(self._rows.keys())

        # Remove deleted accounts
        for email in existing_emails:
            if email not in current_emails:
                self._rows[email].destroy()
                del self._rows[email]

        # Check if re-packing is needed (order changed or new items added)
        order_changed = (list(self._rows.keys()) != current_emails)

        for acc in accounts:
            email = acc.email
            if email in self._rows:
                # Update in-place
                self._rows[email].update_data(acc, is_active=(email == active_email))
            else:
                # Create new row
                row = AccountRow(
                    self._scroll, acc,
                    is_active_in_antigravity=(email == active_email),
                    on_toggle=self._on_toggle,
                    on_edit=self._on_edit,
                    on_remove=self._on_remove,
                    on_move_up=self._on_move_up,
                    on_move_down=self._on_move_down,
                )
                self._rows[email] = row
                order_changed = True

        # Re-pack if order or set changed
        if order_changed:
            for email in current_emails:
                row = self._rows.get(email)
                if row:
                    row.pack_forget()
                    row.pack(fill='x', padx=4, pady=2)

        # Status bar
        ag_status = 'Antigravity: Running' if self._ctrl.antigravity_running else 'Antigravity: Not running'
        active_str = f' | Active: {active_email}' if active_email else ''
        self._lbl_status.configure(text=f'{ag_status}{active_str}')
        self._lbl_time.configure(
            text=f'Updated: {datetime.now().strftime("%H:%M:%S")}')

        self._autostart_var.set(autostart.is_enabled_in_task_manager())

    # ── periodic tick (only updates timers in-place) ───────────────
    def _schedule_tick(self):
        self._ctrl.tick()
        if self.state() != 'withdrawn' and (self.winfo_viewable() or self.winfo_ismapped()):
            self.refresh()
        self.after(TIMER_TICK_MS, self._schedule_tick)

    # ── callbacks ──────────────────────────────────────────────────
    def _on_move_up(self, email: str):
        self._ctrl.move_account_up(email)
        self.refresh()

    def _on_move_down(self, email: str):
        self._ctrl.move_account_down(email)
        self.refresh()

    def _on_toggle(self, email: str):
        accs = self._ctrl.get_accounts()
        acc = next((a for a in accs if a.email == email), None)
        if not acc:
            return
        if acc.is_locked():
            self._ctrl.manual_unlock(email)
        else:
            self._ask_hours(email, 'Lock Account',
                            f'Hours until quota resets for\n{email}:',
                            default_val='120',
                            callback=self._ctrl.manual_lock)
        self.refresh()

    def _on_edit(self, email: str):
        self._ask_hours(email, 'Edit Cooldown',
                        f'New cooldown in hours for\n{email}:',
                        default_val='120',
                        callback=self._ctrl.update_cooldown)

    def _on_remove(self, email: str):
        dlg = ctk.CTkInputDialog(
            text=f'Type "yes" to remove\n{email}',
            title='Remove Account',
        )
        ans = dlg.get_input()
        if ans and ans.strip().lower() in ('yes', 'y'):
            self._ctrl.remove_account(email)
            self.refresh()

    def _ask_hours(self, email: str, title: str, prompt: str,
                   default_val: str, callback: Callable):
        dlg = ctk.CTkInputDialog(text=f'{prompt}\n(default: {default_val})', title=title)
        val = dlg.get_input()
        if val is not None:
            val = val.strip() or default_val
            try:
                hours = float(val)
                if hours > 0:
                    callback(email, hours)
                    self.refresh()
            except ValueError:
                pass

    # ── show / hide ────────────────────────────────────────────────
    def show(self):
        try:
            import _tkinter
            _tkinter.setbusywaitinterval(FG_BUSY_WAIT_MS)
        except Exception:
            pass
        self.deiconify()
        self.refresh()
        self.lift()
        self.focus_force()

    def hide(self):
        self.withdraw()
        try:
            import _tkinter
            _tkinter.setbusywaitinterval(BG_BUSY_WAIT_MS)
        except Exception:
            pass

    def toggle(self):
        if self.state() == 'withdrawn' or not self.winfo_viewable():
            self.show()
        else:
            self.hide()

    def _on_close(self):
        self.hide()
