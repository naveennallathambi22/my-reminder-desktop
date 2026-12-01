"""Theme definitions and Qt stylesheets for My Reminder."""

DARK_THEME_QSS = """
QMainWindow, QDialog {
    background-color: #12151D;
    color: #F8FAFC;
    font-family: "Segoe UI", -apple-system, sans-serif;
    font-size: 13px;
}

QWidget {
    color: #F8FAFC;
    font-family: "Segoe UI", -apple-system, sans-serif;
}

/* Sidebar */
#SidebarFrame {
    background-color: #181C26;
    border-right: 1px solid #282E3E;
}

#SidebarLogoText {
    font-size: 17px;
    font-weight: bold;
    color: #FF7A00;
}

#SidebarSubtext {
    font-size: 11px;
    color: #94A3B8;
}

/* Nav Buttons */
QPushButton.NavButton {
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
    color: #94A3B8;
}

QPushButton.NavButton:hover {
    background-color: #222736;
    color: #F8FAFC;
}

QPushButton.NavButton:checked, QPushButton.NavButton[active="true"] {
    background-color: #282F42;
    color: #FF7A00;
    font-weight: bold;
    border-left: 3px solid #FF7A00;
}

/* Primary Action Buttons */
QPushButton.PrimaryButton {
    background-color: #FF7A00;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 10px 18px;
    font-weight: 600;
    font-size: 13px;
}

QPushButton.PrimaryButton:hover {
    background-color: #FF8F26;
}

QPushButton.PrimaryButton:pressed {
    background-color: #E66A00;
}

QPushButton.SecondaryButton {
    background-color: #222736;
    color: #F8FAFC;
    border: 1px solid #333B4F;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 500;
    font-size: 12px;
}

QPushButton.SecondaryButton:hover {
    background-color: #2D3448;
    border-color: #48526E;
}

QPushButton.DangerButton {
    background-color: #7F1D1D;
    color: #FCA5A5;
    border: 1px solid #991B1B;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 500;
    font-size: 12px;
}

QPushButton.DangerButton:hover {
    background-color: #991B1B;
    color: #FFFFFF;
}

/* Cards & Panels */
QFrame.CardFrame {
    background-color: #1A1F2C;
    border: 1px solid #282E3E;
    border-radius: 12px;
}

QFrame.StatCard {
    background-color: #1A1F2C;
    border: 1px solid #282E3E;
    border-radius: 12px;
    padding: 14px;
}

QFrame.StatCard:hover {
    border-color: #384259;
}

/* Text Inputs, ComboBoxes, Spinners */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox {
    background-color: #181C26;
    color: #F8FAFC;
    border: 1px solid #2F3649;
    border-radius: 8px;
    padding: 8px 12px;
    selection-background-color: #FF7A00;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus {
    border: 1px solid #FF7A00;
    background-color: #1C212E;
}

QComboBox::drop-down {
    border: none;
    margin-right: 8px;
}

QComboBox QAbstractItemView {
    background-color: #181C26;
    border: 1px solid #2F3649;
    selection-background-color: #FF7A00;
    selection-color: #FFFFFF;
    color: #F8FAFC;
}

/* ScrollBars */
QScrollBar:vertical {
    border: none;
    background: #141720;
    width: 8px;
    border-radius: 4px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #2D3548;
    border-radius: 4px;
    min-height: 20px;
}

QScrollBar::handle:vertical:hover {
    background: #FF7A00;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* Checkboxes */
QCheckBox {
    spacing: 8px;
    color: #F8FAFC;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 1px solid #3B445B;
    background-color: #181C26;
}

QCheckBox::indicator:checked {
    background-color: #FF7A00;
    border-color: #FF7A00;
}

/* Header & Subheadings */
QLabel.PageTitle {
    font-size: 22px;
    font-weight: bold;
    color: #F8FAFC;
}

QLabel.PageSubtitle {
    font-size: 13px;
    color: #94A3B8;
}

QLabel.MetricValue {
    font-size: 26px;
    font-weight: bold;
    color: #F8FAFC;
}

QLabel.MetricLabel {
    font-size: 12px;
    color: #94A3B8;
    font-weight: 500;
}
"""

LIGHT_THEME_QSS = """
QMainWindow, QDialog {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: "Segoe UI", -apple-system, sans-serif;
    font-size: 13px;
}

QWidget {
    color: #0F172A;
    font-family: "Segoe UI", -apple-system, sans-serif;
}

/* Sidebar */
#SidebarFrame {
    background-color: #FFFFFF;
    border-right: 1px solid #E2E8F0;
}

#SidebarLogoText {
    font-size: 17px;
    font-weight: bold;
    color: #EA580C;
}

#SidebarSubtext {
    font-size: 11px;
    color: #64748B;
}

/* Nav Buttons */
QPushButton.NavButton {
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
    color: #64748B;
}

QPushButton.NavButton:hover {
    background-color: #F1F5F9;
    color: #0F172A;
}

QPushButton.NavButton:checked, QPushButton.NavButton[active="true"] {
    background-color: #FFF7ED;
    color: #EA580C;
    font-weight: bold;
    border-left: 3px solid #EA580C;
}

/* Primary Action Buttons */
QPushButton.PrimaryButton {
    background-color: #EA580C;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 10px 18px;
    font-weight: 600;
    font-size: 13px;
}

QPushButton.PrimaryButton:hover {
    background-color: #F97316;
}

QPushButton.SecondaryButton {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 500;
    font-size: 12px;
}

QPushButton.SecondaryButton:hover {
    background-color: #F1F5F9;
}

QPushButton.DangerButton {
    background-color: #FEE2E2;
    color: #991B1B;
    border: 1px solid #FCA5A5;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 500;
    font-size: 12px;
}

/* Cards & Panels */
QFrame.CardFrame {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}

QFrame.StatCard {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 14px;
}

QFrame.StatCard:hover {
    border-color: #CBD5E1;
}

/* Text Inputs, ComboBoxes */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 8px 12px;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid #EA580C;
}

/* Header & Subheadings */
QLabel.PageTitle {
    font-size: 22px;
    font-weight: bold;
    color: #0F172A;
}

QLabel.PageSubtitle {
    font-size: 13px;
    color: #64748B;
}

QLabel.MetricValue {
    font-size: 26px;
    font-weight: bold;
    color: #0F172A;
}

QLabel.MetricLabel {
    font-size: 12px;
    color: #64748B;
    font-weight: 500;
}
"""


def get_stylesheet(theme_name: str = "Dark") -> str:
    """Return Qt stylesheet string for selected theme."""
    if theme_name.lower() == "light":
        return LIGHT_THEME_QSS
    return DARK_THEME_QSS


PRIORITY_COLORS = {
    "CRITICAL": {"bg": "#7F1D1D", "text": "#FCA5A5", "border": "#B91C1C"},
    "HIGH": {"bg": "#7C2D12", "text": "#FDBA74", "border": "#C2410C"},
    "MEDIUM": {"bg": "#1E3A8A", "text": "#93C5FD", "border": "#2563EB"},
    "LOW": {"bg": "#064E3B", "text": "#6EE7B7", "border": "#059669"},
}
