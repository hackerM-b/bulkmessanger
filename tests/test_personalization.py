"""Tests for the CounselReach Dynamic Personalization Engine."""

from __future__ import annotations

import pytest

from counselreach.core.personalization import (
    extract_placeholders,
    get_available_field_names,
    has_unresolved_placeholders,
    html_to_plain_text,
    render_template,
    validate_template_for_recipients,
)


def test_bracket_and_mustache_rendering():
    rec = {
        "Name": "Rahul Sharma",
        "Experience": "12 Years",
        "City": "Indore",
        "Email": "rahul@example.com",
        "Registration Number": "MP/1422/2014",
    }
    tpl = (
        "Dear [Name],\n"
        "We noticed your {{Experience}} of experience in [City].\n"
        "Reg: [Registration Number]"
    )
    rendered, unresolved = render_template(tpl, rec)
    assert unresolved == []
    assert "Dear Rahul Sharma," in rendered
    assert "12 Years of experience in Indore." in rendered
    assert "Reg: MP/1422/2014" in rendered
    assert has_unresolved_placeholders(rendered) == []


def test_alias_resolution():
    rec = {
        "Advocate Name": "Priya Jain",
        "Years of Experience": "5 Years",
        "Mobile Number": "+919876543212",
    }
    rendered, unres = render_template("Hi [Name], exp=[Experience], ph=[Phone]", rec)
    assert unres == []
    assert rendered == "Hi Priya Jain, exp=5 Years, ph=+919876543212"


def test_html_escaping_protects_markup():
    rec = {"Name": "A & B <Law>"}
    rendered, unres = render_template("<p>Dear [Name]</p>", rec, is_html=True)
    assert unres == []
    assert rendered == "<p>Dear A &amp; B &lt;Law&gt;</p>"


def test_strict_mode_blocks_unresolved_placeholders():
    rec = {"Name": "Amit Verma"}
    with pytest.raises(ValueError):
        render_template("Hello [Name], ref [NonExistent]", rec, strict=True)


def test_validation_detects_unknown_and_missing():
    cols = ["Name", "Experience", "City"]
    recipients = [
        {"Name": "Rahul Sharma", "Experience": "12 Years", "City": "Indore"},
        {"Name": "Amit Verma", "Experience": "", "City": "Bhopal"},
        {"Name": "", "Experience": "5 Years", "City": "Ujjain"},
    ]
    report = validate_template_for_recipients(
        ["Dear [Name], exp [Experience], [UnknownCol]"],
        cols,
        recipients,
    )
    assert "[UnknownCol]" in report.unknown_placeholders
    assert report.has_errors
    assert report.missing_value_counts.get("[Experience]") == 1
    assert 1 in report.invalid_recipient_indices
    assert 2 in report.invalid_recipient_indices


def test_extract_and_available_fields():
    tokens = extract_placeholders("Hi [Name], {{City}}, [Name], [College]")
    assert [t.field_name for t in tokens] == ["Name", "City", "College"]
    fields = get_available_field_names(["Advocate Name", "Registration Number", "College"])
    assert "Name" in fields
    assert "Registration Number" in fields
    assert "College" in fields


def test_html_to_plain_text():
    out = html_to_plain_text("<p>Hello <b>Rahul</b></p><ul><li>Item 1</li><li>Item 2</li></ul>")
    assert "Hello Rahul" in out
    assert "• Item 1" in out
    assert "• Item 2" in out
