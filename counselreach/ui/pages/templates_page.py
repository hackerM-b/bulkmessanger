"""Templates Page — Manage reusable WhatsApp & Email message templates."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.database import log_activity, session_scope
from counselreach.core.models import Template
from counselreach.core.personalization import html_to_plain_text
from counselreach.ui.widgets import (
    EmptyState,
    SearchInput,
    SectionHeader,
    configure_table,
    confirm_action,
    make_badge_cell,
    make_button,
    show_toast,
)


class TemplateEditorDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None, template_id: Optional[int] = None) -> None:
        super().__init__(parent)
        self.template_id = template_id
        self.setWindowTitle("Edit Template" if template_id else "New Template")
        self.resize(580, 500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        self.txt_name = QLineEdit()
        self.cmb_channel = QComboBox()
        self.cmb_channel.addItems(["email", "whatsapp"])
        self.cmb_channel.currentTextChanged.connect(self._toggle_channel_fields)
        self.txt_category = QLineEdit("Outreach")
        self.txt_subject = QLineEdit()
        self.txt_meta_name = QLineEdit()
        self.txt_meta_name.setPlaceholderText("Optional official Meta template name")
        self.txt_body = QPlainTextEdit()
        self.txt_body.setMinimumHeight(190)

        form.addRow("Template Name *:", self.txt_name)
        form.addRow("Channel:", self.cmb_channel)
        form.addRow("Category:", self.txt_category)
        form.addRow("Email Subject:", self.txt_subject)
        form.addRow("Meta Template Name:", self.txt_meta_name)
        form.addRow("Body:", self.txt_body)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        btns.addWidget(make_button("Cancel", on_click=self.reject))
        btns.addWidget(make_button("Save Template", variant="primary", on_click=self._save))
        lay.addLayout(btns)

        self._load()
        self._toggle_channel_fields(self.cmb_channel.currentText())

    def _toggle_channel_fields(self, ch: str) -> None:
        self.txt_subject.setEnabled(ch == "email")
        self.txt_meta_name.setEnabled(ch == "whatsapp")

    def _load(self) -> None:
        if not self.template_id:
            return
        with session_scope() as session:
            t = session.get(Template, self.template_id)
            if t:
                self.txt_name.setText(t.name)
                self.cmb_channel.setCurrentText(t.channel)
                self.txt_category.setText(t.category)
                self.txt_subject.setText(t.subject)
                self.txt_meta_name.setText(t.meta_template_name)
                self.txt_body.setPlainText(t.body_text or html_to_plain_text(t.body_html))

    def _save(self) -> None:
        name = self.txt_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Name Required", "Please enter a template name.")
            return
        ch = self.cmb_channel.currentText()
        body = self.txt_body.toPlainText().strip()
        html_body = "<p>" + body.replace("\n\n", "</p><p>").replace("\n", "<br/>") + "</p>" if ch == "email" and body else ""
        with session_scope() as session:
            if self.template_id:
                t = session.get(Template, self.template_id)
                if t:
                    t.name = name
                    t.channel = ch
                    t.category = self.txt_category.text().strip() or "General"
                    t.subject = self.txt_subject.text().strip() if ch == "email" else ""
                    t.meta_template_name = self.txt_meta_name.text().strip() if ch == "whatsapp" else ""
                    t.body_text = body
                    t.body_html = html_body
            else:
                session.add(
                    Template(
                        name=name,
                        channel=ch,
                        category=self.txt_category.text().strip() or "General",
                        subject=self.txt_subject.text().strip() if ch == "email" else "",
                        meta_template_name=self.txt_meta_name.text().strip() if ch == "whatsapp" else "",
                        body_text=body,
                        body_html=html_body,
                    )
                )
        self.accept()


class TemplatesPage(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.addWidget(SectionHeader("Templates", "Reusable personalized templates for WhatsApp and Email campaigns."), 1)
        top.addWidget(make_button("New Template", variant="primary", icon_name="plus", on_click=self._add))
        lay.addLayout(top)

        flt = QHBoxLayout()
        self.txt_search = SearchInput("Search templates…")
        self.txt_search.textChanged.connect(self.refresh)
        self.cmb_channel = QComboBox()
        self.cmb_channel.setMinimumHeight(34)
        self.cmb_channel.addItem("All Channels", "")
        self.cmb_channel.addItem("Email", "email")
        self.cmb_channel.addItem("WhatsApp", "whatsapp")
        self.cmb_channel.currentIndexChanged.connect(self.refresh)
        flt.addWidget(self.txt_search, 2)
        flt.addWidget(self.cmb_channel)
        flt.addStretch()
        lay.addLayout(flt)

        self.tbl = QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(["Template Name", "Channel", "Category", "Meta Status", "Updated", "Actions"])
        configure_table(self.tbl, stretch_last=False)
        self.tbl.setColumnWidth(0, 250)
        self.tbl.setColumnWidth(1, 100)
        self.tbl.setColumnWidth(2, 110)
        self.tbl.setColumnWidth(3, 120)
        self.tbl.setColumnWidth(4, 145)
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.verticalHeader().setDefaultSectionSize(44)
        lay.addWidget(self.tbl, 1)

        self.empty = EmptyState(
            "templates",
            "No Templates Saved",
            "Save reusable WhatsApp or Email templates here, or click 'Save as Template' inside Message Studio.",
            action_text="Create Template",
            on_action=self._add,
        )
        lay.addWidget(self.empty, 1)

    def refresh(self) -> None:
        s = self.txt_search.text().strip()
        ch = self.cmb_channel.currentData()
        with session_scope() as session:
            q = session.query(Template)
            if ch:
                q = q.filter(Template.channel == ch)
            if s:
                q = q.filter(Template.name.ilike(f"%{s}%") | Template.body_text.ilike(f"%{s}%"))
            rows = q.order_by(Template.updated_at.desc()).all()
            data = [(t.id, t.name, t.channel, t.category, t.meta_status, t.updated_at) for t in rows]

        has = bool(data)
        self.tbl.setVisible(has)
        self.empty.setVisible(not has)
        self.tbl.setRowCount(len(data))
        for r, (tid, name, channel, cat, meta_st, updated) in enumerate(data):
            self.tbl.setItem(r, 0, QTableWidgetItem(name))
            self.tbl.setCellWidget(r, 1, make_badge_cell(channel.title(), channel))
            self.tbl.setItem(r, 2, QTableWidgetItem(cat))
            self.tbl.setCellWidget(r, 3, make_badge_cell(meta_st or "Local", meta_st.lower() if meta_st else "neutral"))
            self.tbl.setItem(r, 4, QTableWidgetItem(updated.strftime("%Y-%m-%d %H:%M") if updated else ""))
            wrap = QWidget()
            wl = QHBoxLayout(wrap)
            wl.setContentsMargins(6, 4, 6, 4)
            wl.setSpacing(6)
            wl.addWidget(make_button("Edit", icon_name="edit", on_click=lambda _=False, x=tid: self._edit(x)))
            wl.addWidget(make_button("Duplicate", icon_name="copy", on_click=lambda _=False, x=tid: self._duplicate(x)))
            wl.addWidget(make_button("", variant="danger-soft", icon_name="trash", tooltip="Delete template", on_click=lambda _=False, x=tid, n=name: self._delete(x, n)))
            wl.addStretch()
            self.tbl.setCellWidget(r, 5, wrap)

    def _add(self) -> None:
        if TemplateEditorDialog(self).exec():
            show_toast(self, "Template saved.", "success")
            self.refresh()

    def _edit(self, tid: int) -> None:
        if TemplateEditorDialog(self, tid).exec():
            show_toast(self, "Template updated.", "success")
            self.refresh()

    def _duplicate(self, tid: int) -> None:
        with session_scope() as session:
            src = session.get(Template, tid)
            if src:
                session.add(
                    Template(
                        name=f"{src.name} (Copy)",
                        channel=src.channel,
                        category=src.category,
                        subject=src.subject,
                        body_text=src.body_text,
                        body_html=src.body_html,
                        meta_template_name=src.meta_template_name,
                        meta_language=src.meta_language,
                    )
                )
        show_toast(self, "Template duplicated.", "info")
        self.refresh()

    def _delete(self, tid: int, name: str) -> None:
        if not confirm_action(self, "Delete Template", f"Delete template '{name}'?"):
            return
        with session_scope() as session:
            t = session.get(Template, tid)
            if t:
                session.delete(t)
        log_activity(f"Deleted template '{name}'.", level="warning", category="template")
        show_toast(self, "Template deleted.", "info")
        self.refresh()
