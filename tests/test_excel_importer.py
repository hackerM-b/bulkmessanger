"""Tests for Excel/CSV importer, column mapping, validation, duplicates, and DB commit."""

from __future__ import annotations

from pathlib import Path

import openpyxl

from counselreach.core.database import init_database, reset_engine, session_scope
from counselreach.core.excel_importer import (
    analyze_sheet,
    build_import_preview,
    commit_import,
    list_sheets,
    read_sheet,
    validate_email_address,
    validate_phone_number,
)
from counselreach.core.models import Contact, ContactList, ImportBatch


def test_email_and_phone_validation():
    ok, em = validate_email_address("  Rahul.Sharma@Example.COM ")
    assert ok and em == "rahul.sharma@example.com"
    ok_bad, _ = validate_email_address("not-an-email")
    assert not ok_bad

    ph_ok, ph = validate_phone_number("9876543210", default_region="IN")
    assert ph_ok and ph == "+919876543210"
    ph_bad, _ = validate_phone_number("123")
    assert not ph_bad


def test_xlsx_multi_sheet_mapping_duplicates_and_commit(tmp_path: Path):
    xlsx = tmp_path / "advocates.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Main"
    ws.append(["Advocate Name", "Experience", "Mobile Number", "Email Address", "City", "College"])
    ws.append(["Rahul Sharma", "12 Years", "9876543210", "rahul@example.com", "Indore", "DAVV"])
    ws.append(["Amit Verma", "8 Years", "9876543211", "amit@example.com", "Bhopal", "NLIU"])
    # Duplicate email
    ws.append(["Rahul Duplicate", "12 Years", "9876543299", "rahul@example.com", "Indore", "DAVV"])
    # Invalid email & phone + empty name
    ws.append(["", "3 Years", "12", "bad-email", "Ujjain", "Vikram"])
    ws2 = wb.create_sheet("SheetTwo")
    ws2.append(["Name", "Email"])
    ws2.append(["Extra", "extra@example.com"])
    wb.save(str(xlsx))

    sheets = list_sheets(xlsx)
    assert sheets == ["Main", "SheetTwo"]

    sd = read_sheet(xlsx, "Main")
    assert sd.sheet_name == "Main"
    assert len(sd.rows) == 4

    cols, mapping = analyze_sheet(sd)
    assert mapping["Advocate Name"] == "Name"
    assert mapping["Experience"] == "Experience"
    assert mapping["Mobile Number"] == "Phone"
    assert mapping["Email Address"] == "Email"
    assert mapping["City"] == "City"
    assert mapping["College"] == "Custom"

    preview = build_import_preview(sd, mapping, default_region="IN")
    assert preview.total_rows == 4
    assert preview.valid_email_count == 3
    assert preview.invalid_email_count == 1
    assert preview.valid_phone_count == 3
    assert preview.invalid_phone_count == 1
    assert preview.duplicate_count == 1
    assert preview.missing_name_count == 1

    db_file = tmp_path / "test.db"
    reset_engine()
    init_database(db_file)
    try:
        with session_scope() as session:
            clist, batch = commit_import(session, preview, "Indore Advocates", skip_duplicates=True, skip_invalid=False)
            assert clist.id is not None
            assert batch.imported_rows == 3
            assert batch.skipped_rows == 1

        with session_scope() as session:
            assert session.query(ContactList).count() == 1
            assert session.query(ImportBatch).count() == 1
            contacts = session.query(Contact).order_by(Contact.id.asc()).all()
            assert len(contacts) == 3
            assert contacts[0].custom_fields["College"] == "DAVV"
            assert contacts[0].to_merge_dict()["Name"] == "Rahul Sharma"
    finally:
        reset_engine()


def test_csv_import(tmp_path: Path):
    csv_path = tmp_path / "contacts.csv"
    csv_path.write_text(
        "Full Name,Email,Phone,City\nPriya Jain,priya@example.com,9876543212,Ujjain\n",
        encoding="utf-8",
    )
    sd = read_sheet(csv_path)
    _, mapping = analyze_sheet(sd)
    assert mapping["Full Name"] == "Name"
    preview = build_import_preview(sd, mapping)
    assert preview.total_rows == 1
    assert preview.valid_email_count == 1
    assert preview.valid_phone_count == 1
