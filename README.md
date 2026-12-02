# 🛡️ Anti Monitor

**Anti Monitor** is a lightweight, event-driven Windows background utility with system tray integration that monitors Google account quotas and rate limits in **Antigravity**.

When working across multiple Google accounts in Antigravity, hitting quota exhaustion (`RESOURCE_EXHAUSTED`) can interrupt your workflow. Anti Monitor automatically tracks the active account, listens to Antigravity logs via Windows OS filesystem events, displays real-time cooldown timers, attributes quota hits accurately by timestamp even across rapid account switches, and alerts you via dynamic tray icon colors.

---

## ✨ Features

- **🔕 Stealth System Tray Operation**:
  - Runs quietly in the Windows notification area (System Tray).
  - Dynamic tray icon color based on Antigravity state and available (unlocked) accounts:
    - 🟢 **Green**: Antigravity is running and **more than 1** account is available.
    - 🟠 **Orange**: Antigravity is running and **exactly 1** account is available (warning threshold).
    - 🔴 **Red**: Antigravity is running and **0** accounts are available (all in cooldown).
    - ⚪ **Grey**: Antigravity is not running (power-saving deep sleep mode).
  - Asynchronous tray updates (`TrayUpdater` thread) prevent `Shell_NotifyIconW` calls from stalling the UI.
  - Tray tooltip and submenu show live status, active user, and per-account remaining cooldown.

- **🔒 100% Non-Blocking Safe Read (Zero File Locks)**:
  - Uses native Windows API file sharing flags (`FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE`).
  - **Never locks Antigravity log files or storage configs**. Antigravity can write, rotate, or delete logs without interference or permission errors.

- **⚡ Event-Driven & Ultra-Low Resource Usage**:
  - Powered by Win32 overlapped `ReadDirectoryChangesW` watchers instead of tight polling loops.
  - **0.00% CPU** when idle in tray; minimal memory footprint.
  - `app_storage.json` reads are cached by `(st_mtime_ns, st_size)` to skip redundant JSON parsing.
  - Incremental tail reading (`seek`) processes only newly appended bytes from `language_server.log`, with `st_ctime_ns` detection for log rotation.

- **🎯 Timestamp-Correlated Quota Attribution**:
  - Parses exact microsecond glog timestamps (`I1201 23:27:47.282369`) from `RESOURCE_EXHAUSTED` log entries.
  - Correlates each quota hit against an in-memory timestamped history of account switches (`st_mtime_ns` of `app_storage.json`), ensuring the exhausted account is locked accurately even if you switch accounts during cooldown or before detection activates.

- **📊 Responsive Squared Dark UI**:
  - Aesthetic squared dark theme (`corner_radius=0`) matching Antigravity's look and feel.
  - Highlights currently signed-in account with an **`ACTIVE`** badge (synced with `agy.onboarding.lastLoginUsername`, with fallback to `jetski.onboarding.lastLoginUsername`).
  - Pre-built in-window modal overlay for instant, zero-lag lock/remove actions without spawning separate OS dialog windows.
  - Cached row rendering avoids redrawing unchanged account cards.
  - Controls per account: **▲ / ▼** (reorder), **Lock / Free** (manual cooldown / early unlock), and **✕** (remove).

- **🚀 Windows Task Manager Autostart**:
  - Registers cleanly in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` and `StartupApproved\Run`.
  - Appears natively in the Windows 10/11 Task Manager **Startup** tab with proper enabled/disabled status.

---

## ⚙️ Application States, Checks & Transitions

Anti Monitor operates along two independent dimensions: **Antigravity Process State** (`Not Running` vs `Running`) and **UI Visibility State** (`Hidden in Tray` vs `Open Window`).

### 1. Operational States

| State | Antigravity | Window | Behavior & Active Checks | Resource Profile |
| :--- | :--- | :--- | :--- | :--- |
| **Deep Sleep (Default)** | Not running | Hidden in tray | • `LogWatcher` is suspended on `Event.wait()` (**0 disk/CPU activity**).<br>• `ProcessDetector` sleeps on `ReadDirectoryChangesW` (`%APPDATA%\Antigravity`) with a **60s** safety timeout.<br>• UI loop runs with `10,000 ms` busy-wait interval; `refresh()` is skipped.<br>• **60s** expiration timer runs **only if at least 1 account is locked** (0 timers when all accounts are available). | ~0.00% CPU |
| **Active Background** | Running | Hidden in tray | • `LogWatcher` watches `%APPDATA%\Antigravity\logs` via `ReadDirectoryChangesW` with a **2s** bounded timeout fallback (catches both instant NTFS events and buffered open-handle writes within ≤2s).<br>• `ProcessDetector` watches `%APPDATA%\Antigravity` for `app_storage.json` (account switches) and `lockfile`/`Preferences`, plus **60s** process check.<br>• **60s** expiration timer runs **only if ≥1 account is locked**.<br>• UI `refresh()` is skipped. | ~0.00% CPU idle |
| **Interactive (Idle IDE)** | Not running | Open | • Same background checks as **Deep Sleep**.<br>• UI switches `_tkinter` busy-wait interval to **15 ms** for instant button/scroll response.<br>• **60s** timer refreshes countdown labels (cached rows skip unchanged redraws). | 0% idle, snappy UI |
| **Interactive (Active IDE)** | Running | Open | • Same background watchers as **Active Background**.<br>• UI busy-wait interval is **15 ms**.<br>• Any quota hit, account switch, or **60s** timer immediately updates visible cards and `TrayUpdater`. | < 0.1% on updates |

---

### 2. State Transitions

```text
  [Antigravity Closed] ──(lockfile / Preferences / app_storage.json touched OR 60s check)──► [Antigravity Running]
          ▲                                                                                            │
          └──────(lockfile / Preferences change OR 60s CreateToolhelp32Snapshot == False)──────────────┘

  [Hidden in Tray (10s busy-wait)] ──(Tray Left-Click / "Show / Hide")──► [Open Window (15ms busy-wait)]
          ▲                                                                              │
          └──────────────────────(Window Close "X" / "Show / Hide")──────────────────────┘
```

| Transition | Trigger Type | Exact Condition |
| :--- | :--- | :--- |
| **Not Running → Running** | **Event-driven** *(primary)* + **60s timer** *(fallback)* | Touching `lockfile`, `Preferences`, or `app_storage.json` in `%APPDATA%\Antigravity` wakes `ProcessDetector` (`60 ms` settle); verified via Win32 `CreateToolhelp32Snapshot` (`Antigravity.exe`). Immediately syncs `check_active_account()` and activates `LogWatcher`. |
| **Running → Not Running** | **Event-driven** *(if files change)* + **60s timer** *(guaranteed)* | Deletion/modification of `lockfile` or `Preferences`, or next `60s` snapshot when no `Antigravity.exe` process exists (handles crashes where `lockfile` stays on disk). Deactivates `LogWatcher` back into deep sleep and sets tray icon to Grey. |
| **Hidden → Open Window** | **User action** | Left-clicking tray icon or selecting **Show / Hide**. Sets `_tkinter` busy-wait to `15 ms`, expires any due locks (`tick()`), syncs `check_active_account()` (cached) & autostart state, shows window, and ensures the `60s` UI timer is active. |
| **Open Window → Hidden** | **User action** | Clicking window close (`X`) or **Show / Hide**. Closes any open modal overlay, calls `withdraw()` (never destroys widgets), and restores `10,000 ms` busy-wait. |

---

### 3. Background Checks Schedule

| Check / Worker | Trigger Mechanism | Interval / Cooldown | What It Does |
| :--- | :--- | :--- | :--- |
| **Process detection** (`ProcessDetector`) | **Event-driven** (`ReadDirectoryChangesW` on `lockfile`, `Preferences`, `app_storage.json`) + **Timer fallback** | Instant (`60 ms` settle + `1s` burst cooldown) / **60 s** max timeout | Runs Win32 `CreateToolhelp32Snapshot` (~11 ms) to verify `Antigravity.exe` state. |
| **Active account tracking** (`Controller.check_active_account`) | **Event-driven** (`app_storage.json` change) + **Window open** + **Process start** *(+ 60s fallback only if watcher unavailable)* | Instant (`60 ms` settle + `1s` cooldown) | Checks `(st_mtime_ns, st_size)` (~0.06 ms); parses `app_storage.json` only on actual change, updates `_account_history`, saves `last_active_email`, refreshes UI/tray. |
| **Quota log watching** (`LogWatcher`) | **Event-driven** (`ReadDirectoryChangesW` on `language_server.log`) + **2s timeout fallback** *(active only when IDE runs)* | Instant on NTFS notify, or **≤ 2.0 s** on buffered writes (`2.0 s` burst cooldown) | Ignores `main.log` noise; detects truncation or `st_ctime_ns` log rotation; reads only newly appended bytes via `CreateFileW` (`FILE_SHARE_ALL`); extracts `RESOURCE_EXHAUSTED` cooldown & glog timestamp. |
| **Cooldown expiration** (`Controller.tick`) | **Conditional timer** (`MainWindow._schedule_tick`) | **60 s** *(only while window is open OR ≥1 account is locked)* | Unlocks expired accounts (`unblock_at <= now`) in memory and refreshes visible window. |
| **Tray icon / menu refresh** (`TrayUpdater`) | **Event-driven** (`threading.Event` via `request_update()`) | On state change only (`0%` CPU wait) | Updates icon color, tooltip, and menu only when their cached signatures actually change (off the UI thread). |

---

## 📦 Installation

> [!NOTE]
> Compiled binaries (`dist/`, `build/`, `installer_output/`) and local user data (`accounts_status.json`) are excluded via `.gitignore` and are **not** stored in the Git repository. You can either run directly from source or build the installer locally.

### Option 1: Run from Source (Directly from GitHub)
```bash
# Clone the repository
git clone https://github.com/amt0r/anti-monitor.git
cd anti-monitor

# Install dependencies
pip install -r requirements.txt

# Launch application
python main.py
```

### Option 2: Build & Install via Windows Setup (`.exe`)
1. Clone the repository and build locally with `build.bat` (or download a packaged `AntiMonitor_Setup_*.exe` from **GitHub Releases**, if available).
2. Run the generated installer: `installer_output\AntiMonitor_Setup_1.0.6.exe`.
3. Choose whether to enable **"Start with Windows"**.
4. Once installed, Anti Monitor starts in the system tray near your system clock.

> **Upgrading:** You do not need to uninstall an older version first—running a newer installer upgrades in place while preserving your tracked accounts in `%APPDATA%\AntiMonitor\accounts_status.json`.

---

## 🛠️ Building Locally

### Requirements
- Windows 10 / 11
- Python 3.10+ (`pip install -r requirements.txt`)
- [Inno Setup 6](https://jrsoftware.org/isdl.php) *(optional—required only if you want `build.bat` to compile the setup `.exe`)*

### One-Click Build
Run from the repository root:
```cmd
build.bat
```
Locally (in git-ignored folders), this script will:
1. Install runtime dependencies from `requirements.txt` and `pyinstaller`.
2. Verify `icon.ico` exists (generating it via `assets\generate_icon.py` if missing).
3. Build the standalone executable package in `dist\Anti Monitor\Anti Monitor.exe`.
4. If Inno Setup 6 (`ISCC.exe`) is installed, compile `installer_output\AntiMonitor_Setup_1.0.6.exe`.

---

## 📂 Repository Structure

Files tracked in the GitHub repository:

```text
anti-monitor/
├── assets/
│   └── generate_icon.py    # Icon generator script
├── core/
│   ├── controller.py       # State coordinator, account history & timestamp correlation
│   ├── log_watcher.py      # Event-driven ReadDirectoryChangesW log tailing & quota detection
│   └── process_detector.py # Win32 snapshot process check + app_storage.json watcher
├── models/
│   └── account.py          # AccountStatus data model & ISO 8601 serialization
├── storage/
│   └── json_store.py       # Atomic, thread-safe JSON read/write for user data
├── ui/
│   └── main_window.py      # CustomTkinter squared dark dashboard & in-window modal overlay
├── utils/
│   ├── autostart.py        # Windows Registry StartupApproved integration
│   ├── constants.py        # Paths, timing intervals & styling colors
│   ├── dir_watcher.py      # Shared Win32 overlapped ReadDirectoryChangesW helper
│   ├── parsers.py          # Quota regex, glog timestamp parsing & duration formatters
│   └── safe_io.py          # Win32 non-blocking file I/O primitives
├── .gitignore              # Excludes build/, dist/, installer_output/, *.spec, accounts_status.json
├── LICENSE                 # MIT License
├── README.md               # Documentation
├── build.bat               # Automated PyInstaller + Inno Setup build script
├── icon.ico                # Application icon
├── installer.iss           # Inno Setup installation compiler script
├── main.py                 # Application entrypoint & lifecycle wiring
├── requirements.txt        # Python dependencies
└── tray_icon.py            # System tray icon & async TrayUpdater worker
```

---

## ⚙️ Data Storage

- **Installed `.exe` (`sys.frozen`):** stores tracked accounts and preferences in `%APPDATA%\AntiMonitor\accounts_status.json`.
- **Running from source (`python main.py`):** stores `accounts_status.json` in the repository root (ignored by `.gitignore`).

Your data is completely decoupled from program binaries, ensuring that updates and re-installations never overwrite your account configurations.

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
