"""Explicit Dry-Run / Simulation providers for QA and preview workflows.

All message IDs are clearly prefixed with 'SIMULATED-' so dry-run runs are
never confused with real deliveries over live APIs.
"""

from __future__ import annotations

import uuid
from typing import List, Optional

from counselreach.core.integrations.base import AttachmentPayload, ConnectionStatus, ProviderResult


class MockEmailProvider:
    name = "Simulated Email (Dry-Run)"

    def __init__(self, fail_addresses: Optional[set[str]] = None) -> None:
        self.fail_addresses = {a.lower() for a in (fail_addresses or set())}
        self.sent_messages: List[dict] = []

    def test_connection(self) -> ConnectionStatus:
        return ConnectionStatus(
            connected=True,
            provider=self.name,
            account_label="dry-run@local.test",
            details="Dry-Run simulator active — NO real emails will be sent.",
        )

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
        if to_email.lower() in self.fail_addresses:
            return ProviderResult(success=False, error="Simulated transient delivery failure.", retryable=True, simulated=True)
        mid = f"SIMULATED-MAIL-{uuid.uuid4().hex[:10].upper()}"
        self.sent_messages.append(
            {
                "id": mid,
                "to_email": to_email,
                "to_name": to_name,
                "subject": subject,
                "html_body": html_body,
                "plain_body": plain_body,
                "attachments": [a.file_name for a in (attachments or [])],
            }
        )
        return ProviderResult(success=True, message_id=mid, simulated=True)


class MockWhatsAppProvider:
    name = "Simulated WhatsApp (Dry-Run)"

    def __init__(self, fail_numbers: Optional[set[str]] = None) -> None:
        self.fail_numbers = set(fail_numbers or set())
        self.sent_messages: List[dict] = []

    def test_connection(self) -> ConnectionStatus:
        return ConnectionStatus(
            connected=True,
            provider=self.name,
            account_label="Dry-Run Simulator",
            details="Dry-Run simulator active — NO real WhatsApp messages will be sent.",
        )

    def send_text(
        self,
        *,
        to_phone_e164: str,
        body: str,
        attachments: Optional[List[AttachmentPayload]] = None,
    ) -> ProviderResult:
        if to_phone_e164 in self.fail_numbers:
            return ProviderResult(success=False, error="Simulated WhatsApp API error.", retryable=True, simulated=True)
        mid = f"SIMULATED-WA-{uuid.uuid4().hex[:10].upper()}"
        self.sent_messages.append(
            {
                "id": mid,
                "to": to_phone_e164,
                "body": body,
                "attachments": [a.file_name for a in (attachments or [])],
            }
        )
        return ProviderResult(success=True, message_id=mid, simulated=True)

    def send_template(
        self,
        *,
        to_phone_e164: str,
        template_name: str,
        language_code: str,
        body_parameters: List[str],
        attachments: Optional[List[AttachmentPayload]] = None,
    ) -> ProviderResult:
        if to_phone_e164 in self.fail_numbers:
            return ProviderResult(success=False, error="Simulated template error.", retryable=True, simulated=True)
        mid = f"SIMULATED-WATPL-{uuid.uuid4().hex[:10].upper()}"
        self.sent_messages.append(
            {
                "id": mid,
                "to": to_phone_e164,
                "template_name": template_name,
                "language_code": language_code,
                "body_parameters": list(body_parameters),
                "attachments": [a.file_name for a in (attachments or [])],
            }
        )
        return ProviderResult(success=True, message_id=mid, simulated=True)
