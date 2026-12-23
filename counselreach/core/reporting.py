"""Reporting and CSV/XLSX export utilities for CounselReach."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List, Optional

from counselreach.core.database import session_scope
from counselreach.core.models import (
    ActivityLog,
    Campaign,
    CampaignRecipient,
    Contact,
    ContactList,
)


def get_overview_metrics() -> Dict[str, int]:
    """Return high-level metrics for the Executive Overview dashboard."""
    with session_scope() as session:
        total_contacts = session.query(Contact).count()
        total_lists = session.query(ContactList).count()
        total_campaigns = session.query(Campaign).count()
        active_campaigns = session.query(Campaign).filter(Campaign.status.in_(("running", "paused", "scheduled"))).count()
        recs = session.query(CampaignRecipient.email_status, CampaignRecipient.wa_status).all()

    email_sent = sum(1 for e, _ in recs if e in ("sent", "delivered", "read"))
    wa_sent = sum(1 for _, w in recs if w in ("sent", "delivered", "read"))
    delivered = sum(1 for e, w in recs if e == "delivered") + sum(1 for e, w in recs if w == "delivered")
    read = sum(1 for e, w in recs if e == "read") + sum(1 for e, w in recs if w == "read")
    failed = sum(1 for e, w in recs if e == "failed") + sum(1 for e, w in recs if w == "failed")
    pending = sum(1 for e, w in recs if e in ("pending", "sending")) + sum(1 for e, w in recs if w in ("pending", "sending"))
    skipped = sum(1 for e, w in recs if e == "skipped") + sum(1 for e, w in recs if w == "skipped")
    suppressed = sum(1 for e, w in recs if e == "suppressed") + sum(1 for e, w in recs if w == "suppressed")

    return {
        "total_contacts": total_contacts,
        "total_lists": total_lists,
        "total_campaigns": total_campaigns,
        "active_campaigns": active_campaigns,
        "email_sent": email_sent,
        "wa_sent": wa_sent,
        "delivered": delivered,
        "read": read,
        "failed": failed,
        "pending": pending,
        "skipped": skipped,
        "suppressed": suppressed,
    }


def export_campaign_report(campaign_id: int, output_path: str | Path) -> Path:
    """Export per-recipient delivery report as XLSX or CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [
        "Recipient Name",
        "Email",
        "Phone",
        "Email Status",
        "Email Message ID",
        "Email Attempts",
        "Email Error",
        "Email Sent At",
        "WhatsApp Status",
        "WhatsApp Message ID",
        "WhatsApp Attempts",
        "WhatsApp Error",
        "WhatsApp Sent At",
    ]
    with session_scope() as session:
        campaign = session.get(Campaign, campaign_id)
        if not campaign:
            raise ValueError(f"Campaign {campaign_id} not found.")
        rows = (
            session.query(CampaignRecipient)
            .filter(CampaignRecipient.campaign_id == campaign_id)
            .order_by(CampaignRecipient.id.asc())
            .all()
        )
        data = [
            [
                r.contact_name,
                r.contact_email,
                r.contact_phone,
                r.email_status,
                r.email_message_id,
                r.email_attempts,
                r.email_error,
                r.email_sent_at.strftime("%Y-%m-%d %H:%M:%S") if r.email_sent_at else "",
                r.wa_status,
                r.wa_message_id,
                r.wa_attempts,
                r.wa_error,
                r.wa_sent_at.strftime("%Y-%m-%d %H:%M:%S") if r.wa_sent_at else "",
            ]
            for r in rows
        ]

    if path.suffix.lower() == ".xlsx":
        import openpyxl
        from openpyxl.styles import Font, PatternFill

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Campaign Report"
        ws.append(headers)
        header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
        for row_vals in data:
            ws.append(row_vals)
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(48, max(12, max_len + 3))
        wb.save(str(path))
    else:
        with path.open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(headers)
            writer.writerows(data)
    return path


def export_contacts(output_path: str | Path, list_id: Optional[int] = None) -> Path:
    """Export contacts (with consent & custom fields) as XLSX or CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with session_scope() as session:
        q = session.query(Contact)
        if list_id is not None:
            q = q.filter(Contact.list_id == list_id)
        contacts = q.order_by(Contact.id.asc()).all()
        custom_keys: List[str] = []
        seen = set()
        for c in contacts:
            for k in c.custom_fields.keys():
                if k not in seen and k not in {"Name", "Email", "Phone", "Experience", "City", "State", "Organization"}:
                    seen.add(k)
                    custom_keys.append(k)
        headers = [
            "Name",
            "Email",
            "Phone",
            "Experience",
            "City",
            "State",
            "Organization",
            "Email Valid",
            "Phone Valid",
            "Email Consent",
            "WhatsApp Consent",
            "Email Opted Out",
            "WhatsApp Opted Out",
        ] + custom_keys
        data = []
        for c in contacts:
            cf = c.custom_fields
            row = [
                c.name,
                c.email,
                c.phone_e164 or c.phone_raw,
                c.experience,
                c.city,
                c.state,
                c.organization,
                "Yes" if c.email_valid else "No",
                "Yes" if c.phone_valid else "No",
                "Yes" if c.email_consent else "No",
                "Yes" if c.whatsapp_consent else "No",
                "Yes" if c.email_opted_out else "No",
                "Yes" if c.whatsapp_opted_out else "No",
            ] + [str(cf.get(k, "")) for k in custom_keys]
            data.append(row)

    if path.suffix.lower() == ".xlsx":
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Contacts"
        ws.append(headers)
        for r in data:
            ws.append(r)
        wb.save(str(path))
    else:
        with path.open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(headers)
            writer.writerows(data)
    return path


def export_activity_logs(output_path: str | Path, level: str = "", channel: str = "") -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = ["Timestamp", "Level", "Category", "Channel", "Campaign ID", "Recipient", "Target", "Message"]
    with session_scope() as session:
        q = session.query(ActivityLog)
        if level:
            q = q.filter(ActivityLog.level == level)
        if channel:
            q = q.filter(ActivityLog.channel == channel)
        logs = q.order_by(ActivityLog.created_at.desc()).limit(10000).all()
        data = [
            [
                l.created_at.strftime("%Y-%m-%d %H:%M:%S") if l.created_at else "",
                l.level,
                l.category,
                l.channel,
                l.campaign_id or "",
                l.recipient_name,
                l.recipient_target,
                l.message,
            ]
            for l in logs
        ]

    if path.suffix.lower() == ".xlsx":
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Activity Logs"
        ws.append(headers)
        for r in data:
            ws.append(r)
        wb.save(str(path))
    else:
        with path.open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(headers)
            writer.writerows(data)
    return path
