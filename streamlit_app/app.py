"""My Reminder — Streamlit Web Dashboard Companion.

A secondary companion web interface providing reminder management, analytics,
filtering, sorting, and safe export/import for My Reminder.

IMPORTANT ARCHITECTURAL RULE:
A web dashboard running in a browser cannot guarantee native Windows desktop
notifications while the browser is closed. The native Windows 11 desktop application
remains the primary notification engine.
"""

import io
import json
import os
import sys
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any, Dict, List

# Add project root to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import streamlit as st

from app import __app_name__, __version__
from app.database.connection import DatabaseConnection
from app.database.exceptions import ValidationError
from app.database.migrations import MigrationManager
from app.database.models import Priority, RecurrenceRule, Reminder, ReminderStatus
from app.services.reminder_service import ReminderService
from app.settings.config import get_db_path
from streamlit_app.utils import ensure_utc, parse_export_data, validate_import_item


@st.cache_resource
def get_service() -> ReminderService:
    """Initialize and return the database connection and reminder service."""
    db_path = get_db_path()
    conn = DatabaseConnection(db_path)
    MigrationManager(conn).apply_migrations()
    return ReminderService(conn)


def render_dashboard(service: ReminderService) -> None:
    """Render the main analytics dashboard."""
    st.title("📊 Reminder Dashboard")
    st.caption(f"Live database overview: `{get_db_path()}`")

    now_utc = datetime.now(timezone.utc)
    today_date = datetime.now().date()
    all_reminders = service.list_reminders(limit=2000)

    total_cnt = len(all_reminders)
    completed_cnt = sum(1 for r in all_reminders if r.status == ReminderStatus.COMPLETED)
    today_cnt = sum(
        1 for r in all_reminders
        if r.status != ReminderStatus.COMPLETED and (r.next_occurrence or r.scheduled_at).date() == today_date
    )
    overdue_cnt = sum(
        1 for r in all_reminders
        if r.status != ReminderStatus.COMPLETED and ensure_utc(r.next_occurrence or r.scheduled_at) < now_utc
    )
    pending_cnt = total_cnt - completed_cnt

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Reminders", total_cnt)
    col2.metric("Due Today", today_cnt)
    col3.metric("Pending", pending_cnt)
    col4.metric(
        "Overdue",
        overdue_cnt,
        delta=f"{overdue_cnt} need attention" if overdue_cnt else "All clear",
        delta_color="inverse" if overdue_cnt else "normal",
    )
    col5.metric("Completed", completed_cnt)

    st.markdown("---")

    # Up Next Highlight
    pending_sorted = [r for r in all_reminders if r.status != ReminderStatus.COMPLETED]
    pending_sorted.sort(key=lambda r: (r.next_occurrence or r.scheduled_at))

    if pending_sorted:
        next_rem = pending_sorted[0]
        st.subheader("⭐ Next Scheduled Reminder")
        target_time = (next_rem.next_occurrence or next_rem.scheduled_at).strftime("%A, %B %d, %Y at %I:%M %p")
        st.info(f"**{next_rem.title}** ({next_rem.category}) — Due: **{target_time}** • Priority: `{next_rem.priority.value}`")
    else:
        st.success("🎉 You have no pending reminders! Everything is up to date.")

    # Quick Add Form
    with st.expander("➕ Quick Add New Reminder", expanded=False):
        with st.form("quick_add_dashboard_form", clear_on_submit=True):
            f_title = st.text_input("Title *", placeholder="Enter reminder title...")
            f_desc = st.text_area("Description", placeholder="Optional details or instructions...")
            col_d, col_t = st.columns(2)
            f_date = col_d.date_input("Scheduled Date", min_value=date.today())
            f_time = col_t.time_input("Scheduled Time", value=time(hour=9, minute=0))

            col_c, col_p, col_r = st.columns(3)
            f_cat = col_c.selectbox("Category", ["General", "Work", "Personal", "Health", "Finance", "Study"])
            f_prio = col_p.selectbox("Priority", [p.value for p in Priority], index=1)
            f_rule = col_r.selectbox("Recurrence", ["Does not repeat", "Daily", "Weekly", "Monthly"])

            submit = st.form_submit_button("Create Reminder", type="primary")
            if submit:
                rule_map = {
                    "Does not repeat": RecurrenceRule.NONE,
                    "Daily": RecurrenceRule.DAILY,
                    "Weekly": RecurrenceRule.WEEKLY,
                    "Monthly": RecurrenceRule.MONTHLY,
                }
                sched_dt = datetime.combine(f_date, f_time).replace(tzinfo=timezone.utc)
                try:
                    service.create_reminder(
                        title=f_title,
                        description=f_desc,
                        scheduled_at=sched_dt,
                        category=f_cat,
                        priority=Priority(f_prio),
                        recurrence_rule=rule_map[f_rule],
                    )
                    st.success(f"Reminder '{f_title}' created successfully!")
                    st.rerun()
                except ValidationError as err:
                    st.error(f"Validation Error: {err}")


def render_add_reminder(service: ReminderService) -> None:
    """Render the dedicated Add Reminder view."""
    st.title("➕ Create New Reminder")
    st.write("Add a new reminder to the local My Reminder database.")

    with st.form("dedicated_add_form", clear_on_submit=True):
        title = st.text_input("Title *", placeholder="Reminder title (required)")
        description = st.text_area("Description", placeholder="Optional reminder notes or checklist...")

        col_d, col_t = st.columns(2)
        sched_date = col_d.date_input("Scheduled Date", min_value=date.today())
        sched_time = col_t.time_input("Scheduled Time", value=time(hour=9, minute=0))

        col_c, col_p, col_r = st.columns(3)
        category = col_c.selectbox("Category", ["General", "Work", "Personal", "Health", "Finance", "Study"])
        priority = col_p.selectbox("Priority", [p.value for p in Priority], index=1)
        recurrence = col_r.selectbox("Recurrence Rule", ["Does not repeat", "Daily", "Weekly", "Monthly"])

        submitted = st.form_submit_button("Save Reminder", type="primary")
        if submitted:
            rule_map = {
                "Does not repeat": RecurrenceRule.NONE,
                "Daily": RecurrenceRule.DAILY,
                "Weekly": RecurrenceRule.WEEKLY,
                "Monthly": RecurrenceRule.MONTHLY,
            }
            sched_dt = datetime.combine(sched_date, sched_time).replace(tzinfo=timezone.utc)
            try:
                service.create_reminder(
                    title=title,
                    description=description,
                    scheduled_at=sched_dt,
                    category=category,
                    priority=Priority(priority),
                    recurrence_rule=rule_map[recurrence],
                )
                st.success(f"✅ Reminder '{title}' added to database!")
            except ValidationError as e:
                st.error(f"⚠️ Validation error: {e}")


def render_reminder_lists(service: ReminderService, view_selection: str) -> None:
    """Render reminder list views with searching, filtering, sorting, edit, snooze, and delete."""
    now_utc = datetime.now(timezone.utc)
    today_date = datetime.now().date()
    raw_list = service.list_reminders(limit=2000)

    # Filter by screen type
    if view_selection == "📅 Today":
        st.title("📅 Today's Reminders")
        items = [
            r for r in raw_list
            if r.status != ReminderStatus.COMPLETED and (r.next_occurrence or r.scheduled_at).date() == today_date
        ]
    elif view_selection == "⏳ Upcoming":
        st.title("⏳ Upcoming Reminders")
        items = [
            r for r in raw_list
            if r.status != ReminderStatus.COMPLETED
            and ensure_utc(r.next_occurrence or r.scheduled_at) >= now_utc
        ]
    elif view_selection == "⚠️ Overdue":
        st.title("⚠️ Overdue Reminders")
        items = [
            r for r in raw_list
            if r.status != ReminderStatus.COMPLETED
            and ensure_utc(r.next_occurrence or r.scheduled_at) < now_utc
        ]
    elif view_selection == "✅ Completed":
        st.title("✅ Completed Reminders")
        items = [r for r in raw_list if r.status == ReminderStatus.COMPLETED]
    else:
        st.title("📋 All Reminders")
        items = raw_list

    # Search, Filter, and Sort Controls
    st.write("---")
    ctrl_col1, ctrl_col2, ctrl_col3, ctrl_col4 = st.columns([3, 2, 2, 3])

    search_q = ctrl_col1.text_input("🔍 Search title/notes", placeholder="Type keyword...")
    categories = sorted(list({r.category for r in raw_list if r.category}))
    sel_cat = ctrl_col2.selectbox("Filter Category", ["All Categories"] + categories)
    sel_prio = ctrl_col3.selectbox("Filter Priority", ["All Priorities"] + [p.value for p in Priority])
    sort_choice = ctrl_col4.selectbox(
        "Sort By",
        [
            "Due Date (Earliest First)",
            "Due Date (Latest First)",
            "Priority (High to Low)",
            "Priority (Low to High)",
            "Title (A-Z)",
            "Created Date (Newest)",
        ],
    )

    # Apply search and filters
    filtered_items: List[Reminder] = []
    for r in items:
        if search_q:
            q_lower = search_q.lower()
            in_title = q_lower in r.title.lower()
            in_desc = bool(r.description and q_lower in r.description.lower())
            if not (in_title or in_desc):
                continue
        if sel_cat != "All Categories" and r.category != sel_cat:
            continue
        if sel_prio != "All Priorities" and r.priority.value != sel_prio:
            continue
        filtered_items.append(r)

    # Apply sorting
    priority_order = {Priority.URGENT: 4, Priority.HIGH: 3, Priority.MEDIUM: 2, Priority.LOW: 1}
    if sort_choice == "Due Date (Earliest First)":
        filtered_items.sort(key=lambda r: ensure_utc(r.next_occurrence or r.scheduled_at))
    elif sort_choice == "Due Date (Latest First)":
        filtered_items.sort(key=lambda r: ensure_utc(r.next_occurrence or r.scheduled_at), reverse=True)
    elif sort_choice == "Priority (High to Low)":
        filtered_items.sort(key=lambda r: priority_order.get(r.priority, 0), reverse=True)
    elif sort_choice == "Priority (Low to High)":
        filtered_items.sort(key=lambda r: priority_order.get(r.priority, 0))
    elif sort_choice == "Title (A-Z)":
        filtered_items.sort(key=lambda r: r.title.lower())
    elif sort_choice == "Created Date (Newest)":
        filtered_items.sort(key=lambda r: ensure_utc(r.created_at), reverse=True)

    st.caption(f"Showing **{len(filtered_items)}** matching reminder(s)")

    if not filtered_items:
        st.info("No reminders match the selected criteria.")
    else:
        for rem in filtered_items:
            with st.container():
                st.markdown(
                    f"""
                    <div style="padding: 10px; border: 1px solid #ddd; border-radius: 6px; margin-bottom: 8px; background: #fafafa;">
                        <span style="font-size: 1.1em; font-weight: bold;">{rem.title}</span> 
                        <span style="color: #666; font-size: 0.9em; margin-left: 10px;">[{rem.category}]</span>
                        <span style="margin-left: 10px; font-weight: 500;">Priority: {rem.priority.value}</span>
                        <span style="margin-left: 10px; color: #888;">Status: {rem.status.value}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                col_info, col_actions = st.columns([4, 3])
                with col_info:
                    dt_due = rem.next_occurrence or rem.scheduled_at
                    st.write(f"🕒 **Due:** {dt_due.strftime('%A, %b %d, %Y at %I:%M %p')}")
                    if rem.description:
                        st.write(f"📝 *{rem.description}*")
                    if rem.recurrence_rule != RecurrenceRule.NONE:
                        st.caption(f"🔄 Recurrence: repeats {rem.recurrence_rule.value.lower()}")

                with col_actions:
                    btn_c1, btn_c2, btn_c3 = st.columns(3)
                    if rem.status != ReminderStatus.COMPLETED:
                        if btn_c1.button("✓ Done", key=f"done_{rem.id}"):
                            service.complete_reminder(rem.id)
                            st.success(f"Completed '{rem.title}'")
                            st.rerun()
                        if btn_c2.button("⏰ +15m", key=f"snooze_{rem.id}"):
                            service.snooze_reminder(rem.id, snooze_minutes=15)
                            st.info(f"Snoozed '{rem.title}' by 15m")
                            st.rerun()
                    else:
                        st.write("✅ *Completed*")

                    if btn_c3.button("🗑️ Delete", key=f"del_{rem.id}"):
                        service.delete_reminder(rem.id)
                        st.warning(f"Deleted '{rem.title}'")
                        st.rerun()

                # Inline Edit Expander
                with st.expander(f"✏️ Edit Details (ID: {rem.id[:8]}...)", expanded=False):
                    with st.form(f"edit_form_{rem.id}"):
                        e_title = st.text_input("Title", value=rem.title)
                        e_desc = st.text_area("Description", value=rem.description or "")
                        cur_due = rem.next_occurrence or rem.scheduled_at
                        c_ed, c_et = st.columns(2)
                        e_date = c_ed.date_input("Date", value=cur_due.date())
                        e_time = c_et.time_input("Time", value=cur_due.time())

                        c_ec, c_ep, c_er = st.columns(3)
                        cat_list = ["General", "Work", "Personal", "Health", "Finance", "Study"]
                        cat_idx = cat_list.index(rem.category) if rem.category in cat_list else 0
                        e_cat = c_ec.selectbox("Category", cat_list, index=cat_idx)

                        prio_list = [p.value for p in Priority]
                        prio_idx = prio_list.index(rem.priority.value)
                        e_prio = c_ep.selectbox("Priority", prio_list, index=prio_idx)

                        rec_list = ["NONE", "DAILY", "WEEKLY", "MONTHLY"]
                        rec_idx = rec_list.index(rem.recurrence_rule.value)
                        e_rec = c_er.selectbox("Recurrence", rec_list, index=rec_idx)

                        save_btn = st.form_submit_button("Save Changes")
                        if save_btn:
                            new_sched = datetime.combine(e_date, e_time).replace(tzinfo=timezone.utc)
                            try:
                                service.update_reminder(
                                    rem.id,
                                    title=e_title,
                                    description=e_desc,
                                    scheduled_at=new_sched,
                                    category=e_cat,
                                    priority=Priority(e_prio),
                                    recurrence_rule=RecurrenceRule(e_rec),
                                    allow_past=True,
                                )
                                st.success("Changes saved successfully!")
                                st.rerun()
                            except ValidationError as val_err:
                                st.error(f"Error updating: {val_err}")

                st.markdown("---")


def render_import_export(service: ReminderService) -> None:
    """Render the Import and Export view."""
    st.title("🔄 Safe Import & Export")
    st.write(
        "Safely backup, migrate, and exchange reminder data. Data is handled strictly within "
        "your local SQLite database or provided as a downloadable client file."
    )

    exp_tab, imp_tab = st.tabs(["📥 Export Data", "📤 Import Data"])

    with exp_tab:
        st.subheader("Export Reminders")
        st.write("Download your reminders as a standardized JSON or CSV file.")
        all_rems = service.list_reminders(limit=5000)
        export_records = parse_export_data(all_rems)

        st.info(f"Total records ready for export: **{len(export_records)}**")

        c_exp1, c_exp2 = st.columns(2)
        with c_exp1:
            json_blob = json.dumps(export_records, indent=2, default=str)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            st.download_button(
                label="📥 Download JSON Backup",
                data=json_blob,
                file_name=f"my_reminders_backup_{timestamp}.json",
                mime="application/json",
                use_container_width=True,
            )

        with c_exp2:
            if export_records:
                df_export = pd.DataFrame(export_records)
                csv_buf = io.StringIO()
                df_export.to_csv(csv_buf, index=False)
                st.download_button(
                    label="📥 Download CSV Export",
                    data=csv_buf.getvalue(),
                    file_name=f"my_reminders_export_{timestamp}.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

    with imp_tab:
        st.subheader("Import Reminders")
        st.write("Upload a valid JSON or CSV file created by My Reminder.")
        uploaded_file = st.file_uploader("Select file to import", type=["json", "csv"])

        if uploaded_file is not None:
            st.write(f"Selected file: `{uploaded_file.name}` ({uploaded_file.size} bytes)")
            if st.button("Process & Import File", type="primary"):
                imported_success = 0
                import_errors: List[str] = []

                try:
                    raw_records: List[Dict[str, Any]] = []
                    if uploaded_file.name.endswith(".json"):
                        content = json.load(uploaded_file)
                        if isinstance(content, list):
                            raw_records = content
                        else:
                            st.error("Invalid JSON format: expected a list of reminder objects.")
                    elif uploaded_file.name.endswith(".csv"):
                        df_in = pd.read_csv(uploaded_file)
                        raw_records = df_in.to_dict(orient="records")

                    for idx, raw_item in enumerate(raw_records):
                        is_valid, msg, clean_item = validate_import_item(raw_item)
                        if not is_valid or not clean_item:
                            import_errors.append(f"Row {idx + 1}: {msg}")
                            continue

                        try:
                            service.create_reminder(
                                title=clean_item["title"],
                                description=clean_item["description"],
                                scheduled_at=clean_item["scheduled_at"],
                                category=clean_item["category"],
                                priority=clean_item["priority"],
                                recurrence_rule=clean_item["recurrence_rule"],
                                allow_past=True,
                            )
                            imported_success += 1
                        except ValidationError as ve:
                            import_errors.append(f"Row {idx + 1} ('{clean_item['title']}'): {ve}")

                    if imported_success > 0:
                        st.success(f"🎉 Successfully imported {imported_success} reminder(s) into SQLite!")
                    if import_errors:
                        with st.expander(f"⚠️ Skipped {len(import_errors)} item(s) due to validation errors"):
                            for err_line in import_errors:
                                st.write(f"- {err_line}")

                except Exception as ex:
                    st.error(f"Failed to parse uploaded file: {ex}")


def render_architecture_limits() -> None:
    """Render architecture, data privacy, and hosting limitations."""
    st.title("ℹ️ Web Architecture, Storage & Hosting Limitations")
    st.markdown(
        """
        ### 🛡️ Critical Architecture Rule & Data Safety
        - **Primary Notification Engine:** The native Windows 11 desktop application (`MyReminder.exe`) is the
          authoritative notification agent. It registers an Application User Model ID (AUMID), listens in the system tray,
          and invokes WinRT toast notifications.
        - **Browser Notification Limitations:** Web applications (Streamlit, web browsers) cannot guarantee local desktop
          notifications when the browser tab or browser process is closed, or when the system enters sleep/modern standby.
        - **No Public SQLite Exposure:** Do **NOT** publish a raw local SQLite file to a public server or mount it over a public
          network drive without end-to-end authentication, encryption, and concurrency control.
        - **Database Concurrency & Sync:** SQLite in WAL mode permits concurrent local readers and one writer, but network mounts
          (SMB, NFS, Cloud Storage sync) can cause file-lock corruption. A hosted web dashboard must not overwrite a local live
          desktop database without an explicit, tested API synchronization layer (e.g. REST API / Supabase sync).

        ---

        ### 🌐 Deployment Options & Free Hosting Investigation

        | Platform | Suitability | Free Tier Limitations | Data Persistence Strategy |
        | :--- | :--- | :--- | :--- |
        | **Local Host (Recommended)** | ⭐⭐⭐⭐⭐ Ideal | Runs locally at `http://localhost:8501`. Direct access to local SQLite. | Zero cloud overhead; 100% private. |
        | **Streamlit Community Cloud** | ⭐⭐⭐ Good for demo | Repositories must be linked on GitHub. Free compute sleeps after inactivity. | Requires external cloud DB (e.g. Neon PostgreSQL, Turso SQLite). Local disk is ephemeral. |
        | **Hugging Face Spaces** | ⭐⭐⭐⭐ Viable | Free 2 vCPU / 16GB tier. Persistent storage volume requires paid add-on. | Ephemeral disk resets on container restart unless persistent storage attached. |
        | **Render / Railway Free** | ⭐⭐⭐ Good | Free tier monthly usage limits / sleep after 15m inactivity. | Requires managed Postgres or Turso edge database. |

        ---

        ### 🚀 How to Run the Web Dashboard Locally
        Run the following command from PowerShell:
        ```powershell
        # From the project root with .venv activated:
        streamlit run streamlit_app/app.py
        ```
        The dashboard will automatically open in your default browser at:
        `http://localhost:8501`
        """
    )


def main() -> None:
    """Main Streamlit execution entry point."""
    st.set_page_config(
        page_title=f"{__app_name__} — Web Dashboard",
        page_icon="⏰",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Sidebar Navigation & Architectural Disclaimer
    st.sidebar.title(f"🔔 {__app_name__}")
    st.sidebar.caption(f"Web Dashboard Companion v{__version__}")

    view_selection = st.sidebar.radio(
        "Navigation",
        [
            "📊 Dashboard",
            "📋 All Reminders",
            "📅 Today",
            "⏳ Upcoming",
            "⚠️ Overdue",
            "✅ Completed",
            "➕ Add Reminder",
            "🔄 Import / Export",
            "ℹ️ Architecture & Limits",
        ],
    )

    st.sidebar.markdown("---")
    st.sidebar.warning(
        "**Desktop Notification Scope:**\n\n"
        "A hosted or browser-based dashboard cannot guarantee background Windows desktop alerts "
        "when the browser tab or process is closed.\n\n"
        "The installed native Windows application remains the active background alert engine."
    )

    st.sidebar.markdown(
        f"<small style='color: gray;'>Database: `{Path(get_db_path()).name}`</small>",
        unsafe_allow_html=True,
    )

    service = get_service()

    if view_selection == "📊 Dashboard":
        render_dashboard(service)
    elif view_selection == "➕ Add Reminder":
        render_add_reminder(service)
    elif view_selection in ["📋 All Reminders", "📅 Today", "⏳ Upcoming", "⚠️ Overdue", "✅ Completed"]:
        render_reminder_lists(service, view_selection)
    elif view_selection == "🔄 Import / Export":
        render_import_export(service)
    elif view_selection == "ℹ️ Architecture & Limits":
        render_architecture_limits()


if st.runtime.exists():
    main()
