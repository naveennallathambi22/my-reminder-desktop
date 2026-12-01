"""Interactive Reminder Card with full action controls."""

from datetime import datetime, timezone
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from app.database.models import Priority, RecurrenceRule, Reminder, ReminderStatus
from app.ui.theme import PRIORITY_COLORS


class ReminderCard(QFrame):
    """Card widget representing an individual reminder with actions."""

    complete_clicked = Signal(int)
    snooze_clicked = Signal(int)
    reschedule_clicked = Signal(int)
    edit_clicked = Signal(int)
    delete_clicked = Signal(int)

    def __init__(self, reminder: Reminder, parent=None):
        super().__init__(parent)
        self.reminder = reminder
        self.setProperty("class", "CardFrame")

        dt = self.reminder.next_occurrence or self.reminder.scheduled_at
        cmp_dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        is_overdue = (cmp_dt < datetime.now(timezone.utc) and self.reminder.status != ReminderStatus.COMPLETED)

        if self.reminder.status == ReminderStatus.COMPLETED:
            border_color = "#1E3A3A"
            bg_color = "#141923"
        elif is_overdue:
            border_color = "#991B1B"
            bg_color = "#1E1922"
        elif self.reminder.status == ReminderStatus.SNOOZED:
            border_color = "#78350F"
            bg_color = "#1C1D28"
        else:
            border_color = "#282E3E"
            bg_color = "#1A1F2C"

        self.setStyleSheet(f"""
            QFrame.CardFrame {{
                background-color: {bg_color};
                border: 1px solid {border_color};
                border-radius: 10px;
                padding: 10px 14px;
            }}
            QFrame.CardFrame:hover {{
                border-color: #384259;
                background-color: #1E2433;
            }}
        """)
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(12)

        # 1. Complete toggle button
        self.complete_btn = QPushButton("✓" if self.reminder.status == ReminderStatus.COMPLETED else "○")
        self.complete_btn.setFixedSize(30, 30)
        self.complete_btn.setCursor(Qt.PointingHandCursor)
        self.complete_btn.setToolTip("Completed" if self.reminder.status == ReminderStatus.COMPLETED else "Mark as Completed")
        if self.reminder.status == ReminderStatus.COMPLETED:
            self.complete_btn.setStyleSheet("""
                background-color: #065F46;
                color: #A7F3D0;
                border: 1px solid #059669;
                border-radius: 15px;
                font-weight: bold;
                font-size: 14px;
            """)
            self.complete_btn.setEnabled(False)
        else:
            self.complete_btn.setStyleSheet("""
                background-color: #242A3A;
                color: #94A3B8;
                border: 1px solid #3B445B;
                border-radius: 15px;
                font-size: 16px;
            """)
            self.complete_btn.clicked.connect(lambda: self.complete_clicked.emit(self.reminder.id))
        layout.addWidget(self.complete_btn)

        # 2. Main content column
        content_col = QVBoxLayout()
        content_col.setSpacing(4)

        # Compute overdue / status before badges
        dt = self.reminder.next_occurrence or self.reminder.scheduled_at
        loc_dt = dt.astimezone() if dt.tzinfo else dt
        time_str = loc_dt.strftime("%b %d, %Y at %I:%M %p")
        now_utc = datetime.now(timezone.utc)
        cmp_dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        is_overdue = (cmp_dt < now_utc and self.reminder.status != ReminderStatus.COMPLETED)

        # Title row
        title_row = QHBoxLayout()
        title_row.setSpacing(8)

        title_lbl = QLabel(self.reminder.title)
        if self.reminder.status == ReminderStatus.COMPLETED:
            title_lbl.setStyleSheet("font-size: 14px; font-weight: 600; color: #64748B; text-decoration: line-through;")
        else:
            title_lbl.setStyleSheet("font-size: 14px; font-weight: 600; color: #F8FAFC;")
        title_row.addWidget(title_lbl)

        # Status badge (Completed / Overdue / Snoozed / Pending)
        if self.reminder.status == ReminderStatus.COMPLETED:
            status_text, s_bg, s_fg = "COMPLETED", "#064E3B", "#34D399"
        elif is_overdue:
            status_text, s_bg, s_fg = "OVERDUE", "#7F1D1D", "#FCA5A5"
        elif self.reminder.status == ReminderStatus.SNOOZED:
            status_text, s_bg, s_fg = "SNOOZED", "#78350F", "#FCD34D"
        else:
            status_text, s_bg, s_fg = "PENDING", "#1E293B", "#93C5FD"

        status_badge = QLabel(status_text)
        status_badge.setStyleSheet(f"""
            background-color: {s_bg};
            color: {s_fg};
            border-radius: 6px;
            padding: 2px 7px;
            font-size: 10px;
            font-weight: bold;
        """)
        title_row.addWidget(status_badge)

        # Category chip
        cat_badge = QLabel(self.reminder.category)
        cat_badge.setStyleSheet("""
            background-color: #242B3C;
            color: #94A3B8;
            border-radius: 6px;
            padding: 2px 8px;
            font-size: 11px;
            font-weight: 500;
        """)
        title_row.addWidget(cat_badge)

        # Priority badge
        p_val = self.reminder.priority.value if isinstance(self.reminder.priority, Priority) else str(self.reminder.priority)
        p_style = PRIORITY_COLORS.get(p_val, PRIORITY_COLORS["MEDIUM"])
        prio_badge = QLabel(p_val)
        prio_badge.setStyleSheet(f"""
            background-color: {p_style['bg']};
            color: {p_style['text']};
            border: 1px solid {p_style['border']};
            border-radius: 6px;
            padding: 2px 8px;
            font-size: 10px;
            font-weight: bold;
        """)
        title_row.addWidget(prio_badge)

        # Recurrence badge if any
        if self.reminder.recurrence_rule != RecurrenceRule.NONE:
            rule_badge = QLabel(f"🔄 {self.reminder.recurrence_rule.value}")
            rule_badge.setStyleSheet("""
                background-color: #1E293B;
                color: #38BDF8;
                border-radius: 6px;
                padding: 2px 7px;
                font-size: 11px;
            """)
            title_row.addWidget(rule_badge)

        title_row.addStretch()
        content_col.addLayout(title_row)

        # Time & description row
        sub_row = QHBoxLayout()
        sub_row.setSpacing(12)

        if self.reminder.status == ReminderStatus.COMPLETED:
            time_lbl = QLabel(f"✅ Completed • Scheduled: {time_str}")
            time_lbl.setStyleSheet("color: #64748B; font-size: 12px;")
        elif is_overdue:
            time_lbl = QLabel(f"⚠️ Overdue: {time_str}")
            time_lbl.setStyleSheet("color: #F87171; font-size: 12px; font-weight: 600;")
        elif self.reminder.status == ReminderStatus.SNOOZED:
            time_lbl = QLabel(f"⏰ Snoozed until: {time_str}")
            time_lbl.setStyleSheet("color: #FBBF24; font-size: 12px; font-weight: 600;")
        else:
            time_lbl = QLabel(f"🕒 {time_str}")
            time_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        sub_row.addWidget(time_lbl)

        if self.reminder.description:
            desc_lbl = QLabel(f"— {self.reminder.description[:60]}{'...' if len(self.reminder.description) > 60 else ''}")
            desc_lbl.setStyleSheet("color: #64748B; font-size: 12px;")
            sub_row.addWidget(desc_lbl)

        sub_row.addStretch()
        content_col.addLayout(sub_row)

        layout.addLayout(content_col, 1)

        # 3. Action buttons
        actions_row = QHBoxLayout()
        actions_row.setSpacing(6)

        if self.reminder.status != ReminderStatus.COMPLETED:
            # Explicit Complete button
            done_btn = QPushButton("✓ Complete")
            done_btn.setCursor(Qt.PointingHandCursor)
            done_btn.setStyleSheet("""
                QPushButton {
                    background-color: #065F46;
                    color: #ECFDF5;
                    border: 1px solid #059669;
                    border-radius: 8px;
                    padding: 7px 12px;
                    font-weight: 600;
                    font-size: 12px;
                }
                QPushButton:hover {
                    background-color: #047857;
                }
            """)
            done_btn.clicked.connect(lambda: self.complete_clicked.emit(self.reminder.id))
            actions_row.addWidget(done_btn)

            # Snooze button
            snooze_btn = QPushButton("⏰ Snooze")
            snooze_btn.setProperty("class", "SecondaryButton")
            snooze_btn.setCursor(Qt.PointingHandCursor)
            snooze_btn.clicked.connect(lambda: self.snooze_clicked.emit(self.reminder.id))
            actions_row.addWidget(snooze_btn)

            # Reschedule button
            resched_btn = QPushButton("📅 Reschedule")
            resched_btn.setProperty("class", "SecondaryButton")
            resched_btn.setCursor(Qt.PointingHandCursor)
            resched_btn.clicked.connect(lambda: self.reschedule_clicked.emit(self.reminder.id))
            actions_row.addWidget(resched_btn)

            # Edit button
            edit_btn = QPushButton("✏️ Edit")
            edit_btn.setProperty("class", "SecondaryButton")
            edit_btn.setCursor(Qt.PointingHandCursor)
            edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self.reminder.id))
            actions_row.addWidget(edit_btn)

        # Delete button
        del_btn = QPushButton("🗑️")
        del_btn.setProperty("class", "DangerButton")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setToolTip("Delete Reminder")
        del_btn.clicked.connect(lambda: self.delete_clicked.emit(self.reminder.id))
        actions_row.addWidget(del_btn)

        layout.addLayout(actions_row)
