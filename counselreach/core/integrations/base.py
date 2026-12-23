"""Shared provider result types and interfaces."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol


@dataclass
class AttachmentPayload:
    file_path: str
    file_name: str
    mime_type: str


@dataclass
class ProviderResult:
    success: bool
    message_id: str = ""
    error: str = ""
    retryable: bool = False
    simulated: bool = False
    raw_response: Dict = field(default_factory=dict)


@dataclass
class ConnectionStatus:
    connected: bool
    provider: str
    account_label: str = ""
    details: str = ""


class EmailProvider(Protocol):
    name: str

    def test_connection(self) -> ConnectionStatus: ...

    def send_email(
        self,
        *,
        to_email: str,
        to_name: str,
        subject: str,
        html_body: str,
        plain_body: str,
        attachments: Optional[List[AttachmentPayload]] = None,
    ) -> ProviderResult: ...


class WhatsAppProvider(Protocol):
    name: str

    def test_connection(self) -> ConnectionStatus: ...

    def send_text(
        self,
        *,
        to_phone_e164: str,
        body: str,
        attachments: Optional[List[AttachmentPayload]] = None,
    ) -> ProviderResult: ...

    def send_template(
        self,
        *,
        to_phone_e164: str,
        template_name: str,
        language_code: str,
        body_parameters: List[str],
        attachments: Optional[List[AttachmentPayload]] = None,
    ) -> ProviderResult: ...
