"""Message Studio — WhatsApp & Email Composers with Dynamic Personalization & Live Preview."""

from __future__ import annotations

import html
from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCharFormat, QTextCursor, QTextListFormat, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.database import get_setting, log_activity, session_scope
from counselreach.core.document_importer import import_message_file
from counselreach.core.models import Contact, ContactList, Template
from counselreach.core.personalization import (
    get_available_field_names,
    html_to_plain_text,
    render_template,
    validate_template_for_recipients,
)
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import (
    Banner,
    Card,
    StatusBadge,
    make_button,
    show_toast,
)


class MessageStudioPage(QWidget):
    """Commercial-grade Message Studio with Dynamic Excel Fields & Live Preview."""

    def __init__(self, *, on_open_wa_web=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._on_open_wa_web = on_open_wa_web
        self._recipients: List[Dict[str, str]] = []
        self._columns: List[str] = []
        self._active_email_target: str = "body"  # 'body' or 'subject'
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)

        # Top Source & Preview Bar
        top_bar = Card(padding=12, spacing=10)
        row = QHBoxLayout()
        row.setSpacing(10)

        row.addWidget(QLabel("<b>Contact List:</b>"))
        self.cmb_list = QComboBox()
        self.cmb_list.setMinimumHeight(34)
        self.cmb_list.setMinimumWidth(190)
        self.cmb_list.setMaximumWidth(250)
        self.cmb_list.currentIndexChanged.connect(self._on_list_changed)
        row.addWidget(self.cmb_list)

        row.addSpacing(6)
        row.addWidget(QLabel("<b>Preview Recipient:</b>"))
        self.cmb_recipient = QComboBox()
        self.cmb_recipient.setMinimumHeight(34)
        self.cmb_recipient.setMinimumWidth(170)
        self.cmb_recipient.setMaximumWidth(220)
        self.cmb_recipient.currentIndexChanged.connect(self._update_previews)
        row.addWidget(self.cmb_recipient)

        row.addStretch()
        row.addWidget(make_button("Import File", icon_name="upload", tooltip="Import TXT, DOCX, or PDF message body", on_click=self._import_file))
        row.addWidget(make_button("Save Template", variant="primary", icon_name="file", on_click=self._save_template))
        top_bar.body_layout.addLayout(row)

        # Dynamic Fields clickable bar
        df_row = QHBoxLayout()
        df_row.setSpacing(8)
        lbl_df = QLabel("Available Excel Fields:")
        lbl_df.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 12px; font-weight: 600;")
        df_row.addWidget(lbl_df)

        self.fields_container = QWidget()
        self.fields_layout = QHBoxLayout(self.fields_container)
        self.fields_layout.setContentsMargins(0, 0, 0, 0)
        self.fields_layout.setSpacing(6)
        fields_scroll = QScrollArea()
        fields_scroll.setWidgetResizable(True)
        fields_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        fields_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        fields_scroll.setFixedHeight(34)
        fields_scroll.setWidget(self.fields_container)
        df_row.addWidget(fields_scroll, 1)

        top_bar.body_layout.addLayout(df_row)
        root.addWidget(top_bar)

        # Validation Banner
        self.banner_val = Banner("Select an Excel contact list or compose using [Name], [Experience], [City], etc.", variant="info")
        root.addWidget(self.banner_val)

        # Dual Channel Tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_whatsapp_tab(), "WhatsApp Composer")
        self.tabs.addTab(self._build_email_tab(), "Email Composer")
        self.tabs.currentChanged.connect(lambda _: self._update_previews())
        root.addWidget(self.tabs, 1)

    def _build_whatsapp_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(14)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Editor side
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(10)

        meta_row = QHBoxLayout()
        meta_row.addWidget(QLabel("Load Approved / Saved Template:"))
        self.cmb_wa_tpl = QComboBox()
        self.cmb_wa_tpl.setMinimumHeight(32)
        self.cmb_wa_tpl.currentIndexChanged.connect(self._load_wa_tpl)
        meta_row.addWidget(self.cmb_wa_tpl, 1)
        ll.addLayout(meta_row)

        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(6)
        fmt_row.addWidget(make_button("Bold", variant="toolbar", on_click=lambda: self._wrap_wa("*")))
        fmt_row.addWidget(make_button("Italic", variant="toolbar", on_click=lambda: self._wrap_wa("_")))
        fmt_row.addWidget(make_button("Strike", variant="toolbar", on_click=lambda: self._wrap_wa("~")))
        fmt_row.addWidget(make_button("Mono", variant="toolbar", on_click=lambda: self._wrap_wa("```")))
        fmt_row.addStretch()
        self.lbl_wa_chars = QLabel("0 / 4096 chars")
        self.lbl_wa_chars.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
        fmt_row.addWidget(self.lbl_wa_chars)
        ll.addLayout(fmt_row)

        self.txt_wa_editor = QPlainTextEdit()
        self.txt_wa_editor.setPlaceholderText(
            "Dear [Name],\n\nWrite your personalized WhatsApp message here.\n"
            "Click any Excel field button above to insert [Field]."
        )
        self.txt_wa_editor.setPlainText(
            "Dear [Name],\n\n"
            "We are contacting you regarding an important legal update.\n\n"
            "Regards,\nApaka Legal Team"
        )
        self.txt_wa_editor.textChanged.connect(self._update_previews)
        ll.addWidget(self.txt_wa_editor, 1)

        tpl_meta = QHBoxLayout()
        tpl_meta.addWidget(QLabel("Meta Template Name (optional):"))
        self.txt_wa_meta = QLineEdit()
        self.txt_wa_meta.setPlaceholderText("e.g., legal_update_notice")
        tpl_meta.addWidget(self.txt_wa_meta, 1)
        ll.addLayout(tpl_meta)

        splitter.addWidget(left)

        # Live Preview side
        right = QFrame()
        right.setObjectName("WaPreviewBox")
        right.setStyleSheet(f"#WaPreviewBox {{ background-color: #EFEAE2; border: 1px solid {Colors.BORDER}; border-radius: 8px; }}")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 14, 16, 14)
        rl.setSpacing(10)

        p_hdr = QHBoxLayout()
        lbl_p = QLabel("WhatsApp Live Preview")
        lbl_p.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {Colors.WHATSAPP};")
        p_hdr.addWidget(lbl_p)
        p_hdr.addStretch()
        self.lbl_wa_to = StatusBadge("Recipient", "whatsapp")
        p_hdr.addWidget(self.lbl_wa_to)
        rl.addLayout(p_hdr)

        self.wa_preview = QTextBrowser()
        self.wa_preview.setStyleSheet(
            "background-color: #FFFFFF; border: 1px solid #D9E2EC; border-radius: 10px; padding: 14px; font-size: 13px;"
        )
        rl.addWidget(self.wa_preview, 1)

        if self._on_open_wa_web is not None:
            rl.addWidget(
                make_button(
                    "Open This Chat in WhatsApp Web",
                    variant="success",
                    icon_name="message",
                    on_click=self._send_preview_via_wa_web,
                )
            )

        splitter.addWidget(right)
        splitter.setSizes([520, 420])
        lay.addWidget(splitter)
        return w

    def _build_email_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(14)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Editor side
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(8)

        tpl_row = QHBoxLayout()
        tpl_row.addWidget(QLabel("Load Saved Template:"))
        self.cmb_email_tpl = QComboBox()
        self.cmb_email_tpl.setMinimumHeight(32)
        self.cmb_email_tpl.currentIndexChanged.connect(self._load_email_tpl)
        tpl_row.addWidget(self.cmb_email_tpl, 1)
        ll.addLayout(tpl_row)

        subj_row = QHBoxLayout()
        subj_row.addWidget(QLabel("<b>Subject:</b>"))
        self.txt_email_subject = QLineEdit("Professional Opportunity for [Name]")
        self.txt_email_subject.setMinimumHeight(34)
        self.txt_email_subject.textChanged.connect(self._update_previews)
        self.txt_email_subject.selectionChanged.connect(lambda: setattr(self, "_active_email_target", "subject"))
        subj_row.addWidget(self.txt_email_subject, 1)
        ll.addLayout(subj_row)

        # Rich-Text Toolbar
        tb = QHBoxLayout()
        tb.setSpacing(4)
        tb.addWidget(make_button("B", variant="toolbar", tooltip="Bold", on_click=self._fmt_bold))
        tb.addWidget(make_button("I", variant="toolbar", tooltip="Italic", on_click=self._fmt_italic))
        tb.addWidget(make_button("U", variant="toolbar", tooltip="Underline", on_click=self._fmt_underline))
        tb.addWidget(make_button("H1", variant="toolbar", tooltip="Heading 1", on_click=lambda: self._fmt_heading(18, True)))
        tb.addWidget(make_button("H2", variant="toolbar", tooltip="Heading 2", on_click=lambda: self._fmt_heading(14, True)))
        tb.addWidget(make_button("P", variant="toolbar", tooltip="Normal text", on_click=lambda: self._fmt_heading(10, False)))
        tb.addWidget(make_button("", variant="toolbar", icon_name="list-bullet", tooltip="Bullet list", on_click=lambda: self._fmt_list(QTextListFormat.Style.ListDisc)))
        tb.addWidget(make_button("", variant="toolbar", icon_name="list-number", tooltip="Numbered list", on_click=lambda: self._fmt_list(QTextListFormat.Style.ListDecimal)))
        tb.addWidget(make_button("", variant="toolbar", icon_name="link", tooltip="Insert hyperlink", on_click=self._fmt_link))
        tb.addWidget(make_button("", variant="toolbar", icon_name="align-left", tooltip="Align left", on_click=lambda: self.txt_email_editor.setAlignment(Qt.AlignmentFlag.AlignLeft)))
        tb.addWidget(make_button("", variant="toolbar", icon_name="align-center", tooltip="Align center", on_click=lambda: self.txt_email_editor.setAlignment(Qt.AlignmentFlag.AlignCenter)))
        tb.addWidget(make_button("", variant="toolbar", icon_name="align-right", tooltip="Align right", on_click=lambda: self.txt_email_editor.setAlignment(Qt.AlignmentFlag.AlignRight)))
        tb.addStretch()
        ll.addLayout(tb)

        self.txt_email_editor = QTextEdit()
        self.txt_email_editor.setHtml(
            "<p>Dear [Name],</p>"
            "<p>We are contacting you regarding an important legal update.</p>"
            "<p>Regards,<br/>Apaka Legal Team</p>"
        )
        self.txt_email_editor.textChanged.connect(self._update_previews)
        self.txt_email_editor.cursorPositionChanged.connect(lambda: setattr(self, "_active_email_target", "body"))
        ll.addWidget(self.txt_email_editor, 1)

        splitter.addWidget(left)

        # Live Email Preview
        right = QFrame()
        right.setStyleSheet(f"background-color: {Colors.BG_CANVAS}; border: 1px solid {Colors.BORDER}; border-radius: 8px;")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(8)

        lbl_p = QLabel("Email Live Preview")
        lbl_p.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {Colors.PRIMARY};")
        rl.addWidget(lbl_p)

        self.email_preview = QTextBrowser()
        self.email_preview.setStyleSheet(
            f"background-color: #FFFFFF; border: 1px solid {Colors.BORDER}; border-radius: 8px; padding: 14px;"
        )
        rl.addWidget(self.email_preview, 1)

        splitter.addWidget(right)
        splitter.setSizes([520, 420])
        lay.addWidget(splitter)
        return w

    # ── Data & Field Chips ──────────────────────────────────────────────────
    def refresh(self) -> None:
        cur_lid = self.cmb_list.currentData()
        self.cmb_list.blockSignals(True)
        self.cmb_list.clear()
        with session_scope() as session:
            lists = session.query(ContactList).order_by(ContactList.created_at.desc()).all()
            for cl in lists:
                self.cmb_list.addItem(cl.name, cl.id)
            wa_tpls = session.query(Template).filter(Template.channel == "whatsapp").order_by(Template.name.asc()).all()
            em_tpls = session.query(Template).filter(Template.channel == "email").order_by(Template.name.asc()).all()
            wa_items = [(t.name, t.body_text, t.meta_template_name) for t in wa_tpls]
            em_items = [(t.name, t.subject, t.body_html, t.body_text) for t in em_tpls]

        if cur_lid is not None:
            idx = self.cmb_list.findData(cur_lid)
            if idx >= 0:
                self.cmb_list.setCurrentIndex(idx)
        self.cmb_list.blockSignals(False)

        self.cmb_wa_tpl.blockSignals(True)
        self.cmb_wa_tpl.clear()
        self.cmb_wa_tpl.addItem("— Select saved template —", None)
        for name, body, meta in wa_items:
            self.cmb_wa_tpl.addItem(name, (body, meta))
        self.cmb_wa_tpl.blockSignals(False)

        self.cmb_email_tpl.blockSignals(True)
        self.cmb_email_tpl.clear()
        self.cmb_email_tpl.addItem("— Select saved template —", None)
        for name, subj, body_html, body_text in em_items:
            self.cmb_email_tpl.addItem(name, (subj, body_html, body_text))
        self.cmb_email_tpl.blockSignals(False)

        self._on_list_changed()

    def _on_list_changed(self) -> None:
        self._recipients.clear()
        self._columns.clear()
        lid = self.cmb_list.currentData()
        if lid:
            with session_scope() as session:
                cl = session.get(ContactList, int(lid))
                if cl:
                    self._columns = cl.detected_columns
                    contacts = session.query(Contact).filter(Contact.list_id == cl.id).order_by(Contact.id.asc()).limit(250).all()
                    for c in contacts:
                        self._recipients.append(c.to_merge_dict())

        self.cmb_recipient.blockSignals(True)
        self.cmb_recipient.clear()
        if self._recipients:
            for i, rec in enumerate(self._recipients):
                label = rec.get("Name") or rec.get("Email") or rec.get("Phone") or f"Recipient {i + 1}"
                self.cmb_recipient.addItem(label, i)
        else:
            self.cmb_recipient.addItem("No contacts imported yet", -1)
        self.cmb_recipient.blockSignals(False)

        self._rebuild_field_chips()
        self._update_previews()

    def _rebuild_field_chips(self) -> None:
        while self.fields_layout.count():
            item = self.fields_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        fields = get_available_field_names(self._columns)
        for f in fields:
            token = f"[{f}]"
            btn = make_button(
                token,
                variant="chip",
                tooltip=f"Click to insert {token} at cursor",
                on_click=lambda _=False, t=token: self._insert_placeholder(t),
            )
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            btn.setFixedHeight(26)
            self.fields_layout.addWidget(btn)
        self.fields_layout.addStretch()

    def _insert_placeholder(self, token: str) -> None:
        if self.tabs.currentIndex() == 0:
            self.txt_wa_editor.insertPlainText(token)
            self.txt_wa_editor.setFocus()
        else:
            if self._active_email_target == "subject":
                self.txt_email_subject.insert(token)
                self.txt_email_subject.setFocus()
            else:
                self.txt_email_editor.insertPlainText(token)
                self.txt_email_editor.setFocus()

    def _current_recipient(self) -> Dict[str, str]:
        idx = self.cmb_recipient.currentData()
        i = int(idx) if idx is not None else 0
        if 0 <= i < len(self._recipients):
            return self._recipients[i]
        return {}

    def _send_preview_via_wa_web(self) -> None:
        rec = self._current_recipient()
        if not rec:
            show_toast(self, "Import an Excel file in Contacts first.", "warning")
            return
        phone = rec.get("Phone", "")
        text, _ = render_template(self.txt_wa_editor.toPlainText(), rec, is_html=False)
        if self._on_open_wa_web:
            self._on_open_wa_web(phone, text)

    def _update_previews(self) -> None:
        rec = self._current_recipient()
        wa_raw = self.txt_wa_editor.toPlainText()
        self.lbl_wa_chars.setText(f"{len(wa_raw)} / 4096 chars")

        if not rec:
            self.lbl_wa_to.set_variant("neutral", "No contacts")
            self.wa_preview.setHtml(
                "<div style='color:#64748B; font-size:13px; padding:12px;'>"
                "Import an Excel file in <b>Contacts</b> to preview your real personalized WhatsApp message here."
                "</div>"
            )
            self.email_preview.setHtml(
                "<div style='color:#64748B; font-size:13px; padding:12px;'>"
                "Import an Excel file in <b>Contacts</b> to preview your real personalized email here."
                "</div>"
            )
            self.banner_val.set_content(
                "No Excel contact list loaded yet. Go to Contacts → Import Excel to use real recipient data.",
                variant="info",
            )
            return

        # WhatsApp preview
        wa_rendered, _wa_unres = render_template(wa_raw, rec, is_html=False)
        wa_safe = html.escape(wa_rendered).replace("\n", "<br/>")
        self.lbl_wa_to.set_variant("whatsapp", f"{rec.get('Name', 'Recipient')} · {rec.get('Phone', '')}")
        self.wa_preview.setHtml(
            f"<div style='font-family:Segoe UI, sans-serif; font-size:13px; line-height:1.5; color:#111827;'>{wa_safe}</div>"
        )

        # Email preview
        sender = get_setting("sender_display_name", "Apaka Legal Team")
        subj_raw = self.txt_email_subject.text()
        body_html_raw = self.txt_email_editor.toHtml()
        subj_rendered, _subj_unres = render_template(subj_raw, rec, is_html=False)
        body_rendered, _body_unres = render_template(body_html_raw, rec, is_html=True)

        header_html = (
            f"<div style='font-size:12px; color:#475569; margin-bottom:10px; padding-bottom:10px; border-bottom:1px solid #E3E6EC;'>"
            f"<div><b>From:</b> {html.escape(sender)}</div>"
            f"<div><b>To:</b> {html.escape(rec.get('Name', ''))} &lt;{html.escape(rec.get('Email', ''))}&gt;</div>"
            f"<div style='margin-top:4px; color:#0F172A;'><b>Subject:</b> {html.escape(subj_rendered)}</div>"
            f"</div>"
        )
        self.email_preview.setHtml(header_html + body_rendered)

        # Live placeholder validation banner
        active_templates = [wa_raw] if self.tabs.currentIndex() == 0 else [subj_raw, self.txt_email_editor.toPlainText()]
        all_cols = self._columns if self._columns else list(rec.keys())
        report = validate_template_for_recipients(active_templates, all_cols, self._recipients)
        if report.unknown_placeholders:
            self.banner_val.set_content(
                f"Unknown placeholder(s) detected: {', '.join(report.unknown_placeholders)} — sending unresolved placeholders is blocked.",
                variant="danger",
            )
        elif report.has_warnings:
            self.banner_val.set_content(
                f"{len(report.invalid_recipient_indices)} recipient(s) are missing values for one or more used placeholders.",
                variant="warning",
            )
        else:
            self.banner_val.set_content(
                f"All {len(report.used_placeholders)} dynamic placeholder(s) resolve cleanly for your imported contacts.",
                variant="success",
            )

    # ── Formatting Helpers ──────────────────────────────────────────────────
    def _wrap_wa(self, marker: str) -> None:
        cur = self.txt_wa_editor.textCursor()
        sel = cur.selectedText()
        cur.insertText(f"{marker}{sel}{marker}" if sel else f"{marker}text{marker}")

    def _fmt_bold(self) -> None:
        fmt = QTextCharFormat()
        is_bold = self.txt_email_editor.fontWeight() == QFont.Weight.Bold
        fmt.setFontWeight(QFont.Weight.Normal if is_bold else QFont.Weight.Bold)
        self.txt_email_editor.mergeCurrentCharFormat(fmt)

    def _fmt_italic(self) -> None:
        fmt = QTextCharFormat()
        fmt.setFontItalic(not self.txt_email_editor.fontItalic())
        self.txt_email_editor.mergeCurrentCharFormat(fmt)

    def _fmt_underline(self) -> None:
        fmt = QTextCharFormat()
        fmt.setFontUnderline(not self.txt_email_editor.fontUnderline())
        self.txt_email_editor.mergeCurrentCharFormat(fmt)

    def _fmt_heading(self, pt_size: int, bold: bool) -> None:
        fmt = QTextCharFormat()
        fmt.setFontPointSize(pt_size)
        fmt.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        self.txt_email_editor.mergeCurrentCharFormat(fmt)

    def _fmt_list(self, style: QTextListFormat.Style) -> None:
        cur = self.txt_email_editor.textCursor()
        lf = QTextListFormat()
        lf.setStyle(style)
        cur.createList(lf)

    def _fmt_link(self) -> None:
        url, ok = QInputDialog.getText(self, "Insert Hyperlink", "URL (https://...):")
        if not ok or not url.strip():
            return
        cur = self.txt_email_editor.textCursor()
        label = cur.selectedText() or url.strip()
        cur.insertHtml(f'<a href="{html.escape(url.strip())}">{html.escape(label)}</a>')

    # ── Templates & Document Import ─────────────────────────────────────────
    def _load_wa_tpl(self) -> None:
        data = self.cmb_wa_tpl.currentData()
        if data:
            body, meta = data
            self.txt_wa_editor.setPlainText(body or "")
            self.txt_wa_meta.setText(meta or "")

    def _load_email_tpl(self) -> None:
        data = self.cmb_email_tpl.currentData()
        if data:
            subj, body_html, body_text = data
            self.txt_email_subject.setText(subj or "")
            if body_html:
                self.txt_email_editor.setHtml(body_html)
            else:
                self.txt_email_editor.setPlainText(body_text or "")

    def _import_file(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self,
            "Import Message From File",
            "",
            "Documents (*.txt *.docx *.pdf);;Text File (*.txt);;Word Document (*.docx);;PDF Document (*.pdf)",
        )
        if not fp:
            return
        try:
            doc = import_message_file(fp)
        except Exception as exc:
            QMessageBox.critical(self, "Import Failed", str(exc))
            return

        if self.tabs.currentIndex() == 0:
            self.txt_wa_editor.setPlainText(doc.plain_text)
        else:
            if doc.suggested_subject and not self.txt_email_subject.text().strip():
                self.txt_email_subject.setText(doc.suggested_subject)
            self.txt_email_editor.setHtml(doc.html_content)
        msg = f"Imported content from {doc.file_name}"
        if doc.warnings:
            msg += f" ({'; '.join(doc.warnings)})"
        show_toast(self, msg, "warning" if doc.warnings else "success")

    def _save_template(self) -> None:
        channel = "whatsapp" if self.tabs.currentIndex() == 0 else "email"
        name, ok = QInputDialog.getText(self, f"Save {channel.title()} Template", "Template Name:")
        if not ok or not name.strip():
            return
        with session_scope() as session:
            if channel == "whatsapp":
                t = Template(
                    name=name.strip(),
                    channel="whatsapp",
                    body_text=self.txt_wa_editor.toPlainText().strip(),
                    meta_template_name=self.txt_wa_meta.text().strip(),
                )
            else:
                html_val = self.txt_email_editor.toHtml()
                t = Template(
                    name=name.strip(),
                    channel="email",
                    subject=self.txt_email_subject.text().strip(),
                    body_html=html_val,
                    body_text=html_to_plain_text(html_val),
                )
            session.add(t)
        log_activity(f"Saved {channel} template '{name.strip()}'.", level="success", category="template")
        show_toast(self, f"Template '{name.strip()}' saved.", "success")
        self.refresh()
