"""Reusable Enterprise UI Components for CounselReach."""

from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, QTimer, Signal, QRectF
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QPainter, QPen, QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from counselreach.ui.icons import get_icon, get_pixmap
from counselreach.ui.theme import Colors, Spacing


class Card(QFrame):
    """Hairline-bordered white surface card."""

    def __init__(self, padding: int = Spacing.CARD_PAD, spacing: int = 12, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.body_layout = QVBoxLayout(self)
        self.body_layout.setContentsMargins(padding, padding, padding, padding)
        self.body_layout.setSpacing(spacing)


class SubtlePanel(QFrame):
    def __init__(self, padding: int = 12, spacing: int = 8, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("SubtlePanel")
        self.body_layout = QVBoxLayout(self)
        self.body_layout.setContentsMargins(padding, padding, padding, padding)
        self.body_layout.setSpacing(spacing)


class StatCard(QFrame):
    """Minimal Stripe/Linear-style KPI metric card."""

    def __init__(
        self,
        label: str,
        value: str = "0",
        subtext: str = "",
        icon_name: str = "",
        accent: str = Colors.TEXT_MUTED,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StatCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(140)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.lbl_title = QLabel(label)
        self.lbl_title.setObjectName("StatLabel")
        top.addWidget(self.lbl_title)
        top.addStretch()
        if icon_name:
            ic = QLabel()
            ic.setPixmap(get_pixmap(icon_name, color=accent, size=15))
            top.addWidget(ic)
        lay.addLayout(top)

        self.lbl_value = QLabel(value)
        self.lbl_value.setObjectName("StatValue")
        lay.addWidget(self.lbl_value)

        self.lbl_sub = QLabel(subtext)
        self.lbl_sub.setObjectName("StatDelta")
        self.lbl_sub.setVisible(bool(subtext))
        lay.addWidget(self.lbl_sub)

    def set_value(self, value: str | int, subtext: Optional[str] = None) -> None:
        self.lbl_value.setText(str(value))
        if subtext is not None:
            self.lbl_sub.setText(subtext)
            self.lbl_sub.setVisible(bool(subtext))


class StatusBadge(QLabel):
    """Compact semantic status pill."""

    STYLES = {
        "success": (Colors.SUCCESS_BG, Colors.SUCCESS, Colors.SUCCESS_BORDER),
        "sent": (Colors.SUCCESS_BG, Colors.SUCCESS, Colors.SUCCESS_BORDER),
        "delivered": (Colors.WHATSAPP_BG, Colors.WHATSAPP, Colors.WHATSAPP_BORDER),
        "read": (Colors.INFO_BG, Colors.INFO, Colors.INFO_BORDER),
        "completed": (Colors.SUCCESS_BG, Colors.SUCCESS, Colors.SUCCESS_BORDER),
        "connected": (Colors.SUCCESS_BG, Colors.SUCCESS, Colors.SUCCESS_BORDER),
        "approved": (Colors.SUCCESS_BG, Colors.SUCCESS, Colors.SUCCESS_BORDER),
        "valid": (Colors.SUCCESS_BG, Colors.SUCCESS, Colors.SUCCESS_BORDER),
        "running": (Colors.INFO_BG, Colors.INFO, Colors.INFO_BORDER),
        "sending": (Colors.INFO_BG, Colors.INFO, Colors.INFO_BORDER),
        "email": (Colors.INFO_BG, Colors.INFO, Colors.INFO_BORDER),
        "whatsapp": (Colors.WHATSAPP_BG, Colors.WHATSAPP, Colors.WHATSAPP_BORDER),
        "warning": (Colors.WARNING_BG, Colors.WARNING, Colors.WARNING_BORDER),
        "paused": (Colors.WARNING_BG, Colors.WARNING, Colors.WARNING_BORDER),
        "pending": (Colors.WARNING_BG, Colors.WARNING, Colors.WARNING_BORDER),
        "scheduled": (Colors.INFO_BG, Colors.INFO, Colors.INFO_BORDER),
        "failed": (Colors.DANGER_BG, Colors.DANGER, Colors.DANGER_BORDER),
        "error": (Colors.DANGER_BG, Colors.DANGER, Colors.DANGER_BORDER),
        "invalid": (Colors.DANGER_BG, Colors.DANGER, Colors.DANGER_BORDER),
        "rejected": (Colors.DANGER_BG, Colors.DANGER, Colors.DANGER_BORDER),
        "suppressed": (Colors.DANGER_BG, Colors.DANGER, Colors.DANGER_BORDER),
        "stopped": (Colors.NEUTRAL_BADGE_BG, Colors.NEUTRAL_BADGE_TEXT, Colors.NEUTRAL_BADGE_BORDER),
        "skipped": (Colors.NEUTRAL_BADGE_BG, Colors.NEUTRAL_BADGE_TEXT, Colors.NEUTRAL_BADGE_BORDER),
        "draft": (Colors.NEUTRAL_BADGE_BG, Colors.NEUTRAL_BADGE_TEXT, Colors.NEUTRAL_BADGE_BORDER),
        "not_applicable": (Colors.NEUTRAL_BADGE_BG, Colors.TEXT_FAINT, Colors.NEUTRAL_BADGE_BORDER),
        "neutral": (Colors.NEUTRAL_BADGE_BG, Colors.NEUTRAL_BADGE_TEXT, Colors.NEUTRAL_BADGE_BORDER),
    }

    def __init__(self, text: str, variant: str = "neutral", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.set_variant(variant, text)

    def set_variant(self, variant: str, text: Optional[str] = None) -> None:
        if text is not None:
            self.setText(text)
        bg, fg, bd = self.STYLES.get(variant.lower(), self.STYLES["neutral"])
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {bd}; "
            f"border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
        )


def make_badge_cell(text: str, variant: str) -> QWidget:
    """Wrap a StatusBadge in a centered QWidget suitable for QTableWidget.setCellWidget."""
    wrap = QWidget()
    lay = QHBoxLayout(wrap)
    lay.setContentsMargins(6, 2, 6, 2)
    lay.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    lay.addWidget(StatusBadge(text, variant))
    return wrap


def make_button(
    text: str,
    *,
    variant: str = "secondary",
    icon_name: str = "",
    icon_color: str = "",
    tooltip: str = "",
    on_click=None,
) -> QPushButton:
    btn = QPushButton(text)
    if variant != "secondary":
        btn.setProperty("variant", variant)
    if icon_name:
        from PySide6.QtCore import QSize
        color = icon_color or (Colors.TEXT_INVERSE if variant in ("primary", "danger", "success") else Colors.TEXT_SECONDARY)
        btn.setIcon(get_icon(icon_name, color=color, size=15))
        btn.setIconSize(QSize(15, 15))
        if text:
            btn.setText(f" {text}")
    if tooltip:
        btn.setToolTip(tooltip)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if on_click is not None:
        btn.clicked.connect(on_click)
    return btn


class SearchInput(QLineEdit):
    def __init__(self, placeholder: str = "Search…", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.addAction(get_icon("search", color=Colors.TEXT_FAINT, size=15), QLineEdit.ActionPosition.LeadingPosition)
        self.setMinimumHeight(34)


class Banner(QFrame):
    """Inline informational / warning / error / success banner."""

    def __init__(self, text: str, variant: str = "info", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        name_map = {
            "info": ("BannerInfo", Colors.INFO, "check-circle"),
            "success": ("BannerSuccess", Colors.SUCCESS, "check-circle"),
            "warning": ("BannerWarning", Colors.WARNING, "alert"),
            "danger": ("BannerDanger", Colors.DANGER, "alert"),
        }
        obj_name, color, icon_name = name_map.get(variant, name_map["info"])
        self.setObjectName(obj_name)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(9)
        self.ic = QLabel()
        self.ic.setPixmap(get_pixmap(icon_name, color=color, size=16))
        self.ic.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.lbl = QLabel(text)
        self.lbl.setWordWrap(True)
        self.lbl.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 500;")
        lay.addWidget(self.ic)
        lay.addWidget(self.lbl, 1)

    def set_content(self, text: str, variant: str = "info") -> None:
        name_map = {
            "info": ("BannerInfo", Colors.INFO, "check-circle"),
            "success": ("BannerSuccess", Colors.SUCCESS, "check-circle"),
            "warning": ("BannerWarning", Colors.WARNING, "alert"),
            "danger": ("BannerDanger", Colors.DANGER, "alert"),
        }
        obj_name, color, icon_name = name_map.get(variant, name_map["info"])
        self.setObjectName(obj_name)
        self.ic.setPixmap(get_pixmap(icon_name, color=color, size=16))
        self.lbl.setText(text)
        self.lbl.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 500;")
        self.style().unpolish(self)
        self.style().polish(self)


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", right_widget: Optional[QWidget] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(2)
        lbl_t = QLabel(title)
        lbl_t.setObjectName("SectionTitle")
        left.addWidget(lbl_t)
        if subtitle:
            lbl_s = QLabel(subtitle)
            lbl_s.setObjectName("SectionSubtitle")
            lbl_s.setWordWrap(True)
            left.addWidget(lbl_s)
        lay.addLayout(left, 1)
        if right_widget:
            lay.addWidget(right_widget)


class EmptyState(QWidget):
    def __init__(
        self,
        icon_name: str,
        title: str,
        description: str,
        action_text: str = "",
        on_action=None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setContentsMargins(32, 42, 32, 42)
        lay.setSpacing(10)

        ic_wrap = QFrame()
        ic_wrap.setFixedSize(48, 48)
        ic_wrap.setStyleSheet(f"background: {Colors.BG_SUBTLE}; border: 1px solid {Colors.BORDER}; border-radius: 10px;")
        ic_lay = QHBoxLayout(ic_wrap)
        ic_lay.setContentsMargins(0, 0, 0, 0)
        ic_lbl = QLabel()
        ic_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic_lbl.setPixmap(get_pixmap(icon_name, color=Colors.TEXT_MUTED, size=22))
        ic_lay.addWidget(ic_lbl)
        lay.addWidget(ic_wrap, alignment=Qt.AlignmentFlag.AlignCenter)

        t = QLabel(title)
        t.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {Colors.TEXT_PRIMARY};")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)

        d = QLabel(description)
        d.setStyleSheet(f"font-size: 12px; color: {Colors.TEXT_MUTED};")
        d.setWordWrap(True)
        d.setMaximumWidth(400)
        d.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(d)

        if action_text and on_action is not None:
            btn = make_button(action_text, variant="primary", icon_name="plus", on_click=on_action)
            lay.addWidget(btn, alignment=Qt.AlignmentFlag.AlignCenter)


class DropZone(QFrame):
    """Drag-and-drop file drop zone."""

    files_dropped = Signal(list)
    clicked = Signal()

    def __init__(self, title: str, subtitle: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(112)

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(6)
        lay.setContentsMargins(20, 18, 20, 18)

        ic = QLabel()
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setPixmap(get_pixmap("upload", color=Colors.PRIMARY, size=22))
        lay.addWidget(ic)

        lbl_t = QLabel(title)
        lbl_t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_t.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {Colors.TEXT_PRIMARY};")
        lay.addWidget(lbl_t)

        lbl_s = QLabel(subtitle)
        lbl_s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_s.setStyleSheet(f"font-size: 12px; color: {Colors.TEXT_MUTED};")
        lay.addWidget(lbl_s)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragging", "true")
            self.style().unpolish(self)
            self.style().polish(self)

    def dragLeaveEvent(self, event) -> None:
        self.setProperty("dragging", "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragging", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


def configure_table(table: QTableWidget, *, stretch_last: bool = True, selectable_rows: bool = True) -> None:
    """Apply consistent enterprise styling & sizing rules to any QTableWidget."""
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(40)
    table.setWordWrap(False)
    table.setSortingEnabled(False)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows if selectable_rows else QTableWidget.SelectionBehavior.SelectItems)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    hdr = table.horizontalHeader()
    hdr.setHighlightSections(False)
    hdr.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    hdr.setStretchLastSection(stretch_last)
    hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)


class BarChartWidget(QWidget):
    """Crisp vector horizontal bar chart rendered via QPainter (zero heavy matplotlib dependency)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._items: List[Tuple[str, int, str]] = []
        self.setMinimumHeight(180)

    def set_data(self, items: List[Tuple[str, int, str]]) -> None:
        """items: list of (label, value, hex_color)."""
        self._items = items
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._items:
            painter.setPen(QColor(Colors.TEXT_MUTED))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No campaign data yet")
            return

        w = self.width()
        h = self.height()
        pad_top = 12
        pad_bottom = 12
        label_w = 104
        val_w = 48
        bar_area_w = max(40, w - label_w - val_w - 20)
        count = len(self._items)
        row_h = max(24, min(38, (h - pad_top - pad_bottom) / max(1, count)))
        max_val = max((v for _, v, _ in self._items), default=1) or 1

        font_lbl = QFont("Segoe UI", 9)
        font_val = QFont("Segoe UI", 9, QFont.Weight.DemiBold)

        for i, (label, val, hex_color) in enumerate(self._items):
            y = pad_top + i * row_h
            # Label
            painter.setFont(font_lbl)
            painter.setPen(QColor(Colors.TEXT_SECONDARY))
            painter.drawText(QRectF(0, y, label_w - 8, row_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)

            # Track
            bar_h = 12
            by = y + (row_h - bar_h) / 2
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(Colors.BG_SUBTLE))
            painter.drawRoundedRect(QRectF(label_w, by, bar_area_w, bar_h), 5, 5)

            # Fill
            fill_w = max(4, (val / max_val) * bar_area_w) if val > 0 else 0
            if fill_w > 0:
                painter.setBrush(QColor(hex_color))
                painter.drawRoundedRect(QRectF(label_w, by, fill_w, bar_h), 5, 5)

            # Value
            painter.setFont(font_val)
            painter.setPen(QColor(Colors.TEXT_PRIMARY))
            painter.drawText(
                QRectF(label_w + bar_area_w + 8, y, val_w, row_h),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{val:,}",
            )


class Toast(QFrame):
    """Non-blocking toast notification anchored bottom-right of parent window."""

    def __init__(self, parent: QWidget, message: str, variant: str = "info") -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        color_map = {
            "success": (Colors.SUCCESS, Colors.SUCCESS_BG, Colors.SUCCESS_BORDER, "check-circle"),
            "warning": (Colors.WARNING, Colors.WARNING_BG, Colors.WARNING_BORDER, "alert"),
            "error": (Colors.DANGER, Colors.DANGER_BG, Colors.DANGER_BORDER, "alert"),
            "info": (Colors.PRIMARY, Colors.INFO_BG, Colors.INFO_BORDER, "check-circle"),
        }
        fg, bg, bd, ic = color_map.get(variant, color_map["info"])
        self.setStyleSheet(
            f"background-color: {bg}; border: 1px solid {bd}; border-radius: 8px;"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(get_pixmap(ic, color=fg, size=16))
        msg_lbl = QLabel(message)
        msg_lbl.setWordWrap(True)
        msg_lbl.setMaximumWidth(360)
        msg_lbl.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; font-size: 12px; font-weight: 500; border: none; background: transparent;")
        lay.addWidget(icon_lbl)
        lay.addWidget(msg_lbl)
        self.adjustSize()

        px = parent.width() - self.width() - 24
        py = parent.height() - self.height() - 24
        self.move(max(16, px), max(16, py))
        self.show()
        self.raise_()
        QTimer.singleShot(3800, self.close)


def show_toast(parent: QWidget, message: str, variant: str = "info") -> None:
    win = parent.window() or parent
    Toast(win, message, variant)


def confirm_action(parent: QWidget, title: str, message: str) -> bool:
    resp = QMessageBox.question(
        parent,
        title,
        message,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return resp == QMessageBox.StandardButton.Yes
