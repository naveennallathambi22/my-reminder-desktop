# Windows 11 Background Operation & Notification Architecture

This document details the background operation lifecycle, system restrictions, and notification delivery mechanisms for **My Reminder** on Windows 11.

---

## 1. Process Lifecycle & Architectural Realities

### The In-Process Scheduler Constraint
When My Reminder runs as a standard desktop application, its internal scheduler (`APScheduler`) executes on threads within that specific process. **If the process is fully terminated (e.g. killed via Task Manager or closed without tray minimization), in-process scheduling stops entirely.**

To guarantee notification delivery throughout the working day without cluttering the taskbar, My Reminder implements a multi-tiered background architecture:

1. **System Tray Minimization (Primary)**:
   - When the user clicks the window close button (`X`), the window hides (`close_to_tray: true`), but the process remains alive in the Windows notification area (System Tray).
   - In this state, the process uses minimal CPU (~0%) and ~45MB RAM while continuing to monitor SQLite on a 3-second tick interval.
2. **Reversible User Auto-Start (`HKCU Run`)**:
   - Reversibly registers `MyReminder` in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.
   - On Windows logon, the application boots silently with `--minimized` directly into the tray.
3. **Headless Background Agent (`app.scheduler.background_runner`)**:
   - A lightweight CLI daemon capable of running without a GUI event loop.

---

## 2. Evaluation of Windows Background Execution Mechanisms

| Mechanism | Execution Model | Permissions Required | Viability for Desktop Reminders |
| :--- | :--- | :--- | :--- |
| **System Tray Background App** | User Session Process | Standard User (No admin) | **Recommended (Default)**. Full access to interactive WinRT toasts, audio, tray icons, and instant UI restoration. |
| **Windows Startup Registry (`HKCU Run`)** | User Session on Logon | Standard User (No admin) | **Recommended (Default)**. Standard Windows mechanism for tray utilities. Completely reversible. |
| **Windows Task Scheduler (`schtasks`)** | User Logon or Scheduled Event | Standard User (if running under current user) | **Viable alternative**. Can be configured to launch the background agent upon logon or every hour. |
| **Windows NT Service** | Session 0 Background Service | Administrator (Elevated UAC) | **Not recommended for toasts**. Windows Services run in isolated Session 0 and cannot interact directly with the desktop, system tray, or show user-session toast notifications without complex IPC proxies. |

> [!IMPORTANT]
> **Permission & Security Policy**:
> My Reminder does **not** silently create background Windows Services or elevated Scheduled Tasks. Auto-start is strictly confined to the user's registry hive (`HKCU`) and is toggled exclusively with user consent in the Settings screen.

---

## 3. Impact of Windows 11 System States

### A. Windows Sleep & Modern Standby (S3 / S0ix)
- **Behavior**: When Windows enters Sleep or Modern Standby, CPU execution is suspended. Standard background threads cannot evaluate reminders.
- **Wake Timers**: While Windows supports ACPI Wake Timers, they require hardware wake timer support, elevated power policy permissions, and user configuration.
- **My Reminder Handling**: When the computer wakes from sleep, `recover_missed_reminders()` executes immediately on the first scheduler tick, detects all reminders that should have fired while asleep, records them as `MISSED`, logs a catch-up notification, and advances recurring schedules.

### B. System Shutdown & Power Off
- **Behavior**: No software can execute while powered down.
- **My Reminder Handling**: On the next application boot or user logon, startup recovery queries all overdue reminders and presents an alert summary in the Action Center.

### C. Windows Focus Assist / Do Not Disturb
- **Behavior**: Windows 11 allows users to enable "Do Not Disturb" manually or automatically during full-screen games, presentations, or scheduled quiet hours.
- **Notification Treatment**: Windows 11 does **not** discard the notification; it silently queues the toast directly into the **Action Center / Notification Center** without showing a pop-up banner or playing a sound.
- **Critical Alarms**: Alarms marked with `ToastScenario.Alarm` can bypass normal quiet hours if configured in Windows Notification settings.

### D. User Session State (Lock Screen / Fast User Switching)
- **Lock Screen**: Toasts appear on the lock screen unless disabled by user privacy settings (*"Show notifications on the lock screen"*).
- **Signed Out / User Switched**: WinRT toasts are bound to the active user session. Reminders scheduled for User A will not display while User B is logged into the console.
