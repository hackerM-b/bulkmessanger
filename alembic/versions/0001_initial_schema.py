"""Initial CounselReach database schema.

Revision ID: 0001
Revises: None
Create Date: 2026-12-20
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "contact_lists",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=200), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_file", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("source_sheet", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("detected_columns_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("column_mapping_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "import_batches",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("list_id", sa.Integer(), sa.ForeignKey("contact_lists.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_name", sa.String(length=300), nullable=False),
        sa.Column("sheet_name", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("imported_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("invalid_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "contacts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("list_id", sa.Integer(), sa.ForeignKey("contact_lists.id", ondelete="CASCADE"), nullable=False),
        sa.Column("import_batch_id", sa.Integer(), sa.ForeignKey("import_batches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("phone_raw", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("phone_e164", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("experience", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("city", sa.String(length=150), nullable=False, server_default=""),
        sa.Column("state", sa.String(length=150), nullable=False, server_default=""),
        sa.Column("organization", sa.String(length=250), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("custom_fields_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("email_valid", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("phone_valid", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("whatsapp_consent", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("email_consent", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("whatsapp_opted_out", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("email_opted_out", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_contacts_list_id", "contacts", ["list_id"])
    op.create_index("ix_contacts_email", "contacts", ["email"])
    op.create_index("ix_contacts_phone", "contacts", ["phone_e164"])
    op.create_index("ix_contacts_name", "contacts", ["name"])

    op.create_table(
        "suppression_list",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("identifier", sa.String(length=320), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False, server_default="Opted out"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("channel", "identifier", name="uq_suppression_channel_ident"),
    )

    op.create_table(
        "templates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False, server_default="General"),
        sa.Column("subject", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("body_html", sa.Text(), nullable=False, server_default=""),
        sa.Column("meta_template_name", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("meta_language", sa.String(length=20), nullable=False, server_default="en_US"),
        sa.Column("meta_status", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("meta_variables_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "attachments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("original_name", sa.String(length=300), nullable=False),
        sa.Column("stored_path", sa.String(length=700), nullable=False),
        sa.Column("extension", sa.String(length=20), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("whatsapp_compatible", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("email_compatible", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "campaigns",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=250), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("list_id", sa.Integer(), sa.ForeignKey("contact_lists.id", ondelete="SET NULL"), nullable=True),
        sa.Column("channel_mode", sa.String(length=20), nullable=False, server_default="both"),
        sa.Column("channel_order", sa.String(length=20), nullable=False, server_default="email_first"),
        sa.Column("execution_mode", sa.String(length=20), nullable=False, server_default="dry_run"),
        sa.Column("email_provider", sa.String(length=30), nullable=False, server_default="gmail"),
        sa.Column("wa_template_id", sa.Integer(), sa.ForeignKey("templates.id", ondelete="SET NULL"), nullable=True),
        sa.Column("wa_body", sa.Text(), nullable=False, server_default=""),
        sa.Column("wa_meta_template_name", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("wa_meta_language", sa.String(length=20), nullable=False, server_default="en_US"),
        sa.Column("wa_variable_mapping_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("email_template_id", sa.Integer(), sa.ForeignKey("templates.id", ondelete="SET NULL"), nullable=True),
        sa.Column("email_subject", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("email_body_html", sa.Text(), nullable=False, server_default=""),
        sa.Column("email_body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("attachment_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("email_rate_per_minute", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("wa_rate_per_minute", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("exclude_invalid_placeholders", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "campaign_recipients",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("campaign_id", sa.Integer(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contact_id", sa.Integer(), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_name", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("contact_email", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("contact_phone", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("merge_data_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("email_status", sa.String(length=30), nullable=False, server_default="not_applicable"),
        sa.Column("email_message_id", sa.String(length=250), nullable=False, server_default=""),
        sa.Column("email_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("email_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("email_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("wa_status", sa.String(length=30), nullable=False, server_default="not_applicable"),
        sa.Column("wa_message_id", sa.String(length=250), nullable=False, server_default=""),
        sa.Column("wa_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("wa_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wa_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_campaign_recipients_campaign_id", "campaign_recipients", ["campaign_id"])
    op.create_index("ix_campaign_recipients_email_status", "campaign_recipients", ["email_status"])
    op.create_index("ix_campaign_recipients_wa_status", "campaign_recipients", ["wa_status"])

    op.create_table(
        "activity_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("level", sa.String(length=20), nullable=False, server_default="info"),
        sa.Column("category", sa.String(length=60), nullable=False, server_default="system"),
        sa.Column("channel", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("campaign_id", sa.Integer(), sa.ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recipient_name", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("recipient_target", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_activity_logs_created_at", "activity_logs", ["created_at"])
    op.create_index("ix_activity_logs_campaign_id", "activity_logs", ["campaign_id"])

    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(length=120), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("level", sa.String(length=20), nullable=False, server_default="info"),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("app_settings")
    op.drop_table("activity_logs")
    op.drop_table("campaign_recipients")
    op.drop_table("campaigns")
    op.drop_table("attachments")
    op.drop_table("templates")
    op.drop_table("suppression_list")
    op.drop_table("contacts")
    op.drop_table("import_batches")
    op.drop_table("contact_lists")
