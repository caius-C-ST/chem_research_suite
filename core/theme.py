"""Modern scientific UI palette and Qt stylesheet for ChemLab Studio."""

from __future__ import annotations

PALETTE = {
    "bg": "#F4F3EE",
    "surface": "#FCFBF8",
    "surface_alt": "#EBF1EC",
    "sidebar": "#24332C",
    "sidebar_hover": "#31443B",
    "sidebar_active": "#4A6E5B",
    "sidebar_text": "#E6EFEA",
    "sidebar_muted": "#9EB5A8",
    "primary": "#4A7C62",
    "primary_hover": "#3E6B54",
    "primary_pressed": "#335845",
    "accent_warm": "#B2704E",
    "text": "#233029",
    "muted": "#5E6E65",
    "border": "#CFD9D2",
    "input_bg": "#FFFFFF",
    "error": "#B54A44",
    "error_bg": "#FBECEB",
    "online_bg": "#DDF2E5",
    "online_fg": "#1D6B42",
    "offline_bg": "#E7EAE8",
    "offline_fg": "#4D5B53",
}


def build_stylesheet() -> str:
    p = PALETTE
    return f"""
    QMainWindow, QWidget#AppRoot {{
        background-color: {p['bg']};
        color: {p['text']};
        font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
        font-size: 13px;
    }}

    QFrame#Sidebar {{
        background-color: {p['sidebar']};
        border: none;
    }}

    QLabel#BrandTitle {{
        color: #FFFFFF;
        font-size: 17px;
        font-weight: 700;
        padding: 4px 0px;
    }}

    QLabel#BrandSubtitle {{
        color: {p['sidebar_muted']};
        font-size: 11px;
    }}

    QPushButton#NavButton {{
        background-color: transparent;
        color: {p['sidebar_text']};
        border: none;
        border-radius: 8px;
        text-align: left;
        padding: 11px 14px;
        font-size: 13px;
        font-weight: 500;
    }}

    QPushButton#NavButton:hover {{
        background-color: {p['sidebar_hover']};
    }}

    QPushButton#NavButton[active="true"] {{
        background-color: {p['sidebar_active']};
        color: #FFFFFF;
        font-weight: 700;
    }}

    QFrame#TopBar {{
        background-color: {p['surface']};
        border-bottom: 1px solid {p['border']};
    }}

    QLabel#PageTitle {{
        font-size: 17px;
        font-weight: 700;
        color: {p['text']};
    }}

    QLabel#PageSubtitle {{
        font-size: 12px;
        color: {p['muted']};
    }}

    QFrame#Card {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 10px;
    }}

    QFrame#SummaryCard {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 10px;
    }}

    QLabel#SectionTitle {{
        font-size: 14px;
        font-weight: 700;
        color: {p['text']};
    }}

    QLabel#MutedLabel {{
        color: {p['muted']};
        font-size: 12px;
    }}

    QLabel#MetricValue {{
        font-size: 19px;
        font-weight: 700;
        color: {p['primary']};
    }}

    QLabel#MetricLabel {{
        font-size: 11px;
        color: {p['muted']};
    }}

    QPushButton {{
        background-color: {p['surface_alt']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 6px 13px;
        font-weight: 500;
    }}

    QPushButton:hover {{
        background-color: #DCE6DE;
    }}

    QPushButton:pressed {{
        background-color: #CEDCD1;
    }}

    QPushButton#PrimaryButton {{
        background-color: {p['primary']};
        color: #FFFFFF;
        border: 1px solid {p['primary']};
        font-weight: 600;
    }}

    QPushButton#PrimaryButton:hover {{
        background-color: {p['primary_hover']};
    }}

    QPushButton#PrimaryButton:pressed {{
        background-color: {p['primary_pressed']};
    }}

    QPushButton#DangerButton {{
        background-color: transparent;
        color: {p['error']};
        border: 1px solid transparent;
        padding: 2px 6px;
        font-weight: 700;
    }}

    QPushButton#DangerButton:hover {{
        background-color: {p['error_bg']};
        border: 1px solid #E5B9B6;
    }}

    QPushButton#NetworkToggle {{
        border-radius: 15px;
        padding: 5px 14px;
        font-weight: 600;
        font-size: 12px;
    }}

    QPushButton#NetworkToggle[online="true"] {{
        background-color: {p['online_bg']};
        color: {p['online_fg']};
        border: 1px solid #8CCBA6;
    }}

    QPushButton#NetworkToggle[online="false"] {{
        background-color: {p['offline_bg']};
        color: {p['offline_fg']};
        border: 1px solid {p['border']};
    }}

    QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QPlainTextEdit {{
        background-color: {p['input_bg']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 5px 8px;
        selection-background-color: {p['primary']};
    }}

    QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {{
        border: 1.5px solid {p['primary']};
    }}

    QLineEdit[invalid="true"] {{
        background-color: {p['error_bg']};
        border: 1.5px solid {p['error']};
    }}

    QTableWidget {{
        background-color: {p['surface']};
        alternate-background-color: #F7F9F7;
        border: 1px solid {p['border']};
        border-radius: 8px;
        gridline-color: #E2E8E4;
        selection-background-color: #DCE9E0;
        selection-color: {p['text']};
    }}

    QHeaderView::section {{
        background-color: {p['surface_alt']};
        color: {p['text']};
        font-weight: 600;
        border: none;
        border-bottom: 1px solid {p['border']};
        border-right: 1px solid #E2E8E4;
        padding: 6px 8px;
    }}

    QTabWidget::pane {{
        border: 1px solid {p['border']};
        border-radius: 8px;
        background-color: {p['surface']};
        top: -1px;
    }}

    QTabBar::tab {{
        background-color: {p['surface_alt']};
        color: {p['muted']};
        border: 1px solid {p['border']};
        border-bottom: none;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        padding: 7px 16px;
        margin-right: 3px;
        font-weight: 600;
    }}

    QTabBar::tab:selected {{
        background-color: {p['surface']};
        color: {p['primary']};
    }}

    QGroupBox {{
        font-weight: 600;
        border: 1px solid {p['border']};
        border-radius: 8px;
        margin-top: 10px;
        padding-top: 10px;
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 5px;
        color: {p['text']};
    }}

    QStatusBar {{
        background-color: {p['surface']};
        border-top: 1px solid {p['border']};
        color: {p['muted']};
    }}

    QMenu {{
        background-color: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 4px;
    }}

    QMenu::item {{
        padding: 6px 18px;
        border-radius: 4px;
    }}

    QMenu::item:selected {{
        background-color: {p['surface_alt']};
        color: {p['primary']};
        font-weight: 600;
    }}
    """
