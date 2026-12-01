"""Add and Edit Reminder Dialog with recurrence and weekday selection."""

from datetime import date, datetime, time, timezone
from typing import Optional

from PySide6.QtCore import QDate, QTime, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)


from app.database.exceptions import ValidationError
from app.database.models import Priority, RecurrenceRule, Reminder
from app.services.reminder_service import ReminderService


class ReminderDialog(QDialog):
    """Modal dialog for creating or editing a reminder."""

    def __init__(
        self,
        service: ReminderService,
        reminder: Optional[Reminder] = None,
        default_category: str = "General",
        parent=None,
    ):
        super().__init__(parent)
        self.service = service
        self.reminder = reminder
        self.default_category = default_category
        self.saved_reminder: Optional[Reminder] = None

        self.setWindowTitle("Edit Reminder" if reminder else "New Reminder")
        self.setMinimumWidth(480)
        self.setModal(True)
        self._setup_ui()
        if reminder:
            self._populate_fields(reminder)

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(16)

        # Header Title
        title_text = "Edit Reminder" if self.reminder else "Create New Reminder"
        header_lbl = QLabel(title_text)
        header_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #F8FAFC;")
        main_layout.addWidget(header_lbl)

        # Error notification banner (hidden by default)
        self.error_banner = QLabel("")
        self.error_banner.setStyleSheet("""
            background-color: #7F1D1D;
            color: #FCA5A5;
            border: 1px solid #991B1B;
            border-radius: 6px;
            padding: 8px 12px;
            font-size: 12px;
        """)
        self.error_banner.setWordWrap(True)
        self.error_banner.setVisible(False)
        main_layout.addWidget(self.error_banner)

        # Form layout
        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignLeft)

        # 1. Title
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("e.g., Team sync, Take medicine, Pay electricity bill")
        form.addRow("Title *", self.title_input)

        # 2. Description
        self.desc_input = QTextEdit()
        self.desc_input.setPlaceholderText("Optional details or notes...")
        self.desc_input.setMaximumHeight(80)
        form.addRow("Description", self.desc_input)

        # 3. Date & Time (default to exact current local date & time)
        datetime_box = QHBoxLayout()
        datetime_box.setSpacing(10)

        now_local = datetime.now()
        self._default_date = QDate(now_local.year, now_local.month, now_local.day)
        self._default_time = QTime(now_local.hour, now_local.minute, 0)

        self.date_picker = QDateEdit()
        self.date_picker.setCalendarPopup(True)
        self.date_picker.setDate(self._default_date)
        datetime_box.addWidget(self.date_picker, 3)

        self.time_picker = QTimeEdit()
        self.time_picker.setDisplayFormat("hh:mm AP")  # 12-hour AM/PM selection
        self.time_picker.setTime(self._default_time)
        datetime_box.addWidget(self.time_picker, 2)

        form.addRow("Scheduled *", datetime_box)

        # 4. Category
        self.category_combo = QComboBox()
        self.category_combo.setEditable(True)
        for cat in ["General", "Work", "Personal", "Health", "Finance", "Family", "Study"]:
            self.category_combo.addItem(cat)
        self.category_combo.setCurrentText(self.default_category)
        form.addRow("Category", self.category_combo)

        # 5. Priority
        self.priority_combo = QComboBox()
        for p in Priority:
            self.priority_combo.addItem(p.value, p)
        self.priority_combo.setCurrentIndex(1)  # Default MEDIUM
        form.addRow("Priority", self.priority_combo)

        # 6. Recurrence Rule
        self.recurrence_combo = QComboBox()
        self.recurrence_combo.addItem("Does not repeat", RecurrenceRule.NONE)
        self.recurrence_combo.addItem("Daily", RecurrenceRule.DAILY)
        self.recurrence_combo.addItem("Weekly", RecurrenceRule.WEEKLY)
        self.recurrence_combo.addItem("Monthly", RecurrenceRule.MONTHLY)
        self.recurrence_combo.addItem("Custom Schedule", RecurrenceRule.CUSTOM)
        self.recurrence_combo.currentIndexChanged.connect(self._on_recurrence_changed)
        form.addRow("Repeat", self.recurrence_combo)

        # 7. Advance Alert Notification Times
        self.advance_combo = QComboBox()
        self.advance_combo.addItem("At scheduled time only", "")
        self.advance_combo.addItem("5 minutes before", "5")
        self.advance_combo.addItem("15 minutes before", "15")
        self.advance_combo.addItem("30 minutes before", "30")
        self.advance_combo.addItem("1 hour before", "60")
        self.advance_combo.addItem("1 day before", "1440")
        self.advance_combo.addItem("15m before & at scheduled time", "15,0")
        self.advance_combo.addItem("30m & 15m before & at scheduled time", "30,15,0")
        form.addRow("Alert Timing", self.advance_combo)

        main_layout.addLayout(form)

        # Recurrence Extra Controls Box
        self.recurrence_extra_box = QGroupBox("Recurrence Details")
        self.recurrence_extra_layout = QVBoxLayout(self.recurrence_extra_box)

        # Custom interval row
        interval_row = QHBoxLayout()
        interval_row.addWidget(QLabel("Repeat every:"))
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 365)
        self.interval_spin.setValue(1)
        interval_row.addWidget(self.interval_spin)
        self.interval_unit_lbl = QLabel("day(s)")
        interval_row.addWidget(self.interval_unit_lbl)
        interval_row.addStretch()
        self.recurrence_extra_layout.addLayout(interval_row)

        # Weekly / Custom: weekday selection
        self.weekly_widget = QWidget()
        weekly_layout = QHBoxLayout(self.weekly_widget)
        weekly_layout.setContentsMargins(0, 0, 0, 0)
        weekly_layout.setSpacing(6)
        self.weekday_checks = {}
        for day in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]:
            chk = QCheckBox(day)
            weekly_layout.addWidget(chk)
            self.weekday_checks[day] = chk
        self.recurrence_extra_layout.addWidget(self.weekly_widget)

        # Monthly: month-end clamping info
        self.monthly_info_label = QLabel(
            "Repeats every month on the scheduled day.\n"
            "My Reminder automatically clamps month-end dates (e.g. 31st to Feb 28/29) "
            "and restores the 31st on full months."
        )
        self.monthly_info_label.setStyleSheet("color: #94A3B8; font-size: 11px;")
        self.monthly_info_label.setWordWrap(True)
        self.recurrence_extra_layout.addWidget(self.monthly_info_label)

        self.recurrence_extra_box.setVisible(False)
        main_layout.addWidget(self.recurrence_extra_box)

        main_layout.addStretch()

        # Action Buttons
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)
        btn_box.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("class", "SecondaryButton")
        self.cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("Save Reminder" if self.reminder else "Create Reminder")
        self.save_btn.setProperty("class", "PrimaryButton")
        self.save_btn.clicked.connect(self._save_reminder)
        btn_box.addWidget(self.save_btn)

        main_layout.addLayout(btn_box)

    def _on_recurrence_changed(self):
        rule = self.recurrence_combo.currentData()
        if rule == RecurrenceRule.WEEKLY:
            self.recurrence_extra_box.setVisible(True)
            self.weekly_widget.setVisible(True)
            self.interval_unit_lbl.setText("week(s)")
            self.monthly_info_label.setVisible(False)
            cur_date = self.date_picker.date()
            weekday_idx = cur_date.dayOfWeek() - 1  # 0=Mon
            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            for idx, name in enumerate(day_names):
                self.weekday_checks[name].setChecked(idx == weekday_idx)
        elif rule == RecurrenceRule.CUSTOM:
            self.recurrence_extra_box.setVisible(True)
            self.weekly_widget.setVisible(True)
            self.interval_unit_lbl.setText("day(s)")
            self.monthly_info_label.setVisible(False)
        elif rule == RecurrenceRule.MONTHLY:
            self.recurrence_extra_box.setVisible(True)
            self.weekly_widget.setVisible(False)
            self.interval_unit_lbl.setText("month(s)")
            self.monthly_info_label.setVisible(True)
        elif rule == RecurrenceRule.DAILY:
            self.recurrence_extra_box.setVisible(True)
            self.weekly_widget.setVisible(False)
            self.interval_unit_lbl.setText("day(s)")
            self.monthly_info_label.setVisible(False)
        else:
            self.recurrence_extra_box.setVisible(False)

    def _populate_fields(self, reminder: Reminder):
        self.title_input.setText(reminder.title)
        if reminder.description:
            self.desc_input.setPlainText(reminder.description)

        active_dt = reminder.next_occurrence or reminder.scheduled_at
        local_dt = active_dt.astimezone() if active_dt.tzinfo else active_dt
        qdate = QDate(local_dt.year, local_dt.month, local_dt.day)
        qtime = QTime(local_dt.hour, local_dt.minute, local_dt.second)
        self.date_picker.setDate(qdate)
        self.time_picker.setTime(qtime)

        self.category_combo.setCurrentText(reminder.category)

        # Priority
        idx = self.priority_combo.findData(reminder.priority)
        if idx >= 0:
            self.priority_combo.setCurrentIndex(idx)

        # Recurrence
        r_idx = self.recurrence_combo.findData(reminder.recurrence_rule)
        if r_idx >= 0:
            self.recurrence_combo.setCurrentIndex(r_idx)

        if reminder.recurrence_interval:
            self.interval_spin.setValue(max(1, reminder.recurrence_interval))

        if reminder.recurrence_days:
            days_set = {d.strip().capitalize()[:3] for d in reminder.recurrence_days.split(",")}
            for name, chk in self.weekday_checks.items():
                chk.setChecked(name in days_set)

        if reminder.advance_notices:
            adv_idx = self.advance_combo.findData(reminder.advance_notices)
            if adv_idx >= 0:
                self.advance_combo.setCurrentIndex(adv_idx)

    def _save_reminder(self):
        title = self.title_input.text().strip()
        description = self.desc_input.toPlainText().strip()
        category = self.category_combo.currentText().strip() or "General"
        priority = self.priority_combo.currentData()
        recurrence = self.recurrence_combo.currentData()
        interval = self.interval_spin.value()
        advance = self.advance_combo.currentData()

        selected_days = [day for day, chk in self.weekday_checks.items() if chk.isChecked()]
        days_str = ",".join(selected_days) if selected_days else None

        # Combine Date and Time into timezone-aware datetime in local zone, then convert to UTC
        qdate = self.date_picker.date()
        qtime = self.time_picker.time()
        local_naive = datetime(
            qdate.year(), qdate.month(), qdate.day(),
            qtime.hour(), qtime.minute(), qtime.second()
        )
        local_aware = local_naive.astimezone()
        scheduled_dt = local_aware.astimezone(timezone.utc)

        try:
            if self.reminder:
                # Update existing
                self.saved_reminder = self.service.update_reminder(
                    reminder_id=self.reminder.id,
                    title=title,
                    description=description,
                    scheduled_at=scheduled_dt,
                    category=category,
                    priority=priority,
                    recurrence_rule=recurrence,
                    recurrence_interval=interval,
                    recurrence_days=days_str,
                    advance_notices=advance,
                )
            else:
                # Allow a grace window if the user kept the exact current-minute default while typing
                kept_default_now = (
                    qdate == self._default_date
                    and qtime == self._default_time
                    and 0 <= (datetime.now() - local_naive).total_seconds() <= 180
                )
                # Create new
                self.saved_reminder = self.service.create_reminder(
                    title=title,
                    description=description,
                    scheduled_at=scheduled_dt,
                    category=category,
                    priority=priority,
                    recurrence_rule=recurrence,
                    allow_past=kept_default_now,
                    recurrence_interval=interval,
                    recurrence_days=days_str,
                    advance_notices=advance,
                )
            self.accept()
        except ValidationError as e:
            self.error_banner.setText(str(e))
            self.error_banner.setVisible(True)
        except Exception as e:
            self.error_banner.setText(f"Failed to save reminder: {e}")
            self.error_banner.setVisible(True)
