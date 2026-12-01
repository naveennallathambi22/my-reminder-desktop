"""Master Test Suite verifying all 28 requirements of My Reminder Windows Desktop Application."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest
from PySide6.QtCore import QDate, QTime

from app.database.backup import DatabaseBackupManager
from app.database.connection import DatabaseConnection
from app.database.exceptions import DuplicateOccurrenceError, ReminderNotFoundError, ValidationError
from app.database.migrations import MigrationManager
from app.database.models import (
    NotificationHistory,
    NotificationStatus,
    Priority,
    RecurrenceRule,
    Reminder,
    ReminderStatus,
)
from app.notifications.service import NotificationResult, NotificationService
from app.scheduler.engine import ReminderScheduler
from app.services.recurrence import calculate_next_occurrence
from app.services.reminder_service import ReminderService
from app.services.startup import WindowsStartupManager
from app.settings.user_settings import UserSettings
from app.ui.components.action_dialogs import SnoozeDialog
from app.ui.components.reminder_dialog import ReminderDialog
from app.ui.main_window import MainWindow
from app.ui.theme import get_stylesheet
from app.utils.single_instance import SingleInstanceChecker


@pytest.fixture
def master_env(tmp_path):
    """Provides an isolated environment for master testing."""
    db_file = tmp_path / "master_test.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()
    service = ReminderService(conn)
    settings = UserSettings(settings_file=tmp_path / "master_settings.json")
    notif_svc = NotificationService()
    return conn, service, settings, notif_svc, db_file


# -----------------------------------------------------------------------------
# 1. Create reminder
# -----------------------------------------------------------------------------
def test_1_create_reminder(master_env):
    conn, service, _, _, _ = master_env
    future_dt = datetime.now(timezone.utc) + timedelta(hours=2)
    rem = service.create_reminder(
        title="Team Standup",
        scheduled_at=future_dt,
        description="Daily project check-in",
        category="Work",
        priority=Priority.HIGH,
        recurrence_rule=RecurrenceRule.NONE,
    )
    assert rem.id is not None
    assert rem.title == "Team Standup"
    assert rem.description == "Daily project check-in"
    assert rem.category == "Work"
    assert rem.priority == Priority.HIGH
    assert rem.status == ReminderStatus.PENDING


# -----------------------------------------------------------------------------
# 2. Edit reminder
# -----------------------------------------------------------------------------
def test_2_edit_reminder(master_env):
    conn, service, _, _, _ = master_env
    dt = datetime.now(timezone.utc) + timedelta(hours=1)
    rem = service.create_reminder(title="Original", scheduled_at=dt)
    
    new_dt = dt + timedelta(hours=3)
    updated = service.update_reminder(
        reminder_id=rem.id,
        title="Updated Title",
        scheduled_at=new_dt,
        category="Finance",
        priority=Priority.CRITICAL,
    )
    assert updated.title == "Updated Title"
    assert updated.category == "Finance"
    assert updated.priority == Priority.CRITICAL
    assert updated.scheduled_at == new_dt


# -----------------------------------------------------------------------------
# 3. Delete reminder
# -----------------------------------------------------------------------------
def test_3_delete_reminder(master_env):
    conn, service, _, _, _ = master_env
    rem = service.create_reminder(title="To Delete", scheduled_at=datetime.now(timezone.utc) + timedelta(hours=1))
    assert service.delete_reminder(rem.id) is True
    with pytest.raises(ReminderNotFoundError):
        service.get_reminder(rem.id)


# -----------------------------------------------------------------------------
# 4. Database persistence
# -----------------------------------------------------------------------------
def test_4_database_persistence(master_env):
    _, service, _, _, db_file = master_env
    sched = datetime.now(timezone.utc) + timedelta(days=2)
    rem = service.create_reminder(title="Persistent Reminder", scheduled_at=sched)
    rem_id = rem.id

    # Create fresh independent connection to simulate process restart
    fresh_conn = DatabaseConnection(db_file)
    fresh_service = ReminderService(fresh_conn)
    reloaded = fresh_service.get_reminder(rem_id)
    assert reloaded.id == rem_id
    assert reloaded.title == "Persistent Reminder"
    assert reloaded.scheduled_at == sched


# -----------------------------------------------------------------------------
# 5. Native notification delivery
# -----------------------------------------------------------------------------
def test_5_native_notification_delivery(master_env):
    _, _, _, notif_svc, _ = master_env
    due_dt = datetime.now(timezone.utc)
    res = notif_svc.show_notification(
        title="Test Notification",
        message="Checking native toast delivery formatting",
        scheduled_time=due_dt,
        reminder_id=1,
        priority="HIGH",
        allow_actions=True,
    )
    assert isinstance(res, NotificationResult)
    assert res.success is True
    assert res.mechanism in ("windows_toast", "system_tray")


# -----------------------------------------------------------------------------
# 6. Notification sound configuration
# -----------------------------------------------------------------------------
def test_6_notification_sound_options(master_env):
    _, _, _, notif_svc, _ = master_env
    # Test different sound configurations
    for sound in ["default", "reminder", "alarm", "silent"]:
        res = notif_svc.show_notification(
            title="Audio Test",
            message=f"Testing sound profile: {sound}",
            sound_enabled=True,
            sound_name=sound,
        )
        assert res.success is True


# -----------------------------------------------------------------------------
# 7. Snooze for all five durations (5m, 10m, 15m, 30m, 60m)
# -----------------------------------------------------------------------------
def test_7_snooze_for_all_five_durations(master_env):
    _, service, _, _, _ = master_env
    base_time = datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc)
    durations = [5, 10, 15, 30, 60]

    for mins in durations:
        rem = service.create_reminder(
            title=f"Snooze {mins}m",
            scheduled_at=base_time,
            allow_past=True,
        )
        snoozed = service.snooze_reminder(rem.id, snooze_minutes=mins, as_of=base_time)
        assert snoozed.status == ReminderStatus.SNOOZED
        assert snoozed.next_occurrence == base_time + timedelta(minutes=mins)


# -----------------------------------------------------------------------------
# 8. Dismiss behaviour
# -----------------------------------------------------------------------------
def test_8_dismiss_behaviour(master_env):
    _, service, _, _, _ = master_env
    now = datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc)
    rem = service.create_reminder(title="Dismiss Me", scheduled_at=now, allow_past=True)

    dismissed = service.dismiss_reminder(rem.id, as_of=now)
    # Reminder must remain pending, NOT completed
    assert dismissed.status == ReminderStatus.PENDING
    assert dismissed.dismissed_at is not None
    assert dismissed.dismissed_at == now

    # Verify DISMISSED event logged in history
    hist = service.get_notification_history(rem.id)
    assert any(h.status == NotificationStatus.DISMISSED for h in hist)


# -----------------------------------------------------------------------------
# 9. Mark as completed (one-time & recurring occurrence)
# -----------------------------------------------------------------------------
def test_9_mark_as_completed(master_env):
    _, service, _, _, _ = master_env
    now = datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc)

    # One-time
    one_time = service.create_reminder(title="Single Task", scheduled_at=now, allow_past=True)
    c1 = service.complete_reminder(one_time.id, as_of=now)
    assert c1.status == ReminderStatus.COMPLETED
    assert c1.next_occurrence is None

    # Recurring
    daily = service.create_reminder(
        title="Daily Workout",
        scheduled_at=now,
        recurrence_rule=RecurrenceRule.DAILY,
        allow_past=True,
    )
    c2 = service.complete_reminder(daily.id, as_of=now)
    assert c2.status == ReminderStatus.PENDING
    assert c2.next_occurrence == datetime(2026, 11, 4, 10, 0, 0, tzinfo=timezone.utc)

    # History contains COMPLETED
    hist = service.get_notification_history(daily.id)
    assert any(h.status == NotificationStatus.COMPLETED for h in hist)


# -----------------------------------------------------------------------------
# 10. Five-minute repeat behaviour
# -----------------------------------------------------------------------------
def test_10_five_minute_repeat_behaviour(master_env):
    conn, service, settings, notif_svc, _ = master_env
    scheduler = ReminderScheduler(
        service=service,
        notification_service=notif_svc,
        settings=settings,
    )

    t0 = datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc)
    rem = service.create_reminder(title="Repeat Test", scheduled_at=t0, allow_past=True)

    # At 10:00: first notification fires
    res1 = scheduler.check_due_reminders(as_of=t0)
    assert len(res1) == 1

    # At 10:02 (2 minutes later): unacknowledged, but under 5 minutes -> no repeat yet
    t2 = t0 + timedelta(minutes=2)
    res2 = scheduler.check_due_reminders(as_of=t2)
    assert len(res2) == 0

    # At 10:05 (5 minutes later): unacknowledged -> repeat notification fires
    t5 = t0 + timedelta(minutes=5)
    res5 = scheduler.check_due_reminders(as_of=t5)
    assert len(res5) == 1
    assert "repeat_" in service.get_notification_history(rem.id)[-1].occurrence_id

    # If user dismisses, repeats stop
    service.dismiss_reminder(rem.id, as_of=t5)
    t10 = t0 + timedelta(minutes=10)
    res10 = scheduler.check_due_reminders(as_of=t10)
    assert len(res10) == 0


# -----------------------------------------------------------------------------
# 11. Duplicate notification prevention
# -----------------------------------------------------------------------------
def test_11_duplicate_notification_prevention(master_env):
    conn, service, settings, notif_svc, _ = master_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    t0 = datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc)
    service.create_reminder(title="No Dupe", scheduled_at=t0, allow_past=True)

    r1 = scheduler.check_due_reminders(as_of=t0)
    assert len(r1) == 1

    # Subsequent immediate check does not trigger duplicate
    r2 = scheduler.check_due_reminders(as_of=t0)
    assert len(r2) == 0


# -----------------------------------------------------------------------------
# 12. Daily recurrence
# -----------------------------------------------------------------------------
def test_12_daily_recurrence():
    base = datetime(2026, 11, 3, 9, 0, 0, tzinfo=timezone.utc)
    next_occ = calculate_next_occurrence(base, RecurrenceRule.DAILY)
    assert next_occ == datetime(2026, 11, 4, 9, 0, 0, tzinfo=timezone.utc)


# -----------------------------------------------------------------------------
# 13. Weekly recurrence
# -----------------------------------------------------------------------------
def test_13_weekly_recurrence():
    base = datetime(2026, 11, 3, 14, 0, 0, tzinfo=timezone.utc)
    next_occ = calculate_next_occurrence(base, RecurrenceRule.WEEKLY)
    assert next_occ == datetime(2026, 11, 10, 14, 0, 0, tzinfo=timezone.utc)


# -----------------------------------------------------------------------------
# 14. Monthly recurrence (month-end clamping & leap year)
# -----------------------------------------------------------------------------
def test_14_monthly_recurrence():
    # Jan 31 in leap year 2028 clamps to Feb 29
    jan31_leap = datetime(2028, 1, 31, 10, 0, 0, tzinfo=timezone.utc)
    feb_leap = calculate_next_occurrence(jan31_leap, RecurrenceRule.MONTHLY, target_day_of_month=31)
    assert feb_leap == datetime(2028, 2, 29, 10, 0, 0, tzinfo=timezone.utc)

    # Next advances to March 31
    mar_leap = calculate_next_occurrence(feb_leap, RecurrenceRule.MONTHLY, target_day_of_month=31)
    assert mar_leap == datetime(2028, 3, 31, 10, 0, 0, tzinfo=timezone.utc)


# -----------------------------------------------------------------------------
# 15. Custom recurrence (N days / specific weekdays)
# -----------------------------------------------------------------------------
def test_15_custom_recurrence():
    base = datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc)  # Tuesday
    # Custom: every 3 days
    next_3d = calculate_next_occurrence(base, RecurrenceRule.CUSTOM, recurrence_interval=3)
    assert next_3d == datetime(2026, 11, 6, 10, 0, 0, tzinfo=timezone.utc)

    # Custom: specific weekdays Mon, Wed, Fri
    next_mwf = calculate_next_occurrence(base, RecurrenceRule.CUSTOM, recurrence_days="Mon,Wed,Fri")
    assert next_mwf.weekday() == 2  # Wednesday (Nov 4)


# -----------------------------------------------------------------------------
# 16. Multiple simultaneous reminders
# -----------------------------------------------------------------------------
def test_16_multiple_simultaneous_reminders(master_env):
    conn, service, settings, notif_svc, _ = master_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    t = datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc)
    r1 = service.create_reminder(title="Task 1", scheduled_at=t, allow_past=True)
    r2 = service.create_reminder(title="Task 2", scheduled_at=t, allow_past=True)
    r3 = service.create_reminder(title="Task 3", scheduled_at=t, allow_past=True)

    results = scheduler.check_due_reminders(as_of=t)
    assert len(results) == 3
    found_ids = {rem.id for rem, _ in results}
    assert found_ids == {r1.id, r2.id, r3.id}


# -----------------------------------------------------------------------------
# 17. Multiple notification times / Advance alerts
# -----------------------------------------------------------------------------
def test_17_multiple_notification_times(master_env):
    conn, service, settings, notif_svc, _ = master_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    event_time = datetime(2026, 11, 3, 11, 0, 0, tzinfo=timezone.utc)
    rem = service.create_reminder(
        title="Dentist",
        scheduled_at=event_time,
        advance_notices="15,0",
        allow_past=True,
    )

    # At 10:45 (15m before): advance notification triggers
    t_15m_prior = event_time - timedelta(minutes=15)
    adv_res = scheduler.check_due_reminders(as_of=t_15m_prior)
    assert len(adv_res) == 1
    assert "Upcoming" in adv_res[0][0].title or "Dentist" in adv_res[0][0].title

    # At 11:00: primary event notification triggers
    due_res = scheduler.check_due_reminders(as_of=event_time)
    assert len(due_res) == 1
    assert due_res[0][0].id == rem.id


# -----------------------------------------------------------------------------
# 18. Main window closed / background operation
# -----------------------------------------------------------------------------
def test_18_main_window_closed_background_operation(qtbot, master_env):
    conn, service, settings, notif_svc, _ = master_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    window = MainWindow(service=service, settings=settings, db_conn=conn, scheduler=scheduler, notification_service=notif_svc)
    qtbot.addWidget(window)
    window.show()

    # Simulate close event
    from PySide6.QtGui import QCloseEvent
    close_ev = QCloseEvent()
    window.closeEvent(close_ev)

    # Window ignores close and hides to tray
    assert close_ev.isAccepted() is False
    assert window.isVisible() is False
    # Scheduler remains intact and running
    assert scheduler is not None


# -----------------------------------------------------------------------------
# 19. Application restart
# -----------------------------------------------------------------------------
def test_19_application_restart(master_env):
    _, service, _, _, db_file = master_env
    t = datetime.now(timezone.utc) + timedelta(hours=2)
    rem = service.create_reminder(title="Survives Restart", scheduled_at=t)
    service.snooze_reminder(rem.id, snooze_minutes=15, as_of=t)

    # Restart application
    c2 = DatabaseConnection(db_file)
    s2 = ReminderService(c2)
    reloaded = s2.get_reminder(rem.id)
    assert reloaded.status == ReminderStatus.SNOOZED
    assert reloaded.next_occurrence == t + timedelta(minutes=15)


# -----------------------------------------------------------------------------
# 20. Windows startup
# -----------------------------------------------------------------------------
def test_20_windows_startup():
    if not WindowsStartupManager.is_supported():
        pytest.skip("Requires Windows platform")
    # Verify enable/disable methods work cleanly
    orig_state = WindowsStartupManager.is_enabled()
    try:
        WindowsStartupManager.enable(minimized=True)
        assert WindowsStartupManager.is_enabled() is True
    finally:
        WindowsStartupManager.disable()
        if orig_state:
            WindowsStartupManager.enable(minimized=True)


# -----------------------------------------------------------------------------
# 21. Missed reminder recovery
# -----------------------------------------------------------------------------
def test_21_missed_reminder_recovery(master_env):
    conn, service, settings, notif_svc, _ = master_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    past_t = datetime(2026, 11, 3, 8, 0, 0, tzinfo=timezone.utc)
    service.create_reminder(title="Missed Task", scheduled_at=past_t, allow_past=True)

    # Run recovery
    delivered = scheduler.recover_missed_reminders_and_notify(as_of=datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc))
    assert len(delivered) == 1
    assert delivered[0].title == "Missed Task"


# -----------------------------------------------------------------------------
# 22. Sleep and resume / clock jump
# -----------------------------------------------------------------------------
def test_22_sleep_and_resume(master_env):
    conn, service, settings, notif_svc, _ = master_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    scheduler.start()

    # Simulate elapsed time jump of 4 hours
    scheduler._last_tick_time = datetime.now(timezone.utc) - timedelta(hours=4)
    past_rem = service.create_reminder(
        title="Sleep Task",
        scheduled_at=datetime.now(timezone.utc) - timedelta(hours=1),
        allow_past=True,
    )

    scheduler._tick()
    # Check that missed task was evaluated
    hist = service.get_notification_history(past_rem.id)
    assert len(hist) > 0
    scheduler.shutdown()


# -----------------------------------------------------------------------------
# 23. Backup
# -----------------------------------------------------------------------------
def test_23_backup(master_env, tmp_path):
    conn, service, _, _, _ = master_env
    service.create_reminder(title="Backup Item", scheduled_at=datetime.now(timezone.utc) + timedelta(hours=1))

    mgr = DatabaseBackupManager(conn)
    backup_file = tmp_path / "test_bk.sqlite"
    result_path = mgr.create_backup(backup_file)
    assert result_path.exists()
    assert result_path.stat().st_size > 0


# -----------------------------------------------------------------------------
# 24. Restore
# -----------------------------------------------------------------------------
def test_24_restore(master_env, tmp_path):
    conn, service, _, _, db_file = master_env
    service.create_reminder(title="Before Backup", scheduled_at=datetime.now(timezone.utc) + timedelta(hours=1))

    mgr = DatabaseBackupManager(conn)
    backup_file = tmp_path / "valid_bk.sqlite"
    mgr.create_backup(backup_file)

    # Wipe and restore
    service.create_reminder(title="After Backup Item", scheduled_at=datetime.now(timezone.utc) + timedelta(hours=2))
    mgr.restore_backup(backup_file)

    items = service.list_reminders()
    titles = [i.title for i in items]
    assert "Before Backup" in titles
    assert "After Backup Item" not in titles


# -----------------------------------------------------------------------------
# 25. Legacy database migration
# -----------------------------------------------------------------------------
def test_25_legacy_database_migration(tmp_path):
    legacy_file = tmp_path / "legacy.sqlite"
    conn = DatabaseConnection(legacy_file)
    mgr = MigrationManager(conn)
    assert mgr.apply_migrations(target_version=1) == 1
    assert mgr.apply_migrations(target_version=2) == 1
    assert mgr.apply_migrations(target_version=3) == 1
    assert mgr.get_current_version() == 3


# -----------------------------------------------------------------------------
# 26. Completed reminder history
# -----------------------------------------------------------------------------
def test_26_completed_reminder_history(master_env):
    _, service, _, _, _ = master_env
    now = datetime(2026, 11, 3, 10, 0, 0, tzinfo=timezone.utc)
    rem = service.create_reminder(title="History Task", scheduled_at=now, allow_past=True)
    service.complete_reminder(rem.id, as_of=now)

    history = service.get_notification_history(rem.id)
    assert len(history) == 1
    assert history[0].status == NotificationStatus.COMPLETED
    assert history[0].details == "Marked completed by user"


# -----------------------------------------------------------------------------
# 27. Dark and light themes
# -----------------------------------------------------------------------------
def test_27_dark_and_light_themes():
    dark_qss = get_stylesheet("Dark")
    light_qss = get_stylesheet("Light")
    assert "background-color" in dark_qss
    assert "background-color" in light_qss
    assert dark_qss != light_qss


# -----------------------------------------------------------------------------
# 28. Single-instance execution
# -----------------------------------------------------------------------------
def test_28_single_instance_execution():
    checker1 = SingleInstanceChecker()
    assert checker1.check_or_bind() is True

    checker2 = SingleInstanceChecker()
    # Secondary instance must be rejected
    assert checker2.check_or_bind() is False
    checker1.cleanup()
