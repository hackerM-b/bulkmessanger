"""Activity Logs Page — Searchable audit trail with details inspector & export."""

from __future__ import annotations

import json
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.database import session_scope
from counselreach.core.models import ActivityLog
from counselreach.core.reporting import export_activity_logs
from counselreach.ui.widgets import (
    SearchInput,
    SectionHeader,
    configure_table,
    make_badge_cell,
    make_button,
    show_toast,
)


class ActivityLogsPage(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.addWidget(SectionHeader("Activity Logs", "Complete audit history of imports, deliveries, errors, and compliance actions."), 1)
        top.addWidget(make_button("Refresh", icon_name="refresh", on_click=self.refresh))
        top.addWidget(make_button("Export Logs", icon_name="download", on_click=self._export))
        lay.addLayout(top)

        flt = QHBoxLayout()
        self.txt_search = SearchInput("Search recipient, event message, target…")
        self.txt_search.textChanged.connect(self.refresh)
        self.cmb_level = QComboBox()
        self.cmb_level.setMinimumHeight(34)
        for lbl, val in [("All Levels", ""), ("Info", "info"), ("Success", "success"), ("Warning", "warning"), ("Error", "error")]:
            self.cmb_level.addItem(lbl, val)
        self.cmb_level.currentIndexChanged.connect(self.refresh)

        self.cmb_channel = QComboBox()
        self.cmb_channel.setMinimumHeight(34)
        for lbl, val in [("All Channels", ""), ("Email", "email"), ("WhatsApp", "whatsapp")]:
            self.cmb_channel.addItem(lbl, val)
        self.cmb_channel.currentIndexChanged.connect(self.refresh)

        flt.addWidget(self.txt_search, 2)
        flt.addWidget(self.cmb_level)
        flt.addWidget(self.cmb_channel)
        flt.addStretch()
        lay.addLayout(flt)

        self.tbl = QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(["Timestamp", "Level", "Channel", "Category", "Recipient", "Message"])
        configure_table(self.tbl, stretch_last=True)
        self.tbl.setColumnWidth(0, 145)
        self.tbl.setColumnWidth(1, 90)
        self.tbl.setColumnWidth(2, 95)
        self.tbl.setColumnWidth(3, 100)
        self.tbl.setColumnWidth(4, 165)
        self.tbl.doubleClicked.connect(self._inspect_selected)
        lay.addWidget(self.tbl, 1)

    def refresh(self) -> None:
        search = self.txt_search.text().strip()
        level = self.cmb_level.currentData()
        channel = self.cmb_channel.currentData()
        with session_scope() as session:
            q = session.query(ActivityLog)
            if level:
                q = q.filter(ActivityLog.level == level)
            if channel:
                q = q.filter(ActivityLog.channel == channel)
            if search:
                pat = f"%{search}%"
                q = q.filter(
                    ActivityLog.message.ilike(pat)
                    | ActivityLog.recipient_name.ilike(pat)
                    | ActivityLog.recipient_target.ilike(pat)
                )
            logs = q.order_by(ActivityLog.created_at.desc()).limit(500).all()
            data = [
                (
                    l.created_at.strftime("%Y-%m-%d %H:%M:%S") if l.created_at else "",
                    l.level,
                    l.channel,
                    l.category,
                    l.recipient_name or l.recipient_target,
                    l.message,
                    l.details_json,
                )
                for l in logs
            ]

        self.tbl.setRowCount(len(data))
        for r, (ts, lvl, ch, cat, rec, msg, details_json) in enumerate(data):
            it0 = QTableWidgetItem(ts)
            it0.setData(Qt.ItemDataRole.UserRole, (ts, lvl, ch, cat, rec, msg, details_json))
            self.tbl.setItem(r, 0, it0)
            lvl_var = "success" if lvl == "success" else "warning" if lvl == "warning" else "error" if lvl == "error" else "neutral"
            self.tbl.setCellWidget(r, 1, make_badge_cell(lvl.upper(), lvl_var))
            if ch:
                self.tbl.setCellWidget(r, 2, make_badge_cell(ch.title(), ch))
            else:
                self.tbl.setItem(r, 2, QTableWidgetItem("System"))
            self.tbl.setItem(r, 3, QTableWidgetItem(cat.title()))
            self.tbl.setItem(r, 4, QTableWidgetItem(rec or "—"))
            msg_it = QTableWidgetItem(msg)
            msg_it.setToolTip(msg)
            self.tbl.setItem(r, 5, msg_it)

    def _inspect_selected(self) -> None:
        sel = self.tbl.selectedItems()
        if not sel:
            return
        it0 = self.tbl.item(sel[0].row(), 0)
        if not it0:
            return
        ts, lvl, ch, cat, rec, msg, details_json = it0.data(Qt.ItemDataRole.UserRole)
        try:
            pretty = json.dumps(json.loads(details_json or "{}"), indent=2, ensure_ascii=False)
        except Exception:
            pretty = details_json or "{}"
        dlg = QDialog(self)
        dlg.setWindowTitle("Log Entry Details")
        dlg.resize(520, 360)
        lay = QVBoxLayout(dlg)
        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(
            f"Timestamp: {ts}\nLevel: {lvl}\nChannel: {ch or 'system'}\nCategory: {cat}\n"
            f"Recipient: {rec or '—'}\n\nMessage:\n{msg}\n\nDetails JSON:\n{pretty}"
        )
        lay.addWidget(txt)
        lay.addWidget(make_button("Close", variant="primary", on_click=dlg.accept))
        dlg.exec()

    def _export(self) -> None:
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Export Activity Logs",
            "counselreach_logs.xlsx",
            "Excel Workbook (*.xlsx);;CSV File (*.csv)",
        )
        if not path_str:
            return
        try:
            out = export_activity_logs(
                path_str,
                level=str(self.cmb_level.currentData() or ""),
                channel=str(self.cmb_channel.currentData() or ""),
            )
            show_toast(self, f"Exported logs to {out.name}", "success")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
