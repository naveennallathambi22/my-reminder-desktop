"""Core business logic for reminders, CRUD, recurrence transitions, and notification history."""

import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from app.database.connection import DatabaseConnection
from app.database.exceptions import (
    DuplicateOccurrenceError,
    ReminderNotFoundError,
    ValidationError,
)
from app.database.models import (
    NotificationHistory,
    NotificationStatus,
    Priority,
    RecurrenceRule,
    Reminder,
    ReminderStatus,
)
from app.services.recurrence import calculate_next_occurrence

logger = logging.getLogger(__name__)


class ReminderService:
    """Provides validated CRUD, occurrence tracking, snooze, and recovery operations."""

    def __init__(self, db_conn: DatabaseConnection):
        self.db_conn = db_conn

    # -------------------------------------------------------------------------
    # Input Validation Helpers
    # -------------------------------------------------------------------------

    def _validate_reminder_input(
        self,
        title: str,
        scheduled_at: datetime,
        priority: Priority,
        recurrence_rule: RecurrenceRule,
        allow_past: bool = False,
        recurrence_interval: int = 1,
    ) -> None:
        """Validate input parameters for creating or updating a reminder."""
        if not title or not title.strip():
            raise ValidationError("Reminder title cannot be empty or blank.")

        if len(title.strip()) > 255:
            raise ValidationError("Reminder title cannot exceed 255 characters.")

        if not isinstance(scheduled_at, datetime):
            raise ValidationError("scheduled_at must be a valid datetime instance.")

        if recurrence_interval < 1:
            raise ValidationError("Recurrence interval must be at least 1.")

        if not allow_past and recurrence_rule == RecurrenceRule.NONE:
            now_utc = datetime.now(timezone.utc)
            sched_utc = scheduled_at if scheduled_at.tzinfo else scheduled_at.replace(tzinfo=timezone.utc)
            if sched_utc < now_utc - timedelta(seconds=60):
                raise ValidationError("Cannot schedule a one-time reminder in the past.")

        if not isinstance(priority, Priority):
            try:
                Priority(str(priority))
            except ValueError:
                raise ValidationError(f"Invalid priority: {priority}")

        if not isinstance(recurrence_rule, RecurrenceRule):
            try:
                RecurrenceRule(str(recurrence_rule))
            except ValueError:
                raise ValidationError(f"Invalid recurrence rule: {recurrence_rule}")

    # -------------------------------------------------------------------------
    # CRUD Operations
    # -------------------------------------------------------------------------

    def create_reminder(
        self,
        title: str,
        scheduled_at: datetime,
        description: Optional[str] = None,
        timezone_str: str = "UTC",
        category: str = "General",
        priority: Priority = Priority.MEDIUM,
        recurrence_rule: RecurrenceRule = RecurrenceRule.NONE,
        allow_past: bool = False,
        recurrence_interval: int = 1,
        recurrence_days: Optional[str] = None,
        advance_notices: Optional[str] = None,
    ) -> Reminder:
        """Create and persist a new reminder."""
        self._validate_reminder_input(
            title=title,
            scheduled_at=scheduled_at,
            priority=priority,
            recurrence_rule=recurrence_rule,
            allow_past=allow_past,
            recurrence_interval=recurrence_interval,
        )

        now_utc = datetime.now(timezone.utc)
        target_day = scheduled_at.day if recurrence_rule == RecurrenceRule.MONTHLY else None
        
        # Calculate initial next_occurrence
        if allow_past or recurrence_rule == RecurrenceRule.NONE:
            next_occ = scheduled_at
        else:
            sched_cmp = scheduled_at if scheduled_at.tzinfo else scheduled_at.replace(tzinfo=timezone.utc)
            if sched_cmp <= now_utc:
                next_occ = calculate_next_occurrence(
                    scheduled_at=scheduled_at,
                    rule=recurrence_rule,
                    after_dt=now_utc,
                    target_day_of_month=target_day,
                    tz_name=timezone_str,
                    recurrence_interval=recurrence_interval,
                    recurrence_days=recurrence_days,
                )
            else:
                next_occ = scheduled_at

        sql = """
            INSERT INTO reminders (
                title, description, scheduled_at, timezone, category,
                priority, recurrence_rule, status, target_day_of_month,
                created_at, updated_at, next_occurrence,
                recurrence_interval, recurrence_days, advance_notices
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            title.strip(),
            description.strip() if description else None,
            scheduled_at.isoformat(),
            timezone_str,
            category.strip() if category else "General",
            priority.value if isinstance(priority, Priority) else priority,
            recurrence_rule.value if isinstance(recurrence_rule, RecurrenceRule) else recurrence_rule,
            ReminderStatus.PENDING.value,
            target_day,
            now_utc.isoformat(),
            now_utc.isoformat(),
            next_occ.isoformat() if next_occ else None,
            recurrence_interval,
            recurrence_days.strip() if recurrence_days else None,
            advance_notices.strip() if advance_notices else None,
        )

        with self.db_conn.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            reminder_id = cursor.lastrowid

        return self.get_reminder(reminder_id)

    def get_reminder(self, reminder_id: int) -> Reminder:
        """Retrieve a reminder by its ID."""
        sql = "SELECT * FROM reminders WHERE id = ?"
        with self.db_conn.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, (reminder_id,))
            row = cursor.fetchone()

        if not row:
            raise ReminderNotFoundError(reminder_id)

        return self._row_to_reminder(row)

    def list_reminders(
        self,
        status: Optional[ReminderStatus] = None,
        category: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Reminder]:
        """List reminders with optional filtering."""
        query = "SELECT * FROM reminders WHERE 1=1"
        params = []

        if status:
            query += " AND status = ?"
            params.append(status.value if isinstance(status, ReminderStatus) else status)

        if category:
            query += " AND category = ?"
            params.append(category)

        query += " ORDER BY next_occurrence ASC, scheduled_at ASC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self.db_conn.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()

        return [self._row_to_reminder(row) for row in rows]

    def update_reminder(
        self,
        reminder_id: int,
        title: Optional[str] = None,
        description: Optional[str] = None,
        scheduled_at: Optional[datetime] = None,
        category: Optional[str] = None,
        priority: Optional[Priority] = None,
        recurrence_rule: Optional[RecurrenceRule] = None,
        timezone_str: Optional[str] = None,
        recurrence_interval: Optional[int] = None,
        recurrence_days: Optional[str] = None,
        advance_notices: Optional[str] = None,
    ) -> Reminder:
        """Update fields of an existing reminder."""
        existing = self.get_reminder(reminder_id)

        new_title = title if title is not None else existing.title
        new_sched = scheduled_at if scheduled_at is not None else existing.scheduled_at
        new_prio = priority if priority is not None else existing.priority
        new_rule = recurrence_rule if recurrence_rule is not None else existing.recurrence_rule
        new_tz = timezone_str if timezone_str is not None else existing.timezone
        new_cat = category if category is not None else existing.category
        new_desc = description if description is not None else existing.description
        new_interval = recurrence_interval if recurrence_interval is not None else existing.recurrence_interval
        new_days = recurrence_days if recurrence_days is not None else existing.recurrence_days
        new_adv = advance_notices if advance_notices is not None else existing.advance_notices

        self._validate_reminder_input(
            title=new_title,
            scheduled_at=new_sched,
            priority=new_prio,
            recurrence_rule=new_rule,
            allow_past=True,
            recurrence_interval=new_interval,
        )

        now_utc = datetime.now(timezone.utc)
        target_day = new_sched.day if new_rule == RecurrenceRule.MONTHLY else None
        schedule_changed = scheduled_at is not None and scheduled_at != existing.scheduled_at
        new_status = (
            ReminderStatus.PENDING.value
            if schedule_changed and existing.status != ReminderStatus.COMPLETED
            else existing.status.value
        )
        new_dismissed = None if schedule_changed else (existing.dismissed_at.isoformat() if existing.dismissed_at else None)

        # Recalculate next occurrence if schedule or rule changed
        if new_rule == RecurrenceRule.NONE:
            next_occ = new_sched
        else:
            sched_cmp = new_sched if new_sched.tzinfo else new_sched.replace(tzinfo=timezone.utc)
            if sched_cmp <= now_utc:
                next_occ = calculate_next_occurrence(
                    scheduled_at=new_sched,
                    rule=new_rule,
                    after_dt=now_utc,
                    target_day_of_month=target_day,
                    tz_name=new_tz,
                    recurrence_interval=new_interval,
                    recurrence_days=new_days,
                )
            else:
                next_occ = new_sched

        sql = """
            UPDATE reminders SET
                title = ?, description = ?, scheduled_at = ?, timezone = ?,
                category = ?, priority = ?, recurrence_rule = ?, status = ?, target_day_of_month = ?,
                updated_at = ?, next_occurrence = ?, dismissed_at = ?,
                recurrence_interval = ?, recurrence_days = ?, advance_notices = ?
            WHERE id = ?
        """
        params = (
            new_title.strip(),
            new_desc.strip() if new_desc else None,
            new_sched.isoformat(),
            new_tz,
            new_cat.strip() if new_cat else "General",
            new_prio.value if isinstance(new_prio, Priority) else new_prio,
            new_rule.value if isinstance(new_rule, RecurrenceRule) else new_rule,
            new_status,
            target_day,
            now_utc.isoformat(),
            next_occ.isoformat() if next_occ else None,
            new_dismissed,
            new_interval,
            new_days.strip() if new_days else None,
            new_adv.strip() if new_adv else None,
            reminder_id,
        )

        with self.db_conn.transaction() as conn:
            conn.execute(sql, params)

        return self.get_reminder(reminder_id)

    def delete_reminder(self, reminder_id: int) -> bool:
        """Delete a reminder and its history."""
        # Verify existence
        self.get_reminder(reminder_id)

        sql = "DELETE FROM reminders WHERE id = ?"
        with self.db_conn.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, (reminder_id,))
            return cursor.rowcount > 0

    # -------------------------------------------------------------------------
    # State Transitions: Complete, Snooze, Dismiss, Reschedule
    # -------------------------------------------------------------------------

    def complete_reminder(self, reminder_id: int, as_of: Optional[datetime] = None) -> Reminder:
        """Mark current occurrence as completed.
        
        Semantics:
        - One-time reminder: status -> COMPLETED, next_occurrence -> None.
        - Recurring reminder: records completed occurrence, status remains PENDING,
          and next_occurrence advances to the next future occurrence.
        - Resets dismissed_at to NULL.
        """
        reminder = self.get_reminder(reminder_id)
        now_dt = as_of or datetime.now(timezone.utc)

        # Record notification history event
        occ_id = f"rem_{reminder.id}_{reminder.next_occurrence.isoformat() if reminder.next_occurrence else now_dt.isoformat()}"
        self.record_notification_event(
            reminder_id=reminder.id,
            occurrence_id=occ_id,
            scheduled_time=reminder.next_occurrence or reminder.scheduled_at,
            triggered_at=now_dt,
            status=NotificationStatus.COMPLETED,
            details="Marked completed by user",
            ignore_duplicate=True,
        )

        if reminder.recurrence_rule == RecurrenceRule.NONE:
            # Mark completely done
            sql = """
                UPDATE reminders SET
                    status = ?, next_occurrence = NULL, dismissed_at = NULL, updated_at = ?
                WHERE id = ?
            """
            with self.db_conn.transaction() as conn:
                conn.execute(sql, (ReminderStatus.COMPLETED.value, now_dt.isoformat(), reminder_id))
        else:
            # Advance to next occurrence
            next_occ = calculate_next_occurrence(
                scheduled_at=reminder.scheduled_at,
                rule=reminder.recurrence_rule,
                after_dt=now_dt,
                target_day_of_month=reminder.target_day_of_month,
                tz_name=reminder.timezone,
                recurrence_interval=reminder.recurrence_interval,
                recurrence_days=reminder.recurrence_days,
            )
            sql = """
                UPDATE reminders SET
                    status = ?, next_occurrence = ?, dismissed_at = NULL, updated_at = ?
                WHERE id = ?
            """
            with self.db_conn.transaction() as conn:
                conn.execute(
                    sql,
                    (
                        ReminderStatus.PENDING.value,
                        next_occ.isoformat() if next_occ else None,
                        now_dt.isoformat(),
                        reminder_id,
                    ),
                )

        return self.get_reminder(reminder_id)

    def snooze_reminder(
        self,
        reminder_id: int,
        snooze_minutes: int = 15,
        as_of: Optional[datetime] = None,
    ) -> Reminder:
        """Temporarily delay reminder occurrence by snooze_minutes.
        
        Semantics:
        - Validates snooze_minutes > 0.
        - Status becomes SNOOZED.
        - next_occurrence is set to now + snooze_minutes.
        - Resets dismissed_at to NULL.
        """
        if snooze_minutes <= 0:
            raise ValidationError("Snooze duration must be greater than 0 minutes.")

        reminder = self.get_reminder(reminder_id)
        now_dt = as_of or datetime.now(timezone.utc)
        snoozed_dt = now_dt + timedelta(minutes=snooze_minutes)

        occ_id = f"snooze_{reminder.id}_{now_dt.isoformat()}"
        self.record_notification_event(
            reminder_id=reminder.id,
            occurrence_id=occ_id,
            scheduled_time=reminder.next_occurrence or now_dt,
            triggered_at=now_dt,
            status=NotificationStatus.SNOOZED,
            details=f"Snoozed for {snooze_minutes} minutes until {snoozed_dt.isoformat()}",
            ignore_duplicate=True,
        )

        sql = """
            UPDATE reminders SET
                status = ?, next_occurrence = ?, dismissed_at = NULL, updated_at = ?
            WHERE id = ?
        """
        with self.db_conn.transaction() as conn:
            conn.execute(
                sql,
                (
                    ReminderStatus.SNOOZED.value,
                    snoozed_dt.isoformat(),
                    now_dt.isoformat(),
                    reminder_id,
                ),
            )

        return self.get_reminder(reminder_id)

    def dismiss_reminder(
        self,
        reminder_id: int,
        as_of: Optional[datetime] = None,
    ) -> Reminder:
        """Dismiss active alert for this occurrence.
        
        Semantics:
        - Keeps reminder pending (does NOT mark it completed).
        - Sets dismissed_at to now, stopping its 5-minute repeat cycle.
        - Records a DISMISSED event in notification_history.
        - Allows the user to snooze or complete it later.
        """
        reminder = self.get_reminder(reminder_id)
        now_dt = as_of or datetime.now(timezone.utc)
        occ_dt = reminder.next_occurrence or reminder.scheduled_at

        occ_id = f"dismiss_{reminder.id}_{occ_dt.isoformat()}"
        self.record_notification_event(
            reminder_id=reminder.id,
            occurrence_id=occ_id,
            scheduled_time=occ_dt,
            triggered_at=now_dt,
            status=NotificationStatus.DISMISSED,
            details="Alert dismissed by user; repeat cycle stopped",
            ignore_duplicate=True,
        )

        sql = "UPDATE reminders SET dismissed_at = ?, updated_at = ? WHERE id = ?"
        with self.db_conn.transaction() as conn:
            conn.execute(sql, (now_dt.isoformat(), now_dt.isoformat(), reminder_id))

        return self.get_reminder(reminder_id)

    def reschedule_reminder(
        self,
        reminder_id: int,
        new_scheduled_at: datetime,
    ) -> Reminder:
        """Reschedule a reminder to a new primary time."""
        if not isinstance(new_scheduled_at, datetime):
            raise ValidationError("new_scheduled_at must be a valid datetime instance.")

        return self.update_reminder(
            reminder_id=reminder_id,
            scheduled_at=new_scheduled_at,
        )

    # -------------------------------------------------------------------------
    # Notification Event History & Duplicate Prevention
    # -------------------------------------------------------------------------

    def record_notification_event(
        self,
        reminder_id: int,
        occurrence_id: str,
        scheduled_time: datetime,
        triggered_at: datetime,
        status: NotificationStatus = NotificationStatus.TRIGGERED,
        details: Optional[str] = None,
        ignore_duplicate: bool = False,
    ) -> NotificationHistory:
        """Record an alert event. Enforces unique occurrence_id without redundant rollbacks."""
        # 1. Check existing occurrence first to prevent avoidable transaction rollback warnings
        existing = self.get_notification_event_by_occurrence(occurrence_id)
        if existing is not None:
            if ignore_duplicate:
                logger.debug("Duplicate occurrence %s ignored.", occurrence_id)
                return existing
            raise DuplicateOccurrenceError(
                f"Notification occurrence '{occurrence_id}' has already been processed."
            )

        sql = """
            INSERT INTO notification_history (
                reminder_id, occurrence_id, scheduled_time, triggered_at, status, details
            ) VALUES (?, ?, ?, ?, ?, ?)
        """
        params = (
            reminder_id,
            occurrence_id,
            scheduled_time.isoformat(),
            triggered_at.isoformat(),
            status.value if isinstance(status, NotificationStatus) else status,
            details,
        )

        try:
            with self.db_conn.transaction() as conn:
                cursor = conn.cursor()
                cursor.execute(sql, params)
                event_id = cursor.lastrowid
        except Exception as e:
            if "UNIQUE constraint failed" in str(e) or "occurrence_id" in str(e):
                if ignore_duplicate:
                    logger.debug("Duplicate occurrence %s ignored after conflict.", occurrence_id)
                    conflicted = self.get_notification_event_by_occurrence(occurrence_id)
                    if conflicted:
                        return conflicted
                raise DuplicateOccurrenceError(
                    f"Notification occurrence '{occurrence_id}' has already been processed."
                ) from e
            raise

        return NotificationHistory(
            id=event_id,
            reminder_id=reminder_id,
            occurrence_id=occurrence_id,
            scheduled_time=scheduled_time,
            triggered_at=triggered_at,
            status=status,
            details=details,
        )

    def get_notification_event_by_occurrence(self, occurrence_id: str) -> Optional[NotificationHistory]:
        """Retrieve notification event by occurrence token."""
        sql = "SELECT * FROM notification_history WHERE occurrence_id = ?"
        with self.db_conn.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, (occurrence_id,))
            row = cursor.fetchone()

        if not row:
            return None

        return NotificationHistory(
            id=row["id"],
            reminder_id=row["reminder_id"],
            occurrence_id=row["occurrence_id"],
            scheduled_time=datetime.fromisoformat(row["scheduled_time"]),
            triggered_at=datetime.fromisoformat(row["triggered_at"]),
            status=NotificationStatus(row["status"]),
            details=row["details"],
        )

    def get_notification_history(self, reminder_id: int) -> List[NotificationHistory]:
        """Get history of all events for a reminder."""
        sql = "SELECT * FROM notification_history WHERE reminder_id = ? ORDER BY triggered_at ASC"
        with self.db_conn.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, (reminder_id,))
            rows = cursor.fetchall()

        return [
            NotificationHistory(
                id=r["id"],
                reminder_id=r["reminder_id"],
                occurrence_id=r["occurrence_id"],
                scheduled_time=datetime.fromisoformat(r["scheduled_time"]),
                triggered_at=datetime.fromisoformat(r["triggered_at"]),
                status=NotificationStatus(r["status"]),
                details=r["details"],
            )
            for r in rows
        ]

    # -------------------------------------------------------------------------
    # Restart Recovery & Missed Occurrences
    # -------------------------------------------------------------------------

    def get_missed_reminders(
        self,
        as_of: Optional[datetime] = None,
        unnotified_only: bool = False,
    ) -> List[Reminder]:
        """Find reminders that should have fired prior to as_of but were missed.
        
        If unnotified_only is True, excludes reminders whose current next_occurrence
        has already been recorded in notification_history.
        """
        now_dt = as_of or datetime.now(timezone.utc)
        if unnotified_only:
            sql = """
                SELECT r.* FROM reminders r
                WHERE r.status IN ('PENDING', 'SNOOZED')
                  AND r.next_occurrence IS NOT NULL
                  AND r.next_occurrence <= ?
                  AND NOT EXISTS (
                      SELECT 1 FROM notification_history nh
                      WHERE nh.reminder_id = r.id
                        AND (
                            nh.occurrence_id = 'due_' || r.id || '_' || r.next_occurrence
                            OR nh.occurrence_id = 'missed_' || r.id || '_' || r.next_occurrence
                            OR nh.occurrence_id = 'occ_' || r.id || '_' || r.next_occurrence
                        )
                  )
                ORDER BY r.next_occurrence ASC
            """
        else:
            sql = """
                SELECT * FROM reminders
                WHERE status IN ('PENDING', 'SNOOZED')
                  AND next_occurrence IS NOT NULL
                  AND next_occurrence <= ?
                ORDER BY next_occurrence ASC
            """
        with self.db_conn.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, (now_dt.isoformat(),))
            rows = cursor.fetchall()

        return [self._row_to_reminder(r) for r in rows]

    def recover_missed_reminders(self, as_of: Optional[datetime] = None) -> List[Tuple[Reminder, str]]:
        """Process missed reminders on application startup.
        
        Records a MISSED event in notification history and advances recurring reminders.
        """
        now_dt = as_of or datetime.now(timezone.utc)
        missed = self.get_missed_reminders(as_of=now_dt, unnotified_only=True)
        recovery_summary: List[Tuple[Reminder, str]] = []

        for r in missed:
            occ_token = f"missed_{r.id}_{r.next_occurrence.isoformat()}"
            self.record_notification_event(
                reminder_id=r.id,
                occurrence_id=occ_token,
                scheduled_time=r.next_occurrence,
                triggered_at=now_dt,
                status=NotificationStatus.MISSED,
                details="Recorded during startup recovery",
                ignore_duplicate=True,
            )

            if r.recurrence_rule == RecurrenceRule.NONE:
                # Keep status as SNOOZED or PENDING so user can view missed alert
                recovery_summary.append((r, "One-time missed occurrence logged."))
            else:
                # Advance next occurrence forward past current time
                next_occ = calculate_next_occurrence(
                    scheduled_at=r.scheduled_at,
                    rule=r.recurrence_rule,
                    after_dt=now_dt,
                    target_day_of_month=r.target_day_of_month,
                    tz_name=r.timezone,
                )
                sql = "UPDATE reminders SET next_occurrence = ?, updated_at = ? WHERE id = ?"
                with self.db_conn.transaction() as conn:
                    conn.execute(sql, (next_occ.isoformat() if next_occ else None, now_dt.isoformat(), r.id))
                updated = self.get_reminder(r.id)
                recovery_summary.append((updated, f"Advanced recurring schedule to {next_occ}"))

        return recovery_summary

    # -------------------------------------------------------------------------
    # Internal Deserialization
    # -------------------------------------------------------------------------

    def _row_to_reminder(self, row) -> Reminder:
        """Convert an SQLite Row into a typed Reminder dataclass."""
        keys = row.keys() if hasattr(row, "keys") else []
        return Reminder(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            scheduled_at=datetime.fromisoformat(row["scheduled_at"]),
            timezone=row["timezone"],
            category=row["category"],
            priority=Priority(row["priority"]),
            recurrence_rule=RecurrenceRule(row["recurrence_rule"]),
            status=ReminderStatus(row["status"]),
            target_day_of_month=row["target_day_of_month"],
            created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else None,
            updated_at=datetime.fromisoformat(row["updated_at"]) if row["updated_at"] else None,
            next_occurrence=datetime.fromisoformat(row["next_occurrence"]) if row["next_occurrence"] else None,
            recurrence_interval=row["recurrence_interval"] if "recurrence_interval" in keys and row["recurrence_interval"] is not None else 1,
            recurrence_days=row["recurrence_days"] if "recurrence_days" in keys else None,
            advance_notices=row["advance_notices"] if "advance_notices" in keys else None,
            dismissed_at=datetime.fromisoformat(row["dismissed_at"]) if "dismissed_at" in keys and row["dismissed_at"] else None,
        )
