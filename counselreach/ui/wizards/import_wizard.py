"""Multi-step Excel / CSV Import & Intelligent Column Mapping Wizard."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.database import get_setting, log_activity, session_scope
from counselreach.core.excel_importer import (
    STANDARD_TARGET_FIELDS,
    ImportPreview,
    SheetData,
    analyze_sheet,
    build_import_preview,
    commit_import,
    list_sheets,
    read_sheet,
)
from counselreach.core.models import Contact, ContactList
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import (
    Banner,
    Card,
    DropZone,
    StatCard,
    configure_table,
    make_badge_cell,
    make_button,
    show_toast,
)


class ImportExcelWizard(QDialog):
    """Guided 3-step Excel/CSV import wizard with intelligent column mapping & preview."""

    def __init__(self, parent: Optional[QWidget] = None, preselected_list_id: Optional[int] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Import Contacts from Excel / CSV")
        self.resize(980, 680)
        self.setMinimumSize(820, 560)
        self.setModal(True)

        self.preselected_list_id = preselected_list_id
        self.file_path: Optional[Path] = None
        self.sheet_data: Optional[SheetData] = None
        self.mapping_combos: Dict[str, QComboBox] = {}
        self.preview: Optional[ImportPreview] = None
        self.created_list_id: Optional[int] = None

        self._build_ui()
        self._load_existing_lists()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(14)

        # Header + step indicator
        hdr = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        lbl_t = QLabel("Import Excel / CSV Contacts")
        lbl_t.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.lbl_step_desc = QLabel("Step 1 of 3 — Select spreadsheet file, worksheet, and destination list")
        self.lbl_step_desc.setStyleSheet(f"font-size: 12px; color: {Colors.TEXT_MUTED};")
        title_box.addWidget(lbl_t)
        title_box.addWidget(self.lbl_step_desc)
        hdr.addLayout(title_box, 1)

        self.step_pills = []
        for i, label in enumerate(["1. Upload", "2. Map Columns", "3. Validate & Import"]):
            pill = QLabel(label)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pill.setStyleSheet(self._pill_style(i == 0))
            self.step_pills.append(pill)
            hdr.addWidget(pill)
        root.addLayout(hdr)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {Colors.BORDER};")
        root.addWidget(sep)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_step1())
        self.stack.addWidget(self._build_step2())
        self.stack.addWidget(self._build_step3())
        root.addWidget(self.stack, 1)

        # Footer navigation
        footer = QHBoxLayout()
        self.btn_cancel = make_button("Cancel", on_click=self.reject)
        footer.addWidget(self.btn_cancel)
        footer.addStretch()
        self.btn_back = make_button("Back", icon_name="chevron-left", on_click=self._go_back)
        self.btn_back.setVisible(False)
        self.btn_next = make_button("Continue", variant="primary", icon_name="chevron-right", on_click=self._go_next)
        self.btn_next.setEnabled(False)
        footer.addWidget(self.btn_back)
        footer.addWidget(self.btn_next)
        root.addLayout(footer)

    def _pill_style(self, active: bool) -> str:
        if active:
            return (
                f"background-color: {Colors.PRIMARY_SOFT}; color: {Colors.PRIMARY}; "
                f"border: 1px solid {Colors.PRIMARY_BORDER}; border-radius: 12px; "
                f"padding: 4px 12px; font-size: 11px; font-weight: 600;"
            )
        return (
            f"background-color: {Colors.BG_SUBTLE}; color: {Colors.TEXT_MUTED}; "
            f"border: 1px solid {Colors.BORDER}; border-radius: 12px; "
            f"padding: 4px 12px; font-size: 11px; font-weight: 500;"
        )

    def _build_step1(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(14)

        self.dropzone = DropZone(
            "Drop your Excel or CSV file here, or click to browse",
            "Supports .XLSX, .XLS, and .CSV files with flexible column headers and multiple sheets",
        )
        self.dropzone.clicked.connect(self._browse_file)
        self.dropzone.files_dropped.connect(self._on_files_dropped)
        lay.addWidget(self.dropzone)

        self.banner_file = Banner("No file selected yet.", variant="info")
        lay.addWidget(self.banner_file)

        card = Card(padding=16, spacing=12)
        self.step1_form = QFormLayout()
        form = self.step1_form
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.cmb_sheet = QComboBox()
        self.cmb_sheet.setMinimumHeight(34)
        self.cmb_sheet.setEnabled(False)
        self.cmb_sheet.currentTextChanged.connect(self._on_sheet_changed)
        form.addRow("Worksheet:", self.cmb_sheet)

        self.cmb_dest_mode = QComboBox()
        self.cmb_dest_mode.setMinimumHeight(34)
        self.cmb_dest_mode.addItems(["Create a new Contact List", "Append to an existing Contact List"])
        self.cmb_dest_mode.currentIndexChanged.connect(self._on_dest_mode_changed)
        form.addRow("Destination:", self.cmb_dest_mode)

        self.txt_list_name = QLineEdit()
        self.txt_list_name.setMinimumHeight(34)
        self.txt_list_name.setPlaceholderText("e.g., Client Contacts 2026")
        form.addRow("New List Name:", self.txt_list_name)

        self.cmb_existing_list = QComboBox()
        self.cmb_existing_list.setMinimumHeight(34)
        form.addRow("Existing List:", self.cmb_existing_list)
        form.setRowVisible(self.cmb_existing_list, False)

        self.txt_list_desc = QLineEdit()
        self.txt_list_desc.setMinimumHeight(34)
        self.txt_list_desc.setPlaceholderText("Optional description or campaign context")
        form.addRow("Description:", self.txt_list_desc)

        card.body_layout.addLayout(form)
        lay.addWidget(card)
        lay.addStretch()
        return page

    def _build_step2(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        self.lbl_map_info = QLabel("Review automatically detected column mappings. Every non-ignored column stays available for dynamic personalization.")
        self.lbl_map_info.setWordWrap(True)
        self.lbl_map_info.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-size: 12px;")
        lay.addWidget(self.lbl_map_info)

        self.tbl_mapping = QTableWidget(0, 5)
        self.tbl_mapping.setHorizontalHeaderLabels(
            ["Excel Column Header", "Detected Type", "Non-Empty", "Sample Values", "Map To Field"]
        )
        configure_table(self.tbl_mapping, stretch_last=False)
        self.tbl_mapping.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_mapping.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_mapping.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_mapping.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tbl_mapping.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.tbl_mapping.setColumnWidth(4, 195)
        self.tbl_mapping.verticalHeader().setDefaultSectionSize(56)
        lay.addWidget(self.tbl_mapping, 1)

        return page

    def _build_step3(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(10)
        self.stat_total = StatCard("Total Rows", "0")
        self.stat_valid_email = StatCard("Valid Emails", "0")
        self.stat_valid_phone = StatCard("Valid Phones", "0")
        self.stat_dups = StatCard("Duplicates", "0")
        self.stat_invalid = StatCard("Warnings / Invalid", "0")
        for s in (self.stat_total, self.stat_valid_email, self.stat_valid_phone, self.stat_dups, self.stat_invalid):
            stats_row.addWidget(s)
        lay.addLayout(stats_row)

        self.banner_validation = Banner("", variant="success")
        lay.addWidget(self.banner_validation)

        self.tbl_preview = QTableWidget(0, 7)
        self.tbl_preview.setHorizontalHeaderLabels(
            ["Row", "Name", "Email", "Phone", "Experience", "City", "Status / Notes"]
        )
        configure_table(self.tbl_preview, stretch_last=True)
        self.tbl_preview.setColumnWidth(0, 56)
        self.tbl_preview.setColumnWidth(1, 150)
        self.tbl_preview.setColumnWidth(2, 180)
        self.tbl_preview.setColumnWidth(3, 130)
        self.tbl_preview.setColumnWidth(4, 100)
        self.tbl_preview.setColumnWidth(5, 100)
        lay.addWidget(self.tbl_preview, 1)

        opts = Card(padding=12, spacing=8)
        opt_row1 = QHBoxLayout()
        self.chk_skip_dups = QCheckBox("Skip duplicate rows (matching email or phone)")
        self.chk_skip_dups.setChecked(True)
        self.chk_skip_invalid = QCheckBox("Skip rows with neither valid email nor phone")
        opt_row1.addWidget(self.chk_skip_dups)
        opt_row1.addSpacing(20)
        opt_row1.addWidget(self.chk_skip_invalid)
        opt_row1.addStretch()
        opts.body_layout.addLayout(opt_row1)

        opt_row2 = QHBoxLayout()
        self.chk_email_consent = QCheckBox("Authorized Email outreach consent confirmed")
        self.chk_email_consent.setChecked(True)
        self.chk_wa_consent = QCheckBox("Authorized WhatsApp outreach consent confirmed")
        self.chk_wa_consent.setChecked(True)
        opt_row2.addWidget(self.chk_email_consent)
        opt_row2.addSpacing(20)
        opt_row2.addWidget(self.chk_wa_consent)
        opt_row2.addStretch()
        opts.body_layout.addLayout(opt_row2)

        lay.addWidget(opts)
        return page

    def _load_existing_lists(self) -> None:
        self.cmb_existing_list.clear()
        with session_scope() as session:
            lists = session.query(ContactList).order_by(ContactList.name.asc()).all()
            for cl in lists:
                self.cmb_existing_list.addItem(cl.name, cl.id)
        if self.preselected_list_id is not None:
            idx = self.cmb_existing_list.findData(self.preselected_list_id)
            if idx >= 0:
                self.cmb_dest_mode.setCurrentIndex(1)
                self.cmb_existing_list.setCurrentIndex(idx)

    def _on_dest_mode_changed(self, idx: int) -> None:
        is_existing = idx == 1
        self.step1_form.setRowVisible(self.txt_list_name, not is_existing)
        self.step1_form.setRowVisible(self.cmb_existing_list, is_existing)

    def _browse_file(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(
            self,
            "Select Excel or CSV File",
            "",
            "Spreadsheets (*.xlsx *.xls *.csv);;Excel Workbook (*.xlsx);;Legacy Excel (*.xls);;CSV File (*.csv)",
        )
        if file_str:
            self._load_file(Path(file_str))

    def _on_files_dropped(self, paths: list) -> None:
        if paths:
            self._load_file(Path(paths[0]))

    def _load_file(self, path: Path) -> None:
        try:
            sheets = list_sheets(path)
        except Exception as exc:
            QMessageBox.critical(self, "Unable to Open File", str(exc))
            return

        self.file_path = path
        self.cmb_sheet.blockSignals(True)
        self.cmb_sheet.clear()
        self.cmb_sheet.addItems(sheets)
        self.cmb_sheet.setEnabled(len(sheets) > 1)
        self.cmb_sheet.blockSignals(False)

        if not self.txt_list_name.text().strip():
            self.txt_list_name.setText(path.stem.replace("_", " ").replace("-", " ").title())

        self._read_selected_sheet(sheets[0])

    def _on_sheet_changed(self, sheet_name: str) -> None:
        if self.file_path and sheet_name:
            self._read_selected_sheet(sheet_name)

    def _read_selected_sheet(self, sheet_name: str) -> None:
        assert self.file_path is not None
        try:
            sd = read_sheet(self.file_path, sheet_name)
        except Exception as exc:
            QMessageBox.critical(self, "Error Reading Worksheet", str(exc))
            return

        if not sd.headers:
            self.banner_file.set_content("The selected worksheet appears to be empty.", variant="warning")
            self.btn_next.setEnabled(False)
            return

        self.sheet_data = sd
        self.banner_file.set_content(
            f"Loaded '{sd.file_name}'  ·  Sheet: '{sd.sheet_name}'  ·  {len(sd.rows):,} data rows  ·  {len(sd.headers)} columns detected",
            variant="success",
        )
        self.btn_next.setEnabled(True)

    def _populate_mapping_table(self) -> None:
        assert self.sheet_data is not None
        cols, suggested_map = analyze_sheet(self.sheet_data)
        self.mapping_combos.clear()
        self.tbl_mapping.setRowCount(len(cols))

        for row_idx, col in enumerate(cols):
            h_item = QTableWidgetItem(col.header)
            h_item.setToolTip(col.header)
            self.tbl_mapping.setItem(row_idx, 0, h_item)

            variant = "email" if col.detected_type == "email" else "whatsapp" if col.detected_type == "phone" else "neutral"
            self.tbl_mapping.setCellWidget(row_idx, 1, make_badge_cell(col.detected_type.upper(), variant))

            cnt_item = QTableWidgetItem(f"{col.non_empty_count} / {len(self.sheet_data.rows)}")
            self.tbl_mapping.setItem(row_idx, 2, cnt_item)

            sample_str = "  ·  ".join(col.sample_values[:3])
            s_item = QTableWidgetItem(sample_str)
            s_item.setToolTip("\n".join(col.sample_values))
            self.tbl_mapping.setItem(row_idx, 3, s_item)

            cmb = QComboBox()
            cmb.addItems(STANDARD_TARGET_FIELDS)
            cmb.setMinimumHeight(34)
            cmb.setStyleSheet("padding: 3px 10px; font-size: 13px;")
            target = suggested_map.get(col.header, "Custom")
            idx = cmb.findText(target)
            if idx >= 0:
                cmb.setCurrentIndex(idx)
            wrap = QWidget()
            wl = QHBoxLayout(wrap)
            wl.setContentsMargins(8, 8, 8, 8)
            wl.addWidget(cmb)
            self.tbl_mapping.setCellWidget(row_idx, 4, wrap)
            self.mapping_combos[col.header] = cmb

    def _collect_mapping(self) -> Dict[str, str]:
        return {header: cmb.currentText() for header, cmb in self.mapping_combos.items()}

    def _populate_preview(self) -> None:
        assert self.sheet_data is not None
        mapping = self._collect_mapping()
        default_region = get_setting("default_country_code", "IN") or "IN"

        existing_emails: set[str] = set()
        existing_phones: set[str] = set()
        if self.cmb_dest_mode.currentIndex() == 1 and self.cmb_existing_list.currentData():
            lid = int(self.cmb_existing_list.currentData())
            with session_scope() as session:
                for em, ph in session.query(Contact.email, Contact.phone_e164).filter(Contact.list_id == lid).all():
                    if em:
                        existing_emails.add(em.lower())
                    if ph:
                        existing_phones.add(ph)

        self.preview = build_import_preview(
            self.sheet_data,
            mapping,
            default_region=default_region,
            existing_emails=existing_emails,
            existing_phones=existing_phones,
        )
        p = self.preview
        self.stat_total.set_value(f"{p.total_rows:,}")
        self.stat_valid_email.set_value(f"{p.valid_email_count:,}", f"{p.invalid_email_count} invalid" if p.invalid_email_count else "All checked")
        self.stat_valid_phone.set_value(f"{p.valid_phone_count:,}", f"{p.invalid_phone_count} invalid" if p.invalid_phone_count else "All checked")
        self.stat_dups.set_value(f"{p.duplicate_count:,}")
        self.stat_invalid.set_value(f"{p.invalid_record_count:,}")

        if p.duplicate_count == 0 and p.invalid_record_count == 0:
            self.banner_validation.set_content(
                f"All {p.total_rows:,} rows passed validation with zero duplicates or warnings. Ready to import.",
                variant="success",
            )
        else:
            self.banner_validation.set_content(
                f"Found {p.duplicate_count:,} duplicate(s), {p.invalid_email_count:,} invalid email(s), "
                f"{p.invalid_phone_count:,} invalid phone(s), and {p.missing_name_count:,} row(s) missing Name. "
                f"Review options below before importing.",
                variant="warning",
            )

        sample_rows = p.parsed_rows[:200]
        self.tbl_preview.setRowCount(len(sample_rows))
        for r_idx, pr in enumerate(sample_rows):
            self.tbl_preview.setItem(r_idx, 0, QTableWidgetItem(str(pr.row_number)))
            self.tbl_preview.setItem(r_idx, 1, QTableWidgetItem(pr.name or "—"))

            em_item = QTableWidgetItem(pr.email or "—")
            if pr.email and not pr.email_valid:
                em_item.setForeground(QColor(Colors.DANGER))
            self.tbl_preview.setItem(r_idx, 2, em_item)

            ph_item = QTableWidgetItem(pr.phone_e164 or pr.phone_raw or "—")
            if pr.phone_raw and not pr.phone_valid:
                ph_item.setForeground(QColor(Colors.DANGER))
            self.tbl_preview.setItem(r_idx, 3, ph_item)

            self.tbl_preview.setItem(r_idx, 4, QTableWidgetItem(pr.experience or "—"))
            self.tbl_preview.setItem(r_idx, 5, QTableWidgetItem(pr.city or "—"))

            notes = []
            if pr.is_duplicate:
                notes.append(pr.duplicate_reason or "Duplicate")
            notes.extend(pr.issues)
            note_text = "; ".join(notes) if notes else "Ready"
            status_item = QTableWidgetItem(note_text)
            if pr.is_duplicate:
                status_item.setForeground(QColor(Colors.WARNING))
            elif pr.issues:
                status_item.setForeground(QColor(Colors.DANGER))
            else:
                status_item.setForeground(QColor(Colors.SUCCESS))
            status_item.setToolTip(note_text)
            self.tbl_preview.setItem(r_idx, 6, status_item)

    def _update_step_ui(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        descs = [
            "Step 1 of 3 — Select spreadsheet file, worksheet, and destination list",
            "Step 2 of 3 — Verify automatic column recognition and manual mappings",
            "Step 3 of 3 — Review validation summary, duplicates, and confirm import",
        ]
        self.lbl_step_desc.setText(descs[idx])
        for i, pill in enumerate(self.step_pills):
            pill.setStyleSheet(self._pill_style(i == idx))
        self.btn_back.setVisible(idx > 0)
        self.btn_next.setText("Import Contacts" if idx == 2 else "Continue")

    def _go_back(self) -> None:
        cur = self.stack.currentIndex()
        if cur > 0:
            self._update_step_ui(cur - 1)

    def _go_next(self) -> None:
        cur = self.stack.currentIndex()
        if cur == 0:
            if not self.sheet_data:
                return
            if self.cmb_dest_mode.currentIndex() == 0 and not self.txt_list_name.text().strip():
                QMessageBox.warning(self, "List Name Required", "Please enter a name for the new Contact List.")
                return
            if self.cmb_dest_mode.currentIndex() == 1 and not self.cmb_existing_list.currentData():
                QMessageBox.warning(self, "List Required", "Please select an existing Contact List or create a new one.")
                return
            self._populate_mapping_table()
            self._update_step_ui(1)
        elif cur == 1:
            self._populate_preview()
            self._update_step_ui(2)
        elif cur == 2:
            self._commit()

    def _commit(self) -> None:
        if not self.preview:
            return
        existing_id = int(self.cmb_existing_list.currentData()) if self.cmb_dest_mode.currentIndex() == 1 else None
        try:
            with session_scope() as session:
                clist, batch = commit_import(
                    session,
                    self.preview,
                    self.txt_list_name.text().strip(),
                    description=self.txt_list_desc.text().strip(),
                    skip_duplicates=self.chk_skip_dups.isChecked(),
                    skip_invalid=self.chk_skip_invalid.isChecked(),
                    whatsapp_consent=self.chk_wa_consent.isChecked(),
                    email_consent=self.chk_email_consent.isChecked(),
                    existing_list_id=existing_id,
                )
                self.created_list_id = clist.id
                imported = batch.imported_rows
                skipped = batch.skipped_rows
                list_name = clist.name
            log_activity(
                f"Imported {imported} contact(s) into '{list_name}' ({skipped} skipped) from {self.preview.sheet_data.file_name}.",
                level="success",
                category="import",
            )
            if self.parent():
                show_toast(self.parent(), f"Imported {imported:,} contacts into '{list_name}'.", "success")
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Import Failed", str(exc))
