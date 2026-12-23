"""Unified Settings & Accounts Page — WhatsApp (QR Web + Cloud API), Email (SMTP + OAuth), Backup."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from counselreach import APP_NAME, APP_PUBLISHER, APP_VERSION
from counselreach.config import (
    get_backups_dir,
    get_database_path,
    get_logs_dir,
    get_user_data_dir,
    open_path_in_file_manager,
)
from counselreach.core.database import (
    backup_database,
    get_schema_version,
    get_setting,
    log_activity,
    restore_database,
    session_scope,
    set_setting,
)
from counselreach.core.integrations.gmail_api import (
    SECRET_GMAIL_TOKEN,
    GmailAPIProvider,
)
from counselreach.core.integrations.ms_graph import (
    SECRET_MS_GRAPH_CACHE,
    MicrosoftGraphProvider,
)
from counselreach.core.integrations.smtp_provider import (
    SECRET_SMTP_PASSWORD,
    SMTP_PRESETS,
    SMTPProvider,
)
from counselreach.core.integrations.whatsapp_cloud import (
    SECRET_WA_ACCESS_TOKEN,
    WhatsAppCloudProvider,
)
from counselreach.core.models import Template
from counselreach.core.security import delete_secret, has_secret, set_secret
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import (
    Banner,
    Card,
    SectionHeader,
    StatusBadge,
    confirm_action,
    make_button,
    show_toast,
)
from counselreach.ui.widgets_wa_web import WhatsAppWebWidget


def _open_folder(path: Path) -> None:
    open_path_in_file_manager(path)


class SettingsAccountsPage(QWidget):
    """Simple, clean 3-tab hub: WhatsApp Accounts, Email Accounts, and App Settings."""

    def __init__(self, *, on_profile_changed: Optional[Callable[[], None]] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._on_profile_changed = on_profile_changed
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(12)
        self._main_lay = lay

        self._page_header = SectionHeader(
            "Settings & Accounts",
            "Connect WhatsApp (QR Web or Cloud API), Email (App Password or Google/Microsoft Sign-In), and manage backups.",
        )
        lay.addWidget(self._page_header)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_whatsapp_tab(), "WhatsApp (QR Code && API)")
        self.tabs.addTab(self._build_email_tab(), "Email Login")
        self.tabs.addTab(self._build_general_tab(), "Settings && Backup")
        lay.addWidget(self.tabs, 1)

    def _build_whatsapp_tab(self) -> QWidget:
        outer = QWidget()
        lay = QVBoxLayout(outer)
        lay.setContentsMargins(12, 12, 12, 12)
        self._wa_outer_lay = lay
        self.wa_sub_tabs = QTabWidget()
        sub_tabs = self.wa_sub_tabs

        # Sub-tab 1: QR Code WhatsApp Web
        qr_wrap = QWidget()
        ql = QVBoxLayout(qr_wrap)
        ql.setContentsMargins(10, 10, 10, 10)
        self._qr_wrap_lay = ql
        self.wa_web = WhatsAppWebWidget()
        self.wa_web.focus_mode_changed.connect(self._apply_focus_chrome)
        ql.addWidget(self.wa_web)
        sub_tabs.addTab(qr_wrap, "QR Code Login (WhatsApp Web)")

        # Sub-tab 2: Official Meta Cloud API
        api_scroll = QScrollArea()
        api_scroll.setWidgetResizable(True)
        api_w = QWidget()
        al = QVBoxLayout(api_w)
        al.setContentsMargins(10, 12, 10, 12)
        al.setSpacing(12)

        wa_card = Card()
        hdr = QHBoxLayout()
        hdr.addWidget(SectionHeader("Official Meta WhatsApp Business Cloud API", "Recommended & policy-safe for high-volume business outreach (zero ban risk)."), 1)
        self.badge_wa_api = StatusBadge("Not Configured", "neutral")
        hdr.addWidget(self.badge_wa_api)
        wa_card.body_layout.addLayout(hdr)

        form = QFormLayout()
        form.setSpacing(10)
        self.txt_wa_phone_id = QLineEdit()
        self.txt_wa_phone_id.setPlaceholderText("Meta Phone Number ID")
        self.txt_wa_waba_id = QLineEdit()
        self.txt_wa_waba_id.setPlaceholderText("WhatsApp Business Account ID (for template sync)")
        self.txt_wa_token = QLineEdit()
        self.txt_wa_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_wa_token.setPlaceholderText("Permanent System User Access Token (saved securely)")
        form.addRow("Phone Number ID:", self.txt_wa_phone_id)
        form.addRow("WABA ID:", self.txt_wa_waba_id)
        form.addRow("Access Token:", self.txt_wa_token)
        wa_card.body_layout.addLayout(form)

        btns = QHBoxLayout()
        btns.addWidget(make_button("Save && Connect", variant="primary", on_click=self._save_wa_api))
        btns.addWidget(make_button("Test Connection", icon_name="check-circle", on_click=self._test_wa_api))
        btns.addWidget(make_button("Sync Templates", icon_name="refresh", on_click=self._sync_wa_templates))
        btns.addStretch()
        btns.addWidget(make_button("Clear Token", variant="danger-soft", on_click=self._clear_wa_api))
        wa_card.body_layout.addLayout(btns)
        al.addWidget(wa_card)
        al.addStretch()
        api_scroll.setWidget(api_w)
        sub_tabs.addTab(api_scroll, "Official Cloud API (Safe Bulk)")

        lay.addWidget(sub_tabs)
        return outer

    def _build_email_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(14)

        # Default Email method
        def_card = Card(padding=14, spacing=8)
        drow = QHBoxLayout()
        drow.addWidget(QLabel("<b>Default Email Sender:</b>"))
        self.cmb_default_email = QComboBox()
        self.cmb_default_email.setMinimumHeight(34)
        self.cmb_default_email.addItem("Email + App Password (SMTP — Simplest)", "smtp")
        self.cmb_default_email.addItem("Google Sign-In (Gmail API OAuth)", "gmail")
        self.cmb_default_email.addItem("Microsoft Sign-In (Outlook / M365)", "ms_graph")
        self.cmb_default_email.currentIndexChanged.connect(
            lambda: set_setting("default_email_provider", str(self.cmb_default_email.currentData()))
        )
        drow.addWidget(self.cmb_default_email)
        drow.addStretch()
        def_card.body_layout.addLayout(drow)
        lay.addWidget(def_card)

        # ── 1. Simple Email + App Password (SMTP) ─────────────────────────
        smtp_card = Card()
        shdr = QHBoxLayout()
        shdr.addWidget(SectionHeader("Option 1: Email + App Password (Quickest Login)", "No Google Cloud project needed. Works with Gmail, Outlook, Zoho, or custom SMTP."), 1)
        self.badge_smtp = StatusBadge("Not Connected", "neutral")
        shdr.addWidget(self.badge_smtp)
        smtp_card.body_layout.addLayout(shdr)

        sform = QFormLayout()
        sform.setSpacing(10)
        self.cmb_smtp_preset = QComboBox()
        self.cmb_smtp_preset.addItems(list(SMTP_PRESETS.keys()))
        self.cmb_smtp_preset.currentTextChanged.connect(self._apply_smtp_preset)
        self.txt_smtp_email = QLineEdit()
        self.txt_smtp_email.setPlaceholderText("yourname@gmail.com")
        self.txt_smtp_pass = QLineEdit()
        self.txt_smtp_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_smtp_pass.setPlaceholderText("16-character App Password (stored securely in Windows Credential Manager)")
        self.txt_smtp_host = QLineEdit("smtp.gmail.com")
        self.spn_smtp_port = QSpinBox()
        self.spn_smtp_port.setRange(1, 65535)
        self.spn_smtp_port.setValue(587)
        sform.addRow("Provider:", self.cmb_smtp_preset)
        sform.addRow("Email Address:", self.txt_smtp_email)
        sform.addRow("App Password:", self.txt_smtp_pass)
        sform.addRow("SMTP Host:", self.txt_smtp_host)
        sform.addRow("SMTP Port:", self.spn_smtp_port)
        smtp_card.body_layout.addLayout(sform)

        sbtns = QHBoxLayout()
        sbtns.addWidget(make_button("Save && Test Login", variant="primary", icon_name="check-circle", on_click=self._save_test_smtp))
        sbtns.addStretch()
        sbtns.addWidget(make_button("Disconnect", variant="danger-soft", on_click=self._clear_smtp))
        smtp_card.body_layout.addLayout(sbtns)
        smtp_card.body_layout.addWidget(
            Banner("For Gmail: Google Account → Security → 2-Step Verification → App Passwords → generate a password and paste it above.", variant="info")
        )
        lay.addWidget(smtp_card)

        # ── 2. One-Click Google Sign-In (OAuth 2.0) ───────────────────────
        gm_card = Card()
        ghdr = QHBoxLayout()
        ghdr.addWidget(SectionHeader("Option 2: Sign in with Google (One-Click OAuth)", "Opens your browser to authorize Gmail safely with no password stored."), 1)
        self.badge_gm = StatusBadge("Not Connected", "neutral")
        ghdr.addWidget(self.badge_gm)
        gm_card.body_layout.addLayout(ghdr)

        gbtns = QHBoxLayout()
        gbtns.addWidget(make_button("Upload Google client_secret.json", icon_name="upload", on_click=self._upload_gmail_json))
        gbtns.addWidget(make_button("Sign in with Google", variant="primary", icon_name="shield", on_click=self._auth_gmail))
        gbtns.addWidget(make_button("Test", icon_name="check-circle", on_click=self._test_gmail))
        gbtns.addStretch()
        gbtns.addWidget(make_button("Disconnect", variant="danger-soft", on_click=self._disconnect_gmail))
        gm_card.body_layout.addLayout(gbtns)
        lay.addWidget(gm_card)

        # ── 3. One-Click Microsoft Sign-In (OAuth 2.0) ────────────────────
        ms_card = Card()
        mhdr = QHBoxLayout()
        mhdr.addWidget(SectionHeader("Option 3: Sign in with Microsoft 365 / Outlook", "Uses official Microsoft OAuth 2.0 browser sign-in."), 1)
        self.badge_ms = StatusBadge("Not Connected", "neutral")
        mhdr.addWidget(self.badge_ms)
        ms_card.body_layout.addLayout(mhdr)

        mform = QFormLayout()
        mform.setSpacing(8)
        self.txt_ms_client = QLineEdit()
        self.txt_ms_client.setPlaceholderText("Azure App Client ID (one-time setup)")
        self.txt_ms_tenant = QLineEdit("common")
        mform.addRow("Client ID:", self.txt_ms_client)
        mform.addRow("Tenant ID:", self.txt_ms_tenant)
        ms_card.body_layout.addLayout(mform)

        mbtns = QHBoxLayout()
        mbtns.addWidget(make_button("Sign in with Microsoft", variant="primary", icon_name="shield", on_click=self._auth_ms))
        mbtns.addWidget(make_button("Test", icon_name="check-circle", on_click=self._test_ms))
        mbtns.addStretch()
        mbtns.addWidget(make_button("Disconnect", variant="danger-soft", on_click=self._disconnect_ms))
        ms_card.body_layout.addLayout(mbtns)
        lay.addWidget(ms_card)

        lay.addStretch()
        scroll.setWidget(w)
        return scroll

    def _build_general_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(14)

        prof_card = Card()
        prof_card.body_layout.addWidget(SectionHeader("Sender & Organization Profile", "Shown on outgoing emails and app header."))
        pform = QFormLayout()
        pform.setSpacing(10)
        self.txt_org = QLineEdit()
        self.txt_sender = QLineEdit()
        self.txt_profile_name = QLineEdit()
        self.txt_country = QLineEdit()
        self.txt_country.setMaxLength(4)
        em_drow = QHBoxLayout()
        self.spn_em_dmin = QSpinBox()
        self.spn_em_dmin.setRange(0, 900)
        self.spn_em_dmin.setSuffix(" sec")
        self.spn_em_dmax = QSpinBox()
        self.spn_em_dmax.setRange(0, 900)
        self.spn_em_dmax.setSuffix(" sec")
        em_drow.addWidget(self.spn_em_dmin)
        em_drow.addWidget(QLabel("to"))
        em_drow.addWidget(self.spn_em_dmax)
        em_drow.addStretch()
        wa_drow = QHBoxLayout()
        self.spn_wa_dmin = QSpinBox()
        self.spn_wa_dmin.setRange(0, 900)
        self.spn_wa_dmin.setSuffix(" sec")
        self.spn_wa_dmax = QSpinBox()
        self.spn_wa_dmax.setRange(0, 900)
        self.spn_wa_dmax.setSuffix(" sec")
        wa_drow.addWidget(self.spn_wa_dmin)
        wa_drow.addWidget(QLabel("to"))
        wa_drow.addWidget(self.spn_wa_dmax)
        wa_drow.addStretch()
        pform.addRow("Organization:", self.txt_org)
        pform.addRow("Sender Name:", self.txt_sender)
        pform.addRow("Header Display Name:", self.txt_profile_name)
        pform.addRow("Default Country Code:", self.txt_country)
        pform.addRow("Email Random Delay:", em_drow)
        pform.addRow("WhatsApp Random Delay:", wa_drow)
        prof_card.body_layout.addLayout(pform)
        srow = QHBoxLayout()
        srow.addStretch()
        srow.addWidget(make_button("Save Settings", variant="primary", icon_name="check", on_click=self._save_general))
        prof_card.body_layout.addLayout(srow)
        lay.addWidget(prof_card)

        db_card = Card()
        db_card.body_layout.addWidget(SectionHeader("Data & Backup", "All data stays safely outside the installation folder."))
        self.lbl_paths = QLabel("")
        self.lbl_paths.setWordWrap(True)
        self.lbl_paths.setStyleSheet(f"font-size: 12px; color: {Colors.TEXT_SECONDARY}; line-height: 1.5;")
        db_card.body_layout.addWidget(self.lbl_paths)

        db_btns = QHBoxLayout()
        db_btns.addWidget(make_button("Backup Database", variant="primary", icon_name="database", on_click=self._backup))
        db_btns.addWidget(make_button("Restore Backup", icon_name="refresh", on_click=self._restore))
        db_btns.addWidget(make_button("Open Data Folder", icon_name="folder", on_click=lambda: _open_folder(get_user_data_dir())))
        db_btns.addWidget(make_button("Open Logs Folder", icon_name="folder", on_click=lambda: _open_folder(get_logs_dir())))
        db_btns.addStretch()
        db_card.body_layout.addLayout(db_btns)
        lay.addWidget(db_card)

        about_card = Card()
        about_card.body_layout.addWidget(SectionHeader(APP_NAME, f"Version {APP_VERSION} · {APP_PUBLISHER}"))
        about_card.body_layout.addWidget(
            QLabel("Simple, real WhatsApp & Email bulk messenger with Excel personalization and secure credential storage.")
        )
        lay.addWidget(about_card)
        lay.addStretch()
        scroll.setWidget(w)
        return scroll

    def _apply_focus_chrome(self, enabled: bool) -> None:
        self._page_header.setVisible(not enabled)
        self.tabs.tabBar().setVisible(not enabled)
        self.wa_sub_tabs.tabBar().setVisible(not enabled)
        if enabled:
            self._main_lay.setContentsMargins(6, 6, 6, 6)
            self._main_lay.setSpacing(0)
            self._wa_outer_lay.setContentsMargins(0, 0, 0, 0)
            self._qr_wrap_lay.setContentsMargins(0, 0, 0, 0)
        else:
            self._main_lay.setContentsMargins(24, 18, 24, 18)
            self._main_lay.setSpacing(12)
            self._wa_outer_lay.setContentsMargins(12, 12, 12, 12)
            self._qr_wrap_lay.setContentsMargins(10, 10, 10, 10)

    def open_whatsapp_qr_tab(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.wa_web.load_whatsapp_web()

    def open_wa_campaign_queue(self, campaign_id: int) -> None:
        self.tabs.setCurrentIndex(0)
        self.wa_web.load_campaign_queue(campaign_id)

    def refresh(self) -> None:
        # WhatsApp Cloud API
        self.txt_wa_phone_id.setText(get_setting("wa_phone_number_id"))
        self.txt_wa_waba_id.setText(get_setting("wa_business_account_id"))
        wa_has = has_secret(SECRET_WA_ACCESS_TOKEN)
        self.badge_wa_api.set_variant("connected" if (wa_has and self.txt_wa_phone_id.text().strip()) else "neutral", "Configured" if wa_has else "Not Configured")

        # Email defaults & SMTP
        def_ep = get_setting("default_email_provider", "smtp")
        self.cmb_default_email.blockSignals(True)
        idx = self.cmb_default_email.findData(def_ep)
        if idx >= 0:
            self.cmb_default_email.setCurrentIndex(idx)
        self.cmb_default_email.blockSignals(False)

        self.txt_smtp_email.setText(get_setting("smtp_email"))
        self.txt_smtp_host.setText(get_setting("smtp_host", "smtp.gmail.com"))
        self.spn_smtp_port.setValue(int(get_setting("smtp_port", "587") or 587))
        smtp_ok = bool(get_setting("smtp_email") and has_secret(SECRET_SMTP_PASSWORD))
        self.badge_smtp.set_variant("connected" if smtp_ok else "neutral", get_setting("smtp_email") if smtp_ok else "Not Connected")

        gm_email = get_setting("gmail_sender_email")
        self.badge_gm.set_variant("connected" if has_secret(SECRET_GMAIL_TOKEN) else "neutral", gm_email or ("Connected" if has_secret(SECRET_GMAIL_TOKEN) else "Not Connected"))

        self.txt_ms_client.setText(get_setting("ms_graph_client_id"))
        self.txt_ms_tenant.setText(get_setting("ms_graph_tenant_id", "common"))
        ms_email = get_setting("ms_graph_sender_email")
        self.badge_ms.set_variant("connected" if has_secret(SECRET_MS_GRAPH_CACHE) else "neutral", ms_email or ("Connected" if has_secret(SECRET_MS_GRAPH_CACHE) else "Not Connected"))

        # General
        self.txt_org.setText(get_setting("org_name", "Apaka Legal"))
        self.txt_sender.setText(get_setting("sender_display_name", "Apaka Legal Team"))
        self.txt_profile_name.setText(get_setting("profile_name", "Admin"))
        self.txt_country.setText(get_setting("default_country_code", "IN"))
        self.spn_em_dmin.setValue(int(get_setting("email_delay_min_sec", "5") or 5))
        self.spn_em_dmax.setValue(int(get_setting("email_delay_max_sec", "15") or 15))
        self.spn_wa_dmin.setValue(int(get_setting("wa_delay_min_sec", "60") or 60))
        self.spn_wa_dmax.setValue(int(get_setting("wa_delay_max_sec", "120") or 120))
        self.lbl_paths.setText(
            f"<b>Data Folder:</b> {get_user_data_dir()}<br/>"
            f"<b>Database:</b> {get_database_path()}<br/>"
            f"<b>Backups:</b> {get_backups_dir()}<br/>"
            f"<b>Schema Revision:</b> {get_schema_version()}"
        )

    # ── Handlers ────────────────────────────────────────────────────────────
    def _apply_smtp_preset(self, name: str) -> None:
        host, port, _sec = SMTP_PRESETS.get(name, ("", 587, "starttls"))
        if host:
            self.txt_smtp_host.setText(host)
        self.spn_smtp_port.setValue(port)

    def _save_test_smtp(self) -> None:
        host = self.txt_smtp_host.text().strip()
        port = self.spn_smtp_port.value()
        email = self.txt_smtp_email.text().strip()
        pw = self.txt_smtp_pass.text().strip()
        set_setting("smtp_host", host)
        set_setting("smtp_port", str(port))
        set_setting("smtp_security", "ssl" if port == 465 else "starttls")
        set_setting("smtp_email", email)
        if pw:
            set_secret(SECRET_SMTP_PASSWORD, pw)
            self.txt_smtp_pass.clear()
        status = SMTPProvider().test_connection()
        if status.connected:
            self.badge_smtp.set_variant("connected", email)
            show_toast(self, f"Email connected: {email}", "success")
            log_activity(f"SMTP connected for {email}", level="success", category="account", channel="email")
        else:
            self.badge_smtp.set_variant("error", "Error")
            QMessageBox.warning(self, "Email Login Failed", status.details)

    def _clear_smtp(self) -> None:
        delete_secret(SECRET_SMTP_PASSWORD)
        set_setting("smtp_email", "")
        show_toast(self, "SMTP credentials cleared.", "info")
        self.refresh()

    def _save_wa_api(self) -> None:
        set_setting("wa_phone_number_id", self.txt_wa_phone_id.text().strip())
        set_setting("wa_business_account_id", self.txt_wa_waba_id.text().strip())
        tok = self.txt_wa_token.text().strip()
        if tok:
            set_secret(SECRET_WA_ACCESS_TOKEN, tok)
            self.txt_wa_token.clear()
        show_toast(self, "WhatsApp Cloud API credentials saved securely.", "success")
        self.refresh()

    def _clear_wa_api(self) -> None:
        delete_secret(SECRET_WA_ACCESS_TOKEN)
        show_toast(self, "WhatsApp Cloud API token removed.", "info")
        self.refresh()

    def _test_wa_api(self) -> None:
        status = WhatsAppCloudProvider(
            phone_number_id=self.txt_wa_phone_id.text().strip(),
            business_account_id=self.txt_wa_waba_id.text().strip(),
            access_token=self.txt_wa_token.text().strip() or None,
        ).test_connection()
        if status.connected:
            self.badge_wa_api.set_variant("connected", "Connected")
            QMessageBox.information(self, "WhatsApp Connected", f"{status.account_label}\n{status.details}")
        else:
            self.badge_wa_api.set_variant("error", "Error")
            QMessageBox.warning(self, "WhatsApp Connection Failed", status.details)

    def _sync_wa_templates(self) -> None:
        try:
            tpls = WhatsAppCloudProvider(
                phone_number_id=self.txt_wa_phone_id.text().strip(),
                business_account_id=self.txt_wa_waba_id.text().strip(),
                access_token=self.txt_wa_token.text().strip() or None,
            ).sync_templates()
            added = 0
            with session_scope() as session:
                for item in tpls:
                    mname = item.get("name", "")
                    if not mname:
                        continue
                    body_text = next((c.get("text", "") for c in item.get("components", []) if c.get("type") == "BODY"), "")
                    existing = session.query(Template).filter(Template.meta_template_name == mname).first()
                    if existing:
                        existing.meta_status = item.get("status", "")
                        existing.meta_language = item.get("language", "en_US")
                        if body_text:
                            existing.body_text = body_text
                    else:
                        session.add(
                            Template(
                                name=mname.replace("_", " ").title(),
                                channel="whatsapp",
                                category=item.get("category", "Meta"),
                                body_text=body_text,
                                meta_template_name=mname,
                                meta_language=item.get("language", "en_US"),
                                meta_status=item.get("status", ""),
                                meta_variables_json=json.dumps([]),
                            )
                        )
                        added += 1
            show_toast(self, f"Synced {len(tpls)} Meta template(s) ({added} new).", "success")
        except Exception as exc:
            QMessageBox.warning(self, "Sync Failed", str(exc))

    def _upload_gmail_json(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Select Google OAuth client_secret.json", "", "JSON Files (*.json)")
        if not fp:
            return
        try:
            GmailAPIProvider().save_client_secrets_file(fp)
            show_toast(self, "Google client_secret.json saved. Now click 'Sign in with Google'.", "success")
        except Exception as exc:
            QMessageBox.critical(self, "Invalid File", str(exc))

    def _auth_gmail(self) -> None:
        status = GmailAPIProvider().authorize_interactive()
        if status.connected:
            show_toast(self, f"Signed in as {status.account_label}", "success")
        else:
            QMessageBox.warning(self, "Google Sign-In", status.details)
        self.refresh()

    def _test_gmail(self) -> None:
        status = GmailAPIProvider().test_connection()
        if status.connected:
            QMessageBox.information(self, "Gmail Connected", status.details)
        else:
            QMessageBox.warning(self, "Gmail Not Connected", status.details)

    def _disconnect_gmail(self) -> None:
        GmailAPIProvider().disconnect()
        show_toast(self, "Google account disconnected.", "info")
        self.refresh()

    def _auth_ms(self) -> None:
        set_setting("ms_graph_client_id", self.txt_ms_client.text().strip())
        set_setting("ms_graph_tenant_id", self.txt_ms_tenant.text().strip() or "common")
        status = MicrosoftGraphProvider().authorize_interactive()
        if status.connected:
            show_toast(self, f"Signed in as {status.account_label}", "success")
        else:
            QMessageBox.warning(self, "Microsoft Sign-In", status.details)
        self.refresh()

    def _test_ms(self) -> None:
        status = MicrosoftGraphProvider().test_connection()
        if status.connected:
            QMessageBox.information(self, "Microsoft 365 Connected", status.details)
        else:
            QMessageBox.warning(self, "Microsoft 365 Not Connected", status.details)

    def _disconnect_ms(self) -> None:
        MicrosoftGraphProvider().disconnect()
        show_toast(self, "Microsoft account disconnected.", "info")
        self.refresh()

    def _save_general(self) -> None:
        set_setting("org_name", self.txt_org.text().strip())
        set_setting("sender_display_name", self.txt_sender.text().strip())
        set_setting("profile_name", self.txt_profile_name.text().strip() or "Admin")
        set_setting("default_country_code", (self.txt_country.text().strip() or "IN").upper())
        set_setting("email_delay_min_sec", str(self.spn_em_dmin.value()))
        set_setting("email_delay_max_sec", str(max(self.spn_em_dmin.value(), self.spn_em_dmax.value())))
        set_setting("wa_delay_min_sec", str(self.spn_wa_dmin.value()))
        set_setting("wa_delay_max_sec", str(max(self.spn_wa_dmin.value(), self.spn_wa_dmax.value())))
        if self._on_profile_changed:
            self._on_profile_changed()
        show_toast(self, "Settings saved.", "success")

    def _backup(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(self, "Backup Database", str(get_backups_dir() / "apaka_legal_backup.db"), "SQLite Backup (*.db)")
        if not fp:
            return
        try:
            dest = backup_database(Path(fp))
            show_toast(self, f"Backup saved: {dest.name}", "success")
        except Exception as exc:
            QMessageBox.critical(self, "Backup Failed", str(exc))

    def _restore(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Restore Database", str(get_backups_dir()), "SQLite Backup (*.db)")
        if not fp:
            return
        if not confirm_action(self, "Restore Backup", "Replace current data with this backup? A safety copy is saved first."):
            return
        try:
            safety = restore_database(Path(fp))
            self.refresh()
            show_toast(self, f"Restored! Safety copy: {safety.name}", "warning")
        except Exception as exc:
            QMessageBox.critical(self, "Restore Failed", str(exc))
