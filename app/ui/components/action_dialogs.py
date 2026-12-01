"""Snooze and Reschedule action dialogs."""

from datetime import datetime, timezone
from PySide6.QtCore import QDate, QTime, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QDateEdit,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
)

from app.database.models import Reminder
from app.services.reminder_service import ReminderService


class SnoozeDialog(QDialog):
    """Dialog to delay a reminder for a chosen duration."""

    def __init__(self, reminder: Reminder, service: ReminderService, default_minutes: int = 15, parent=None):
        super().__init__(parent)
        self.reminder = reminder
        self.service = service
        self.selected_minutes = default_minutes
        self.setWindowTitle(f"Snooze: {reminder.title}")
        self.setMinimumWidth(360)
        self.setModal(True)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        title_lbl = QLabel(f"Snooze Reminder")
        title_lbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #F8FAFC;")
        layout.addWidget(title_lbl)

        sub_lbl = QLabel(f"Choose delay for '{self.reminder.title}':")
        sub_lbl.setStyleSheet("color: #94A3B8; font-size: 13px;")
        sub_lbl.setWordWrap(True)
        layout.addWidget(sub_lbl)

        # Quick options
        self.btn_group = QButtonGroup(self)
        preset_box = QVBoxLayout()
        preset_box.setSpacing(8)

        presets = [
            (5, "5 minutes"),
            (10, "10 minutes"),
            (15, "15 minutes"),
            (30, "30 minutes"),
            (60, "1 hour"),
        ]

        for mins, text in presets:
            rb = QRadioButton(text)
            if mins == self.selected_minutes:
                rb.setChecked(True)
            self.btn_group.addButton(rb, mins)
            preset_box.addLayout(self._wrap_rb(rb))

        # Custom minutes
        self.custom_rb = QRadioButton("Custom:")
        self.custom_spin = QSpinBox()
        self.custom_spin.setRange(1, 1440)
        self.custom_spin.setValue(self.selected_minutes)
        self.custom_spin.setSuffix(" min")
        self.btn_group.addButton(self.custom_rb, -1)

        custom_row = QHBoxLayout()
        custom_row.addWidget(self.custom_rb)
        custom_row.addWidget(self.custom_spin)
        custom_row.addStretch()
        preset_box.addLayout(custom_row)

        layout.addLayout(preset_box)
        layout.addStretch()

        # Buttons
        btn_box = QHBoxLayout()
        btn_box.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setProperty("class", "SecondaryButton")
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)

        snooze_btn = QPushButton("Snooze")
        snooze_btn.setProperty("class", "PrimaryButton")
        snooze_btn.clicked.connect(self._apply_snooze)
        btn_box.addWidget(snooze_btn)

        layout.addLayout(btn_box)

    def _wrap_rb(self, rb):
        row = QHBoxLayout()
        row.addWidget(rb)
        row.addStretch()
        return row

    def _apply_snooze(self):
        checked_id = self.btn_group.checkedId()
        if checked_id == -1:
            minutes = self.custom_spin.value()
        else:
            minutes = checked_id

        self.service.snooze_reminder(self.reminder.id, snooze_minutes=minutes)
        self.accept()


class RescheduleDialog(QDialog):
    """Dialog to adjust the scheduled date/time of a reminder."""

    def __init__(self, reminder: Reminder, service: ReminderService, parent=None):
        super().__init__(parent)
        self.reminder = reminder
        self.service = service
        self.setWindowTitle(f"Reschedule: {reminder.title}")
        self.setMinimumWidth(380)
        self.setModal(True)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        title_lbl = QLabel("Reschedule Reminder")
        title_lbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #F8FAFC;")
        layout.addWidget(title_lbl)

        form = QFormLayout()
        form.setSpacing(12)

        cur_dt = self.reminder.next_occurrence or self.reminder.scheduled_at
        loc_cur = cur_dt.astimezone() if cur_dt.tzinfo else cur_dt
        self.date_picker = QDateEdit()
        self.date_picker.setCalendarPopup(True)
        self.date_picker.setDate(QDate(loc_cur.year, loc_cur.month, loc_cur.day))
        form.addRow("New Date", self.date_picker)

        self.time_picker = QTimeEdit()
        self.time_picker.setDisplayFormat("hh:mm AP")
        self.time_picker.setTime(QTime(loc_cur.hour, loc_cur.minute, loc_cur.second))
        form.addRow("New Time", self.time_picker)

        layout.addLayout(form)
        layout.addStretch()

        btn_box = QHBoxLayout()
        btn_box.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setProperty("class", "SecondaryButton")
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)

        apply_btn = QPushButton("Save Schedule")
        apply_btn.setProperty("class", "PrimaryButton")
        apply_btn.clicked.connect(self._apply_reschedule)
        btn_box.addWidget(apply_btn)

        layout.addLayout(btn_box)

    def _apply_reschedule(self):
        qd = self.date_picker.date()
        qt = self.time_picker.time()
        local_naive = datetime(
            qd.year(), qd.month(), qd.day(),
            qt.hour(), qt.minute(), qt.second()
        )
        local_aware = local_naive.astimezone()
        new_dt = local_aware.astimezone(timezone.utc)
        self.service.reschedule_reminder(self.reminder.id, new_scheduled_at=new_dt)
        self.accept()
