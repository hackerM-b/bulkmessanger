"""Tests for TXT & DOCX message importer and attachment validation."""

from __future__ import annotations

from pathlib import Path

from counselreach.core.attachments import (
    delete_attachment,
    store_attachment,
    validate_attachment_file,
)
from counselreach.core.database import init_database, reset_engine, session_scope
from counselreach.core.document_importer import import_message_file
from counselreach.core.models import Attachment


def test_import_txt_message(tmp_path: Path):
    p = tmp_path / "msg.txt"
    p.write_text("Subject: Opportunity\n\nDear [Name],\nWe noticed [Experience].", encoding="utf-8")
    doc = import_message_file(p)
    assert doc.suggested_subject == "Opportunity"
    assert "Dear [Name]" in doc.plain_text
    assert "<p>" in doc.html_content


def test_import_docx_message(tmp_path: Path):
    from docx import Document

    p = tmp_path / "invite.docx"
    d = Document()
    d.add_heading("Professional Invitation", level=1)
    para = d.add_paragraph("Dear ")
    r = para.add_run("[Name]")
    r.bold = True
    d.add_paragraph("Bullet one", style="List Bullet")
    d.save(str(p))

    doc = import_message_file(p)
    assert doc.suggested_subject == "Professional Invitation"
    assert "<strong>[Name]</strong>" in doc.html_content
    assert "<ul>" in doc.html_content
    assert "• Bullet one" in doc.plain_text


def test_attachment_validation_and_storage(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("COUNSELREACH_DATA_DIR", str(tmp_path / "data"))
    bad = tmp_path / "script.exe"
    bad.write_bytes(b"MZ")
    res_bad = validate_attachment_file(bad)
    assert not res_bad.valid

    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    assert not validate_attachment_file(empty).valid

    good = tmp_path / "brochure.txt"
    good.write_text("CounselReach Brochure", encoding="utf-8")
    res_good = validate_attachment_file(good)
    assert res_good.valid
    assert res_good.email_compatible
    assert res_good.whatsapp_compatible

    reset_engine()
    init_database(tmp_path / "data" / "test.db")
    try:
        with session_scope() as session:
            att1, _ = store_attachment(session, good)
            att2, _ = store_attachment(session, good)  # SHA-256 dedupe
            assert att1.id == att2.id
            assert session.query(Attachment).count() == 1
            assert delete_attachment(session, att1.id)
            assert session.query(Attachment).count() == 0
    finally:
        reset_engine()
