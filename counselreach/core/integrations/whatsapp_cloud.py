"""Official Meta WhatsApp Business Cloud API integration.

Stores access tokens securely via Windows Credential Manager (counselreach.core.security).
Never uses unofficial browser automation or scraping.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional

import requests

from counselreach.core.database import get_setting
from counselreach.core.integrations.base import AttachmentPayload, ConnectionStatus, ProviderResult
from counselreach.core.security import get_secret

logger = logging.getLogger(__name__)

SECRET_WA_ACCESS_TOKEN = "meta_whatsapp_access_token"
TIMEOUT_SECONDS = 30


class WhatsAppCloudProvider:
    name = "Meta WhatsApp Cloud API"

    def __init__(
        self,
        phone_number_id: Optional[str] = None,
        business_account_id: Optional[str] = None,
        access_token: Optional[str] = None,
        api_version: Optional[str] = None,
    ) -> None:
        self.phone_number_id = (phone_number_id if phone_number_id is not None else get_setting("wa_phone_number_id")).strip()
        self.business_account_id = (
            business_account_id if business_account_id is not None else get_setting("wa_business_account_id")
        ).strip()
        self.access_token = (access_token if access_token is not None else (get_secret(SECRET_WA_ACCESS_TOKEN) or "")).strip()
        self.api_version = (api_version or get_setting("wa_api_version", "v21.0")).strip() or "v21.0"
        self.base_url = f"https://graph.facebook.com/{self.api_version}"
        self._media_cache: Dict[str, str] = {}

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}

    def _ensure_configured(self) -> Optional[str]:
        if not self.access_token:
            return "Meta WhatsApp access token is not configured."
        if not self.phone_number_id:
            return "Meta WhatsApp Phone Number ID is not configured."
        return None

    def test_connection(self) -> ConnectionStatus:
        err = self._ensure_configured()
        if err:
            return ConnectionStatus(connected=False, provider=self.name, details=err)
        try:
            url = f"{self.base_url}/{self.phone_number_id}"
            resp = requests.get(
                url,
                headers=self._headers(),
                params={"fields": "display_phone_number,verified_name,quality_rating"},
                timeout=TIMEOUT_SECONDS,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code == 200:
                verified = data.get("verified_name", "")
                number = data.get("display_phone_number", self.phone_number_id)
                quality = data.get("quality_rating", "UNKNOWN")
                return ConnectionStatus(
                    connected=True,
                    provider=self.name,
                    account_label=f"{verified} ({number})" if verified else str(number),
                    details=f"Connected cleanly. Quality rating: {quality}",
                )
            msg = (data.get("error") or {}).get("message") or f"HTTP {resp.status_code}"
            return ConnectionStatus(connected=False, provider=self.name, details=msg)
        except Exception as exc:
            return ConnectionStatus(connected=False, provider=self.name, details=str(exc))

    def sync_templates(self) -> List[Dict]:
        """Fetch approved/pending message templates from Meta Business Account."""
        if not self.access_token or not self.business_account_id:
            raise ValueError("Both Access Token and WhatsApp Business Account ID (WABA ID) are required to sync templates.")
        url = f"{self.base_url}/{self.business_account_id}/message_templates"
        resp = requests.get(
            url,
            headers=self._headers(),
            params={"limit": 100, "fields": "name,status,language,category,components"},
            timeout=TIMEOUT_SECONDS,
        )
        data = resp.json() if resp.content else {}
        if resp.status_code != 200:
            msg = (data.get("error") or {}).get("message") or f"HTTP {resp.status_code}"
            raise RuntimeError(f"Template sync failed: {msg}")
        return list(data.get("data", []))

    def upload_media(self, attachment: AttachmentPayload) -> str:
        """Upload a media/document file once per campaign and cache media_id."""
        cache_key = f"{attachment.file_path}:{attachment.mime_type}"
        if cache_key in self._media_cache:
            return self._media_cache[cache_key]

        path = Path(attachment.file_path)
        if not path.exists():
            raise FileNotFoundError(f"Attachment missing: {path}")

        url = f"{self.base_url}/{self.phone_number_id}/media"
        with path.open("rb") as fh:
            resp = requests.post(
                url,
                headers=self._headers(),
                data={"messaging_product": "whatsapp"},
                files={"file": (attachment.file_name, fh, attachment.mime_type)},
                timeout=60,
            )
        data = resp.json() if resp.content else {}
        if resp.status_code not in (200, 201) or "id" not in data:
            msg = (data.get("error") or {}).get("message") or f"HTTP {resp.status_code}"
            raise RuntimeError(f"Media upload failed for {attachment.file_name}: {msg}")
        media_id = str(data["id"])
        self._media_cache[cache_key] = media_id
        return media_id

    def _normalize_to(self, to_phone_e164: str) -> str:
        return "".join(ch for ch in to_phone_e164 if ch.isdigit())

    def _send_payload(self, payload: Dict) -> ProviderResult:
        url = f"{self.base_url}/{self.phone_number_id}/messages"
        try:
            resp = requests.post(
                url,
                headers={**self._headers(), "Content-Type": "application/json"},
                json=payload,
                timeout=TIMEOUT_SECONDS,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code in (200, 201):
                msgs = data.get("messages") or []
                msg_id = str(msgs[0].get("id", "")) if msgs else ""
                return ProviderResult(success=True, message_id=msg_id, raw_response=data)
            err = data.get("error") or {}
            msg = err.get("message") or f"HTTP {resp.status_code}"
            retryable = resp.status_code in (429, 500, 502, 503, 504) or err.get("is_transient", False)
            return ProviderResult(success=False, error=msg, retryable=retryable, raw_response=data)
        except requests.RequestException as exc:
            return ProviderResult(success=False, error=str(exc), retryable=True)

    def _send_attachment_message(self, to_digits: str, att: AttachmentPayload, caption: str = "") -> ProviderResult:
        try:
            media_id = self.upload_media(att)
        except Exception as exc:
            return ProviderResult(success=False, error=str(exc), retryable=False)

        is_image = att.mime_type.startswith("image/")
        media_type = "image" if is_image else "document"
        media_obj: Dict = {"id": media_id}
        if caption:
            media_obj["caption"] = caption[:1024]
        if not is_image:
            media_obj["filename"] = att.file_name

        return self._send_payload(
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to_digits,
                "type": media_type,
                media_type: media_obj,
            }
        )

    def send_text(
        self,
        *,
        to_phone_e164: str,
        body: str,
        attachments: Optional[List[AttachmentPayload]] = None,
    ) -> ProviderResult:
        err = self._ensure_configured()
        if err:
            return ProviderResult(success=False, error=err, retryable=False)
        to_digits = self._normalize_to(to_phone_e164)
        if not to_digits:
            return ProviderResult(success=False, error="Invalid recipient phone number.", retryable=False)

        # Send text message
        result = self._send_payload(
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to_digits,
                "type": "text",
                "text": {"preview_url": True, "body": body},
            }
        )
        if not result.success:
            return result

        # Send any attachments sequentially as document/image messages
        for att in attachments or []:
            att_res = self._send_attachment_message(to_digits, att)
            if not att_res.success:
                return ProviderResult(
                    success=False,
                    message_id=result.message_id,
                    error=f"Message sent, but attachment '{att.file_name}' failed: {att_res.error}",
                    retryable=att_res.retryable,
                )
        return result

    def send_template(
        self,
        *,
        to_phone_e164: str,
        template_name: str,
        language_code: str,
        body_parameters: List[str],
        attachments: Optional[List[AttachmentPayload]] = None,
    ) -> ProviderResult:
        err = self._ensure_configured()
        if err:
            return ProviderResult(success=False, error=err, retryable=False)
        to_digits = self._normalize_to(to_phone_e164)
        if not to_digits:
            return ProviderResult(success=False, error="Invalid recipient phone number.", retryable=False)

        components = []
        if body_parameters:
            components.append(
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": str(p)} for p in body_parameters],
                }
            )
        payload = {
            "messaging_product": "whatsapp",
            "to": to_digits,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language_code or "en_US"},
                "components": components,
            },
        }
        result = self._send_payload(payload)
        if not result.success:
            return result
        for att in attachments or []:
            att_res = self._send_attachment_message(to_digits, att)
            if not att_res.success:
                return ProviderResult(
                    success=False,
                    message_id=result.message_id,
                    error=f"Template sent, but attachment '{att.file_name}' failed: {att_res.error}",
                    retryable=att_res.retryable,
                )
        return result
