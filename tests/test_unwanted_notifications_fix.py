"""Verification suite for preventing unwanted notifications, test data leakage, and production isolation."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

from app.database.connection import DatabaseConnection
from app.database.migrations import MigrationManager
from app.database.models import Priority, ReminderStatus, NotificationStatus
from app.notifications.service import NotificationService
from app.scheduler.engine import ReminderScheduler
from app.services.reminder_service import ReminderService
from app.settings.config import get_db_path
from app.settings.user_settings import UserSettings


@pytest.fixture
def isolated_env(tmp_path):
    """Provides a completely isolated database, service, settings, and notification service."""
    db_file = tmp_path / "scenario_test.sqlite"
    conn = DatabaseConnection(db_file)
    MigrationManager(conn).apply_migrations()
    service = ReminderService(conn)
    settings = UserSettings(settings_file=tmp_path / "scenario_settings.json")
    notif_svc = NotificationService(test_mode=True)
    return conn, service, settings, notif_svc, db_file


def test_scenario_1_no_pending_reminders_zero_notifications(isolated_env):
    """1. Launch application with no pending reminders: zero notifications."""
    _, service, settings, notif_svc, _ = isolated_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)

    results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(results) == 0
    assert len(notif_svc.dispatched_notifications) == 0


def test_scenario_2_future_reminder_zero_premature_notifications(isolated_env):
    """2. Launch application with one future reminder: zero premature notifications."""
    _, service, settings, notif_svc, _ = isolated_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)

    now = datetime.now(timezone.utc)
    service.create_reminder(
        title="Doctor Appointment",
        scheduled_at=now + timedelta(hours=3),
    )

    results = scheduler.check_due_reminders(as_of=now)
    assert len(results) == 0
    assert len(notif_svc.dispatched_notifications) == 0


def test_scenario_3_due_reminder_one_notification_cycle(isolated_env):
    """3. Launch application with one due reminder: one notification cycle."""
    _, service, settings, notif_svc, _ = isolated_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)

    now = datetime.now(timezone.utc)
    past_due = now - timedelta(minutes=5)
    service.create_reminder(
        title="Pay Electric Bill",
        scheduled_at=past_due,
        allow_past=True,
    )

    results = scheduler.check_due_reminders(as_of=now)
    assert len(results) == 1
    assert len(notif_svc.dispatched_notifications) == 1
    assert notif_svc.dispatched_notifications[0]["title"] == "Pay Electric Bill"

    # Running immediately again before 5 minutes should NOT create duplicate notifications
    second_results = scheduler.check_due_reminders(as_of=now + timedelta(seconds=10))
    assert len(second_results) == 0
    assert len(notif_svc.dispatched_notifications) == 1


def test_scenario_4_production_safeguard_blocks_test_data(isolated_env):
    """4. In production mode, automated test reminders are blocked from dispatching."""
    _, service, settings, _, _ = isolated_env
    # Explicitly instantiate with test_mode=False (simulating production)
    prod_notif = NotificationService(test_mode=False)
    scheduler = ReminderScheduler(service=service, notification_service=prod_notif, settings=settings)

    now = datetime.now(timezone.utc) - timedelta(minutes=1)
    # Create reminder with test-like title
    service.create_reminder(
        title="Concurrent Reminder #5",
        scheduled_at=now,
        allow_past=True,
    )

    results = scheduler.check_due_reminders(as_of=datetime.now(timezone.utc))
    assert len(results) == 0  # Blocked by eligibility safeguard!


def test_scenario_5_production_database_untouched_by_tests(isolated_env):
    """5. Unit tests: no production database changes."""
    prod_db = get_db_path()
    # Ensure our isolated env points to temporary file, not prod_db
    _, _, _, _, test_db = isolated_env
    assert str(test_db) != str(prod_db)
    assert Path(test_db).exists()


def test_scenario_6_restart_application_no_duplicate_notifications(isolated_env):
    """7. Restart application: no duplicate notifications for already triggered occurrence."""
    conn, service, settings, notif_svc, _ = isolated_env
    now = datetime.now(timezone.utc)
    past_due = now - timedelta(minutes=10)

    rem = service.create_reminder(
        title="Team Standup",
        scheduled_at=past_due,
        allow_past=True,
    )

    # First app session: scheduler triggers due notification
    scheduler_session_1 = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    res1 = scheduler_session_1.check_due_reminders(as_of=now)
    assert len(res1) == 1

    # App restarts: New scheduler instance initializes
    scheduler_session_2 = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    # Recovery should not re-trigger because it was already notified
    recovered = scheduler_session_2.recover_missed_reminders_and_notify(as_of=now + timedelta(seconds=5))
    assert len(recovered) == 0

    # Periodic check also avoids duplicate
    res2 = scheduler_session_2.check_due_reminders(as_of=now + timedelta(seconds=10))
    assert len(res2) == 0


def test_scenario_8_scheduler_clean_shutdown(isolated_env):
    """8. Exit application: no remaining unintended background scheduler."""
    _, service, settings, notif_svc, _ = isolated_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)
    scheduler.start()
    assert scheduler.is_running is True

    scheduler.shutdown(wait=False)
    assert scheduler.is_running is False


def test_scenario_9_complete_reminder_stops_all_notifications(isolated_env):
    """9. Complete a reminder: no subsequent notifications for that occurrence."""
    _, service, settings, notif_svc, _ = isolated_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)

    now = datetime.now(timezone.utc)
    rem = service.create_reminder(
        title="Review Budget",
        scheduled_at=now - timedelta(minutes=10),
        allow_past=True,
    )

    # First check triggers initial notification
    results1 = scheduler.check_due_reminders(as_of=now)
    assert len(results1) == 1

    # User marks reminder as completed
    service.complete_reminder(rem.id)

    # Advance clock by 10 minutes (beyond repeat window)
    results2 = scheduler.check_due_reminders(as_of=now + timedelta(minutes=10))
    assert len(results2) == 0


def test_scenario_10_snooze_reminder_delivers_after_interval(isolated_env):
    """10. Snooze a reminder: exactly one notification after selected duration."""
    _, service, settings, notif_svc, _ = isolated_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)

    now = datetime.now(timezone.utc)
    rem = service.create_reminder(
        title="Call Electrician",
        scheduled_at=now - timedelta(minutes=2),
        allow_past=True,
    )

    # First delivery
    r1 = scheduler.check_due_reminders(as_of=now)
    assert len(r1) == 1

    # User snoozes for 10 minutes
    service.snooze_reminder(rem.id, snooze_minutes=10)
    snoozed_rem = service.get_reminder(rem.id)
    assert snoozed_rem.status == ReminderStatus.SNOOZED

    # At +5 minutes (before snooze expiry): 0 notifications
    r_mid = scheduler.check_due_reminders(as_of=now + timedelta(minutes=5))
    assert len(r_mid) == 0

    # At +11 minutes (after snooze expiry): exactly 1 new notification
    r_after = scheduler.check_due_reminders(as_of=now + timedelta(minutes=11))
    assert len(r_after) == 1
    assert r_after[0][0].id == rem.id


def test_thread_local_winrt_toaster_uses_app_id(monkeypatch):
    """Ensure NotificationService creates thread-local toasters with explicit APP_ID."""
    import threading
    from unittest.mock import MagicMock
    from app.settings.config import APP_ID

    created_instances = []

    def fake_toaster_factory(app_title, notifierAUMID=None):
        inst = MagicMock()
        inst.app_title = app_title
        inst.notifierAUMID = notifierAUMID
        inst.thread_id = threading.get_ident()
        created_instances.append(inst)
        return inst

    import windows_toasts
    monkeypatch.setattr(windows_toasts, "InteractableWindowsToaster", fake_toaster_factory)

    svc = NotificationService(test_mode=False)
    main_toaster = svc._get_toaster()
    assert main_toaster is not None
    assert main_toaster.notifierAUMID == APP_ID

    worker_toasters = []
    def worker():
        worker_toasters.append(svc._get_toaster())

    t = threading.Thread(target=worker)
    t.start()
    t.join()

    assert len(worker_toasters) == 1
    assert worker_toasters[0] is not main_toaster
    assert worker_toasters[0].notifierAUMID == APP_ID
    assert worker_toasters[0].thread_id != main_toaster.thread_id


def test_reminder_card_displays_local_time(qtbot, isolated_env):
    """Ensure ReminderCard converts UTC stored scheduled_at into local time instead of showing UTC."""
    from PySide6.QtWidgets import QLabel
    from app.ui.components.reminder_card import ReminderCard

    _, service, _, _, _ = isolated_env
    future_utc = datetime.now(timezone.utc) + timedelta(hours=3)
    rem = service.create_reminder(title="Timezone Check", scheduled_at=future_utc)
    card = ReminderCard(rem)
    qtbot.addWidget(card)

    expected_local = future_utc.astimezone().strftime("%b %d, %Y at %I:%M %p")
    label_texts = [lbl.text() for lbl in card.findChildren(QLabel)]
    assert any(expected_local in text for text in label_texts)


def test_reminder_dialog_defaults_to_current_date_time_and_preserves_exact_time(qtbot, isolated_env):
    """Ensure ReminderDialog defaults to today's current local date/time and preserves it on save & reopen."""
    from PySide6.QtCore import QDate, QTime
    from PySide6.QtWidgets import QLabel
    from app.ui.components.reminder_dialog import ReminderDialog
    from app.ui.components.reminder_card import ReminderCard

    _, service, _, _, _ = isolated_env
    before = datetime.now()
    dlg = ReminderDialog(service=service)
    qtbot.addWidget(dlg)

    # Default date and time match current local date/hour/minute
    assert dlg.date_picker.date() == QDate(before.year, before.month, before.day)
    assert dlg.time_picker.time().hour() == before.hour
    assert abs(dlg.time_picker.time().minute() - before.minute) <= 1

    # Save immediately with explicit local time (not 10:00)
    chosen_local = (before + timedelta(hours=2)).replace(second=0, microsecond=0)
    dlg.title_input.setText("Evening Walk")
    dlg.desc_input.setPlainText("30 minutes around park")
    dlg.date_picker.setDate(QDate(chosen_local.year, chosen_local.month, chosen_local.day))
    dlg.time_picker.setTime(QTime(chosen_local.hour, chosen_local.minute, 0))
    dlg._save_reminder()

    saved = dlg.saved_reminder
    assert saved is not None

    # Card displays exact local time
    card = ReminderCard(saved)
    qtbot.addWidget(card)
    expected_str = chosen_local.strftime("%b %d, %Y at %I:%M %p")
    assert any(expected_str in lbl.text() for lbl in card.findChildren(QLabel))

    # Reopening in Edit dialog displays the exact same local date & time
    edit_dlg = ReminderDialog(service=service, reminder=saved)
    qtbot.addWidget(edit_dlg)
    assert edit_dlg.date_picker.date() == QDate(chosen_local.year, chosen_local.month, chosen_local.day)
    assert edit_dlg.time_picker.time().hour() == chosen_local.hour
    assert edit_dlg.time_picker.time().minute() == chosen_local.minute


def test_reminder_card_has_complete_button_and_status_badges(qtbot, isolated_env):
    """Ensure pending cards expose an explicit Complete button and status badges distinguish states."""
    from PySide6.QtWidgets import QLabel, QPushButton
    from app.ui.components.reminder_card import ReminderCard

    _, service, _, _, _ = isolated_env
    rem = service.create_reminder(
        title="Pay Water Bill",
        scheduled_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )

    pending_card = ReminderCard(rem)
    qtbot.addWidget(pending_card)
    btn_texts = [b.text() for b in pending_card.findChildren(QPushButton)]
    lbl_texts = [l.text() for l in pending_card.findChildren(QLabel)]
    assert any("Complete" in t for t in btn_texts)
    assert "PENDING" in lbl_texts

    clicked = []
    pending_card.complete_clicked.connect(clicked.append)
    complete_btn = next(b for b in pending_card.findChildren(QPushButton) if "Complete" in b.text())
    complete_btn.click()
    assert clicked == [rem.id]

    completed_rem = service.complete_reminder(rem.id)
    comp_card = ReminderCard(completed_rem)
    qtbot.addWidget(comp_card)
    comp_lbls = [l.text() for l in comp_card.findChildren(QLabel)]
    assert "COMPLETED" in comp_lbls


def test_reminder_alert_popup_all_snooze_and_complete_actions(qtbot, isolated_env):
    """Verify ReminderAlertDialog displays all 5 snooze intervals (5m..1h), Complete, and Dismiss."""
    from app.ui.components.reminder_alert_popup import ReminderAlertDialog

    _, service, _, _, _ = isolated_env
    rem = service.create_reminder(
        title="Drink Water",
        description="Stay hydrated",
        scheduled_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        allow_past=True,
    )

    dlg = ReminderAlertDialog(rem)
    qtbot.addWidget(dlg)

    assert sorted(dlg.snooze_buttons.keys()) == [5, 10, 15, 30, 60]

    snoozed_events = []
    completed_events = []
    dismissed_events = []
    dlg.snooze_requested.connect(lambda rid, m: snoozed_events.append((rid, m)))
    dlg.complete_requested.connect(completed_events.append)
    dlg.dismiss_requested.connect(dismissed_events.append)

    for mins in (5, 10, 15, 30, 60):
        dlg.snooze_buttons[mins].click()
    assert snoozed_events == [(rem.id, 5), (rem.id, 10), (rem.id, 15), (rem.id, 30), (rem.id, 60)]

    dlg2 = ReminderAlertDialog(rem)
    qtbot.addWidget(dlg2)
    dlg2.complete_requested.connect(completed_events.append)
    dlg2.complete_btn.click()
    assert completed_events == [rem.id]

    dlg3 = ReminderAlertDialog(rem)
    qtbot.addWidget(dlg3)
    dlg3.dismiss_requested.connect(dismissed_events.append)
    dlg3.dismiss_btn.click()
    assert dismissed_events == [rem.id]


def test_repeated_snooze_and_dismiss_persistence_across_restart(isolated_env):
    """Verify repeated snoozes update without duplicates and snoozed reminders still fire if dismissed earlier."""
    _, service, settings, notif_svc, db_file = isolated_env
    scheduler = ReminderScheduler(service=service, notification_service=notif_svc, settings=settings)

    t0 = datetime.now(timezone.utc) - timedelta(minutes=2)
    rem = service.create_reminder(title="Standup Check", description="Daily check", scheduled_at=t0, allow_past=True)

    # Trigger 1
    assert len(scheduler.check_due_reminders(as_of=t0 + timedelta(seconds=10))) == 1
    # Dismiss notification, then Snooze 5 minutes
    service.dismiss_reminder(rem.id, as_of=t0 + timedelta(seconds=15))
    service.snooze_reminder(rem.id, snooze_minutes=5, as_of=t0 + timedelta(seconds=20))

    # Snooze again for 10 minutes without dismissing or completing (repeated snooze, no duplicate reminder row)
    service.snooze_reminder(rem.id, snooze_minutes=10, as_of=t0 + timedelta(minutes=5, seconds=30))
    assert len(service.list_reminders()) == 1

    # Simulate application restart using a new connection & scheduler
    new_conn = DatabaseConnection(db_file)
    new_service = ReminderService(new_conn)
    new_scheduler = ReminderScheduler(service=new_service, notification_service=notif_svc, settings=settings)

    reloaded = new_service.get_reminder(rem.id)
    assert reloaded.status == ReminderStatus.SNOOZED
    assert reloaded.description == "Daily check"

    # Fires cleanly after the snoozed time (t0 + 15m30s)
    res_after = new_scheduler.check_due_reminders(as_of=t0 + timedelta(minutes=16))
    assert len(res_after) == 1
    assert res_after[0][0].id == rem.id


