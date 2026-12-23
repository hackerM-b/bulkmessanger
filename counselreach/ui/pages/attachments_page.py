"""Attachments Manager — Drag-and-drop upload, preview, validation & channel limits."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.attachments import (
    delete_attachment,
    format_file_size,
    store_attachment,
)
from counselreach.core.database import log_activity, session_scope
from counselreach.core.models import Attachment
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import (
    Card,
    DropZone,
    SectionHeader,
    configure_table,
    confirm_action,
    make_badge_cell,
    make_button,
    show_toast,
)


class AttachmentsPage(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.addWidget(
            SectionHeader(
                "Attachment Manager",
                "Supported formats: PDF, DOCX, DOC, TXT, JPG, JPEG, PNG. Respects provider size limits.",
            ),
            1,
        )
        top.addWidget(make_button("Browse Files", variant="primary", icon_name="upload", on_click=self._browse))
        lay.addLayout(top)

        self.dropzone = DropZone(
            "Drag & drop files here, or click to add multiple attachments",
            "Email limit: 20 MB/file  ·  WhatsApp images: 5 MB  ·  WhatsApp documents: 100 MB",
        )
        self.dropzone.clicked.connect(self._browse)
        self.dropzone.files_dropped.connect(self._ingest_files)
        lay.addWidget(self.dropzone)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        lay.addWidget(self.progress)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.tbl = QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(["File Name", "Type", "Size", "Email", "WhatsApp", "Action"])
        configure_table(self.tbl, stretch_last=False)
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl.setColumnWidth(1, 70)
        self.tbl.setColumnWidth(2, 85)
        self.tbl.setColumnWidth(3, 80)
        self.tbl.setColumnWidth(4, 90)
        self.tbl.setColumnWidth(5, 80)
        self.tbl.verticalHeader().setDefaultSectionSize(44)
        self.tbl.itemSelectionChanged.connect(self._update_preview)
        splitter.addWidget(self.tbl)

        # Preview card
        prev_card = Card()
        prev_card.setMinimumWidth(260)
        prev_card.body_layout.addWidget(QLabel("<b>File Preview</b>"))
        self.lbl_preview_img = QLabel("Select an attachment to inspect details.")
        self.lbl_preview_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_preview_img.setMinimumHeight(180)
        self.lbl_preview_img.setWordWrap(True)
        self.lbl_preview_img.setStyleSheet(
            f"background: {Colors.BG_SUBTLE}; border: 1px solid {Colors.BORDER}; border-radius: 8px; padding: 12px; color: {Colors.TEXT_MUTED};"
        )
        prev_card.body_layout.addWidget(self.lbl_preview_img, 1)
        self.lbl_preview_meta = QLabel("")
        self.lbl_preview_meta.setWordWrap(True)
        self.lbl_preview_meta.setStyleSheet(f"font-size: 12px; color: {Colors.TEXT_SECONDARY};")
        prev_card.body_layout.addWidget(self.lbl_preview_meta)
        splitter.addWidget(prev_card)
        splitter.setSizes([680, 290])
        lay.addWidget(splitter, 1)

    def _browse(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Attachments",
            "",
            "Supported Files (*.pdf *.docx *.doc *.txt *.jpg *.jpeg *.png);;All Files (*.*)",
        )
        if files:
            self._ingest_files(files)

    def _ingest_files(self, paths: list) -> None:
        self.progress.setVisible(True)
        self.progress.setRange(0, len(paths))
        added = 0
        errors = []
        with session_scope() as session:
            for i, p in enumerate(paths, start=1):
                try:
                    store_attachment(session, p)
                    added += 1
                except Exception as exc:
                    errors.append(f"• {Path(p).name}: {exc}")
                self.progress.setValue(i)
        self.progress.setVisible(False)
        if added:
            log_activity(f"Uploaded {added} attachment(s).", level="success", category="attachment")
            show_toast(self, f"Added {added} valid attachment(s).", "success")
        if errors:
            QMessageBox.warning(
                self,
                "Unsupported or Oversized Files Rejected",
                "The following files were NOT silently discarded and were rejected:\n\n" + "\n".join(errors),
            )
        self.refresh()

    def refresh(self) -> None:
        with session_scope() as session:
            atts = session.query(Attachment).order_by(Attachment.created_at.desc()).all()
            data = [
                (a.id, a.original_name, a.extension, a.size_bytes, a.email_compatible, a.whatsapp_compatible, a.stored_path, a.mime_type)
                for a in atts
            ]
        self.tbl.setRowCount(len(data))
        for r, (aid, name, ext, size, em_ok, wa_ok, path, mime) in enumerate(data):
            it = QTableWidgetItem(name)
            it.setData(Qt.ItemDataRole.UserRole, (aid, name, ext, size, path, mime))
            it.setToolTip(name)
            self.tbl.setItem(r, 0, it)
            self.tbl.setItem(r, 1, QTableWidgetItem(ext.upper().lstrip(".")))
            self.tbl.setItem(r, 2, QTableWidgetItem(format_file_size(size)))
            self.tbl.setCellWidget(r, 3, make_badge_cell("OK" if em_ok else "Limit", "success" if em_ok else "error"))
            self.tbl.setCellWidget(r, 4, make_badge_cell("OK" if wa_ok else "Limit", "whatsapp" if wa_ok else "error"))
            btn = make_button("", variant="danger-soft", icon_name="trash", tooltip="Remove attachment", on_click=lambda _=False, x=aid, n=name: self._remove(x, n))
            self.tbl.setCellWidget(r, 5, btn)

    def _update_preview(self) -> None:
        sel = self.tbl.selectedItems()
        if not sel:
            return
        item = self.tbl.item(sel[0].row(), 0)
        if not item:
            return
        _aid, name, ext, size, path_str, mime = item.data(Qt.ItemDataRole.UserRole)
        path = Path(path_str)
        if ext in (".jpg", ".jpeg", ".png") and path.exists():
            pm = QPixmap(str(path))
            if not pm.isNull():
                self.lbl_preview_img.setPixmap(pm.scaled(240, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            else:
                self.lbl_preview_img.setText("Image preview unavailable.")
        elif ext == ".txt" and path.exists():
            try:
                snippet = path.read_text(encoding="utf-8", errors="replace")[:500]
                self.lbl_preview_img.setPixmap(QPixmap())
                self.lbl_preview_img.setText(snippet)
            except Exception:
                self.lbl_preview_img.setText("TXT preview unavailable.")
        else:
            self.lbl_preview_img.setPixmap(QPixmap())
            self.lbl_preview_img.setText(f"{ext.upper().lstrip('.')} Document\n\n{name}\n({format_file_size(size)})")
        self.lbl_preview_meta.setText(f"<b>File:</b> {name}<br/><b>MIME:</b> {mime}<br/><b>Size:</b> {format_file_size(size)}")

    def _remove(self, aid: int, name: str) -> None:
        if not confirm_action(self, "Remove Attachment", f"Remove '{name}' from the attachment library?"):
            return
        with session_scope() as session:
            delete_attachment(session, aid)
        show_toast(self, f"Removed '{name}'.", "info")
        self.refresh()
