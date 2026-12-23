"""Settings Page — Profile, compliance defaults, DB backup/restore & system diagnostics."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from counselreach import APP_NAME, APP_PUBLISHER, APP_VERSION
from counselreach.config import get_backups_dir, get_database_path, get_logs_dir, get_user_data_dir
from counselreach.core.database import (
    backup_database,
    get_schema_version,
    get_setting,
    restore_database,
    set_setting,
)
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import Card, SectionHeader, confirm_action, make_button, show_toast


def _open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]


class SettingsPage(QWidget):
    def __init__(self, *, on_profile_changed: Optional[Callable[[], None]] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._on_profile_changed = on_profile_changed
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(16)

        # Profile & Org
        org_card = Card()
        org_card.body_layout.addWidget(SectionHeader("Organization & Sender Profile", "Displayed in email previews, headers, and workspace profile menu."))
        form1 = QFormLayout()
        form1.setSpacing(10)
        self.txt_org = QLineEdit()
        self.txt_sender = QLineEdit()
        self.txt_profile_name = QLineEdit()
        self.txt_profile_email = QLineEdit()
        self.txt_country = QLineEdit()
        self.txt_country.setMaxLength(4)
        self.txt_country.setPlaceholderText("IN, US, GB, etc.")
        form1.addRow("Organization Name:", self.txt_org)
        form1.addRow("Sender Display Name:", self.txt_sender)
        form1.addRow("Profile Name:", self.txt_profile_name)
        form1.addRow("Profile Email:", self.txt_profile_email)
        form1.addRow("Default Country Code:", self.txt_country)
        org_card.body_layout.addLayout(form1)
        lay.addWidget(org_card)

        # Rate Limit & Compliance Defaults
        rate_card = Card()
        rate_card.body_layout.addWidget(SectionHeader("Rate Limiting & Reliability Defaults", "Deterministic provider-compliant defaults applied to new campaigns."))
        form2 = QFormLayout()
        form2.setSpacing(10)
        self.spn_email_rate = QSpinBox()
        self.spn_email_rate.setRange(1, 120)
        self.spn_email_rate.setSuffix(" emails / min")
        self.spn_wa_rate = QSpinBox()
        self.spn_wa_rate.setRange(1, 120)
        self.spn_wa_rate.setSuffix(" messages / min")
        self.spn_retries = QSpinBox()
        self.spn_retries.setRange(0, 5)
        form2.addRow("Default Email Rate:", self.spn_email_rate)
        form2.addRow("Default WhatsApp Rate:", self.spn_wa_rate)
        form2.addRow("Default Max Retries:", self.spn_retries)
        rate_card.body_layout.addLayout(form2)
        save_row = QHBoxLayout()
        save_row.addStretch()
        save_row.addWidget(make_button("Save Settings", variant="primary", icon_name="check", on_click=self._save))
        rate_card.body_layout.addLayout(save_row)
        lay.addWidget(rate_card)

        # Database Backup & Restore
        db_card = Card()
        db_card.body_layout.addWidget(SectionHeader("Database & Storage", "Application data is safely stored in your Windows user-data directory, outside the install folder."))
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

        # About
        about_card = Card()
        about_card.body_layout.addWidget(SectionHeader(f"About {APP_NAME}", f"Version {APP_VERSION} · {APP_PUBLISHER}"))
        about_lbl = QLabel(
            "Commercial-grade Windows desktop software for Excel contact management, dynamic personalization, "
            "and authorized outreach via official Meta WhatsApp Cloud API, Gmail API (OAuth 2.0), and Microsoft Graph."
        )
        about_lbl.setWordWrap(True)
        about_lbl.setStyleSheet(f"font-size: 12px; color: {Colors.TEXT_MUTED};")
        about_card.body_layout.addWidget(about_lbl)
        lay.addWidget(about_card)

        lay.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def refresh(self) -> None:
        self.txt_org.setText(get_setting("org_name"))
        self.txt_sender.setText(get_setting("sender_display_name"))
        self.txt_profile_name.setText(get_setting("profile_name", "Administrator"))
        self.txt_profile_email.setText(get_setting("profile_email", "admin@counselreach.local"))
        self.txt_country.setText(get_setting("default_country_code", "IN"))
        self.spn_email_rate.setValue(int(get_setting("default_email_rate_per_minute", "20") or 20))
        self.spn_wa_rate.setValue(int(get_setting("default_wa_rate_per_minute", "30") or 30))
        self.spn_retries.setValue(int(get_setting("default_max_retries", "2") or 2))

        self.lbl_paths.setText(
            f"<b>Data Directory:</b> {get_user_data_dir()}<br/>"
            f"<b>Database File:</b> {get_database_path()}<br/>"
            f"<b>Backups Directory:</b> {get_backups_dir()}<br/>"
            f"<b>Schema Revision:</b> {get_schema_version()}"
        )

    def _save(self) -> None:
        set_setting("org_name", self.txt_org.text().strip())
        set_setting("sender_display_name", self.txt_sender.text().strip())
        set_setting("profile_name", self.txt_profile_name.text().strip() or "Administrator")
        set_setting("profile_email", self.txt_profile_email.text().strip())
        set_setting("default_country_code", (self.txt_country.text().strip() or "IN").upper())
        set_setting("default_email_rate_per_minute", str(self.spn_email_rate.value()))
        set_setting("default_wa_rate_per_minute", str(self.spn_wa_rate.value()))
        set_setting("default_max_retries", str(self.spn_retries.value()))
        if self._on_profile_changed:
            self._on_profile_changed()
        show_toast(self, "Settings saved.", "success")

    def _backup(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(
            self,
            "Save Database Backup",
            str(get_backups_dir() / "counselreach_backup.db"),
            "SQLite Backup (*.db)",
        )
        if not fp:
            return
        try:
            dest = backup_database(Path(fp))
            show_toast(self, f"Backup created: {dest.name}", "success")
        except Exception as exc:
            QMessageBox.critical(self, "Backup Failed", str(exc))

    def _restore(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self,
            "Restore Database Backup",
            str(get_backups_dir()),
            "SQLite Backup (*.db)",
        )
        if not fp:
            return
        if not confirm_action(
            self,
            "Restore Database",
            "Restoring a backup replaces your current data (an automatic safety snapshot will be created first). Continue?",
        ):
            return
        try:
            safety = restore_database(Path(fp))
            self.refresh()
            show_toast(self, f"Database restored. Safety backup: {safety.name}", "warning")
        except Exception as exc:
            QMessageBox.critical(self, "Restore Failed", str(exc))
