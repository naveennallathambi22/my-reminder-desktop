"""Dashboard view featuring real-time clock, live database metrics, and next reminder hero card."""

from datetime import datetime, timezone, timedelta
from typing import List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.database.models import Priority, Reminder, ReminderStatus
from app.services.reminder_service import ReminderService
from app.ui.components.reminder_card import ReminderCard


class StatCard(QFrame):
    """Clickable dashboard metric card."""

    clicked = Signal(str)

    def __init__(self, title: str, count_key: str, icon_str: str, accent_color: str = "#FF7A00", parent=None):
        super().__init__(parent)
        self.count_key = count_key
        self.setProperty("class", "StatCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(f"""
            QFrame.StatCard {{
                background-color: #1A1F2C;
                border: 1px solid #282E3E;
                border-radius: 12px;
                padding: 16px;
            }}
            QFrame.StatCard:hover {{
                border-color: {accent_color};
                background-color: #1F2535;
            }}
        """)
        self._setup_ui(title, icon_str, accent_color)

    def _setup_ui(self, title: str, icon_str: str, accent_color: str):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        top_row = QHBoxLayout()
        icon_lbl = QLabel(icon_str)
        icon_lbl.setStyleSheet(f"font-size: 20px; color: {accent_color};")
        top_row.addWidget(icon_lbl)
        top_row.addStretch()

        self.title_lbl = QLabel(title)
        self.title_lbl.setProperty("class", "MetricLabel")
        top_row.addWidget(self.title_lbl)
        layout.addLayout(top_row)

        self.count_lbl = QLabel("0")
        self.count_lbl.setProperty("class", "MetricValue")
        layout.addWidget(self.count_lbl)

    def set_count(self, count: int, alert: bool = False):
        self.count_lbl.setText(str(count))
        if alert and count > 0:
            self.count_lbl.setStyleSheet("font-size: 26px; font-weight: bold; color: #EF4444;")
        else:
            self.count_lbl.setStyleSheet("font-size: 26px; font-weight: bold; color: #F8FAFC;")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.count_key)
        super().mousePressEvent(event)


class DashboardView(QWidget):
    """Main dashboard showing live metrics, clock, and upcoming reminders."""

    navigate_requested = Signal(str)
    add_reminder_requested = Signal()
    refresh_needed = Signal()

    def __init__(self, service: ReminderService, parent=None):
        super().__init__(parent)
        self.service = service
        self._setup_ui()

        # Real-time clock timer
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_clock)
        self.clock_timer.start(1000)
        self._update_clock()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(18)

        # Header: Title, Live Clock, and New Reminder Button
        header_row = QHBoxLayout()
        header_col = QVBoxLayout()
        header_col.setSpacing(2)

        page_title = QLabel("Dashboard")
        page_title.setProperty("class", "PageTitle")
        header_col.addWidget(page_title)

        self.clock_lbl = QLabel("")
        self.clock_lbl.setProperty("class", "PageSubtitle")
        header_col.addWidget(self.clock_lbl)

        header_row.addLayout(header_col)
        header_row.addStretch()

        add_btn = QPushButton("+ New Reminder")
        add_btn.setProperty("class", "PrimaryButton")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self.add_reminder_requested.emit)
        header_row.addWidget(add_btn)

        main_layout.addLayout(header_row)

        # Metric Stat Cards (Grid)
        grid = QGridLayout()
        grid.setSpacing(14)

        self.card_total = StatCard("Total Reminders", "all", "📋", "#3B82F6")
        self.card_today = StatCard("Today's Reminders", "today", "📅", "#10B981")
        self.card_upcoming = StatCard("Upcoming", "upcoming", "⏳", "#8B5CF6")
        self.card_overdue = StatCard("Overdue Alerts", "overdue", "⚠️", "#EF4444")
        self.card_completed = StatCard("Completed", "completed", "✅", "#14B8A6")

        for card in [self.card_total, self.card_today, self.card_upcoming, self.card_overdue, self.card_completed]:
            card.clicked.connect(self.navigate_requested.emit)

        grid.addWidget(self.card_total, 0, 0)
        grid.addWidget(self.card_today, 0, 1)
        grid.addWidget(self.card_upcoming, 0, 2)
        grid.addWidget(self.card_overdue, 0, 3)
        grid.addWidget(self.card_completed, 0, 4)

        main_layout.addLayout(grid)

        # Next Scheduled Reminder Hero Card
        self.hero_frame = QFrame()
        self.hero_frame.setProperty("class", "CardFrame")
        self.hero_frame.setStyleSheet("""
            QFrame.CardFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1F2536, stop:1 #272138);
                border: 1px solid #FF7A00;
                border-radius: 12px;
                padding: 16px 20px;
            }
        """)
        hero_layout = QHBoxLayout(self.hero_frame)
        hero_layout.setContentsMargins(18, 14, 18, 14)
        hero_layout.setSpacing(16)

        hero_col = QVBoxLayout()
        hero_col.setSpacing(4)

        hero_badge = QLabel("NEXT SCHEDULED REMINDER")
        hero_badge.setStyleSheet("color: #FF7A00; font-size: 11px; font-weight: bold; letter-spacing: 1px;")
        hero_col.addWidget(hero_badge)

        self.hero_title = QLabel("No upcoming reminders")
        self.hero_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #F8FAFC;")
        hero_col.addWidget(self.hero_title)

        self.hero_time = QLabel("You're all caught up! Create a new reminder to stay organized.")
        self.hero_time.setStyleSheet("font-size: 13px; color: #94A3B8;")
        hero_col.addWidget(self.hero_time)

        hero_layout.addLayout(hero_col, 1)

        # Hero Action Buttons
        self.hero_actions_col = QHBoxLayout()
        self.hero_actions_col.setSpacing(8)

        self.hero_complete_btn = QPushButton("✓ Mark Done")
        self.hero_complete_btn.setProperty("class", "PrimaryButton")
        self.hero_complete_btn.setVisible(False)
        self.hero_complete_btn.clicked.connect(self._on_hero_complete_clicked)
        self.hero_actions_col.addWidget(self.hero_complete_btn)

        self.hero_snooze_btn = QPushButton("⏰ Snooze 15m")
        self.hero_snooze_btn.setProperty("class", "SecondaryButton")
        self.hero_snooze_btn.setVisible(False)
        self.hero_snooze_btn.clicked.connect(self._on_hero_snooze_clicked)
        self.hero_actions_col.addWidget(self.hero_snooze_btn)

        hero_layout.addLayout(self.hero_actions_col)
        main_layout.addWidget(self.hero_frame)

        # Section: Upcoming Reminders List
        sec_header = QHBoxLayout()
        sec_lbl = QLabel("Up Next")
        sec_lbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #F8FAFC;")
        sec_header.addWidget(sec_lbl)
        sec_header.addStretch()

        view_all_btn = QPushButton("View All →")
        view_all_btn.setProperty("class", "SecondaryButton")
        view_all_btn.clicked.connect(lambda: self.navigate_requested.emit("all"))
        sec_header.addWidget(view_all_btn)
        main_layout.addLayout(sec_header)

        # Scrollable list for upcoming cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(8)

        scroll.setWidget(self.list_container)
        main_layout.addWidget(scroll, 1)

        self.current_next_reminder: Optional[Reminder] = None

    def _update_clock(self):
        now = datetime.now()
        self.clock_lbl.setText(now.strftime("%A, %B %d, %Y • %I:%M:%S %p"))

    def refresh_data(self):
        """Query live database and update metrics and upcoming reminders."""
        now_utc = datetime.now(timezone.utc)
        all_reminders = self.service.list_reminders(limit=500)

        total_count = len(all_reminders)
        completed_count = sum(1 for r in all_reminders if r.status == ReminderStatus.COMPLETED)

        # Today's reminders: scheduled date matches today local
        today_local = datetime.now().date()
        today_count = 0
        upcoming_count = 0
        overdue_count = 0
        next_reminder: Optional[Reminder] = None

        active_sorted: List[Reminder] = []

        for r in all_reminders:
            if r.status == ReminderStatus.COMPLETED:
                continue

            dt = r.next_occurrence or r.scheduled_at
            loc_dt = dt.astimezone() if dt.tzinfo else dt
            # Check local date
            if loc_dt.date() == today_local:
                today_count += 1

            cmp_dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            if cmp_dt < now_utc:
                overdue_count += 1
            else:
                upcoming_count += 1

            active_sorted.append(r)

        # Update metric cards
        self.card_total.set_count(total_count)
        self.card_today.set_count(today_count)
        self.card_upcoming.set_count(upcoming_count)
        self.card_overdue.set_count(overdue_count, alert=True)
        self.card_completed.set_count(completed_count)

        # Find the next scheduled reminder
        active_sorted.sort(key=lambda r: (r.next_occurrence or r.scheduled_at))

        # Clear existing list items
        while self.list_layout.count() > 0:
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if active_sorted:
            next_rem = active_sorted[0]
            self.current_next_reminder = next_rem
            self.hero_title.setText(next_rem.title)

            dt = next_rem.next_occurrence or next_rem.scheduled_at
            loc_dt = dt.astimezone() if dt.tzinfo else dt
            cmp_dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            time_str = loc_dt.strftime("%A, %b %d at %I:%M %p")

            if cmp_dt < now_utc:
                diff = now_utc - cmp_dt
                hours = int(diff.total_seconds() // 3600)
                mins = int((diff.total_seconds() % 3600) // 60)
                overdue_str = f"{hours}h {mins}m overdue" if hours > 0 else f"{mins}m overdue"
                self.hero_time.setText(f"⚠️ {time_str} ({overdue_str}) — Priority: {next_rem.priority.value}")
            else:
                diff = cmp_dt - now_utc
                hours = int(diff.total_seconds() // 3600)
                mins = int((diff.total_seconds() % 3600) // 60)
                relative_str = f"in {hours}h {mins}m" if hours > 0 else f"in {mins}m"
                self.hero_time.setText(f"🕒 {time_str} ({relative_str}) — Category: {next_rem.category}")

            self.hero_complete_btn.setVisible(True)
            self.hero_snooze_btn.setVisible(True)

            # Populate preview of top 5 reminders
            for rem in active_sorted[:5]:
                card = ReminderCard(rem, self)
                card.complete_clicked.connect(self._complete_item)
                card.snooze_clicked.connect(self._snooze_item)
                card.delete_clicked.connect(self._delete_item)
                self.list_layout.addWidget(card)
        else:
            self.current_next_reminder = None
            self.hero_title.setText("No pending reminders")
            self.hero_time.setText("You're all caught up! Create a new reminder to stay organized.")
            self.hero_complete_btn.setVisible(False)
            self.hero_snooze_btn.setVisible(False)

            empty_lbl = QLabel("No active reminders scheduled. Click '+ New Reminder' to add one.")
            empty_lbl.setStyleSheet("color: #64748B; padding: 24px; text-align: center;")
            empty_lbl.setAlignment(Qt.AlignCenter)
            self.list_layout.addWidget(empty_lbl)

    def _on_hero_complete_clicked(self):
        if self.current_next_reminder and self.current_next_reminder.id:
            self._complete_hero(self.current_next_reminder.id)

    def _on_hero_snooze_clicked(self):
        if self.current_next_reminder and self.current_next_reminder.id:
            self._snooze_hero(self.current_next_reminder.id)

    def _complete_hero(self, reminder_id: int):
        self.service.complete_reminder(reminder_id)
        self.refresh_needed.emit()

    def _snooze_hero(self, reminder_id: int):
        self.service.snooze_reminder(reminder_id, snooze_minutes=15)
        self.refresh_needed.emit()

    def _complete_item(self, reminder_id: int):
        self.service.complete_reminder(reminder_id)
        self.refresh_needed.emit()

    def _snooze_item(self, reminder_id: int):
        self.service.snooze_reminder(reminder_id, snooze_minutes=15)
        self.refresh_needed.emit()

    def _delete_item(self, reminder_id: int):
        self.service.delete_reminder(reminder_id)
        self.refresh_needed.emit()
