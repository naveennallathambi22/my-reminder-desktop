# My Reminder — Troubleshooting and Known Issues Guide

This guide describes operational diagnostics, recovery procedures, and known environmental behaviors for **My Reminder** on Windows 11.

---

## 1. Common Diagnostics & Troubleshooting

### Issue 1: Notifications do not pop up as banners
- **Cause 1: Windows 11 "Do Not Disturb" or "Focus Assist" is active.**
  - **Diagnostic:** Look at the bottom-right clock area for a bell icon with a "Z" or moon.
  - **Resolution:** Open the Windows 11 Action Center (`Win + N`). Toasts delivered during quiet hours are queued silently in the Action Center list. To enable banners during quiet hours, go to **Settings > System > Notifications > Set priority notifications** and add My Reminder.
- **Cause 2: Notifications are disabled in Windows Settings.**
  - **Resolution:** Open **Settings > System > Notifications**, scroll to **My Reminder**, and ensure toggle is **On** with *"Show notification banners"* checked.

### Issue 2: Reminders did not fire while the laptop was sleeping
- **Cause:** When Windows enters Sleep (S3 / Modern Standby), CPU threads are halted. Software schedulers cannot run while hardware is suspended.
- **My Reminder Recovery:** When your laptop wakes up, My Reminder's `recover_missed_reminders()` routine immediately evaluates the database, records `MISSED` history entries, and displays a summary notification in Action Center.

### Issue 3: Application reports "Another instance is already running"
- **Cause:** Single-instance protection detected an active instance or a stale local IPC socket following an abrupt system shutdown.
- **Resolution:** Check the system tray (notification area) for the My Reminder icon. If the previous process crashed, terminate any orphan `python.exe` / `MyReminder.exe` via Task Manager (`Ctrl + Shift + Esc`). The socket file will automatically clear on the next launch.

### Issue 4: Auto-start with Windows is not launching the application
- **Diagnostic:** Check Windows Task Manager (`Ctrl + Shift + Esc`) > **Startup apps** tab.
- **Resolution:** Ensure `MyReminder` is marked as **Enabled**. If running from source in development, ensure Python was not uninstalled or moved. You can toggle the feature off and back on in **Settings > Windows 11 Startup**.

---

## 2. Defect Classification & Resolution Matrix (Phase 5 QA)

| Defect ID | Description | Severity | Resolution / Status |
| :--- | :--- | :--- | :--- |
| **DEF-01** | `QWidget` missing from imports in `reminder_dialog.py` | **High** | Fixed in Phase 3. Added `QWidget` to `PySide6.QtWidgets` imports. Retested and passed. |
| **DEF-02** | Initial recurrence timing advanced past `now` when `allow_past=True` | **High** | Fixed in Phase 2. Set `next_occ = scheduled_at` when `allow_past=True` to allow missed occurrence detection. Retested and passed. |
| **DEF-03** | Potential unhandled exception in `show_notification` aborting scheduler loop | **High** | Fixed in Phase 5. Wrapped dispatch in try/except with exception isolation per reminder. Retested and passed. |
| **DEF-04** | Windows Toaster silent queuing under Focus Assist | **Low (OS behavior)** | Documented. Windows 11 queues toasts to Action Center without banner during quiet hours. |
| **DEF-05** | Notification delivery while computer is suspended/sleeping | **Low (Hardware)** | Handled via startup/wake recovery routine (`recover_missed_reminders()`). |
| **DEF-06** | Test fixtures dispatched live Windows toasts ("Concurrent Reminder #", "Due Task") | **Critical** | Fixed: Added automatic test mode detection in `NotificationService`, environment isolation via `tests/conftest.py`, and scheduler eligibility safeguards blocking automated test titles in production. |

---

## 3. SQLite Database Maintenance & WAL Integrity

- **Database Path:** `%LOCALAPPDATA%\MyReminder\My Reminder\my_reminder.sqlite`
- **WAL Files:** You may notice `my_reminder.sqlite-wal` and `my_reminder.sqlite-shm`. These are standard SQLite Write-Ahead Logging temporary files that enable high concurrency. Do not manually delete these files while the application is running.
- **Manual Backup:** Use the **Settings > Create Database Backup** button to create an online snapshot without locking the database.
