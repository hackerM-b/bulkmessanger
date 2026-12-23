"""Contacts Management — Search, filter, sort, pagination, bulk actions, consent & suppression."""

from __future__ import annotations

import json
from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.database import get_setting, log_activity, session_scope
from counselreach.core.excel_importer import validate_email_address, validate_phone_number
from counselreach.core.models import Contact, ContactList, ImportBatch, SuppressionEntry
from counselreach.core.reporting import export_contacts
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import (
    Card,
    SearchInput,
    configure_table,
    confirm_action,
    make_badge_cell,
    make_button,
    show_toast,
)

PAGE_SIZE = 50


class ContactEditorDialog(QDialog):
    """Create or edit a single contact with independent WhatsApp & Email consent."""

    def __init__(self, parent: Optional[QWidget] = None, contact_id: Optional[int] = None) -> None:
        super().__init__(parent)
        self.contact_id = contact_id
        self.setWindowTitle("Edit Contact" if contact_id else "Add Contact")
        self.resize(520, 520)
        self._build_ui()
        self._load_data()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        self.cmb_list = QComboBox()
        self.txt_name = QLineEdit()
        self.txt_email = QLineEdit()
        self.txt_phone = QLineEdit()
        self.txt_exp = QLineEdit()
        self.txt_city = QLineEdit()
        self.txt_state = QLineEdit()
        self.txt_org = QLineEdit()
        self.txt_notes = QPlainTextEdit()
        self.txt_notes.setMaximumHeight(76)

        form.addRow("Contact List:", self.cmb_list)
        form.addRow("Full Name:", self.txt_name)
        form.addRow("Email:", self.txt_email)
        form.addRow("Phone:", self.txt_phone)
        form.addRow("Experience:", self.txt_exp)
        form.addRow("City:", self.txt_city)
        form.addRow("State:", self.txt_state)
        form.addRow("Organization:", self.txt_org)
        form.addRow("Notes:", self.txt_notes)
        lay.addLayout(form)

        self.chk_email_consent = QCheckBox("Email outreach consent")
        self.chk_email_consent.setChecked(True)
        self.chk_email_optout = QCheckBox("Email opted out (suppressed)")
        self.chk_wa_consent = QCheckBox("WhatsApp outreach consent")
        self.chk_wa_consent.setChecked(True)
        self.chk_wa_optout = QCheckBox("WhatsApp opted out (suppressed)")
        for chk in (self.chk_email_consent, self.chk_email_optout, self.chk_wa_consent, self.chk_wa_optout):
            lay.addWidget(chk)

        self.lbl_custom = QLabel("")
        self.lbl_custom.setWordWrap(True)
        self.lbl_custom.setStyleSheet(f"font-size: 11px; color: {Colors.TEXT_MUTED};")
        lay.addWidget(self.lbl_custom)

        lay.addStretch()
        btns = QHBoxLayout()
        btns.addStretch()
        btns.addWidget(make_button("Cancel", on_click=self.reject))
        btns.addWidget(make_button("Save Contact", variant="primary", on_click=self._save))
        lay.addLayout(btns)

    def _load_data(self) -> None:
        with session_scope() as session:
            lists = session.query(ContactList).order_by(ContactList.name.asc()).all()
            for cl in lists:
                self.cmb_list.addItem(cl.name, cl.id)
            if self.contact_id:
                c = session.get(Contact, self.contact_id)
                if c:
                    idx = self.cmb_list.findData(c.list_id)
                    if idx >= 0:
                        self.cmb_list.setCurrentIndex(idx)
                    self.txt_name.setText(c.name)
                    self.txt_email.setText(c.email)
                    self.txt_phone.setText(c.phone_e164 or c.phone_raw)
                    self.txt_exp.setText(c.experience)
                    self.txt_city.setText(c.city)
                    self.txt_state.setText(c.state)
                    self.txt_org.setText(c.organization)
                    self.txt_notes.setPlainText(c.notes)
                    self.chk_email_consent.setChecked(c.email_consent)
                    self.chk_email_optout.setChecked(c.email_opted_out)
                    self.chk_wa_consent.setChecked(c.whatsapp_consent)
                    self.chk_wa_optout.setChecked(c.whatsapp_opted_out)
                    extra = {k: v for k, v in c.custom_fields.items() if k not in {"Name", "Email", "Phone", "Experience", "City", "State", "Organization"}}
                    if extra:
                        self.lbl_custom.setText("Custom Excel Fields: " + " · ".join(f"{k}={v}" for k, v in extra.items()))

    def _save(self) -> None:
        if not self.cmb_list.currentData():
            QMessageBox.warning(self, "Contact List Required", "Please create or import a contact list first.")
            return
        region = get_setting("default_country_code", "IN") or "IN"
        email_ok, email_norm = validate_email_address(self.txt_email.text())
        phone_ok, phone_norm = validate_phone_number(self.txt_phone.text(), default_region=region)

        with session_scope() as session:
            if self.contact_id:
                c = session.get(Contact, self.contact_id)
                if not c:
                    return
                c.list_id = int(self.cmb_list.currentData())
                c.name = self.txt_name.text().strip()
                c.email = email_norm
                c.email_valid = email_ok
                c.phone_raw = self.txt_phone.text().strip()
                c.phone_e164 = phone_norm if phone_ok else ""
                c.phone_valid = phone_ok
                c.experience = self.txt_exp.text().strip()
                c.city = self.txt_city.text().strip()
                c.state = self.txt_state.text().strip()
                c.organization = self.txt_org.text().strip()
                c.notes = self.txt_notes.toPlainText().strip()
                c.email_consent = self.chk_email_consent.isChecked()
                c.email_opted_out = self.chk_email_optout.isChecked()
                c.whatsapp_consent = self.chk_wa_consent.isChecked()
                c.whatsapp_opted_out = self.chk_wa_optout.isChecked()
            else:
                cf = {
                    "Name": self.txt_name.text().strip(),
                    "Email": email_norm,
                    "Phone": phone_norm if phone_ok else self.txt_phone.text().strip(),
                    "Experience": self.txt_exp.text().strip(),
                    "City": self.txt_city.text().strip(),
                    "State": self.txt_state.text().strip(),
                    "Organization": self.txt_org.text().strip(),
                }
                c = Contact(
                    list_id=int(self.cmb_list.currentData()),
                    name=cf["Name"],
                    email=email_norm,
                    email_valid=email_ok,
                    phone_raw=self.txt_phone.text().strip(),
                    phone_e164=phone_norm if phone_ok else "",
                    phone_valid=phone_ok,
                    experience=cf["Experience"],
                    city=cf["City"],
                    state=cf["State"],
                    organization=cf["Organization"],
                    notes=self.txt_notes.toPlainText().strip(),
                    custom_fields_json=json.dumps(cf, ensure_ascii=False),
                    email_consent=self.chk_email_consent.isChecked(),
                    email_opted_out=self.chk_email_optout.isChecked(),
                    whatsapp_consent=self.chk_wa_consent.isChecked(),
                    whatsapp_opted_out=self.chk_wa_optout.isChecked(),
                )
                session.add(c)
        self.accept()


class SuppressionDialog(QDialog):
    """Manage global opt-out / suppression list."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Suppression & Opt-Out List")
        self.resize(680, 460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        top = QHBoxLayout()
        self.cmb_ch = QComboBox()
        self.cmb_ch.addItems(["email", "whatsapp", "both"])
        self.txt_ident = QLineEdit()
        self.txt_ident.setPlaceholderText("email@example.com or +919876543210")
        self.txt_reason = QLineEdit()
        self.txt_reason.setPlaceholderText("Reason (e.g., Unsubscribed)")
        top.addWidget(self.cmb_ch)
        top.addWidget(self.txt_ident, 2)
        top.addWidget(self.txt_reason, 1)
        top.addWidget(make_button("Add", variant="primary", icon_name="plus", on_click=self._add))
        lay.addLayout(top)

        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["Channel", "Identifier", "Reason", "Action"])
        configure_table(self.tbl, stretch_last=False)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl.setColumnWidth(0, 95)
        self.tbl.setColumnWidth(2, 170)
        self.tbl.setColumnWidth(3, 90)
        lay.addWidget(self.tbl, 1)
        self._refresh()

    def _refresh(self) -> None:
        with session_scope() as session:
            rows = session.query(SuppressionEntry).order_by(SuppressionEntry.created_at.desc()).all()
            self.tbl.setRowCount(len(rows))
            for r, e in enumerate(rows):
                self.tbl.setCellWidget(r, 0, make_badge_cell(e.channel.upper(), "suppressed"))
                self.tbl.setItem(r, 1, QTableWidgetItem(e.identifier))
                self.tbl.setItem(r, 2, QTableWidgetItem(e.reason))
                btn = make_button("Remove", variant="danger-soft", on_click=lambda _=False, eid=e.id: self._remove(eid))
                self.tbl.setCellWidget(r, 3, btn)

    def _add(self) -> None:
        ident = self.txt_ident.text().strip()
        if not ident:
            return
        ch = self.cmb_ch.currentText()
        if ch in ("email", "both") and "@" in ident:
            ident = ident.lower()
        reason = self.txt_reason.text().strip() or "Manual opt-out"
        with session_scope() as session:
            exists = session.query(SuppressionEntry).filter_by(channel=ch, identifier=ident).first()
            if not exists:
                session.add(SuppressionEntry(channel=ch, identifier=ident, reason=reason))
        self.txt_ident.clear()
        self.txt_reason.clear()
        self._refresh()

    def _remove(self, entry_id: int) -> None:
        with session_scope() as session:
            row = session.get(SuppressionEntry, entry_id)
            if row:
                session.delete(row)
        self._refresh()


class ImportHistoryDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Excel Import History")
        self.resize(760, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        tbl = QTableWidget(0, 7)
        tbl.setHorizontalHeaderLabels(["Date", "File", "Sheet", "Total", "Imported", "Duplicates", "Skipped"])
        configure_table(tbl, stretch_last=True)
        with session_scope() as session:
            batches = session.query(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(200).all()
            tbl.setRowCount(len(batches))
            for r, b in enumerate(batches):
                tbl.setItem(r, 0, QTableWidgetItem(b.created_at.strftime("%Y-%m-%d %H:%M")))
                tbl.setItem(r, 1, QTableWidgetItem(b.file_name))
                tbl.setItem(r, 2, QTableWidgetItem(b.sheet_name))
                tbl.setItem(r, 3, QTableWidgetItem(str(b.total_rows)))
                tbl.setItem(r, 4, QTableWidgetItem(str(b.imported_rows)))
                tbl.setItem(r, 5, QTableWidgetItem(str(b.duplicate_rows)))
                tbl.setItem(r, 6, QTableWidgetItem(str(b.skipped_rows)))
        lay.addWidget(tbl)


class ContactsPage(QWidget):
    def __init__(self, *, on_import_excel: Callable[[], None], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._on_import_excel = on_import_excel
        self._page = 0
        self._total = 0
        self._sort_col = "id"
        self._sort_asc = False
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        # Row 1: Section Header + Primary Actions
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        self.lbl_count = QLabel("0 contact(s)")
        self.lbl_count.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 13px; font-weight: 500;")
        hdr.addWidget(self.lbl_count)
        hdr.addStretch()
        hdr.addWidget(make_button("Suppression List", icon_name="ban", on_click=self._open_suppression))
        hdr.addWidget(make_button("Import History", icon_name="logs", on_click=lambda: ImportHistoryDialog(self).exec()))
        hdr.addWidget(make_button("Export", icon_name="download", on_click=self._export))
        hdr.addWidget(make_button("Import Excel", icon_name="upload", on_click=self._on_import_excel))
        hdr.addWidget(make_button("Add Contact", variant="primary", icon_name="plus", on_click=self._add_contact))
        lay.addLayout(hdr)

        # Row 2: Search, Filters & Bulk Actions
        top = QHBoxLayout()
        top.setSpacing(8)
        self.txt_search = SearchInput("Search name, email, phone, city…")
        self.txt_search.setMinimumWidth(240)
        self.txt_search.textChanged.connect(self._reset_and_refresh)
        top.addWidget(self.txt_search, 2)

        self.cmb_list = QComboBox()
        self.cmb_list.setMinimumHeight(34)
        self.cmb_list.setMinimumWidth(165)
        self.cmb_list.currentIndexChanged.connect(self._reset_and_refresh)
        top.addWidget(self.cmb_list)

        self.cmb_filter = QComboBox()
        self.cmb_filter.setMinimumHeight(34)
        self.cmb_filter.setMinimumWidth(155)
        self.cmb_filter.addItem("All Contacts", "all")
        self.cmb_filter.addItem("Email Eligible", "email_ok")
        self.cmb_filter.addItem("WhatsApp Eligible", "wa_ok")
        self.cmb_filter.addItem("Opted Out / Suppressed", "opted_out")
        self.cmb_filter.addItem("Invalid Email / Phone", "invalid")
        self.cmb_filter.currentIndexChanged.connect(self._reset_and_refresh)
        top.addWidget(self.cmb_filter)

        top.addStretch()
        self.btn_edit = make_button("Edit", icon_name="edit", on_click=self._edit_selected)
        self.btn_suppress = make_button("Opt-Out", icon_name="ban", on_click=self._suppress_selected)
        self.btn_delete = make_button("Delete", variant="danger-soft", icon_name="trash", on_click=self._delete_selected)
        self.btn_delete_all = make_button("Delete All", variant="danger", icon_name="trash", tooltip="Delete all contacts in the current list (or all lists)", on_click=self._delete_all)
        top.addWidget(self.btn_edit)
        top.addWidget(self.btn_suppress)
        top.addWidget(self.btn_delete)
        top.addWidget(self.btn_delete_all)
        lay.addLayout(top)

        # Table
        self.tbl = QTableWidget(0, 8)
        self.tbl.setHorizontalHeaderLabels(
            ["Name", "Email", "Phone", "Experience", "City", "Email Consent", "WA Consent", "List"]
        )
        configure_table(self.tbl, stretch_last=True)
        self.tbl.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.tbl.setColumnWidth(0, 175)
        self.tbl.setColumnWidth(1, 200)
        self.tbl.setColumnWidth(2, 135)
        self.tbl.setColumnWidth(3, 100)
        self.tbl.setColumnWidth(4, 110)
        self.tbl.setColumnWidth(5, 115)
        self.tbl.setColumnWidth(6, 115)
        self.tbl.doubleClicked.connect(self._edit_selected)
        self.tbl.horizontalHeader().sectionClicked.connect(self._on_sort_clicked)
        lay.addWidget(self.tbl, 1)

        # Pagination
        pager = QHBoxLayout()
        self.lbl_page = QLabel("Page 1 of 1")
        self.lbl_page.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 12px;")
        pager.addWidget(self.lbl_page)
        pager.addStretch()
        self.btn_prev = make_button("Previous", icon_name="chevron-left", on_click=self._prev_page)
        self.btn_next = make_button("Next", icon_name="chevron-right", on_click=self._next_page)
        pager.addWidget(self.btn_prev)
        pager.addWidget(self.btn_next)
        lay.addLayout(pager)

    def _reload_list_combo(self) -> None:
        cur = self.cmb_list.currentData()
        self.cmb_list.blockSignals(True)
        self.cmb_list.clear()
        self.cmb_list.addItem("All Contact Lists", None)
        with session_scope() as session:
            for cl in session.query(ContactList).order_by(ContactList.name.asc()).all():
                self.cmb_list.addItem(cl.name, cl.id)
        if cur is not None:
            idx = self.cmb_list.findData(cur)
            if idx >= 0:
                self.cmb_list.setCurrentIndex(idx)
        self.cmb_list.blockSignals(False)

    def _reset_and_refresh(self) -> None:
        self._page = 0
        self.refresh(reload_lists=False)

    def _on_sort_clicked(self, col_idx: int) -> None:
        col_map = {0: "name", 1: "email", 2: "phone_e164", 3: "experience", 4: "city"}
        col = col_map.get(col_idx)
        if not col:
            return
        if self._sort_col == col:
            self._sort_asc = not self._sort_asc
        else:
            self._sort_col = col
            self._sort_asc = True
        self.refresh(reload_lists=False)

    def refresh(self, reload_lists: bool = True) -> None:
        if reload_lists:
            self._reload_list_combo()
        search = self.txt_search.text().strip().lower()
        list_id = self.cmb_list.currentData()
        flt = self.cmb_filter.currentData()

        with session_scope() as session:
            q = session.query(Contact, ContactList.name).join(ContactList, Contact.list_id == ContactList.id)
            if list_id is not None:
                q = q.filter(Contact.list_id == int(list_id))
            if search:
                pat = f"%{search}%"
                q = q.filter(
                    Contact.name.ilike(pat)
                    | Contact.email.ilike(pat)
                    | Contact.phone_raw.ilike(pat)
                    | Contact.phone_e164.ilike(pat)
                    | Contact.city.ilike(pat)
                )
            if flt == "email_ok":
                q = q.filter(Contact.email_valid == True, Contact.email_consent == True, Contact.email_opted_out == False)  # noqa: E712
            elif flt == "wa_ok":
                q = q.filter(Contact.phone_valid == True, Contact.whatsapp_consent == True, Contact.whatsapp_opted_out == False)  # noqa: E712
            elif flt == "opted_out":
                q = q.filter((Contact.email_opted_out == True) | (Contact.whatsapp_opted_out == True))  # noqa: E712
            elif flt == "invalid":
                q = q.filter((Contact.email_valid == False) & (Contact.phone_valid == False))  # noqa: E712

            self._total = q.count()
            sort_attr = getattr(Contact, self._sort_col, Contact.id)
            q = q.order_by(sort_attr.asc() if self._sort_asc else sort_attr.desc())
            rows = q.offset(self._page * PAGE_SIZE).limit(PAGE_SIZE).all()

        self.tbl.setRowCount(len(rows))
        for r, (c, list_name) in enumerate(rows):
            n_item = QTableWidgetItem(c.name or "—")
            n_item.setData(Qt.ItemDataRole.UserRole, c.id)
            self.tbl.setItem(r, 0, n_item)
            self.tbl.setItem(r, 1, QTableWidgetItem(c.email or "—"))
            self.tbl.setItem(r, 2, QTableWidgetItem(c.phone_e164 or c.phone_raw or "—"))
            self.tbl.setItem(r, 3, QTableWidgetItem(c.experience or "—"))
            self.tbl.setItem(r, 4, QTableWidgetItem(c.city or "—"))

            e_lbl, e_var = (
                ("Opted Out", "suppressed") if c.email_opted_out
                else ("Consented", "success") if (c.email_consent and c.email_valid)
                else ("Invalid", "invalid") if not c.email_valid
                else ("No Consent", "warning")
            )
            w_lbl, w_var = (
                ("Opted Out", "suppressed") if c.whatsapp_opted_out
                else ("Consented", "whatsapp") if (c.whatsapp_consent and c.phone_valid)
                else ("Invalid", "invalid") if not c.phone_valid
                else ("No Consent", "warning")
            )
            self.tbl.setCellWidget(r, 5, make_badge_cell(e_lbl, e_var))
            self.tbl.setCellWidget(r, 6, make_badge_cell(w_lbl, w_var))
            self.tbl.setItem(r, 7, QTableWidgetItem(list_name))

        pages = max(1, (self._total + PAGE_SIZE - 1) // PAGE_SIZE)
        self.lbl_count.setText(f"{self._total:,} contact(s) matching filter")
        self.lbl_page.setText(f"Page {self._page + 1} of {pages}")
        self.btn_prev.setEnabled(self._page > 0)
        self.btn_next.setEnabled(self._page + 1 < pages)
        self.btn_delete_all.setEnabled(self._total > 0)

    def _selected_ids(self) -> list[int]:
        ids = []
        seen = set()
        for idx in self.tbl.selectedIndexes():
            row = idx.row()
            if row not in seen:
                seen.add(row)
                item = self.tbl.item(row, 0)
                if item:
                    cid = item.data(Qt.ItemDataRole.UserRole)
                    if cid is not None:
                        ids.append(int(cid))
        return ids

    def _add_contact(self) -> None:
        if ContactEditorDialog(self).exec():
            show_toast(self, "Contact saved.", "success")
            self.refresh(reload_lists=False)

    def _edit_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            show_toast(self, "Select a contact to edit.", "info")
            return
        if ContactEditorDialog(self, ids[0]).exec():
            show_toast(self, "Contact updated.", "success")
            self.refresh(reload_lists=False)

    def _suppress_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            return
        if not confirm_action(self, "Opt-Out Selected Contacts", f"Mark {len(ids)} contact(s) as opted out of both Email and WhatsApp?"):
            return
        with session_scope() as session:
            for cid in ids:
                c = session.get(Contact, cid)
                if c:
                    c.email_opted_out = True
                    c.whatsapp_opted_out = True
        log_activity(f"Marked {len(ids)} contact(s) as opted out.", level="warning", category="compliance")
        show_toast(self, f"{len(ids)} contact(s) suppressed.", "warning")
        self.refresh(reload_lists=False)

    def _delete_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            return
        if not confirm_action(self, "Delete Contacts", f"Permanently delete {len(ids)} selected contact(s)?"):
            return
        with session_scope() as session:
            session.query(Contact).filter(Contact.id.in_(ids)).delete(synchronize_session=False)
        show_toast(self, f"Deleted {len(ids)} contact(s).", "info")
        self.refresh(reload_lists=False)

    def _delete_all(self) -> None:
        list_id = self.cmb_list.currentData()
        list_name = self.cmb_list.currentText()
        with session_scope() as session:
            if list_id is not None:
                count = session.query(Contact).filter(Contact.list_id == int(list_id)).count()
                target_label = f"list '{list_name}'"
            else:
                count = session.query(Contact).count()
                target_label = "ALL contact lists"
        if count == 0:
            show_toast(self, "No contacts to delete.", "info")
            return
        if not confirm_action(
            self,
            "Delete All Contacts",
            f"Permanently delete ALL {count:,} contact(s) from {target_label}?\n\nThis cannot be undone.",
        ):
            return
        with session_scope() as session:
            if list_id is not None:
                session.query(Contact).filter(Contact.list_id == int(list_id)).delete(synchronize_session=False)
                # Remove the emptied list so dropdowns stay clean
                cl = session.get(ContactList, int(list_id))
                if cl and session.query(Contact).filter(Contact.list_id == cl.id).count() == 0:
                    session.delete(cl)
            else:
                session.query(Contact).delete(synchronize_session=False)
                session.query(ContactList).delete(synchronize_session=False)
        log_activity(f"Deleted all {count:,} contact(s) from {target_label}.", level="warning", category="contacts")
        show_toast(self, f"Deleted all {count:,} contact(s).", "warning")
        self._page = 0
        self.refresh(reload_lists=True)

    def _open_suppression(self) -> None:
        SuppressionDialog(self).exec()

    def _export(self) -> None:
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Export Contacts",
            "apaka_legal_contacts.xlsx",
            "Excel Workbook (*.xlsx);;CSV File (*.csv)",
        )
        if not path_str:
            return
        try:
            lid = self.cmb_list.currentData()
            out = export_contacts(path_str, list_id=int(lid) if lid else None)
            show_toast(self, f"Exported contacts to {out.name}", "success")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _prev_page(self) -> None:
        if self._page > 0:
            self._page -= 1
            self.refresh(reload_lists=False)

    def _next_page(self) -> None:
        if (self._page + 1) * PAGE_SIZE < self._total:
            self._page += 1
            self.refresh(reload_lists=False)
