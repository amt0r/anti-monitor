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
                 on_remove: Callable[[str], None],
                 on_move_up: Callable[[str], None],
                 on_move_down: Callable[[str], None]):
        super().__init__(master, fg_color=COLORS['bg_secondary'],
                         corner_radius=0, height=56)
        self.pack_propagate(False)
        self._email = account.email
        self._on_toggle = on_toggle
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

        self._btn_remove = ctk.CTkButton(
            self._btn_frame, text='✕', width=26, height=26,
            font=('Segoe UI', 11),
            fg_color='#333333', hover_color='#b71c1c',
            corner_radius=0,
            command=lambda: self._on_remove(self._email),
        )
        self._btn_remove.pack(side='left', padx=(4, 0))

        self._last_render_state = None
        self.update_data(account, is_active_in_antigravity)

    def update_data(self, account: AccountStatus, is_active: bool):
        """Update row contents in-place without redundant widget redraws."""
        self._email = account.email
        locked = account.is_locked()

        if locked:
            rem = account.remaining_seconds()
            color = COLORS['status_yellow'] if rem < 7200 else COLORS['status_red']
            sub = f'{format_remaining(rem)} left'
            if account.unblock_at:
                sub += f'  ·  resets {account.unblock_at.strftime("%b %d, %H:%M")}'
            sub_color = '#ff8a80' if rem >= 7200 else COLORS['status_yellow']
        else:
            color = COLORS['status_green']
            sub = ''
            sub_color = ''

        render_state = (account.email, is_active, locked, color, sub, sub_color)
        if render_state == self._last_render_state:
            return
        self._last_render_state = render_state

        if self._lbl_email.cget('text') != account.email:
            self._lbl_email.configure(text=account.email)

        # Active badge
        if is_active:
            if not self._badge_active.winfo_ismapped():
                self._badge_active.pack(side='left', padx=8)
        else:
            if self._badge_active.winfo_ismapped():
                self._badge_active.pack_forget()

        # Status strip & action button & sub-text
        if locked:
            self._strip.configure(fg_color=color)
            self._lbl_sub.configure(text=sub, text_color=sub_color)
            if not self._lbl_sub.winfo_ismapped():
                self._lbl_sub.pack(fill='x', pady=(1, 0))

            self._btn_toggle.configure(
                text='Free',
                fg_color=COLORS['status_green'],
                hover_color='#2e7d32',
            )
        else:
            self._strip.configure(fg_color=color)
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
        self._tick_job: Optional[str] = None

        # ── window setup ───────────────────────────────────────────
        self.title(f'{APP_NAME} v{APP_VERSION}')
        self.geometry('700x500')
        self.minsize(540, 360)
        self.configure(fg_color=COLORS['bg_primary'], corner_radius=0)
        self.protocol('WM_DELETE_WINDOW', self._on_close)

        self._build_ui()

        # Start hidden in tray
        self.withdraw()
        self.ensure_tick_scheduled()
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

        self._last_status_text = ''
        self._last_autostart_val = self._autostart_var.get()
        self._build_modal_overlay()
        self.refresh()

    def _build_modal_overlay(self):
        """Pre-built in-window squared dialog overlay (avoids OS Toplevel delays)."""
        self._modal_active = False
        self._modal_on_submit: Optional[Callable[[str], None]] = None

        self._modal_backdrop = ctk.CTkFrame(
            self, fg_color='#141414', corner_radius=0,
        )
        self._modal_backdrop.bind('<Button-1>', lambda _e: self._close_modal())

        self._modal_card = ctk.CTkFrame(
            self._modal_backdrop,
            fg_color=COLORS['bg_secondary'],
            border_width=1,
            border_color='#606060',
            corner_radius=0,
            width=360,
        )
        self._modal_card.place(relx=0.5, rely=0.5, anchor='center')
        # Prevent clicks inside the card from triggering backdrop close
        self._modal_card.bind('<Button-1>', lambda _e: 'break')

        self._modal_title = ctk.CTkLabel(
            self._modal_card, text='',
            font=('Segoe UI', 13, 'bold'),
            text_color=COLORS['text_primary'],
            anchor='w',
        )
        self._modal_title.pack(fill='x', padx=18, pady=(14, 6))

        self._modal_prompt = ctk.CTkLabel(
            self._modal_card, text='',
            font=('Segoe UI', 11),
            text_color=COLORS['text_secondary'],
            justify='left', anchor='w', wraplength=320,
        )
        self._modal_prompt.pack(fill='x', padx=18, pady=(0, 10))

        self._modal_entry = ctk.CTkEntry(
            self._modal_card,
            width=324, height=32,
            fg_color=COLORS['bg_primary'],
            border_color='#505050',
            text_color=COLORS['text_primary'],
            font=('Segoe UI', 12),
            corner_radius=0,
        )
        self._modal_entry.pack(fill='x', padx=18, pady=(0, 14))
        self._modal_entry.bind('<Return>', lambda _e: self._submit_modal())
        self._modal_entry.bind('<Escape>', lambda _e: self._close_modal())

        btn_row = ctk.CTkFrame(self._modal_card, fg_color='transparent', corner_radius=0)
        btn_row.pack(fill='x', padx=18, pady=(0, 16))

        self._modal_btn_cancel = ctk.CTkButton(
            btn_row, text='Cancel', width=90, height=28,
            font=('Segoe UI', 11),
            fg_color='#404040', hover_color='#555555',
            corner_radius=0,
            command=self._close_modal,
        )
        self._modal_btn_cancel.pack(side='right', padx=(8, 0))

        self._modal_btn_ok = ctk.CTkButton(
            btn_row, text='Confirm', width=90, height=28,
            font=('Segoe UI', 11, 'bold'),
            fg_color='#c62828', hover_color='#b71c1c',
            corner_radius=0,
            command=self._submit_modal,
        )
        self._modal_btn_ok.pack(side='right')

        self.bind('<Escape>', self._on_escape_key)

    def _on_escape_key(self, _event=None):
        if self._modal_active:
            self._close_modal()

    def _open_modal(self, title: str, prompt: str, initial_value: str,
                    confirm_text: str, on_submit: Callable[[str], None],
                    select_all: bool = False):
        self._modal_on_submit = on_submit
        self._modal_title.configure(text=title)
        self._modal_prompt.configure(text=prompt)
        self._modal_btn_ok.configure(text=confirm_text)

        self._modal_entry.delete(0, 'end')
        if initial_value:
            self._modal_entry.insert(0, initial_value)
            if select_all:
                self._modal_entry.select_range(0, 'end')

        self._modal_active = True
        self._modal_backdrop.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._modal_backdrop.lift()
        self._modal_entry.focus_set()

    def _submit_modal(self):
        if not self._modal_active:
            return
        val = self._modal_entry.get()
        cb = self._modal_on_submit
        self._close_modal()
        if cb is not None:
            cb(val)

    def _close_modal(self):
        if not self._modal_active:
            return
        self._modal_active = False
        self._modal_on_submit = None
        self._modal_backdrop.place_forget()
        self.focus_set()
        self._sync_hover_under_pointer()

    def _sync_hover_under_pointer(self):
        """Ensure the button currently under the pointer immediately accepts clicks."""
        self.update_idletasks()
        x, y = self.winfo_pointerxy()
        w = self.winfo_containing(x, y)
        while w is not None and w is not self:
            if isinstance(w, ctk.CTkButton):
                if not w._mouse_inside:
                    w._on_enter()
                break
            w = getattr(w, 'master', None)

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
        status_text = f'{ag_status}{active_str}'
        if status_text != self._last_status_text:
            self._lbl_status.configure(text=status_text)
            self._last_status_text = status_text

        self._lbl_time.configure(
            text=f'Updated: {datetime.now().strftime("%H:%M:%S")}')

    def _sync_autostart_switch(self):
        autostart_enabled = autostart.is_enabled_in_task_manager()
        if autostart_enabled != self._last_autostart_val:
            self._autostart_var.set(autostart_enabled)
            self._last_autostart_val = autostart_enabled

    def _is_visible(self) -> bool:
        return self.state() != 'withdrawn' and bool(self.winfo_viewable() or self.winfo_ismapped())

    def ensure_tick_scheduled(self):
        """Run the 60s expiration/refresh timer only when window is open or an account is locked."""
        if self._tick_job is None and (self._is_visible() or self._ctrl.has_locked_accounts()):
            self._tick_job = self.after(TIMER_TICK_MS, self._schedule_tick)

    # ── periodic tick (only updates timers in-place) ───────────────
    def _schedule_tick(self):
        self._tick_job = None
        self._ctrl.tick()
        if self._is_visible():
            self.refresh()
        self.ensure_tick_scheduled()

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
            self.refresh()
        else:
            self._ask_hours(email, 'Lock Account',
                            f'Hours until quota resets for\n{email}:',
                            default_val='120',
                            callback=self._ctrl.manual_lock)

    def _on_remove(self, email: str):
        def _confirm_remove(ans: str):
            if ans and ans.strip().lower() in ('yes', 'y'):
                self._ctrl.remove_account(email)
                self.refresh()
                self._sync_hover_under_pointer()

        self._open_modal(
            title='Remove Account',
            prompt=f'Type "yes" to remove:\n{email}',
            initial_value='',
            confirm_text='Remove',
            on_submit=_confirm_remove,
        )

    def _ask_hours(self, email: str, title: str, prompt: str,
                   default_val: str, callback: Callable):
        def _confirm_hours(val: str):
            raw = val.strip() or default_val
            try:
                hours = float(raw)
                if hours > 0:
                    callback(email, hours)
                    self.refresh()
                    self.ensure_tick_scheduled()
                    self._sync_hover_under_pointer()
            except ValueError:
                pass

        self._open_modal(
            title=title,
            prompt=f'{prompt} (default: {default_val})',
            initial_value=default_val,
            confirm_text='Lock',
            on_submit=_confirm_hours,
            select_all=True,
        )

    # ── show / hide ────────────────────────────────────────────────
    def show(self):
        try:
            import _tkinter
            _tkinter.setbusywaitinterval(FG_BUSY_WAIT_MS)
        except Exception:
            pass
        self._ctrl.tick()
        self._ctrl.check_active_account()
        self._sync_autostart_switch()
        self.deiconify()
        self.refresh()
        self.ensure_tick_scheduled()
        self.lift()
        self.focus_force()

    def hide(self):
        self._close_modal()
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
