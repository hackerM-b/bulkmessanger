"""Streamlined 5-Step Campaign Creation Wizard (real sending only — no simulation)."""

from __future__ import annotations

import json
from datetime import timezone
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.attachments import format_file_size, store_attachment
from counselreach.core.campaign_engine import prepare_campaign_recipients
from counselreach.core.database import get_setting, log_activity, session_scope, set_setting
from counselreach.core.models import (
    Attachment,
    Campaign,
    Contact,
    ContactList,
    SuppressionEntry,
    Template,
)
from counselreach.core.personalization import (
    get_available_field_names,
    html_to_plain_text,
    render_template,
    validate_template_for_recipients,
)
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import Banner, Card, StatCard, make_button


STEP_TITLES = [
    "Name & Contact List",
    "Channel & Account",
    "Messages & Files",
    "Speed & Schedule",
    "Preview & Launch",
]


class CampaignWizard(QDialog):
    """Clean, fast 5-step real campaign wizard."""

    def __init__(self, parent: Optional[QWidget] = None, preselected_list_id: Optional[int] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New Campaign — Apaka Legal Bulk Messenger")
        self.resize(980, 680)
        self.setMinimumSize(840, 560)
        self.setModal(True)

        self.preselected_list_id = preselected_list_id
        self.created_campaign_id: Optional[int] = None
        self.launch_immediately: bool = False
        self._contacts_cache: List[Dict[str, str]] = []
        self._columns_cache: List[str] = []

        self._build_ui()
        self._load_reference_data()
        self._go_to_step(0)

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Left Step Rail
        rail = QFrame()
        rail.setObjectName("WizardRail")
        rail.setFixedWidth(220)
        rail.setStyleSheet(f"#WizardRail {{ background-color: {Colors.BG_SIDEBAR}; border-right: 1px solid {Colors.BORDER}; }}")
        rlay = QVBoxLayout(rail)
        rlay.setContentsMargins(14, 18, 14, 18)
        rlay.setSpacing(6)
        lbl_brand = QLabel("New Campaign")
        lbl_brand.setStyleSheet("font-size: 14px; font-weight: 700; padding: 0 6px 8px 6px;")
        rlay.addWidget(lbl_brand)

        self.step_labels: List[QLabel] = []
        for idx, title in enumerate(STEP_TITLES):
            lbl = QLabel(f"{idx + 1}.  {title}")
            lbl.setStyleSheet("padding: 8px 10px; border-radius: 6px; font-size: 12px;")
            self.step_labels.append(lbl)
            rlay.addWidget(lbl)
        rlay.addStretch()
        root.addWidget(rail)

        # Right area
        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(24, 20, 24, 16)
        right_lay.setSpacing(12)

        self.lbl_step_header = QLabel("")
        self.lbl_step_header.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.lbl_step_sub = QLabel("")
        self.lbl_step_sub.setStyleSheet(f"font-size: 12px; color: {Colors.TEXT_MUTED};")
        right_lay.addWidget(self.lbl_step_header)
        right_lay.addWidget(self.lbl_step_sub)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {Colors.BORDER};")
        right_lay.addWidget(sep)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._step_1_name_and_list())
        self.stack.addWidget(self._step_2_channel())
        self.stack.addWidget(self._step_3_messages())
        self.stack.addWidget(self._step_4_schedule())
        self.stack.addWidget(self._step_5_preview_and_launch())
        right_lay.addWidget(self.stack, 1)

        footer = QHBoxLayout()
        footer.addWidget(make_button("Cancel", on_click=self.reject))
        footer.addStretch()
        self.btn_back = make_button("Back", icon_name="chevron-left", on_click=self._go_back)
        self.btn_save_draft = make_button("Save Draft", on_click=lambda: self._finalize(launch=False))
        self.btn_save_draft.setVisible(False)
        self.btn_next = make_button("Continue", variant="primary", icon_name="chevron-right", on_click=self._go_next)
        footer.addWidget(self.btn_back)
        footer.addWidget(self.btn_save_draft)
        footer.addWidget(self.btn_next)
        right_lay.addLayout(footer)
        root.addWidget(right, 1)

    def _step_1_name_and_list(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(12)
        card = Card()
        form = QFormLayout()
        form.setSpacing(14)

        self.txt_name = QLineEdit()
        self.txt_name.setMinimumHeight(36)
        self.txt_name.setPlaceholderText("e.g., Legal Notice — March 2026")
        form.addRow("Campaign Name *:", self.txt_name)

        self.cmb_list = QComboBox()
        self.cmb_list.setMinimumHeight(36)
        self.cmb_list.currentIndexChanged.connect(self._on_list_changed)
        form.addRow("Excel Contact List *:", self.cmb_list)

        self.lbl_list_summary = QLabel("—")
        self.lbl_list_summary.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-size: 12px;")
        self.lbl_list_summary.setWordWrap(True)
        form.addRow("Summary:", self.lbl_list_summary)

        self.txt_desc = QPlainTextEdit()
        self.txt_desc.setMaximumHeight(88)
        self.txt_desc.setPlaceholderText("Optional notes…")
        form.addRow("Notes:", self.txt_desc)
        card.body_layout.addLayout(form)
        lay.addWidget(card)

        self.banner_no_lists = Banner(
            "No Excel contact lists imported yet. Close this wizard and click Contacts → Import Excel first.",
            variant="warning",
        )
        self.banner_no_lists.setVisible(False)
        lay.addWidget(self.banner_no_lists)
        lay.addStretch()
        return w

    def _step_2_channel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(14)
        card = Card()
        card.body_layout.addWidget(QLabel("<b>Select Channel</b>"))
        self.grp_channel = QButtonGroup(self)
        self.rb_both = QRadioButton("Both Email && WhatsApp")
        self.rb_email = QRadioButton("Email Only")
        self.rb_wa = QRadioButton("WhatsApp Only")
        self.rb_both.setChecked(True)
        for rb in (self.rb_both, self.rb_email, self.rb_wa):
            self.grp_channel.addButton(rb)
            card.body_layout.addWidget(rb)
        lay.addWidget(card)

        card2 = Card()
        form = QFormLayout()
        form.setSpacing(12)
        self.cmb_order = QComboBox()
        self.cmb_order.setMinimumHeight(34)
        self.cmb_order.addItem("Email first, then WhatsApp", "email_first")
        self.cmb_order.addItem("WhatsApp first, then Email", "whatsapp_first")
        self.cmb_order.addItem("Parallel queues", "independent")
        form.addRow("Send Order:", self.cmb_order)

        self.cmb_email_provider = QComboBox()
        self.cmb_email_provider.setMinimumHeight(34)
        self.cmb_email_provider.addItem("Email + App Password (SMTP)", "smtp")
        self.cmb_email_provider.addItem("Google Sign-In (Gmail API OAuth)", "gmail")
        self.cmb_email_provider.addItem("Microsoft 365 (Outlook OAuth)", "ms_graph")
        def_ep = get_setting("default_email_provider", "smtp")
        idx = self.cmb_email_provider.findData(def_ep)
        if idx >= 0:
            self.cmb_email_provider.setCurrentIndex(idx)
        form.addRow("Email Account:", self.cmb_email_provider)

        self.cmb_wa_method = QComboBox()
        self.cmb_wa_method.setMinimumHeight(34)
        self.cmb_wa_method.addItem("WhatsApp Web QR Scan (No Cloud API — assisted queue)", "live_wa_web")
        self.cmb_wa_method.addItem("Official Meta Cloud API (Automatic background sending)", "live")
        def_wa = get_setting("default_wa_provider", "wa_web")
        self.cmb_wa_method.setCurrentIndex(0 if def_wa == "wa_web" else 1)
        form.addRow("WhatsApp Method:", self.cmb_wa_method)

        card2.body_layout.addLayout(form)
        lay.addWidget(card2)

        lay.addWidget(
            Banner(
                "Note: WhatsApp Web QR mode uses your scanned session with a 1–5 min pause countdown between chats "
                "(no Cloud API needed), but unofficial Web bulk sending can still carry restriction/ban risk. "
                "Official Cloud API is the only policy-compliant unattended method.",
                variant="warning",
            )
        )
        lay.addStretch()
        return w

    def _step_3_messages(self) -> QWidget:
        outer = QWidget()
        outer_lay = QVBoxLayout(outer)
        outer_lay.setContentsMargins(0, 0, 0, 0)
        outer_lay.setSpacing(8)

        # Dynamic Field chips inside fixed-height scroll container (never overlaps editors)
        chips_bar = QHBoxLayout()
        chips_bar.setSpacing(8)
        lbl_ins = QLabel("Insert:")
        lbl_ins.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 12px; font-weight: 600;")
        chips_bar.addWidget(lbl_ins)

        self.fields_container = QWidget()
        self.fields_row = QHBoxLayout(self.fields_container)
        self.fields_row.setContentsMargins(0, 0, 0, 0)
        self.fields_row.setSpacing(6)
        self.fields_scroll = QScrollArea()
        self.fields_scroll.setWidgetResizable(True)
        self.fields_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.fields_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.fields_scroll.setFixedHeight(36)
        self.fields_scroll.setWidget(self.fields_container)
        chips_bar.addWidget(self.fields_scroll, 1)
        outer_lay.addLayout(chips_bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 2, 6, 4)
        lay.setSpacing(10)

        self.wa_box = Card(padding=14, spacing=8)
        wa_top = QHBoxLayout()
        wa_top.addWidget(QLabel("<b>WhatsApp Message</b>"))
        wa_top.addStretch()
        self.cmb_wa_tpl = QComboBox()
        self.cmb_wa_tpl.setMinimumWidth(220)
        self.cmb_wa_tpl.currentIndexChanged.connect(self._on_wa_tpl_selected)
        wa_top.addWidget(self.cmb_wa_tpl)
        self.wa_box.body_layout.addLayout(wa_top)
        self.txt_wa_body = QPlainTextEdit()
        self.txt_wa_body.setMinimumHeight(92)
        self.txt_wa_body.setPlaceholderText("Dear [Name],\n\nWrite your WhatsApp message…")
        self.wa_box.body_layout.addWidget(self.txt_wa_body)
        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        meta_row.addWidget(QLabel("Meta Template Name (optional):"))
        self.txt_wa_meta_name = QLineEdit()
        self.txt_wa_meta_name.setMinimumHeight(32)
        self.txt_wa_meta_name.setPlaceholderText("Approved template name for Cloud API")
        meta_row.addWidget(self.txt_wa_meta_name, 1)
        self.wa_box.body_layout.addLayout(meta_row)
        lay.addWidget(self.wa_box)

        self.email_box = Card(padding=14, spacing=8)
        em_top = QHBoxLayout()
        em_top.addWidget(QLabel("<b>Email Message</b>"))
        em_top.addStretch()
        self.cmb_email_tpl = QComboBox()
        self.cmb_email_tpl.setMinimumWidth(220)
        self.cmb_email_tpl.currentIndexChanged.connect(self._on_email_tpl_selected)
        em_top.addWidget(self.cmb_email_tpl)
        self.email_box.body_layout.addLayout(em_top)
        self.txt_email_subject = QLineEdit()
        self.txt_email_subject.setMinimumHeight(32)
        self.txt_email_subject.setPlaceholderText("Email Subject (supports [Name], etc.)")
        self.email_box.body_layout.addWidget(self.txt_email_subject)
        self.txt_email_body = QPlainTextEdit()
        self.txt_email_body.setMinimumHeight(92)
        self.txt_email_body.setPlaceholderText("Dear [Name],\n\nWrite your email message…")
        self.email_box.body_layout.addWidget(self.txt_email_body)
        lay.addWidget(self.email_box)

        # Attachments quick strip
        att_row = QHBoxLayout()
        att_row.addWidget(QLabel("<b>Attachments:</b>"))
        self.lbl_att_count = QLabel("0 attached")
        att_row.addWidget(self.lbl_att_count)
        att_row.addStretch()
        att_row.addWidget(make_button("Add File", icon_name="upload", on_click=self._upload_attachment))
        lay.addLayout(att_row)
        self.lst_attachments = QListWidget()
        self.lst_attachments.setMinimumHeight(64)
        self.lst_attachments.setMaximumHeight(90)
        self.lst_attachments.itemChanged.connect(self._update_att_count)
        lay.addWidget(self.lst_attachments)
        lay.addStretch()

        scroll.setWidget(w)
        outer_lay.addWidget(scroll, 1)
        return outer

    def _step_4_schedule(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        card = Card()
        form = QFormLayout()
        form.setSpacing(14)

        self.chk_schedule = QCheckBox("Schedule for a later date/time")
        self.dt_schedule = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.dt_schedule.setCalendarPopup(True)
        self.dt_schedule.setEnabled(False)
        self.chk_schedule.toggled.connect(self.dt_schedule.setEnabled)
        form.addRow("Schedule:", self.chk_schedule)
        form.addRow("Launch At:", self.dt_schedule)

        em_preset_row = QHBoxLayout()
        self.cmb_em_preset = QComboBox()
        self.cmb_em_preset.setMinimumHeight(32)
        self.cmb_em_preset.addItem("5 – 15 seconds (recommended)", (5, 15))
        self.cmb_em_preset.addItem("15 – 30 seconds", (15, 30))
        self.cmb_em_preset.addItem("30 – 60 seconds", (30, 60))
        self.cmb_em_preset.addItem("1 – 2 minutes (60 to 120 sec)", (60, 120))
        self.cmb_em_preset.addItem("Custom range", None)
        self.cmb_em_preset.currentIndexChanged.connect(self._apply_em_delay_preset)
        em_preset_row.addWidget(self.cmb_em_preset)
        em_preset_row.addStretch()
        form.addRow("Email Pause Preset:", em_preset_row)

        # Configurable break between messages (default 5-15 sec)
        em_delay_row = QHBoxLayout()
        self.spn_em_dmin = QSpinBox()
        self.spn_em_dmin.setRange(0, 900)
        self.spn_em_dmin.setValue(int(get_setting("email_delay_min_sec", "5") or 5))
        self.spn_em_dmin.setSuffix(" sec")
        self.spn_em_dmax = QSpinBox()
        self.spn_em_dmax.setRange(0, 900)
        self.spn_em_dmax.setValue(int(get_setting("email_delay_max_sec", "15") or 15))
        self.spn_em_dmax.setSuffix(" sec")
        em_delay_row.addWidget(self.spn_em_dmin)
        em_delay_row.addWidget(QLabel("to"))
        em_delay_row.addWidget(self.spn_em_dmax)
        em_delay_row.addStretch()
        form.addRow("Email Random Delay:", em_delay_row)

        wa_preset_row = QHBoxLayout()
        self.cmb_wa_preset = QComboBox()
        self.cmb_wa_preset.setMinimumHeight(32)
        self.cmb_wa_preset.addItem("1 – 2 minutes (60 to 120 sec)", (60, 120))
        self.cmb_wa_preset.addItem("1 – 5 minutes (60 to 300 sec)", (60, 300))
        self.cmb_wa_preset.addItem("5 – 15 seconds (fast)", (5, 15))
        self.cmb_wa_preset.addItem("Custom range", None)
        self.cmb_wa_preset.currentIndexChanged.connect(self._apply_wa_delay_preset)
        wa_preset_row.addWidget(self.cmb_wa_preset)
        wa_preset_row.addStretch()
        form.addRow("WhatsApp Pause Preset:", wa_preset_row)

        wa_delay_row = QHBoxLayout()
        self.spn_wa_dmin = QSpinBox()
        self.spn_wa_dmin.setRange(0, 900)
        self.spn_wa_dmin.setValue(int(get_setting("wa_delay_min_sec", "60") or 60))
        self.spn_wa_dmin.setSuffix(" sec")
        self.spn_wa_dmax = QSpinBox()
        self.spn_wa_dmax.setRange(0, 900)
        self.spn_wa_dmax.setValue(int(get_setting("wa_delay_max_sec", "120") or 120))
        self.spn_wa_dmax.setSuffix(" sec")
        wa_delay_row.addWidget(self.spn_wa_dmin)
        wa_delay_row.addWidget(QLabel("to"))
        wa_delay_row.addWidget(self.spn_wa_dmax)
        wa_delay_row.addStretch()
        form.addRow("WhatsApp Delay Between Sends:", wa_delay_row)

        self.spn_retries = QSpinBox()
        self.spn_retries.setRange(0, 5)
        self.spn_retries.setValue(int(get_setting("default_max_retries", "2") or 2))
        form.addRow("Max Retries:", self.spn_retries)

        self.chk_exclude_invalid = QCheckBox("Skip recipients with missing placeholders (never send raw [Name])")
        self.chk_exclude_invalid.setChecked(True)
        form.addRow("Safety:", self.chk_exclude_invalid)

        card.body_layout.addLayout(form)
        lay.addWidget(card)
        lay.addWidget(
            Banner(
                "Email pauses 5–15s by default; WhatsApp pauses 1–2 min (or 1–5 min preset) randomly between sends "
                "to avoid sudden bursts. Note: timing alone cannot guarantee preventing restrictions on unofficial WhatsApp Web usage.",
                variant="info",
            )
        )
        lay.addStretch()
        return w

    def _step_5_preview_and_launch(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(10)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.cf_total = StatCard("Total", "0")
        self.cf_email = StatCard("Email Eligible", "0")
        self.cf_wa = StatCard("WA Eligible", "0")
        self.cf_invalid = StatCard("Invalid", "0")
        self.cf_supp = StatCard("Suppressed", "0")
        for s in (self.cf_total, self.cf_email, self.cf_wa, self.cf_invalid, self.cf_supp):
            row1.addWidget(s)
        lay.addLayout(row1)

        self.banner_validation = Banner("", variant="info")
        lay.addWidget(self.banner_validation)

        top = QHBoxLayout()
        top.addWidget(QLabel("<b>Preview Recipient:</b>"))
        self.cmb_preview_recipient = QComboBox()
        self.cmb_preview_recipient.setMinimumHeight(32)
        self.cmb_preview_recipient.currentIndexChanged.connect(self._render_preview)
        top.addWidget(self.cmb_preview_recipient, 1)
        lay.addLayout(top)

        self.browser_preview = QTextBrowser()
        self.browser_preview.setStyleSheet(
            f"background-color: {Colors.BG_SURFACE}; border: 1px solid {Colors.BORDER}; border-radius: 8px; padding: 12px;"
        )
        lay.addWidget(self.browser_preview, 1)

        self.chk_confirm_auth = QCheckBox(
            "I confirm these recipients have authorized outreach and I want to send real messages."
        )
        lay.addWidget(self.chk_confirm_auth)
        return w

    # ── Helpers ─────────────────────────────────────────────────────────────
    def _load_reference_data(self) -> None:
        with session_scope() as session:
            lists = session.query(ContactList).order_by(ContactList.name.asc()).all()
            self.cmb_list.blockSignals(True)
            self.cmb_list.clear()
            for cl in lists:
                cnt = session.query(Contact).filter(Contact.list_id == cl.id).count()
                self.cmb_list.addItem(f"{cl.name} ({cnt:,} contacts)", cl.id)
            self.cmb_list.blockSignals(False)
            self.banner_no_lists.setVisible(len(lists) == 0)

            wa_tpls = session.query(Template).filter(Template.channel == "whatsapp").order_by(Template.name.asc()).all()
            self.cmb_wa_tpl.clear()
            self.cmb_wa_tpl.addItem("— Load WhatsApp Template —", None)
            for t in wa_tpls:
                self.cmb_wa_tpl.addItem(t.name, (t.id, t.body_text, t.meta_template_name))

            em_tpls = session.query(Template).filter(Template.channel == "email").order_by(Template.name.asc()).all()
            self.cmb_email_tpl.clear()
            self.cmb_email_tpl.addItem("— Load Email Template —", None)
            for t in em_tpls:
                self.cmb_email_tpl.addItem(t.name, (t.id, t.subject, t.body_html, t.body_text))

        self._reload_attachments()
        if self.preselected_list_id:
            idx = self.cmb_list.findData(self.preselected_list_id)
            if idx >= 0:
                self.cmb_list.setCurrentIndex(idx)
        self._on_list_changed()

    def _reload_attachments(self) -> None:
        checked = set(self._selected_attachment_ids())
        self.lst_attachments.blockSignals(True)
        self.lst_attachments.clear()
        with session_scope() as session:
            for att in session.query(Attachment).order_by(Attachment.created_at.desc()).all():
                item = QListWidgetItem(f"{att.original_name} ({format_file_size(att.size_bytes)})")
                item.setData(Qt.ItemDataRole.UserRole, att.id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if att.id in checked else Qt.CheckState.Unchecked)
                self.lst_attachments.addItem(item)
        self.lst_attachments.blockSignals(False)
        self._update_att_count()

    def _update_att_count(self) -> None:
        self.lbl_att_count.setText(f"{len(self._selected_attachment_ids())} attached")

    def _selected_attachment_ids(self) -> List[int]:
        out = []
        for i in range(self.lst_attachments.count()):
            it = self.lst_attachments.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                out.append(int(it.data(Qt.ItemDataRole.UserRole)))
        return out

    def _upload_attachment(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Attach Files", "", "Supported (*.pdf *.docx *.doc *.txt *.jpg *.jpeg *.png)"
        )
        if not files:
            return
        with session_scope() as session:
            for fp in files:
                try:
                    store_attachment(session, fp)
                except Exception as exc:
                    QMessageBox.warning(self, "Attachment Rejected", f"{Path(fp).name}: {exc}")
        self._reload_attachments()

    def _on_list_changed(self) -> None:
        lid = self.cmb_list.currentData()
        self._contacts_cache.clear()
        self._columns_cache.clear()
        if not lid:
            self.lbl_list_summary.setText("No list selected.")
            return
        with session_scope() as session:
            cl = session.get(ContactList, int(lid))
            if not cl:
                return
            contacts = session.query(Contact).filter(Contact.list_id == cl.id).order_by(Contact.id.asc()).all()
            self._columns_cache = cl.detected_columns
            for c in contacts:
                self._contacts_cache.append(c.to_merge_dict())
            em_ok = sum(1 for c in contacts if c.email_valid and c.email_consent and not c.email_opted_out)
            wa_ok = sum(1 for c in contacts if c.phone_valid and c.whatsapp_consent and not c.whatsapp_opted_out)
            self.lbl_list_summary.setText(f"{len(contacts):,} total  ·  {em_ok:,} email eligible  ·  {wa_ok:,} WhatsApp eligible")
        self._rebuild_field_chips()

    def _rebuild_field_chips(self) -> None:
        while self.fields_row.count():
            it = self.fields_row.takeAt(0)
            widget = it.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        for f in get_available_field_names(self._columns_cache):
            tok = f"[{f}]"
            btn = make_button(tok, variant="chip", on_click=lambda _=False, t=tok: self._insert_chip(t))
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            btn.setFixedHeight(26)
            self.fields_row.addWidget(btn)
        self.fields_row.addStretch()

    def _insert_chip(self, token: str) -> None:
        if self.txt_wa_body.hasFocus() or (self._channel_mode() == "whatsapp"):
            self.txt_wa_body.insertPlainText(token)
        elif self.txt_email_subject.hasFocus():
            self.txt_email_subject.insert(token)
        else:
            self.txt_email_body.insertPlainText(token)

    def _on_wa_tpl_selected(self) -> None:
        d = self.cmb_wa_tpl.currentData()
        if d:
            _tid, body, meta = d
            self.txt_wa_body.setPlainText(body or "")
            self.txt_wa_meta_name.setText(meta or "")

    def _on_email_tpl_selected(self) -> None:
        d = self.cmb_email_tpl.currentData()
        if d:
            _tid, subj, bhtml, btxt = d
            self.txt_email_subject.setText(subj or "")
            self.txt_email_body.setPlainText(btxt or html_to_plain_text(bhtml or ""))

    def _apply_em_delay_preset(self) -> None:
        val = self.cmb_em_preset.currentData()
        if val is not None:
            d_min, d_max = val
            self.spn_em_dmin.setValue(d_min)
            self.spn_em_dmax.setValue(d_max)

    def _apply_wa_delay_preset(self) -> None:
        val = self.cmb_wa_preset.currentData()
        if val is not None:
            d_min, d_max = val
            self.spn_wa_dmin.setValue(d_min)
            self.spn_wa_dmax.setValue(d_max)

    def _channel_mode(self) -> str:
        if self.rb_email.isChecked():
            return "email"
        if self.rb_wa.isChecked():
            return "whatsapp"
        return "both"

    def _populate_summary_and_preview(self) -> None:
        lid = self.cmb_list.currentData()
        mode = self._channel_mode()
        total = em_ok = wa_ok = supp = invalid = 0
        if lid:
            with session_scope() as session:
                sup_e = {s.identifier.lower() for s in session.query(SuppressionEntry).filter(SuppressionEntry.channel.in_(("email", "both"))).all()}
                sup_w = {s.identifier for s in session.query(SuppressionEntry).filter(SuppressionEntry.channel.in_(("whatsapp", "both"))).all()}
                for c in session.query(Contact).filter(Contact.list_id == int(lid)).all():
                    total += 1
                    e_sup = c.email_opted_out or not c.email_consent or (c.email and c.email.lower() in sup_e)
                    w_sup = c.whatsapp_opted_out or not c.whatsapp_consent or (c.phone_e164 in sup_w)
                    if mode in ("email", "both"):
                        if e_sup:
                            supp += 1
                        elif c.email_valid:
                            em_ok += 1
                        else:
                            invalid += 1
                    if mode in ("whatsapp", "both"):
                        if w_sup:
                            supp += 1
                        elif c.phone_valid:
                            wa_ok += 1
                        else:
                            invalid += 1
        self.cf_total.set_value(f"{total:,}")
        self.cf_email.set_value(f"{em_ok:,}")
        self.cf_wa.set_value(f"{wa_ok:,}")
        self.cf_invalid.set_value(f"{invalid:,}")
        self.cf_supp.set_value(f"{supp:,}")

        tpls = []
        if mode in ("whatsapp", "both"):
            tpls.append(self.txt_wa_body.toPlainText())
        if mode in ("email", "both"):
            tpls.extend([self.txt_email_subject.text(), self.txt_email_body.toPlainText()])
        rep = validate_template_for_recipients(tpls, self._columns_cache, self._contacts_cache)
        if rep.unknown_placeholders:
            self.banner_validation.set_content(f"Unknown placeholder(s): {', '.join(rep.unknown_placeholders)}", variant="danger")
        elif rep.has_warnings:
            self.banner_validation.set_content(f"{len(rep.invalid_recipient_indices)} recipient(s) missing optional field values.", variant="warning")
        else:
            self.banner_validation.set_content("All placeholders resolve cleanly for eligible recipients.", variant="success")

        self.cmb_preview_recipient.blockSignals(True)
        self.cmb_preview_recipient.clear()
        for i, rec in enumerate(self._contacts_cache[:100]):
            self.cmb_preview_recipient.addItem(rec.get("Name") or rec.get("Email") or f"Row {i + 1}", i)
        self.cmb_preview_recipient.blockSignals(False)
        self._render_preview()

    def _render_preview(self) -> None:
        if not self._contacts_cache:
            self.browser_preview.setHtml("<p>No contacts in selected list.</p>")
            return
        idx = int(self.cmb_preview_recipient.currentData() or 0)
        rec = self._contacts_cache[idx]
        mode = self._channel_mode()
        parts = []
        if mode in ("whatsapp", "both"):
            wa_t, _ = render_template(self.txt_wa_body.toPlainText(), rec)
            parts.append(
                f"<div style='background:#ECFDF5; border:1px solid #A7F3D0; border-radius:7px; padding:10px; margin-bottom:10px;'>"
                f"<b style='color:#047857;'>WhatsApp → {rec.get('Phone','')}</b><br/>{wa_t.replace(chr(10),'<br/>')}</div>"
            )
        if mode in ("email", "both"):
            subj, _ = render_template(self.txt_email_subject.text(), rec)
            body, _ = render_template(self.txt_email_body.toPlainText(), rec, is_html=True)
            parts.append(
                f"<div style='background:#FFFFFF; border:1px solid #BFDBFE; border-radius:7px; padding:10px;'>"
                f"<b style='color:#1D4ED8;'>Email → {rec.get('Email','')}</b><br/>"
                f"<b>Subject:</b> {subj}<hr/>{body.replace(chr(10),'<br/>')}</div>"
            )
        self.browser_preview.setHtml("".join(parts))

    def _go_to_step(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        self.lbl_step_header.setText(f"Step {idx + 1} of 5 — {STEP_TITLES[idx]}")
        subs = [
            "Name your campaign and choose your imported Excel contact list.",
            "Choose channels and which connected email account to send from.",
            "Write personalized messages (using [Name], etc.) and attach files.",
            "Set send speed and optional launch schedule.",
            "Review real recipient previews and confirm launch.",
        ]
        self.lbl_step_sub.setText(subs[idx])
        for i, lbl in enumerate(self.step_labels):
            if i == idx:
                lbl.setStyleSheet(
                    f"background-color: {Colors.PRIMARY_SOFT}; color: {Colors.PRIMARY}; "
                    f"font-weight: 600; padding: 8px 10px; border-radius: 6px; font-size: 12px;"
                )
            else:
                lbl.setStyleSheet(f"color: {Colors.TEXT_PRIMARY if i < idx else Colors.TEXT_MUTED}; padding: 8px 10px; border-radius: 6px; font-size: 12px;")

        mode = self._channel_mode()
        self.wa_box.setVisible(mode in ("whatsapp", "both"))
        self.email_box.setVisible(mode in ("email", "both"))
        if idx == 4:
            self._populate_summary_and_preview()
        self.btn_back.setVisible(idx > 0)
        self.btn_save_draft.setVisible(idx == 4)
        self.btn_next.setText("Launch Campaign" if idx == 4 else "Continue")

    def _go_back(self) -> None:
        if self.stack.currentIndex() > 0:
            self._go_to_step(self.stack.currentIndex() - 1)

    def _go_next(self) -> None:
        cur = self.stack.currentIndex()
        if cur == 0:
            if not self.txt_name.text().strip():
                QMessageBox.warning(self, "Name Required", "Please enter a campaign name.")
                return
            if not self.cmb_list.currentData():
                QMessageBox.warning(self, "List Required", "Please import and select a contact list first.")
                return
        elif cur == 2:
            mode = self._channel_mode()
            if mode in ("whatsapp", "both") and not self.txt_wa_body.toPlainText().strip() and not self.txt_wa_meta_name.text().strip():
                QMessageBox.warning(self, "WhatsApp Message Required", "Please enter a WhatsApp message.")
                return
            if mode in ("email", "both") and (not self.txt_email_subject.text().strip() or not self.txt_email_body.toPlainText().strip()):
                QMessageBox.warning(self, "Email Required", "Please enter both an Email Subject and Body.")
                return
        if cur < 4:
            self._go_to_step(cur + 1)
        else:
            self._finalize(launch=True)

    def _finalize(self, launch: bool) -> None:
        if launch and not self.chk_confirm_auth.isChecked():
            QMessageBox.warning(self, "Confirmation Required", "Please check the confirmation box before launching.")
            return
        mode = self._channel_mode()
        plain = self.txt_email_body.toPlainText().strip()
        html_body = "<p>" + plain.replace("\n\n", "</p><p>").replace("\n", "<br/>") + "</p>" if plain else ""
        wa_tpl = self.cmb_wa_tpl.currentData()
        em_tpl = self.cmb_email_tpl.currentData()
        sched_dt = self.dt_schedule.dateTime().toPython().replace(tzinfo=timezone.utc) if self.chk_schedule.isChecked() else None

        em_min = self.spn_em_dmin.value()
        em_max = max(em_min, self.spn_em_dmax.value())
        wa_min = self.spn_wa_dmin.value()
        wa_max = max(wa_min, self.spn_wa_dmax.value())
        set_setting("email_delay_min_sec", str(em_min))
        set_setting("email_delay_max_sec", str(em_max))
        set_setting("wa_delay_min_sec", str(wa_min))
        set_setting("wa_delay_max_sec", str(wa_max))

        with session_scope() as session:
            c = Campaign(
                name=self.txt_name.text().strip(),
                description=self.txt_desc.toPlainText().strip(),
                list_id=int(self.cmb_list.currentData()),
                channel_mode=mode,
                channel_order=str(self.cmb_order.currentData()),
                execution_mode=str(self.cmb_wa_method.currentData() or "live_wa_web"),
                email_provider=str(self.cmb_email_provider.currentData()),
                wa_template_id=wa_tpl[0] if wa_tpl else None,
                wa_body=self.txt_wa_body.toPlainText().strip(),
                wa_meta_template_name=self.txt_wa_meta_name.text().strip(),
                email_template_id=em_tpl[0] if em_tpl else None,
                email_subject=self.txt_email_subject.text().strip(),
                email_body_html=html_body,
                email_body_text=plain,
                attachment_ids_json=json.dumps(self._selected_attachment_ids()),
                email_rate_per_minute=1,
                wa_rate_per_minute=1,
                max_retries=self.spn_retries.value(),
                exclude_invalid_placeholders=self.chk_exclude_invalid.isChecked(),
                scheduled_at=sched_dt,
                status="scheduled" if (launch and sched_dt) else "draft",
            )
            session.add(c)
            session.flush()
            self.created_campaign_id = c.id

        prepare_campaign_recipients(self.created_campaign_id)
        log_activity(f"Campaign '{self.txt_name.text().strip()}' created.", level="info", category="campaign", campaign_id=self.created_campaign_id)
        set_setting("default_wa_provider", "wa_web" if self.cmb_wa_method.currentData() == "live_wa_web" else "cloud_api")
        self.launch_immediately = launch and sched_dt is None
        self.launch_wa_web_queue = launch and sched_dt is None and mode in ("whatsapp", "both") and self.cmb_wa_method.currentData() == "live_wa_web"
        self.accept()
