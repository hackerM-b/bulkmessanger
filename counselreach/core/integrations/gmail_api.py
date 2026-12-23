"""Official Gmail API integration with OAuth 2.0 (google-auth-oauthlib).

Credentials & OAuth refresh tokens are stored securely in Windows Credential Manager.
"""

from __future__ import annotations

import base64
import json
import logging
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders
from pathlib import Path
from typing import List, Optional

from counselreach.core.database import set_setting
from counselreach.core.integrations.base import AttachmentPayload, ConnectionStatus, ProviderResult
from counselreach.core.security import delete_secret, get_secret, set_secret

logger = logging.getLogger(__name__)

SECRET_GMAIL_CLIENT_CONFIG = "gmail_oauth_client_config"
SECRET_GMAIL_TOKEN = "gmail_oauth_token_json"

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
]


class GmailAPIProvider:
    name = "Gmail API (OAuth 2.0)"

    def __init__(self) -> None:
        self._service = None

    def save_client_secrets_file(self, json_path: str | Path) -> None:
        raw = Path(json_path).read_text(encoding="utf-8")
        data = json.loads(raw)
        if "installed" not in data and "web" not in data:
            raise ValueError("Invalid Google OAuth client secrets JSON. Expected 'installed' credentials file.")
        set_secret(SECRET_GMAIL_CLIENT_CONFIG, raw)

    def authorize_interactive(self) -> ConnectionStatus:
        """Launch official OAuth 2.0 browser flow using the stored client config."""
        raw_cfg = get_secret(SECRET_GMAIL_CLIENT_CONFIG)
        if not raw_cfg:
            return ConnectionStatus(
                connected=False,
                provider=self.name,
                details="Please upload your Google OAuth Desktop client_secret.json first.",
            )
        try:
            from google_auth_oauthlib.flow import InstalledAppFlow

            cfg = json.loads(raw_cfg)
            flow = InstalledAppFlow.from_client_config(cfg, GMAIL_SCOPES)
            creds = flow.run_local_server(port=0, prompt="consent")
            set_secret(SECRET_GMAIL_TOKEN, creds.to_json())
            self._service = None
            status = self.test_connection()
            if status.connected and status.account_label:
                set_setting("gmail_sender_email", status.account_label)
            return status
        except Exception as exc:
            return ConnectionStatus(connected=False, provider=self.name, details=f"OAuth authorization failed: {exc}")

    def disconnect(self) -> None:
        delete_secret(SECRET_GMAIL_TOKEN)
        self._service = None
        set_setting("gmail_sender_email", "")

    def _get_credentials(self):
        token_raw = get_secret(SECRET_GMAIL_TOKEN)
        if not token_raw:
            return None
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        creds = Credentials.from_authorized_user_info(json.loads(token_raw), GMAIL_SCOPES)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            set_secret(SECRET_GMAIL_TOKEN, creds.to_json())
        return creds if creds.valid else None

    def _get_service(self):
        if self._service is not None:
            return self._service
        creds = self._get_credentials()
        if not creds:
            raise RuntimeError("Gmail API is not connected. Authorize your Google account in Integrations.")
        from googleapiclient.discovery import build

        self._service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        return self._service

    def test_connection(self) -> ConnectionStatus:
        try:
            svc = self._get_service()
            profile = svc.users().getProfile(userId="me").execute()
            email = profile.get("emailAddress", "")
            return ConnectionStatus(
                connected=True,
                provider=self.name,
                account_label=email,
                details=f"Authorized Gmail account: {email}",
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
        try:
            svc = self._get_service()
            msg = MIMEMultipart("mixed")
            msg["To"] = f"{to_name} <{to_email}>" if to_name else to_email
            msg["Subject"] = subject

            alt = MIMEMultipart("alternative")
            alt.attach(MIMEText(plain_body or "", "plain", "utf-8"))
            if html_body:
                alt.attach(MIMEText(html_body, "html", "utf-8"))
            msg.attach(alt)

            for att in attachments or []:
                path = Path(att.file_path)
                if not path.exists():
                    continue
                maintype, subtype = (att.mime_type.split("/", 1) if "/" in att.mime_type else ("application", "octet-stream"))
                part = MIMEBase(maintype, subtype)
                part.set_payload(path.read_bytes())
                encoders.encode_base64(part)
                part.add_header("Content-Disposition", "attachment", filename=att.file_name)
                msg.attach(part)

            raw_bytes = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
            resp = svc.users().messages().send(userId="me", body={"raw": raw_bytes}).execute()
            return ProviderResult(success=True, message_id=str(resp.get("id", "")), raw_response=resp)
        except Exception as exc:
            err_str = str(exc)
            retryable = any(k in err_str.lower() for k in ("timeout", "rate", "quota", "429", "503", "500"))
            return ProviderResult(success=False, error=err_str, retryable=retryable)
