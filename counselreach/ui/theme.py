"""CounselReach Design System — Linear / Stripe / Attio / Notion inspired.

Defines consistent color tokens, typography scale, spacing constants, and a
comprehensive Qt Style Sheet (QSS) for uniform alignment and visual polish.
"""

from __future__ import annotations

from PySide6.QtGui import QFont, QPalette, QColor
from PySide6.QtWidgets import QApplication


class Colors:
    # Neutrals
    BG_CANVAS = "#F6F7F9"
    BG_SIDEBAR = "#FBFBFD"
    BG_HEADER = "#FFFFFF"
    BG_SURFACE = "#FFFFFF"
    BG_SUBTLE = "#F1F3F6"
    BG_HOVER = "#EEF1F5"
    BG_ACTIVE = "#E6EAF0"

    BORDER = "#E3E6EC"
    BORDER_STRONG = "#CBD2DC"
    BORDER_FOCUS = "#2563EB"

    TEXT_PRIMARY = "#0F172A"
    TEXT_SECONDARY = "#475569"
    TEXT_MUTED = "#64748B"
    TEXT_FAINT = "#94A3B8"
    TEXT_INVERSE = "#FFFFFF"

    # Brand Accent (restrained corporate cobalt/indigo)
    PRIMARY = "#1E40AF"
    PRIMARY_HOVER = "#1E3A8A"
    PRIMARY_PRESSED = "#172554"
    PRIMARY_SOFT = "#EFF6FF"
    PRIMARY_BORDER = "#BFDBFE"

    # Semantic
    SUCCESS = "#15803D"
    SUCCESS_BG = "#F0FDF4"
    SUCCESS_BORDER = "#BBF7D0"

    WARNING = "#B45309"
    WARNING_BG = "#FFFBEB"
    WARNING_BORDER = "#FDE68A"

    DANGER = "#B91C1C"
    DANGER_BG = "#FEF2F2"
    DANGER_BORDER = "#FECACA"

    INFO = "#1D4ED8"
    INFO_BG = "#EFF6FF"
    INFO_BORDER = "#BFDBFE"

    WHATSAPP = "#047857"
    WHATSAPP_BG = "#ECFDF5"
    WHATSAPP_BORDER = "#A7F3D0"

    NEUTRAL_BADGE_BG = "#F1F5F9"
    NEUTRAL_BADGE_TEXT = "#475569"
    NEUTRAL_BADGE_BORDER = "#E2E8F0"


class Spacing:
    XS = 4
    SM = 8
    MD = 12
    LG = 16
    XL = 20
    XXL = 24
    PAGE_PAD = 24
    CARD_PAD = 18
    SIDEBAR_WIDTH = 244
    HEADER_HEIGHT = 56
    RADIUS_SM = 6
    RADIUS_MD = 8
    RADIUS_LG = 10


FONT_FAMILY = '"Inter", "Segoe UI Variable Text", "Segoe UI", Arial, sans-serif'


def make_font(size_pt: int = 9, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(["Inter", "Segoe UI Variable Text", "Segoe UI", "Arial"])
    font.setPointSize(size_pt)
    font.setWeight(weight)
    return font


def build_stylesheet() -> str:
    c = Colors
    return f"""
/* ── Global Base ──────────────────────────────────────────────────────── */
QWidget {{
    font-family: {FONT_FAMILY};
    font-size: 13px;
    color: {c.TEXT_PRIMARY};
    background-color: transparent;
}}

QMainWindow, QDialog {{
    background-color: {c.BG_CANVAS};
}}

QScrollArea {{
    background-color: transparent;
    border: none;
}}

QScrollArea > QWidget > QWidget {{
    background-color: transparent;
}}

QToolTip {{
    background-color: {c.TEXT_PRIMARY};
    color: {c.TEXT_INVERSE};
    border: 1px solid #334155;
    border-radius: 5px;
    padding: 5px 8px;
    font-size: 12px;
}}

/* ── Sidebar & Header ─────────────────────────────────────────────────── */
#Sidebar {{
    background-color: {c.BG_SIDEBAR};
    border-right: 1px solid {c.BORDER};
}}

#TopHeader {{
    background-color: {c.BG_HEADER};
    border-bottom: 1px solid {c.BORDER};
}}

#NavButton {{
    text-align: left;
    padding: 8px 12px;
    border-radius: 7px;
    border: 1px solid transparent;
    color: {c.TEXT_SECONDARY};
    font-size: 13px;
    font-weight: 500;
    background-color: transparent;
}}

#NavButton:hover {{
    background-color: {c.BG_HOVER};
    color: {c.TEXT_PRIMARY};
}}

#NavButton[active="true"] {{
    background-color: {c.BG_SURFACE};
    border: 1px solid {c.BORDER};
    color: {c.TEXT_PRIMARY};
    font-weight: 600;
}}

#BrandTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {c.TEXT_PRIMARY};
    letter-spacing: -0.2px;
}}

#BrandSubtitle {{
    font-size: 11px;
    color: {c.TEXT_MUTED};
}}

#PageTitle {{
    font-size: 17px;
    font-weight: 700;
    color: {c.TEXT_PRIMARY};
}}

#BreadcrumbLabel {{
    font-size: 12px;
    color: {c.TEXT_MUTED};
}}

#SectionTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {c.TEXT_PRIMARY};
}}

#SectionSubtitle {{
    font-size: 12px;
    color: {c.TEXT_MUTED};
}}

/* ── Cards & Containers ───────────────────────────────────────────────── */
#Card {{
    background-color: {c.BG_SURFACE};
    border: 1px solid {c.BORDER};
    border-radius: 8px;
}}

#SubtlePanel {{
    background-color: {c.BG_SUBTLE};
    border: 1px solid {c.BORDER};
    border-radius: 8px;
}}

#StatCard {{
    background-color: {c.BG_SURFACE};
    border: 1px solid {c.BORDER};
    border-radius: 8px;
}}

#StatLabel {{
    font-size: 12px;
    font-weight: 500;
    color: {c.TEXT_MUTED};
}}

#StatValue {{
    font-size: 24px;
    font-weight: 700;
    color: {c.TEXT_PRIMARY};
}}

#StatDelta {{
    font-size: 11px;
    color: {c.TEXT_MUTED};
}}

#DropZone {{
    background-color: #FAFBFD;
    border: 1.5px dashed {c.BORDER_STRONG};
    border-radius: 8px;
}}

#DropZone[dragging="true"] {{
    background-color: {c.PRIMARY_SOFT};
    border: 1.5px dashed {c.PRIMARY};
}}

#BannerInfo {{
    background-color: {c.INFO_BG};
    border: 1px solid {c.INFO_BORDER};
    border-radius: 7px;
}}

#BannerWarning {{
    background-color: {c.WARNING_BG};
    border: 1px solid {c.WARNING_BORDER};
    border-radius: 7px;
}}

#BannerDanger {{
    background-color: {c.DANGER_BG};
    border: 1px solid {c.DANGER_BORDER};
    border-radius: 7px;
}}

#BannerSuccess {{
    background-color: {c.SUCCESS_BG};
    border: 1px solid {c.SUCCESS_BORDER};
    border-radius: 7px;
}}

/* ── Buttons ──────────────────────────────────────────────────────────── */
QPushButton {{
    background-color: {c.BG_SURFACE};
    color: {c.TEXT_PRIMARY};
    border: 1px solid {c.BORDER_STRONG};
    border-radius: 6px;
    padding: 6px 13px;
    font-size: 13px;
    font-weight: 500;
    min-height: 20px;
}}

QPushButton:hover {{
    background-color: {c.BG_SUBTLE};
    border-color: #AEB7C4;
}}

QPushButton:pressed {{
    background-color: {c.BG_ACTIVE};
}}

QPushButton:disabled {{
    background-color: {c.BG_SUBTLE};
    color: {c.TEXT_FAINT};
    border-color: {c.BORDER};
}}

QPushButton[variant="primary"] {{
    background-color: {c.PRIMARY};
    color: {c.TEXT_INVERSE};
    border: 1px solid {c.PRIMARY};
    font-weight: 600;
}}

QPushButton[variant="primary"]:hover {{
    background-color: {c.PRIMARY_HOVER};
    border-color: {c.PRIMARY_HOVER};
}}

QPushButton[variant="primary"]:pressed {{
    background-color: {c.PRIMARY_PRESSED};
}}

QPushButton[variant="primary"]:disabled {{
    background-color: #93A8D6;
    border-color: #93A8D6;
    color: #FFFFFF;
}}

QPushButton[variant="danger"] {{
    background-color: {c.DANGER};
    color: {c.TEXT_INVERSE};
    border: 1px solid {c.DANGER};
    font-weight: 600;
}}

QPushButton[variant="danger"]:hover {{
    background-color: #991B1B;
}}

QPushButton[variant="danger-soft"] {{
    background-color: {c.DANGER_BG};
    color: {c.DANGER};
    border: 1px solid {c.DANGER_BORDER};
}}

QPushButton[variant="danger-soft"]:hover {{
    background-color: #FEE2E2;
}}

QPushButton[variant="danger-soft"]:disabled {{
    background-color: {c.BG_SUBTLE};
    color: {c.TEXT_FAINT};
    border-color: {c.BORDER};
}}

QPushButton[variant="success"] {{
    background-color: {c.WHATSAPP};
    color: {c.TEXT_INVERSE};
    border: 1px solid {c.WHATSAPP};
    font-weight: 600;
}}

QPushButton[variant="success"]:hover {{
    background-color: #065F46;
}}

QPushButton[variant="success"]:disabled {{
    background-color: #94B8AB;
    color: #FFFFFF;
    border-color: #94B8AB;
}}

QPushButton[variant="danger"]:disabled {{
    background-color: #DDA3A3;
    color: #FFFFFF;
    border-color: #DDA3A3;
}}

QPushButton[variant="ghost"] {{
    background-color: transparent;
    border: 1px solid transparent;
    color: {c.TEXT_SECONDARY};
    padding: 5px 8px;
}}

QPushButton[variant="ghost"]:hover {{
    background-color: {c.BG_HOVER};
    color: {c.TEXT_PRIMARY};
}}

QPushButton[variant="chip"] {{
    background-color: {c.PRIMARY_SOFT};
    color: {c.PRIMARY};
    border: 1px solid {c.PRIMARY_BORDER};
    border-radius: 5px;
    padding: 3px 9px;
    font-size: 12px;
    font-weight: 500;
    min-height: 18px;
}}

QPushButton[variant="chip"]:hover {{
    background-color: #DBEAFE;
    border-color: #93C5FD;
}}

QPushButton[variant="toolbar"] {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 4px 7px;
    min-height: 18px;
    min-width: 24px;
    color: {c.TEXT_SECONDARY};
}}

QPushButton[variant="toolbar"]:hover {{
    background-color: {c.BG_HOVER};
    color: {c.TEXT_PRIMARY};
    border-color: {c.BORDER};
}}

QPushButton[variant="toolbar"]:checked {{
    background-color: {c.PRIMARY_SOFT};
    color: {c.PRIMARY};
    border-color: {c.PRIMARY_BORDER};
}}

/* ── Form Controls ────────────────────────────────────────────────────── */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateTimeEdit, QComboBox {{
    background-color: {c.BG_SURFACE};
    border: 1px solid {c.BORDER_STRONG};
    border-radius: 6px;
    padding: 6px 10px;
    color: {c.TEXT_PRIMARY};
    font-size: 13px;
    selection-background-color: {c.PRIMARY_SOFT};
    selection-color: {c.TEXT_PRIMARY};
}}

QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDateTimeEdit:hover {{
    border-color: #94A3B8;
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDateTimeEdit:focus, QComboBox:focus {{
    border: 1.5px solid {c.BORDER_FOCUS};
}}

QLineEdit:disabled, QComboBox:disabled, QTextEdit:disabled, QPlainTextEdit:disabled {{
    background-color: {c.BG_SUBTLE};
    color: {c.TEXT_MUTED};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border: none;
}}

QComboBox QAbstractItemView {{
    background-color: {c.BG_SURFACE};
    border: 1px solid {c.BORDER_STRONG};
    border-radius: 6px;
    padding: 4px;
    outline: none;
    selection-background-color: {c.PRIMARY_SOFT};
    selection-color: {c.TEXT_PRIMARY};
}}

QCheckBox, QRadioButton {{
    spacing: 8px;
    color: {c.TEXT_PRIMARY};
    font-size: 13px;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1.5px solid {c.BORDER_STRONG};
    border-radius: 4px;
    background-color: {c.BG_SURFACE};
}}

QCheckBox::indicator:checked {{
    background-color: {c.PRIMARY};
    border-color: {c.PRIMARY};
}}

QCheckBox::indicator:hover {{
    border-color: {c.PRIMARY};
}}

QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border: 1.5px solid {c.BORDER_STRONG};
    border-radius: 8px;
    background-color: {c.BG_SURFACE};
}}

QRadioButton::indicator:checked {{
    background-color: {c.PRIMARY};
    border-color: {c.PRIMARY};
}}

/* ── Tables ───────────────────────────────────────────────────────────── */
QTableWidget, QTableView {{
    background-color: {c.BG_SURFACE};
    border: 1px solid {c.BORDER};
    border-radius: 8px;
    gridline-color: #EEF1F5;
    selection-background-color: {c.PRIMARY_SOFT};
    selection-color: {c.TEXT_PRIMARY};
    alternate-background-color: #FAFBFD;
    outline: none;
}}

QHeaderView::section {{
    background-color: #F8F9FB;
    color: {c.TEXT_MUTED};
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.4px;
    padding: 9px 12px;
    border: none;
    border-bottom: 1px solid {c.BORDER};
    border-right: 1px solid #EEF1F5;
}}

QHeaderView::section:last {{
    border-right: none;
}}

QTableWidget::item, QTableView::item {{
    padding: 8px 12px;
    border-bottom: 1px solid #F1F3F6;
    color: {c.TEXT_PRIMARY};
}}

QTableWidget::item:selected, QTableView::item:selected {{
    background-color: {c.PRIMARY_SOFT};
    color: {c.TEXT_PRIMARY};
}}

/* ── Tabs ─────────────────────────────────────────────────────────────── */
QTabWidget::pane {{
    border: 1px solid {c.BORDER};
    border-radius: 8px;
    background-color: {c.BG_SURFACE};
    top: -1px;
}}

QTabBar::tab {{
    background-color: transparent;
    color: {c.TEXT_MUTED};
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 500;
    border: none;
    border-bottom: 2px solid transparent;
    margin-right: 4px;
}}

QTabBar::tab:hover {{
    color: {c.TEXT_PRIMARY};
}}

QTabBar::tab:selected {{
    color: {c.PRIMARY};
    border-bottom: 2px solid {c.PRIMARY};
    font-weight: 600;
}}

/* ── Progress Bar ─────────────────────────────────────────────────────── */
QProgressBar {{
    background-color: {c.BG_SUBTLE};
    border: 1px solid {c.BORDER};
    border-radius: 5px;
    height: 8px;
    text-align: center;
    font-size: 10px;
    color: transparent;
}}

QProgressBar::chunk {{
    background-color: {c.PRIMARY};
    border-radius: 4px;
}}

/* ── Splitters & Scrollbars ───────────────────────────────────────────── */
QSplitter::handle {{
    background-color: {c.BORDER};
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: #CBD5E1;
    border-radius: 4px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: #94A3B8;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: #CBD5E1;
    border-radius: 4px;
    min-width: 28px;
}}

QScrollBar::handle:horizontal:hover {{
    background: #94A3B8;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
    width: 0px;
}}

/* ── Menu & Popovers ──────────────────────────────────────────────────── */
QMenu {{
    background-color: {c.BG_SURFACE};
    border: 1px solid {c.BORDER_STRONG};
    border-radius: 8px;
    padding: 5px;
}}

QMenu::item {{
    padding: 7px 14px;
    border-radius: 5px;
    color: {c.TEXT_PRIMARY};
    font-size: 13px;
}}

QMenu::item:selected {{
    background-color: {c.BG_HOVER};
}}

QMenu::separator {{
    height: 1px;
    background-color: {c.BORDER};
    margin: 4px 6px;
}}

/* ── Group Box ────────────────────────────────────────────────────────── */
QGroupBox {{
    background-color: {c.BG_SURFACE};
    border: 1px solid {c.BORDER};
    border-radius: 8px;
    margin-top: 10px;
    padding: 14px;
    font-weight: 600;
    color: {c.TEXT_PRIMARY};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {c.TEXT_SECONDARY};
    font-size: 12px;
}}
"""


def apply_theme(app: QApplication) -> None:
    """Apply the CounselReach enterprise design system to the QApplication."""
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(Colors.BG_CANVAS))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(Colors.TEXT_PRIMARY))
    palette.setColor(QPalette.ColorRole.Base, QColor(Colors.BG_SURFACE))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#FAFBFD"))
    palette.setColor(QPalette.ColorRole.Text, QColor(Colors.TEXT_PRIMARY))
    palette.setColor(QPalette.ColorRole.Button, QColor(Colors.BG_SURFACE))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(Colors.TEXT_PRIMARY))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(Colors.PRIMARY))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(Colors.TEXT_INVERSE))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(Colors.TEXT_FAINT))
    app.setPalette(palette)
    app.setFont(make_font(9))
    app.setStyleSheet(build_stylesheet())
