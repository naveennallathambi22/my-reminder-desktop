"""Filtered list view for All, Today, Upcoming, Overdue, and Completed reminders with search and filters."""

from datetime import datetime, timezone
from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.database.models import Priority, Reminder, ReminderStatus
from app.services.reminder_service import ReminderService
from app.ui.components.action_dialogs import RescheduleDialog, SnoozeDialog
from app.ui.components.reminder_card import ReminderCard
from app.ui.components.reminder_dialog import ReminderDialog


class ReminderListView(QWidget):
    """View presenting filtered reminder lists with search, sorting, and action dialogs."""

    add_reminder_requested = Signal()
    refresh_needed = Signal()

    VIEW_TITLES = {
        "all": "All Reminders",
        "today": "Today's Reminders",
        "upcoming": "Upcoming Reminders",
        "overdue": "Overdue Alerts",
        "completed": "Completed Reminders",
    }

    def __init__(self, service: ReminderService, view_type: str = "all", parent=None):
        super().__init__(parent)
        self.service = service
        self.view_type = view_type
        self.all_items: List[Reminder] = []
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(16)

        # Header: Title, Count badge, and New Reminder Button
        header_row = QHBoxLayout()
        header_col = QVBoxLayout()
        header_col.setSpacing(2)

        self.title_lbl = QLabel(self.VIEW_TITLES.get(self.view_type, "Reminders"))
        self.title_lbl.setProperty("class", "PageTitle")
        header_col.addWidget(self.title_lbl)

        self.subtitle_lbl = QLabel("")
        self.subtitle_lbl.setProperty("class", "PageSubtitle")
        header_col.addWidget(self.subtitle_lbl)

        header_row.addLayout(header_col)
        header_row.addStretch()

        add_btn = QPushButton("+ New Reminder")
        add_btn.setProperty("class", "PrimaryButton")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self.add_reminder_requested.emit)
        header_row.addWidget(add_btn)

        main_layout.addLayout(header_row)

        # Filters Bar: Search, Category, Priority, Sort
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(10)

        # 1. Search Box
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Search by title or notes...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._apply_filters)
        filter_bar.addWidget(self.search_input, 3)

        # 2. Category Filter
        self.category_filter = QComboBox()
        self.category_filter.addItem("All Categories", "")
        self.category_filter.currentIndexChanged.connect(self._apply_filters)
        filter_bar.addWidget(self.category_filter, 2)

        # 3. Priority Filter
        self.priority_filter = QComboBox()
        self.priority_filter.addItem("All Priorities", "")
        for p in Priority:
            self.priority_filter.addItem(f"{p.value} Priority", p.value)
        self.priority_filter.currentIndexChanged.connect(self._apply_filters)
        filter_bar.addWidget(self.priority_filter, 2)

        # 4. Sort Selector
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Date: Earliest First", "date_asc")
        self.sort_combo.addItem("Date: Latest First", "date_desc")
        self.sort_combo.addItem("Priority: High to Low", "priority_desc")
        self.sort_combo.addItem("Title: A to Z", "title_asc")
        self.sort_combo.currentIndexChanged.connect(self._apply_filters)
        filter_bar.addWidget(self.sort_combo, 2)

        main_layout.addLayout(filter_bar)

        # Scroll Area for Cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        self.container = QWidget()
        self.cards_layout = QVBoxLayout(self.container)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(10)

        scroll.setWidget(self.container)
        main_layout.addWidget(scroll, 1)

    def refresh_data(self):
        """Fetch items matching current view type from database."""
        now_utc = datetime.now(timezone.utc)
        today_local = datetime.now().date()

        raw_list = self.service.list_reminders(limit=1000)

        # Update categories dropdown
        existing_cats = {r.category for r in raw_list if r.category}
        cur_cat = self.category_filter.currentData()
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("All Categories", "")
        for cat in sorted(existing_cats):
            self.category_filter.addItem(cat, cat)
        idx = self.category_filter.findData(cur_cat)
        if idx >= 0:
            self.category_filter.setCurrentIndex(idx)
        self.category_filter.blockSignals(False)

        # Filter according to view_type
        filtered: List[Reminder] = []
        for r in raw_list:
            dt = r.next_occurrence or r.scheduled_at
            loc_dt = dt.astimezone() if dt.tzinfo else dt
            cmp_dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            is_overdue = (cmp_dt < now_utc and r.status != ReminderStatus.COMPLETED)

            if self.view_type == "completed":
                if r.status == ReminderStatus.COMPLETED:
                    filtered.append(r)
            elif self.view_type == "overdue":
                if is_overdue:
                    filtered.append(r)
            elif self.view_type == "today":
                if r.status != ReminderStatus.COMPLETED and loc_dt.date() == today_local:
                    filtered.append(r)
            elif self.view_type == "upcoming":
                if r.status != ReminderStatus.COMPLETED and not is_overdue:
                    filtered.append(r)
            else:  # "all"
                filtered.append(r)

        self.all_items = filtered
        self._apply_filters()

    def _apply_filters(self):
        query = self.search_input.text().strip().lower()
        cat_filter = self.category_filter.currentData()
        prio_filter = self.priority_filter.currentData()
        sort_mode = self.sort_combo.currentData()

        visible_items = []
        for r in self.all_items:
            # Search filter
            if query:
                match_title = query in r.title.lower()
                match_desc = r.description and (query in r.description.lower())
                if not (match_title or match_desc):
                    continue

            # Category filter
            if cat_filter and r.category != cat_filter:
                continue

            # Priority filter
            if prio_filter and r.priority.value != prio_filter:
                continue

            visible_items.append(r)

        # Sorting
        prio_order = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}
        if sort_mode == "date_asc":
            visible_items.sort(key=lambda r: (r.next_occurrence or r.scheduled_at))
        elif sort_mode == "date_desc":
            visible_items.sort(key=lambda r: (r.next_occurrence or r.scheduled_at), reverse=True)
        elif sort_mode == "priority_desc":
            visible_items.sort(key=lambda r: prio_order.get(r.priority.value, 0), reverse=True)
        elif sort_mode == "title_asc":
            visible_items.sort(key=lambda r: r.title.lower())

        self.subtitle_lbl.setText(f"Showing {len(visible_items)} of {len(self.all_items)} reminders")
        self._render_cards(visible_items)

    def _render_cards(self, items: List[Reminder]):
        # Clear existing cards
        while self.cards_layout.count() > 0:
            child = self.cards_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not items:
            empty_panel = QFrame()
            empty_panel.setProperty("class", "CardFrame")
            empty_layout = QVBoxLayout(empty_panel)
            empty_layout.setContentsMargins(40, 40, 40, 40)
            empty_layout.setSpacing(10)
            empty_layout.setAlignment(Qt.AlignCenter)

            icon_lbl = QLabel("📭")
            icon_lbl.setStyleSheet("font-size: 38px;")
            icon_lbl.setAlignment(Qt.AlignCenter)
            empty_layout.addWidget(icon_lbl)

            msg_lbl = QLabel(f"No reminders found in {self.VIEW_TITLES.get(self.view_type, 'this section')}")
            msg_lbl.setStyleSheet("font-size: 15px; font-weight: bold; color: #F8FAFC;")
            msg_lbl.setAlignment(Qt.AlignCenter)
            empty_layout.addWidget(msg_lbl)

            sub_lbl = QLabel("Try adjusting your filters or click '+ New Reminder' to create one.")
            sub_lbl.setStyleSheet("color: #64748B; font-size: 12px;")
            sub_lbl.setAlignment(Qt.AlignCenter)
            empty_layout.addWidget(sub_lbl)

            self.cards_layout.addWidget(empty_panel)
            self.cards_layout.addStretch()
            return

        for rem in items:
            card = ReminderCard(rem, self)
            card.complete_clicked.connect(self._on_complete)
            card.snooze_clicked.connect(self._on_snooze)
            card.reschedule_clicked.connect(self._on_reschedule)
            card.edit_clicked.connect(self._on_edit)
            card.delete_clicked.connect(self._on_delete)
            self.cards_layout.addWidget(card)

        self.cards_layout.addStretch()

    def _on_complete(self, reminder_id: int):
        self.service.complete_reminder(reminder_id)
        self.refresh_needed.emit()

    def _on_snooze(self, reminder_id: int):
        rem = self.service.get_reminder(reminder_id)
        dlg = SnoozeDialog(rem, self.service, parent=self)
        if dlg.exec():
            self.refresh_needed.emit()

    def _on_reschedule(self, reminder_id: int):
        rem = self.service.get_reminder(reminder_id)
        dlg = RescheduleDialog(rem, self.service, parent=self)
        if dlg.exec():
            self.refresh_needed.emit()

    def _on_edit(self, reminder_id: int):
        rem = self.service.get_reminder(reminder_id)
        dlg = ReminderDialog(self.service, reminder=rem, parent=self)
        if dlg.exec():
            self.refresh_needed.emit()

    def _on_delete(self, reminder_id: int):
        rem = self.service.get_reminder(reminder_id)
        confirm = QMessageBox.question(
            self,
            "Delete Reminder",
            f"Are you sure you want to delete '{rem.title}'?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            self.service.delete_reminder(reminder_id)
            self.refresh_needed.emit()
