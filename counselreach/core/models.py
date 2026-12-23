"""SQLAlchemy ORM models for CounselReach."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class ContactList(Base):
    __tablename__ = "contact_lists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_file: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    source_sheet: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    detected_columns_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    column_mapping_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    contacts: Mapped[List["Contact"]] = relationship(
        back_populates="contact_list", cascade="all, delete-orphan"
    )
    import_batches: Mapped[List["ImportBatch"]] = relationship(
        back_populates="contact_list", cascade="all, delete-orphan"
    )

    @property
    def detected_columns(self) -> List[str]:
        try:
            data = json.loads(self.detected_columns_json or "[]")
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    @detected_columns.setter
    def detected_columns(self, value: List[str]) -> None:
        self.detected_columns_json = json.dumps(value, ensure_ascii=False)

    @property
    def column_mapping(self) -> Dict[str, str]:
        try:
            data = json.loads(self.column_mapping_json or "{}")
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    @column_mapping.setter
    def column_mapping(self, value: Dict[str, str]) -> None:
        self.column_mapping_json = json.dumps(value, ensure_ascii=False)


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    list_id: Mapped[int] = mapped_column(ForeignKey("contact_lists.id", ondelete="CASCADE"), nullable=False)
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    sheet_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warnings_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    contact_list: Mapped["ContactList"] = relationship(back_populates="import_batches")


class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        Index("ix_contacts_list_id", "list_id"),
        Index("ix_contacts_email", "email"),
        Index("ix_contacts_phone", "phone_e164"),
        Index("ix_contacts_name", "name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    list_id: Mapped[int] = mapped_column(ForeignKey("contact_lists.id", ondelete="CASCADE"), nullable=False)
    import_batch_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL"), nullable=True
    )

    name: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    phone_raw: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    phone_e164: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    experience: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    city: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    organization: Mapped[str] = mapped_column(String(250), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # All original Excel columns preserved verbatim for dynamic personalization
    custom_fields_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    # Validation flags
    email_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    phone_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Independent consent & opt-out controls
    whatsapp_consent: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    email_consent: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    whatsapp_opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    contact_list: Mapped["ContactList"] = relationship(back_populates="contacts")

    @property
    def custom_fields(self) -> Dict[str, Any]:
        try:
            data = json.loads(self.custom_fields_json or "{}")
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    @custom_fields.setter
    def custom_fields(self, value: Dict[str, Any]) -> None:
        self.custom_fields_json = json.dumps(value, ensure_ascii=False)

    def to_merge_dict(self) -> Dict[str, str]:
        """Return a flat dictionary of all personalization fields for this contact."""
        merged: Dict[str, str] = {}
        # Start with original Excel columns
        for k, v in self.custom_fields.items():
            merged[str(k).strip()] = "" if v is None else str(v).strip()

        # Ensure standard canonical keys are populated
        standard = {
            "Name": self.name,
            "Email": self.email,
            "Phone": self.phone_e164 or self.phone_raw,
            "Experience": self.experience,
            "City": self.city,
            "State": self.state,
            "Organization": self.organization,
        }
        for k, v in standard.items():
            if v or k not in merged:
                merged[k] = str(v).strip()
        return merged


class SuppressionEntry(Base):
    __tablename__ = "suppression_list"
    __table_args__ = (UniqueConstraint("channel", "identifier", name="uq_suppression_channel_ident"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # 'email', 'whatsapp', 'both'
    identifier: Mapped[str] = mapped_column(String(320), nullable=False)  # lowercase email or E.164 phone
    reason: Mapped[str] = mapped_column(String(300), default="Opted out", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Template(Base):
    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # 'whatsapp' or 'email'
    category: Mapped[str] = mapped_column(String(80), default="General", nullable=False)
    subject: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    body_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    body_html: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # Meta WhatsApp approved template metadata
    meta_template_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    meta_language: Mapped[str] = mapped_column(String(20), default="en_US", nullable=False)
    meta_status: Mapped[str] = mapped_column(String(40), default="", nullable=False)  # APPROVED / PENDING / REJECTED
    meta_variables_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    original_name: Mapped[str] = mapped_column(String(300), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(700), nullable=False)
    extension: Mapped[str] = mapped_column(String(20), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    whatsapp_compatible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    email_compatible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    list_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("contact_lists.id", ondelete="SET NULL"), nullable=True
    )

    # Channel configuration: 'email', 'whatsapp', 'both'
    channel_mode: Mapped[str] = mapped_column(String(20), default="both", nullable=False)
    # Order: 'email_first', 'whatsapp_first', 'independent'
    channel_order: Mapped[str] = mapped_column(String(20), default="email_first", nullable=False)
    # Real live dispatch mode (simulation removed)
    execution_mode: Mapped[str] = mapped_column(String(20), default="live", nullable=False)
    email_provider: Mapped[str] = mapped_column(String(30), default="smtp", nullable=False)  # smtp / gmail / ms_graph

    # Message content snapshots (so editing a template later doesn't alter running campaigns)
    wa_template_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("templates.id", ondelete="SET NULL"), nullable=True
    )
    wa_body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    wa_meta_template_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    wa_meta_language: Mapped[str] = mapped_column(String(20), default="en_US", nullable=False)
    wa_variable_mapping_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    email_template_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("templates.id", ondelete="SET NULL"), nullable=True
    )
    email_subject: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    email_body_html: Mapped[str] = mapped_column(Text, default="", nullable=False)
    email_body_text: Mapped[str] = mapped_column(Text, default="", nullable=False)

    attachment_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)

    # Compliance & deterministic rate limits (no randomized evasion!)
    email_rate_per_minute: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    wa_rate_per_minute: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    exclude_invalid_placeholders: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Scheduling
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Status: 'draft', 'scheduled', 'running', 'paused', 'stopped', 'completed', 'failed'
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    recipients: Mapped[List["CampaignRecipient"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )

    @property
    def attachment_ids(self) -> List[int]:
        try:
            data = json.loads(self.attachment_ids_json or "[]")
            return [int(x) for x in data] if isinstance(data, list) else []
        except (json.JSONDecodeError, ValueError):
            return []

    @attachment_ids.setter
    def attachment_ids(self, value: List[int]) -> None:
        self.attachment_ids_json = json.dumps([int(x) for x in value])


class CampaignRecipient(Base):
    __tablename__ = "campaign_recipients"
    __table_args__ = (
        Index("ix_campaign_recipients_campaign_id", "campaign_id"),
        Index("ix_campaign_recipients_email_status", "email_status"),
        Index("ix_campaign_recipients_wa_status", "wa_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    contact_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True
    )

    # Snapshot of contact info at launch time
    contact_name: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    contact_email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    merge_data_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    # Independent status per channel:
    # 'not_applicable', 'pending', 'sending', 'sent', 'delivered', 'read', 'failed', 'skipped', 'suppressed'
    email_status: Mapped[str] = mapped_column(String(30), default="not_applicable", nullable=False)
    email_message_id: Mapped[str] = mapped_column(String(250), default="", nullable=False)
    email_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    email_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    email_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    wa_status: Mapped[str] = mapped_column(String(30), default="not_applicable", nullable=False)
    wa_message_id: Mapped[str] = mapped_column(String(250), default="", nullable=False)
    wa_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    wa_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wa_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    campaign: Mapped["Campaign"] = relationship(back_populates="recipients")

    @property
    def merge_data(self) -> Dict[str, str]:
        try:
            data = json.loads(self.merge_data_json or "{}")
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    @merge_data.setter
    def merge_data(self, value: Dict[str, str]) -> None:
        self.merge_data_json = json.dumps(value, ensure_ascii=False)


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    __table_args__ = (
        Index("ix_activity_logs_created_at", "created_at"),
        Index("ix_activity_logs_campaign_id", "campaign_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    level: Mapped[str] = mapped_column(String(20), default="info", nullable=False)  # info, success, warning, error
    category: Mapped[str] = mapped_column(String(60), default="system", nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    campaign_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True
    )
    recipient_name: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    recipient_target: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[str] = mapped_column(String(20), default="info", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
