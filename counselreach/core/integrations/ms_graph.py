"""Optional Microsoft Graph API Email integration using MSAL OAuth 2.0."""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import List, Optional

import requests

from counselreach.core.database import get_setting, set_setting
from counselreach.core.integrations.base import AttachmentPayload, ConnectionStatus, ProviderResult
from counselreach.core.security import delete_secret, get_secret, set_secret

logger = logging.getLogger(__name__)

SECRET_MS_GRAPH_CACHE = "ms_graph_token_cache"
MS_GRAPH_SCOPES = ["Mail.Send", "User.Read"]


class MicrosoftGraphProvider:
    name = "Microsoft Graph (Outlook/M365)"

    def __init__(self, client_id: Optional[str] = None, tenant_id: Optional[str] = None) -> None:
        self.client_id = (client_id if client_id is not None else get_setting("ms_graph_client_id")).strip()
        self.tenant_id = (tenant_id if tenant_id is not None else get_setting("ms_graph_tenant_id", "common")).strip() or "common"

    def _build_app(self):
        import msal

        cache = msal.SerializableTokenCache()
        raw = get_secret(SECRET_MS_GRAPH_CACHE)
        if raw:
            cache.deserialize(raw)
        authority = f"https://login.microsoftonline.com/{self.tenant_id}"
        app = msal.PublicClientApplication(self.client_id, authority=authority, token_cache=cache)
        return app, cache

    def _persist_cache(self, cache) -> None:
        if cache.has_state_changed:
            set_secret(SECRET_MS_GRAPH_CACHE, cache.serialize())

    def authorize_interactive(self) -> ConnectionStatus:
        if not self.client_id:
            return ConnectionStatus(
                connected=False,
                provider=self.name,
                details="Please enter your Azure App Registration Client ID first.",
            )
        try:
            app, cache = self._build_app()
            result = app.acquire_token_interactive(scopes=MS_GRAPH_SCOPES)
            self._persist_cache(cache)
            if "access_token" in result:
                status = self.test_connection()
                if status.connected and status.account_label:
                    set_setting("ms_graph_sender_email", status.account_label)
                return status
            return ConnectionStatus(
                connected=False,
                provider=self.name,
                details=result.get("error_description") or result.get("error") or "Authorization failed.",
            )
        except Exception as exc:
            return ConnectionStatus(connected=False, provider=self.name, details=str(exc))

    def disconnect(self) -> None:
        delete_secret(SECRET_MS_GRAPH_CACHE)
        set_setting("ms_graph_sender_email", "")

    def _get_token(self) -> str:
        if not self.client_id:
            raise RuntimeError("Microsoft Graph Client ID is not configured.")
        app, cache = self._build_app()
        accounts = app.get_accounts()
        if not accounts:
            raise RuntimeError("Microsoft account is not authorized. Connect in Integrations.")
        result = app.acquire_token_silent(MS_GRAPH_SCOPES, account=accounts[0])
        self._persist_cache(cache)
        if not result or "access_token" not in result:
            raise RuntimeError("Microsoft Graph token expired. Please reconnect in Integrations.")
        return result["access_token"]

    def test_connection(self) -> ConnectionStatus:
        try:
            token = self._get_token()
            resp = requests.get(
                "https://graph.microsoft.com/v1.0/me",
                headers={"Authorization": f"Bearer {token}"},
                timeout=20,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code == 200:
                email = data.get("mail") or data.get("userPrincipalName") or ""
                return ConnectionStatus(
                    connected=True,
                    provider=self.name,
                    account_label=email,
                    details=f"Authorized Microsoft 365 account: {email}",
                )
            msg = (data.get("error") or {}).get("message") or f"HTTP {resp.status_code}"
            return ConnectionStatus(connected=False, provider=self.name, details=msg)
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
            token = self._get_token()
            att_list = []
            for att in attachments or []:
                path = Path(att.file_path)
                if not path.exists():
                    continue
                att_list.append(
                    {
                        "@odata.type": "#microsoft.graph.fileAttachment",
                        "name": att.file_name,
                        "contentType": att.mime_type,
                        "contentBytes": base64.b64encode(path.read_bytes()).decode("ascii"),
                    }
                )
            payload = {
                "message": {
                    "subject": subject,
                    "body": {"contentType": "HTML" if html_body else "Text", "content": html_body or plain_body},
                    "toRecipients": [{"emailAddress": {"address": to_email, "name": to_name or to_email}}],
                    "attachments": att_list,
                },
                "saveToSentItems": True,
            }
            resp = requests.post(
                "https://graph.microsoft.com/v1.0/me/sendMail",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=payload,
                timeout=30,
            )
            if resp.status_code in (200, 202):
                msg_id = resp.headers.get("request-id", "msgraph-accepted")
                return ProviderResult(success=True, message_id=msg_id)
            data = resp.json() if resp.content else {}
            msg = (data.get("error") or {}).get("message") or f"HTTP {resp.status_code}"
            return ProviderResult(success=False, error=msg, retryable=resp.status_code in (429, 500, 503, 504))
        except Exception as exc:
            return ProviderResult(success=False, error=str(exc), retryable=True)
