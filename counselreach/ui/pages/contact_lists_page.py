"""Contact Lists Page — Manage imported Excel/CSV lists and launch wizards."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.database import log_activity, session_scope
from counselreach.core.models import Contact, ContactList
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import (
    Banner,
    EmptyState,
    SectionHeader,
    configure_table,
    confirm_action,
    make_button,
    show_toast,
)


class ContactListsPage(QWidget):
    def __init__(
        self,
        *,
        on_import_excel: Callable[[Optional[int]], None],
        on_launch_campaign_for_list: Callable[[int], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._on_import_excel = on_import_excel
        self._on_launch_campaign_for_list = on_launch_campaign_for_list
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)

        top = QHBoxLayout()
        top.addWidget(
            SectionHeader(
                "Contact Lists",
                "Each imported Excel/CSV sheet keeps all custom columns for dynamic personalization.",
            ),
            1,
        )
        top.addWidget(make_button("Import Excel / CSV", variant="primary", icon_name="upload", on_click=lambda: self._on_import_excel(None)))
        lay.addLayout(top)

        self.tbl = QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(
            ["List Name", "Source File", "Total", "Email OK", "WA OK", "Detected Columns", "Actions"]
        )
        configure_table(self.tbl, stretch_last=False)
        hdr = self.tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.tbl.setColumnWidth(0, 195)
        self.tbl.setColumnWidth(1, 160)
        self.tbl.setColumnWidth(2, 65)
        self.tbl.setColumnWidth(3, 80)
        self.tbl.setColumnWidth(4, 72)
        self.tbl.setColumnWidth(6, 285)
        self.tbl.verticalHeader().setDefaultSectionSize(52)
        lay.addWidget(self.tbl, 1)

        self.empty = EmptyState(
            "lists",
            "No Contact Lists Yet",
            "Import an Excel (.xlsx, .xls) or CSV file with automatic header recognition, duplicate checks, and custom personalization columns.",
            action_text="Import Excel / CSV",
            on_action=lambda: self._on_import_excel(None),
        )
        lay.addWidget(self.empty, 1)

        self.banner_tip = Banner(
            "Tip: You can include any custom columns such as Registration Number, College, or Specialization — they appear automatically as clickable [Field] tags inside Message Studio.",
            variant="info",
        )
        lay.addWidget(self.banner_tip)

    def refresh(self) -> None:
        with session_scope() as session:
            lists = session.query(ContactList).order_by(ContactList.created_at.desc()).all()
            rows_data = []
            for cl in lists:
                contacts = session.query(Contact).filter(Contact.list_id == cl.id).all()
                total = len(contacts)
                em_ok = sum(1 for c in contacts if c.email_valid and c.email_consent and not c.email_opted_out)
                wa_ok = sum(1 for c in contacts if c.phone_valid and c.whatsapp_consent and not c.whatsapp_opted_out)
                rows_data.append((cl.id, cl.name, cl.source_file, cl.source_sheet, total, em_ok, wa_ok, cl.detected_columns))

        has_rows = len(rows_data) > 0
        self.tbl.setVisible(has_rows)
        self.empty.setVisible(not has_rows)

        self.tbl.setRowCount(len(rows_data))
        for r, (lid, name, src_file, src_sheet, total, em_ok, wa_ok, cols) in enumerate(rows_data):
            self.tbl.setItem(r, 0, QTableWidgetItem(name))
            src_lbl = f"{src_file} ({src_sheet})" if src_sheet else src_file
            src_item = QTableWidgetItem(src_lbl or "Manual")
            src_item.setToolTip(src_lbl)
            self.tbl.setItem(r, 1, src_item)
            self.tbl.setItem(r, 2, QTableWidgetItem(str(total)))
            self.tbl.setItem(r, 3, QTableWidgetItem(str(em_ok)))
            self.tbl.setItem(r, 4, QTableWidgetItem(str(wa_ok)))
            cols_str = ", ".join(cols) if cols else "Standard"
            col_item = QTableWidgetItem(cols_str)
            col_item.setToolTip(cols_str)
            self.tbl.setItem(r, 5, col_item)

            wrap = QWidget()
            wl = QHBoxLayout(wrap)
            wl.setContentsMargins(6, 6, 6, 6)
            wl.setSpacing(6)
            btn_app = make_button("Append", on_click=lambda _=False, x=lid: self._on_import_excel(x))
            btn_cmp = make_button("Campaign", variant="primary", on_click=lambda _=False, x=lid: self._on_launch_campaign_for_list(x))
            btn_del = make_button("", variant="danger-soft", icon_name="trash", tooltip="Delete list", on_click=lambda _=False, x=lid, n=name: self._delete(x, n))
            for b in (btn_app, btn_cmp, btn_del):
                b.setStyleSheet("padding: 4px 10px; font-size: 12px;")
            wl.addWidget(btn_app)
            wl.addWidget(btn_cmp)
            wl.addWidget(btn_del)
            wl.addStretch()
            self.tbl.setCellWidget(r, 6, wrap)

    def _delete(self, list_id: int, list_name: str) -> None:
        if not confirm_action(self, "Delete Contact List", f"Delete '{list_name}' and all contacts inside it?"):
            return
        with session_scope() as session:
            cl = session.get(ContactList, list_id)
            if cl:
                session.delete(cl)
        log_activity(f"Deleted contact list '{list_name}'.", level="warning", category="contacts")
        show_toast(self, f"Deleted list '{list_name}'.", "info")
        self.refresh()
