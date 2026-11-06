# 🛡️ Anti Monitor

**Anti Monitor** is a lightweight, background Windows utility with system tray integration that monitors Google account quotas and rate limits in **Antigravity**.

When working across multiple Google accounts in Antigravity, hitting quota exhaustion (`RESOURCE_EXHAUSTED`) can interrupt your workflow. Anti Monitor automatically tracks active accounts, watches Antigravity logs for quota resets, displays real-time cooldown timers, and alerts you via dynamic tray icon colors.

---

## ✨ Features

- **🔕 Stealth System Tray Operation**:
  - Runs quietly in the Windows notification area (System Tray).
  - Dynamic tray icon color based on account availability:
    - 🟢 **Green**: Multiple accounts available and ready to use.
    - 🟠 **Orange**: Exactly one account available (warning threshold).
    - 🔴 **Red**: All accounts exhausted / in cooldown.
    - ⚪ **Grey**: Antigravity is closed (power-saving deep sleep mode).
  - Tray tooltip shows live account status summary and active user.
  - Context menu with quick access to show/hide the window, toggle Windows autostart, and quit.

- **🔒 100% Non-Blocking Safe Read (Zero File Locks)**:
  - Uses native Windows API file sharing flags (`FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE`).
  - **Never locks Antigravity log files or storage configs**. Antigravity can write, rotate, or delete logs without interference or permission errors.

- **⚡ Ultra-Low Resource Usage**:
  - **Deep Sleep Mode**: When Antigravity is not running, polling sleeps with OS-level event waiting (0.00% CPU usage).
  - **Incremental Tail**: When active, only reads newly appended bytes from the end of the log file using file pointer seeking.
  - Average footprint: **< 0.1% CPU**, minimal memory usage.

- **📊 Sleek Dark UI**:
  - Aesthetic squared dark theme matching Antigravity's look and feel.
  - Highlights currently signed-in account with an **`ACTIVE`** badge (synced with `agy.onboarding.lastLoginUsername`).
  - Account cards show remaining cooldown, reset target time, and visual status indicators.
  - Reorder accounts with **▲ / ▼** buttons to maintain your preferred switching sequence.

- **⚙️ Manual Overrides**:
  - **Lock / Free**: Manually mark an account as exhausted or unlock early.
  - **Hours**: Adjust custom cooldown durations on the fly.
  - **Add / Remove**: Easily add new Google accounts or delete tracked entries.

- **🚀 Windows Task Manager Autostart**:
  - Registers cleanly in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` and `StartupApproved\Run`.
  - Appears natively in the Windows 10/11 Task Manager **Startup** tab with proper enabled/disabled status.

---

## 📦 Installation

### Option 1: Windows Installer (Recommended)
1. Run the installer from `installer_output\AntiMonitor_Setup_1.0.1.exe`.
2. Choose whether to enable "Start with Windows".
3. Once installed, Anti Monitor starts in the system tray near your system clock.

### Option 2: Run from Source
```bash
# Clone the repository
git clone https://github.com/amt0r/anti-monitor.git
cd anti-monitor

# Install dependencies
pip install -r requirements.txt

# Launch application
python main.py
```

---

## 🛠️ Building

### Requirements
- Python 3.10+
- [Inno Setup 6](https://jrsoftware.org/isdl.php) (optional, for compiling the setup `.exe`)

### One-Click Build
Run the build script:
```cmd
build.bat
```
This script will:
1. Verify Python dependencies and install PyInstaller.
2. Build the standalone executable package in `dist\Anti Monitor\`.
3. Invoke Inno Setup compiler (`ISCC.exe`) to produce `installer_output\AntiMonitor_Setup_1.0.1.exe`.

---

## 📂 Project Architecture

```
anti-monitor/
├── assets/             # Icon generator and media assets
├── core/
│   ├── controller.py   # State coordinator, business logic & timer ticks
│   ├── log_watcher.py  # Non-blocking log tailing & quota event parsing
│   └── process_detector.py # Antigravity process detection (3 min interval)
├── models/
│   └── account.py      # AccountStatus data model & ISO 8601 serialization
├── storage/
│   └── json_store.py   # Atomic, safe JSON read/write for user data
├── ui/
│   ├── main_window.py  # CustomTkinter dark theme dashboard & dialogs
│   └── widgets/        # Account card widgets & progress bars
├── utils/
│   ├── autostart.py    # Windows Registry Startup approved integration
│   ├── constants.py    # Paths, intervals, styling colors
│   ├── parsers.py      # Log line regex parsing & duration formatters
│   └── safe_io.py      # Win32 non-blocking file I/O primitives
├── build.bat           # Automated PyInstaller + Inno Setup build script
├── installer.iss       # Inno Setup installation compiler script
├── main.py             # Application entrypoint & tray coordinator
├── requirements.txt    # Project dependencies
└── README.md           # Documentation
```

---

## ⚙️ Data Storage

Anti Monitor stores your tracked accounts and preferences in:
```
%APPDATA%\AntiMonitor\accounts_status.json
```
Your data is completely decoupled from program binaries, ensuring that updates and re-installations never overwrite your account configurations.

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
