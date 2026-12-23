"""Simple SMTP / App-Password Email Provider (Gmail, Outlook/M365, Zoho, Custom).

Passwords are stored securely in Windows Credential Manager (keyring / DPAPI).
"""

from __future__ import annotations

import logging
import smtplib
import ssl
import uuid
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from counselreach.core.database import get_setting
from counselreach.core.integrations.base import AttachmentPayload, ConnectionStatus, ProviderResult
from counselreach.core.security import get_secret

logger = logging.getLogger(__name__)

SECRET_SMTP_PASSWORD = "smtp_app_password"

SMTP_PRESETS: Dict[str, Tuple[str, int, str]] = {
    "Gmail (App Password)": ("smtp.gmail.com", 587, "starttls"),
    "Outlook / Microsoft 365": ("smtp.office365.com", 587, "starttls"),
    "Zoho Mail": ("smtp.zoho.com", 587, "starttls"),
    "Yahoo Mail": ("smtp.mail.yahoo.com", 587, "starttls"),
    "Custom SMTP": ("", 587, "starttls"),
}


class SMTPProvider:
    name = "Email (SMTP / App Password)"

    def __init__(
        self,
        *,
        host: Optional[str] = None,
        port: Optional[int] = None,
        security: Optional[str] = None,
        email: Optional[str] = None,
        password: Optional[str] = None,
        sender_name: Optional[str] = None,
    ) -> None:
        self.host = (host if host is not None else get_setting("smtp_host", "smtp.gmail.com")).strip()
        self.port = int(port if port is not None else (get_setting("smtp_port", "587") or 587))
        self.security = (security if security is not None else get_setting("smtp_security", "starttls")).strip().lower()
        self.email = (email if email is not None else get_setting("smtp_email", "")).strip()
        self.password = password if password is not None else (get_secret(SECRET_SMTP_PASSWORD) or "")
        self.sender_name = (sender_name if sender_name is not None else get_setting("sender_display_name", "Apaka Legal")).strip()

    def _validate(self) -> Optional[str]:
        if not self.host:
            return "SMTP server host is not configured."
        if not self.email:
            return "Email address is not configured. Go to Settings & Accounts."
        if not self.password:
            return "Email App Password is not configured. Go to Settings & Accounts."
        return None

    def _connect(self) -> smtplib.SMTP:
        ctx = ssl.create_default_context()
        if self.security == "ssl" or self.port == 465:
            server = smtplib.SMTP_SSL(self.host, self.port, timeout=25, context=ctx)
        else:
            server = smtplib.SMTP(self.host, self.port, timeout=25)
            server.ehlo()
            server.starttls(context=ctx)
            server.ehlo()
        server.login(self.email, self.password)
        return server

    def test_connection(self) -> ConnectionStatus:
        err = self._validate()
        if err:
            return ConnectionStatus(connected=False, provider=self.name, details=err)
        try:
            with self._connect() as server:
                server.noop()
            return ConnectionStatus(
                connected=True,
                provider=self.name,
                account_label=self.email,
                details=f"Connected successfully to {self.host}:{self.port} as {self.email}",
            )
        except smtplib.SMTPAuthenticationError:
            return ConnectionStatus(
                connected=False,
                provider=self.name,
                details=(
                    "Authentication failed. For Gmail/Outlook/Yahoo, please use a 16-character App Password "
                    "(not your regular account password) or use the OAuth sign-in button."
                ),
            )
        except Exception as exc:
            return ConnectionStatus(connected=False, provider=self.name, details=str(exc))

    def send_email(
        self,
        *,
        to_email: str,
        to_name: str,
        subject: str,
        html_body: str,
        plain_body: str,
        attachments: Optional[List[AttachmentPayload]] = None,
    ) -> ProviderResult:
        err = self._validate()
        if err:
            return ProviderResult(success=False, error=err, retryable=False)
        try:
            msg = MIMEMultipart("mixed")
            msg["From"] = f"{self.sender_name} <{self.email}>" if self.sender_name else self.email
            msg["To"] = f"{to_name} <{to_email}>" if to_name else to_email
            msg["Subject"] = subject
            msg_id = f"<{uuid.uuid4().hex}@{self.email.split('@')[-1]}>" if "@" in self.email else f"<{uuid.uuid4().hex}@smtp>"
            msg["Message-ID"] = msg_id

            alt = MIMEMultipart("alternative")
            alt.attach(MIMEText(plain_body or "", "plain", "utf-8"))
            if html_body:
                alt.attach(MIMEText(html_body, "html", "utf-8"))
            msg.attach(alt)

            for att in attachments or []:
                path = Path(att.file_path)
                if not path.exists():
                    continue
                maintype, subtype = (
                    att.mime_type.split("/", 1) if "/" in att.mime_type else ("application", "octet-stream")
                )
                part = MIMEBase(maintype, subtype)
                part.set_payload(path.read_bytes())
                encoders.encode_base64(part)
                part.add_header("Content-Disposition", "attachment", filename=att.file_name)
                msg.attach(part)

            with self._connect() as server:
                server.send_message(msg)
            return ProviderResult(success=True, message_id=msg_id)
        except smtplib.SMTPAuthenticationError as exc:
            return ProviderResult(success=False, error=f"SMTP login failed: {exc}", retryable=False)
        except Exception as exc:
            err_s = str(exc)
            retryable = any(k in err_s.lower() for k in ("timeout", "temporarily", "connection", "421", "450", "451"))
            return ProviderResult(success=False, error=err_s, retryable=retryable)
