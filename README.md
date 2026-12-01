# My Reminder

A native Windows 11 desktop reminder and task scheduling application built with Python and PySide6 (Qt 6).

---

## 📌 Project Overview

**My Reminder** is designed to provide high-performance, distraction-free desktop reminders, task alerts, and scheduled notifications for Windows 11. It leverages native Qt desktop integration (system tray, toast notifications, high-DPI scaling) combined with persistent local storage and robust background job scheduling.

### Technology Stack

| Component | Technology | Rationale / Details |
| :--- | :--- | :--- |
| **Platform** | Windows 11 (64-bit) | Target deployment platform with modern styling & notifications |
| **Language** | Python 3.10 – 3.12 | Strongly typed, cross-platform core with extensive ecosystem |
| **UI Framework** | PySide6 (Qt 6.7+) | Native look and feel, dark/light themes, system tray, and rich widgets |
| **Database** | SQLite (embedded) | Zero-configuration, zero-dependency ACID-compliant local database |
| **Scheduler** | APScheduler (3.10+) | Proven, thread-safe background scheduler for recurring and one-shot reminders |
| **Testing** | pytest & pytest-qt | Fast unit and GUI test execution with fixtures |
| **Packaging** | PyInstaller (6.5+) | Freezes Python code into a standalone native Windows executable (`.exe`) |
| **Installer** | Inno Setup 6 | Professional Windows installation wizard and uninstaller |

---

## 📂 Project Architecture

The codebase follows a modular clean-architecture layout under `app/`:

```text
MyReminder/
├── .gitignore                          # Excludes venv, builds, personal SQLite DBs, logs, secrets
├── pyproject.toml                      # PEP 621 packaging & test configuration
├── README.md                           # Project documentation & operational guide
├── BUILD.md                            # Packaging and executable bundling guide
├── requirements.txt                    # Validated dependencies with compatible versions
├── assets/
│   └── icons/                          # Application branding & vector icon emblems
├── data/                               # Local user database directory (excluded from Git)
├── logs/                               # Application runtime logs (excluded from Git)
├── app/
│   ├── __init__.py                     # Package version and metadata
│   ├── main.py                         # Application bootstrap and Qt event loop
│   ├── database/                       # SQLite connection, migrations, and backup managers
│   │   ├── __init__.py
│   │   ├── connection.py
│   │   ├── migrations.py
│   │   ├── models.py
│   │   ├── backup.py
│   │   └── exceptions.py
│   ├── services/                       # Core business logic and recurrence engine
│   │   ├── __init__.py
│   │   ├── reminder_service.py
│   │   └── recurrence.py
│   ├── settings/                       # Config paths and persistent user preferences
│   │   ├── __init__.py
│   │   ├── config.py
│   │   └── user_settings.py
│   ├── notifications/                  # Windows 11 notifications and audio subsystem
│   │   └── __init__.py
│   ├── scheduler/                      # Background task scheduler engine
│   │   └── __init__.py
│   └── ui/                             # PySide6 desktop interface
│       ├── __init__.py
│       ├── main_window.py
│       ├── theme.py
│       ├── components/                 # Sidebar, dialogs, cards
│       │   ├── sidebar.py
│       │   ├── reminder_dialog.py
│       │   ├── reminder_card.py
│       │   └── action_dialogs.py
│       └── screens/                    # Dashboard, list views, settings, about
│           ├── dashboard.py
│           ├── reminder_list_view.py
│           ├── settings_view.py
│           └── about_view.py
├── streamlit_app/                      # Optional web prototype preview
└── tests/                              # Automated test suite (40 tests)
```


---

## 🔒 Data Privacy & Version Control Policy

My Reminder strictly protects user data. As configured in `.gitignore`:
- **Database Files**: All `*.db`, `*.sqlite`, `*.sqlite3` files in the repository and `data/` folder are excluded from Git commits.
- **Log Files**: All runtime logs in `logs/` and `*.log` files are excluded.
- **Virtual Environments & Builds**: `.venv/`, `build/`, `dist/`, and PyInstaller `.spec` outputs are ignored.
- **Secrets**: `.env` and credential files are ignored.

---

## ⚙️ Development Environment & Setup Guide

### 1. Prerequisites
- **Windows 11** (64-bit)
- **Python 3.10, 3.11, or 3.12** (available from [python.org](https://www.python.org/downloads/) or via Windows Package Manager: `winget install Python.Python.3.12`).
  *Ensure "Add python.exe to PATH" is checked during installation.*

---

### 2. Setting Up Virtual Environment in PowerShell

Open **PowerShell** and navigate to your project directory:

```powershell
# Navigate to the project root
Set-Location -Path "D:\MyReminder"
```

#### Step 2.1: Enable Execution Policy (if running scripts is restricted)
If PowerShell blocks script execution (`UnauthorizedAccess`), set the execution policy for the current PowerShell session:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

#### Step 2.2: Create the Virtual Environment
Create an isolated `.venv` directory:
```powershell
python -m venv .venv
```

#### Step 2.3: Activate the Virtual Environment
Run the activation script:
```powershell
.\.venv\Scripts\Activate.ps1
```

Once activated, your command prompt will be prefixed with `(.venv)`.

To verify:
```powershell
# Verify the interpreter path is inside .venv
Get-Command python | Select-Object -ExpandProperty Source
```

#### Step 2.4: Install Dependencies
Upgrade pip and install the validated dependency stack:
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

#### Step 2.5: Run Sanity Tests
Run the test suite using pytest:
```powershell
pytest
```

#### Step 2.6: Run the Desktop Application
Launch My Reminder:
```powershell
python -m app.main
```


#### Step 2.7: Deactivating the Virtual Environment
When finished, deactivate the environment by simply running:
```powershell
deactivate
```

---

## 🚀 Dependency Rationale (requirements.txt)

- **`PySide6>=6.7.0,<6.9.0`**: Provides official Qt 6 bindings with complete Windows 11 high-DPI scaling, dark mode support, and rich event loop handling.
- **`APScheduler>=3.10.4,<4.0.0`**: Stable production release with thread-safe `BackgroundScheduler` and persistence support for reminder events.
- **`platformdirs>=4.2.0`**: Resolves proper Windows `%LOCALAPPDATA%` and `%APPDATA%` paths for local storage without hardcoded file paths.
- **`pytest>=8.0.0`** & **`pytest-qt>=4.4.0`**: Industry-standard test runner with Qt event loop fixtures for testing asynchronous UI components.
- **`pyinstaller>=6.5.0`**: Standalone Windows bundler with native PySide6 hooks for Phase 5 packaging.

---

## 🗺️ Implementation Status & Final Release

My Reminder Windows Desktop Edition is **fully implemented, verified, packaged, and operational**:

- **Core Reminder Engine**: Complete SQLite persistence with ACID transactions, atomic online backups, and versioned schema migrations (`001_initial_schema`, `002_add_tags_support`, `003_custom_recurrence_and_multiple_alerts`).
- **Recurrence Engine**: Full support for One-time, Daily, Weekly (with custom weekday selection), Monthly (with month-end clamping Feb 28/29 and Leap Year awareness), and Custom recurrence (custom interval steps and days of the week).
- **Multiple Notification Times**: Advance notification offsets (e.g. 15m before, 1h before, 1d before, at event time).
- **Native Actionable Windows Toasts**:
  - Interactive Action Center toast notifications with Reminder Title, Description, and formatted Local Scheduled Time.
  - Interactive Snooze dropdown with 5 duration intervals (5m, 10m, 15m, 30m, 1h).
  - Dismiss button and toast swipe/close detection to stop repeat notifications while keeping the reminder pending.
  - Mark as Completed button that marks occurrences completed, updates history, and advances recurring schedules.
  - 5-minute unacknowledged repeat cycle with duplicate prevention.
  - Configurable notification audio sounds (Default, Reminder, Alarm, Silent).
- **Background Execution & Resilience**:
  - Background scheduler (`APScheduler`) operates seamlessly when the main window is closed or hidden to the system tray.
  - Single-instance IPC protection via Qt local sockets.
  - Windows logon auto-start via standard `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.
  - Automatic missed reminder recovery upon Windows startup and system wake from sleep/hibernation.
- **Verification**: Complete automated test suite of **92 tests** (100% passing).
- **Distribution**: Standalone executable `dist/MyReminder.exe` and Inno Setup installer `installer/Output/MyReminder_Setup_v0.1.0.exe`.
