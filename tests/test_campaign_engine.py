"""Tests for Campaign Engine: personalization, consent/suppression, pause/resume, retry, reports."""

from __future__ import annotations

import json
from pathlib import Path

from counselreach.core.campaign_engine import (
    CampaignRunner,
    get_campaign_stats,
    prepare_campaign_recipients,
    recover_interrupted_campaigns,
    retry_failed_recipients,
)
from counselreach.core.database import init_database, reset_engine, session_scope
from counselreach.core.integrations.mock_providers import MockEmailProvider, MockWhatsAppProvider
from counselreach.core.models import (
    Campaign,
    CampaignRecipient,
    Contact,
    ContactList,
    SuppressionEntry,
)
from counselreach.core.reporting import export_campaign_report


def test_campaign_engine_end_to_end(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("COUNSELREACH_DATA_DIR", str(tmp_path / "data"))
    reset_engine()
    init_database(tmp_path / "data" / "test.db")

    try:
        with session_scope() as session:
            cl = ContactList(name="Test Advocates", detected_columns_json=json.dumps(["Name", "Experience", "City"]))
            session.add(cl)
            session.flush()

            session.add_all([
                Contact(
                    list_id=cl.id, name="Rahul Sharma", email="rahul@example.com", email_valid=True,
                    phone_raw="9876543210", phone_e164="+919876543210", phone_valid=True,
                    experience="12 Years", city="Indore",
                    custom_fields_json=json.dumps({"Name": "Rahul Sharma", "Experience": "12 Years", "City": "Indore"}),
                ),
                Contact(
                    list_id=cl.id, name="Amit Verma", email="amit@example.com", email_valid=True,
                    phone_raw="9876543211", phone_e164="+919876543211", phone_valid=True,
                    experience="8 Years", city="Bhopal",
                    custom_fields_json=json.dumps({"Name": "Amit Verma", "Experience": "8 Years", "City": "Bhopal"}),
                ),
                Contact(
                    list_id=cl.id, name="Suppressed User", email="stop@example.com", email_valid=True,
                    phone_raw="9876543212", phone_e164="+919876543212", phone_valid=True,
                    experience="5 Years", city="Ujjain",
                    custom_fields_json=json.dumps({"Name": "Suppressed User", "Experience": "5 Years", "City": "Ujjain"}),
                ),
                Contact(
                    list_id=cl.id, name="Missing Exp", email="missing@example.com", email_valid=True,
                    phone_raw="9876543213", phone_e164="+919876543213", phone_valid=True,
                    experience="", city="Pune",
                    custom_fields_json=json.dumps({"Name": "Missing Exp", "Experience": "", "City": "Pune"}),
                ),
            ])
            session.add(SuppressionEntry(channel="both", identifier="stop@example.com", reason="Opted out"))
            session.add(SuppressionEntry(channel="whatsapp", identifier="+919876543212", reason="Opted out"))

            camp = Campaign(
                name="Test Multi-Channel",
                list_id=cl.id,
                channel_mode="both",
                channel_order="email_first",
                execution_mode="dry_run",
                email_subject="Hello [Name]",
                email_body_html="<p>Dear [Name], we saw your [Experience] experience in [City].</p>",
                email_body_text="Dear [Name], we saw your [Experience] experience in [City].",
                wa_body="Dear [Name], noticed [Experience] experience.",
                email_rate_per_minute=1000,
                wa_rate_per_minute=1000,
                max_retries=0,
                exclude_invalid_placeholders=True,
            )
            session.add(camp)
            session.flush()
            cid = camp.id

        summary = prepare_campaign_recipients(cid)
        assert summary["total"] == 4
        assert summary["email_eligible"] == 2
        assert summary["wa_eligible"] == 2

        mock_email = MockEmailProvider(fail_addresses={"amit@example.com"})
        mock_wa = MockWhatsAppProvider()
        runner = CampaignRunner(email_provider_override=mock_email, wa_provider_override=mock_wa)
        runner.start(cid)
        assert runner.wait_for(cid, timeout=15.0)

        # Verify personalization rendered cleanly
        assert len(mock_email.sent_messages) == 1
        assert mock_email.sent_messages[0]["subject"] == "Hello Rahul Sharma"
        assert "12 Years experience in Indore." in mock_email.sent_messages[0]["plain_body"]
        assert len(mock_wa.sent_messages) == 2
        assert any("Rahul Sharma" in m["body"] and "12 Years" in m["body"] for m in mock_wa.sent_messages)
        assert any("Amit Verma" in m["body"] and "8 Years" in m["body"] for m in mock_wa.sent_messages)

        stats = get_campaign_stats(cid)
        assert stats["email_sent"] == 1
        assert stats["wa_sent"] == 2
        assert stats["failed"] == 1
        assert stats["suppressed"] == 2  # email + wa for stop@example.com
        assert stats["skipped"] == 2  # email + wa for missing [Experience]

        # Test retry failed flow
        mock_email.fail_addresses.clear()
        retried = retry_failed_recipients(cid)
        assert retried == 1
        runner.resume(cid)
        assert runner.wait_for(cid, timeout=15.0)
        stats_after = get_campaign_stats(cid)
        assert stats_after["email_sent"] == 2
        assert stats_after["failed"] == 0

        # Verify configurable pacing delay helpers (Email: 5-15s, WA: 60-120s default 1-2 min)
        wait_em = runner._compute_send_interval("email", rate_per_minute=20)
        wait_wa = runner._compute_send_interval("whatsapp", rate_per_minute=1)
        assert 5.0 <= wait_em <= 15.0
        assert 60.0 <= wait_wa <= 120.0

        # Test restart recovery helper
        with session_scope() as session:
            c = session.get(Campaign, cid)
            c.status = "running"
            rec = session.query(CampaignRecipient).first()
            rec.email_status = "sending"
        recovered = recover_interrupted_campaigns()
        assert recovered >= 2

        # Test report export (XLSX & CSV)
        xlsx_out = export_campaign_report(cid, tmp_path / "report.xlsx")
        csv_out = export_campaign_report(cid, tmp_path / "report.csv")
        assert xlsx_out.exists() and xlsx_out.stat().st_size > 100
        assert csv_out.exists() and "Rahul Sharma" in csv_out.read_text(encoding="utf-8-sig")
    finally:
        reset_engine()
