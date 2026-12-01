"""Background scheduler engine integrated with SQLite, APScheduler, and notifications."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional, Tuple

from apscheduler.schedulers.background import BackgroundScheduler

from app.database.exceptions import DuplicateOccurrenceError
from app.database.models import (
    NotificationHistory,
    NotificationStatus,
    Priority,
    RecurrenceRule,
    Reminder,
    ReminderStatus,
)
from app.notifications.service import NotificationResult, NotificationService
from app.services.recurrence import calculate_next_occurrence
from app.services.reminder_service import ReminderService
from app.settings.user_settings import UserSettings

logger = logging.getLogger(__name__)


class ReminderScheduler:
    """Manages background checking, dispatching, and recurrence progression for reminders."""

    def __init__(
        self,
        service: ReminderService,
        notification_service: NotificationService,
        settings: Optional[UserSettings] = None,
        tick_interval_seconds: int = 3,
        on_refresh_callback: Optional[Callable[[], None]] = None,
        on_reminder_triggered: Optional[Callable[[int, bool], None]] = None,
    ):
        self.service = service
        self.notification_service = notification_service
        self.settings = settings or UserSettings()
        self.tick_interval_seconds = tick_interval_seconds
        self.on_refresh_callback = on_refresh_callback
        self.on_reminder_triggered = on_reminder_triggered

        self._scheduler = BackgroundScheduler(daemon=True)
        self._is_paused = False
        self._is_running = False
        self._last_tick_time: Optional[datetime] = None

    @property
    def is_paused(self) -> bool:
        return self._is_paused

    @property
    def is_running(self) -> bool:
        return self._is_running

    def pause_notifications(self):
        """Temporarily suspend notification alerts."""
        self._is_paused = True
        logger.info("Scheduler notifications PAUSED.")

    def resume_notifications(self):
        """Resume notification alerts."""
        self._is_paused = False
        logger.info("Scheduler notifications RESUMED.")

    def _validate_eligibility(
        self,
        reminder_id: int,
        occ_dt: datetime,
        cycle_token: str,
        now_dt: datetime,
        is_advance: bool = False,
    ) -> Tuple[bool, Optional[Reminder], str]:
        """Validate eligibility before dispatching any notification.
        
        Safeguards:
        1. Reminder exists in database.
        2. Reminder is enabled.
        3. Reminder status is pending or snoozed (not completed or archived).
        4. Notification occurrence is due (or within advance alert window).
        5. Occurrence has not been dismissed.
        6. Reminder is not test data when in production mode.
        """
        rem = self.service.get_reminder(reminder_id)
        if not rem:
            return False, None, "Reminder record not found in database"
        if hasattr(rem, "is_enabled") and not getattr(rem, "is_enabled"):
            return False, rem, "Reminder is disabled"
        if rem.status not in (ReminderStatus.PENDING, ReminderStatus.SNOOZED):
            return False, rem, f"Reminder status is {rem.status.value}"

        occ_cmp = occ_dt if occ_dt.tzinfo else occ_dt.replace(tzinfo=timezone.utc)
        if not is_advance and occ_cmp > now_dt:
            return False, rem, f"Occurrence {occ_cmp.isoformat()} is not yet due"

        if rem.dismissed_at is not None:
            d_cmp = rem.dismissed_at if rem.dismissed_at.tzinfo else rem.dismissed_at.replace(tzinfo=timezone.utc)
            if d_cmp >= occ_cmp:
                return False, rem, f"Occurrence was dismissed at {d_cmp.isoformat()}"

        # Prevent automated test reminders from triggering in production
        is_test_mode = getattr(self.notification_service, "test_mode", False)
        if not is_test_mode:
            test_patterns = ("Concurrent Reminder #", "Due Task", "Unit Test", "QA Test", "Smoke Test", "[TEST]")
            if any(p in rem.title for p in test_patterns):
                return False, rem, "Blocked automated test reminder in production mode"

        return True, rem, "Eligible"

    def recover_missed_reminders_and_notify(self, as_of: Optional[datetime] = None) -> List[Reminder]:
        """Detect missed reminders upon startup or system wake, record them, and display notifications."""
        now_dt = as_of or datetime.now(timezone.utc)
        recovered = self.service.recover_missed_reminders(as_of=now_dt)
        if not recovered:
            return []

        sound_enabled = self.settings.get("sound_enabled", True)
        sound_name = self.settings.get("notification_sound", "default")
        custom_sound_path = self.settings.get("custom_sound_path", "")
        delivered = []
        for rem, msg in recovered:
            sched_time = rem.next_occurrence or rem.scheduled_at
            occ_token = f"missed_recovery_{rem.id}_{sched_time.isoformat() if sched_time else 'none'}"

            eligible, current_rem, reason = self._validate_eligibility(
                reminder_id=rem.id,
                occ_dt=sched_time or now_dt,
                cycle_token=occ_token,
                now_dt=now_dt,
            )
            if not eligible:
                logger.info(
                    "DIAGNOSTIC: Skipped recovery notification for reminder_id=%d, cycle_token=%s. Reason: %s",
                    rem.id,
                    occ_token,
                    reason,
                )
                continue

            logger.info(
                "DIAGNOSTIC: Delivering missed reminder notification: reminder_id=%d, occurrence_id=%s, cycle_token=%s, title='%s'",
                rem.id,
                occ_token,
                occ_token,
                rem.title,
            )
            try:
                self.notification_service.show_notification(
                    title=f"[Missed] {rem.title}",
                    message=f"Missed while device was off or application was closed.\n{rem.description or ''}".strip(),
                    reminder_id=rem.id,
                    scheduled_time=sched_time,
                    sound_enabled=sound_enabled,
                    sound_name=sound_name,
                    custom_sound_path=custom_sound_path,
                    priority=rem.priority.value if isinstance(rem.priority, Priority) else rem.priority,
                    allow_actions=True,
                )
                delivered.append(rem)
                if self.on_reminder_triggered:
                    try:
                        self.on_reminder_triggered(rem.id, True)
                    except Exception as cb_ex:
                        logger.debug("Reminder triggered callback error: %s", cb_ex)
            except Exception as e:
                logger.error("Failed to notify missed reminder %d: %s", rem.id, e)

        return delivered

    def start(self):
        """Start the background scheduler and run missed reminder recovery."""
        if self._is_running:
            return

        logger.info("Starting ReminderScheduler engine...")
        self._last_tick_time = datetime.now(timezone.utc)

        # 1. Recover missed reminders on startup and deliver notifications
        try:
            missed = self.recover_missed_reminders_and_notify()
            if missed:
                logger.info("Recovered and notified %d missed reminders on startup.", len(missed))
        except Exception as e:
            logger.error("Error during startup recovery: %s", e)

        # 2. Add recurring evaluation job
        self._scheduler.add_job(
            self._tick,
            "interval",
            seconds=self.tick_interval_seconds,
            id="my_reminder_eval_job",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        self._scheduler.start()
        self._is_running = True
        logger.info("ReminderScheduler started with tick interval %ds.", self.tick_interval_seconds)

        # 3. Perform immediate initial check
        try:
            self._tick()
        except Exception as e:
            logger.warning("Initial scheduler evaluation tick error: %s", e)

    def shutdown(self, wait: bool = False):
        """Stop background scheduler."""
        if self._is_running:
            self._scheduler.shutdown(wait=wait)
            self._is_running = False
            logger.info("ReminderScheduler shut down.")

    def _tick(self):
        """Periodic tick executed by background scheduler."""
        now_utc = datetime.now(timezone.utc)
        
        # Check for system sleep/wake or clock jump
        if self._last_tick_time is not None:
            elapsed = (now_utc - self._last_tick_time).total_seconds()
            if elapsed > (self.tick_interval_seconds * 4) or elapsed < 0:
                logger.info("System sleep/wake or clock jump detected (elapsed: %.1fs). Running recovery.", elapsed)
                try:
                    self.recover_missed_reminders_and_notify(as_of=now_utc)
                except Exception as ex:
                    logger.warning("Recovery on wake failed: %s", ex)
        self._last_tick_time = now_utc

        try:
            self.check_due_reminders(as_of=now_utc)
        except Exception as e:
            logger.error("Error in scheduler tick: %s", e, exc_info=True)

    def check_due_reminders(self, as_of: Optional[datetime] = None) -> List[Tuple[Reminder, NotificationResult]]:
        """Query SQLite for due reminders, deliver notifications, and record results.
        
        Handles:
        - Advance notifications (multiple notification times)
        - Simultaneous reminders (all due items are evaluated)
        - Duplicate prevention via unique occurrence_id in notification_history
        - 5-minute unacknowledged repeat cycle (stops on Snooze, Dismiss, or Complete)
        - Pause mode
        """
        now_dt = as_of or datetime.now(timezone.utc)
        due_reminders = self.service.get_missed_reminders(as_of=now_dt, unnotified_only=True)

        results: List[Tuple[Reminder, NotificationResult]] = []
        sound_enabled = self.settings.get("sound_enabled", True)
        sound_name = self.settings.get("notification_sound", "default")
        custom_sound_path = self.settings.get("custom_sound_path", "")

        # Check Pause State FIRST before dispatching occurrences
        if self._is_paused:
            if due_reminders:
                logger.info("Notifications paused: holding %d due reminder(s).", len(due_reminders))
                for rem in due_reminders:
                    res = NotificationResult(
                        success=False,
                        mechanism="held_paused",
                        timestamp=now_dt,
                        error_message="Notifications are currently paused by the user.",
                    )
                    results.append((rem, res))
            return results

        # --- A. Process Primary Due Notifications ---
        for rem in due_reminders:
            occ_dt = rem.next_occurrence or rem.scheduled_at
            occ_token = f"due_{rem.id}_{occ_dt.isoformat()}"

            # Safeguard Check: Verify reminder eligibility before attempting dispatch
            eligible, current_rem, reason = self._validate_eligibility(
                reminder_id=rem.id,
                occ_dt=occ_dt,
                cycle_token=occ_token,
                now_dt=now_dt,
            )
            if not eligible:
                logger.info("DIAGNOSTIC: Skipped due reminder ID %d (%s). Reason: %s", rem.id, occ_token, reason)
                continue

            logger.info(
                "DIAGNOSTIC: Due notification cycle starting: reminder_id=%d, occurrence_id=%s, title='%s'",
                rem.id,
                occ_token,
                rem.title,
            )

            # Duplicate Prevention Check
            try:
                self.service.record_notification_event(
                    reminder_id=rem.id,
                    occurrence_id=occ_token,
                    scheduled_time=occ_dt,
                    triggered_at=now_dt,
                    status=NotificationStatus.TRIGGERED,
                    details="Scheduler evaluated primary occurrence.",
                    ignore_duplicate=False,
                )
            except DuplicateOccurrenceError:
                continue
            except Exception as e:
                logger.error("Failed to record trigger token for reminder %d: %s", rem.id, e)
                continue

            # Dispatch Notification
            try:
                res = self.notification_service.show_notification(
                    title=rem.title,
                    message=rem.description or f"Priority: {rem.priority.value} • Category: {rem.category}",
                    reminder_id=rem.id,
                    scheduled_time=occ_dt,
                    sound_enabled=sound_enabled,
                    sound_name=sound_name,
                    custom_sound_path=custom_sound_path,
                    priority=rem.priority.value if isinstance(rem.priority, Priority) else rem.priority,
                    allow_actions=True,
                )
            except Exception as e:
                logger.error("Notification dispatch failed for reminder %d: %s", rem.id, e, exc_info=True)
                res = NotificationResult(
                    success=False,
                    mechanism="exception",
                    timestamp=now_dt,
                    error_message=str(e),
                )

            # Record Delivery Status
            status_enum = NotificationStatus.DELIVERED if res.success else NotificationStatus.MISSED
            try:
                sql = "UPDATE notification_history SET status = ?, details = ? WHERE occurrence_id = ?"
                with self.service.db_conn.transaction() as conn:
                    conn.execute(sql, (status_enum.value, f"Mechanism: {res.mechanism}. Error: {res.error_message}", occ_token))
            except Exception as e:
                logger.warning("Could not update history status for %s: %s", occ_token, e)

            results.append((rem, res))
            if res.success and self.on_reminder_triggered:
                try:
                    self.on_reminder_triggered(rem.id, False)
                except Exception as cb_ex:
                    logger.debug("Reminder triggered callback error: %s", cb_ex)

        # --- B. Process Advance Notifications (Multiple Notification Times) ---
        all_active = self.service.list_reminders(limit=500)
        for rem in all_active:
            if rem.status not in (ReminderStatus.PENDING, ReminderStatus.SNOOZED):
                continue
            if not rem.advance_notices or not rem.advance_notices.strip():
                continue
            occ_dt = rem.next_occurrence or rem.scheduled_at
            occ_dt_cmp = occ_dt if occ_dt.tzinfo else occ_dt.replace(tzinfo=timezone.utc)
            if occ_dt_cmp <= now_dt:
                continue

            for offset_part in rem.advance_notices.split(","):
                offset_part = offset_part.strip()
                if not offset_part.isdigit():
                    continue
                offset_mins = int(offset_part)
                if offset_mins <= 0:
                    continue
                adv_time = occ_dt_cmp - timedelta(minutes=offset_mins)
                if adv_time <= now_dt < occ_dt_cmp:
                    adv_token = f"adv_{rem.id}_{occ_dt.isoformat()}_{offset_mins}m"

                    eligible, current_rem, reason = self._validate_eligibility(
                        reminder_id=rem.id,
                        occ_dt=occ_dt,
                        cycle_token=adv_token,
                        now_dt=now_dt,
                        is_advance=True,
                    )
                    if not eligible:
                        logger.info("DIAGNOSTIC: Skipped advance reminder ID %d (%s). Reason: %s", rem.id, adv_token, reason)
                        continue

                    try:
                        self.service.record_notification_event(
                            reminder_id=rem.id,
                            occurrence_id=adv_token,
                            scheduled_time=occ_dt,
                            triggered_at=now_dt,
                            status=NotificationStatus.TRIGGERED,
                            details=f"Advance alert {offset_mins}m prior.",
                            ignore_duplicate=False,
                        )
                    except DuplicateOccurrenceError:
                        continue
                    except Exception as e:
                        continue

                    res = self.notification_service.show_notification(
                        title=f"Upcoming ({offset_mins}m): {rem.title}",
                        message=rem.description or f"Scheduled for {occ_dt.strftime('%b %d at %I:%M %p')}",
                        reminder_id=rem.id,
                        scheduled_time=occ_dt,
                        sound_enabled=sound_enabled,
                        sound_name=sound_name,
                        custom_sound_path=custom_sound_path,
                        priority=rem.priority.value if isinstance(rem.priority, Priority) else rem.priority,
                        allow_actions=True,
                    )
                    status_enum = NotificationStatus.DELIVERED if res.success else NotificationStatus.MISSED
                    try:
                        sql = "UPDATE notification_history SET status = ?, details = ? WHERE occurrence_id = ?"
                        with self.service.db_conn.transaction() as conn:
                            conn.execute(sql, (status_enum.value, f"Mechanism: {res.mechanism}", adv_token))
                    except Exception:
                        pass
                    results.append((rem, res))

        # --- C. Process 5-Minute Unacknowledged Repeats ---
        for rem in all_active:
            if rem.status not in (ReminderStatus.PENDING, ReminderStatus.SNOOZED):
                continue
            occ_dt = rem.next_occurrence or rem.scheduled_at
            occ_dt_cmp = occ_dt if occ_dt.tzinfo else occ_dt.replace(tzinfo=timezone.utc)
            if occ_dt_cmp > now_dt:
                continue  # Future / not due yet

            # Check if dismissed (Dismiss stops 5-minute repeats)
            if rem.dismissed_at is not None:
                d_cmp = rem.dismissed_at if rem.dismissed_at.tzinfo else rem.dismissed_at.replace(tzinfo=timezone.utc)
                if d_cmp >= occ_dt_cmp:
                    continue  # User dismissed this occurrence; stop repeating

            # Retrieve event history for this reminder occurrence
            hist = self.service.get_notification_history(rem.id)
            occ_events = [
                h for h in hist
                if h.occurrence_id == f"due_{rem.id}_{occ_dt.isoformat()}"
                or h.occurrence_id.startswith(f"repeat_{rem.id}_{occ_dt.isoformat()}_")
            ]
            if not occ_events:
                continue

            # If user completed it, stop repeating
            if any(h.status == NotificationStatus.COMPLETED for h in occ_events):
                continue

            # Determine elapsed time since last notification
            last_triggered = max(h.triggered_at for h in occ_events)
            last_triggered_cmp = last_triggered if last_triggered.tzinfo else last_triggered.replace(tzinfo=timezone.utc)
            elapsed_sec = (now_dt - last_triggered_cmp).total_seconds()

            # Repeat notification every 5 minutes (300 seconds)
            if elapsed_sec >= 300:
                repeat_count = len([h for h in occ_events if "repeat_" in h.occurrence_id]) + 1
                repeat_token = f"repeat_{rem.id}_{occ_dt.isoformat()}_{repeat_count}"

                eligible, current_rem, reason = self._validate_eligibility(
                    reminder_id=rem.id,
                    occ_dt=occ_dt,
                    cycle_token=repeat_token,
                    now_dt=now_dt,
                )
                if not eligible:
                    logger.info("DIAGNOSTIC: Skipped repeat reminder ID %d (%s). Reason: %s", rem.id, repeat_token, reason)
                    continue

                logger.info("Repeating unacknowledged notification (cycle %d) for reminder %d: '%s'", repeat_count, rem.id, rem.title)
                try:
                    self.service.record_notification_event(
                        reminder_id=rem.id,
                        occurrence_id=repeat_token,
                        scheduled_time=occ_dt,
                        triggered_at=now_dt,
                        status=NotificationStatus.TRIGGERED,
                        details=f"Unacknowledged repeat notification #{repeat_count}",
                        ignore_duplicate=False,
                    )
                except DuplicateOccurrenceError:
                    continue
                except Exception as e:
                    continue

                res = self.notification_service.show_notification(
                    title=f"[Reminder] {rem.title}",
                    message=rem.description or f"Priority: {rem.priority.value} • Category: {rem.category}",
                    reminder_id=rem.id,
                    scheduled_time=occ_dt,
                    sound_enabled=sound_enabled,
                    sound_name=sound_name,
                    custom_sound_path=custom_sound_path,
                    priority=rem.priority.value if isinstance(rem.priority, Priority) else rem.priority,
                    allow_actions=True,
                )
                status_enum = NotificationStatus.DELIVERED if res.success else NotificationStatus.MISSED
                try:
                    sql = "UPDATE notification_history SET status = ?, details = ? WHERE occurrence_id = ?"
                    with self.service.db_conn.transaction() as conn:
                        conn.execute(sql, (status_enum.value, f"Mechanism: {res.mechanism}", repeat_token))
                except Exception:
                    pass
                results.append((rem, res))
                if res.success and self.on_reminder_triggered:
                    try:
                        self.on_reminder_triggered(rem.id, False)
                    except Exception as cb_ex:
                        logger.debug("Reminder triggered callback error: %s", cb_ex)

        if results and self.on_refresh_callback:
            try:
                self.on_refresh_callback()
            except Exception as e:
                logger.debug("Refresh callback failed: %s", e)

        return results

    def schedule_test_notification(
        self,
        seconds: int = 15,
        title: str = "Test Reminder",
        message: str = "This is a real scheduled notification test.",
    ) -> Reminder:
        """Schedule a real reminder in the future (10–30s) to verify actual scheduler triggering."""
        target_dt = datetime.now(timezone.utc) + timedelta(seconds=max(1, seconds))
        created = self.service.create_reminder(
            title=title,
            description=message,
            scheduled_at=target_dt,
            category="Test",
            priority=Priority.HIGH,
            recurrence_rule=RecurrenceRule.NONE,
            allow_past=True,
        )
        logger.info("Scheduled real test notification (ID %d) due in %d seconds at %s", created.id, seconds, target_dt)
        return created

