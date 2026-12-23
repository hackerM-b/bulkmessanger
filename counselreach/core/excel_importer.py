"""Excel (XLSX/XLS) and CSV Importer with Intelligent Column Mapping & Validation.

Features:
- Multi-sheet XLSX / XLS inspection and sheet selection
- CSV with automatic encoding & delimiter sniffing
- Automatic column header recognition and fuzzy alias mapping
- Sample-based data type detection (email, phone, integer, date, text)
- RFC email validation via email-validator
- International phone validation & E.164 normalization via phonenumbers
- Duplicate detection (by email or normalized phone within file and optionally DB)
- Detailed preview summary before committing anything to SQLite
- Preserves ALL original Excel columns inside custom_fields_json for dynamic personalization
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from counselreach.core.models import Contact, ContactList, ImportBatch
from counselreach.core.personalization import CANONICAL_ALIASES, normalize_field_key

logger = logging.getLogger(__name__)

STANDARD_TARGET_FIELDS = [
    "ignore",
    "Name",
    "Email",
    "Phone",
    "Experience",
    "City",
    "State",
    "Organization",
    "Custom",
]

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


@dataclass
class ColumnInfo:
    index: int
    header: str
    detected_type: str  # 'email', 'phone', 'number', 'text', 'empty'
    suggested_target: str  # one of STANDARD_TARGET_FIELDS (excluding 'ignore' when matched)
    sample_values: List[str] = field(default_factory=list)
    non_empty_count: int = 0


@dataclass
class ParsedRow:
    row_number: int  # 1-based Excel row number (excluding header)
    raw: Dict[str, str]
    name: str = ""
    email: str = ""
    email_valid: bool = False
    phone_raw: str = ""
    phone_e164: str = ""
    phone_valid: bool = False
    experience: str = ""
    city: str = ""
    state: str = ""
    organization: str = ""
    is_duplicate: bool = False
    duplicate_reason: str = ""
    issues: List[str] = field(default_factory=list)


@dataclass
class SheetData:
    file_path: str
    file_name: str
    sheet_name: str
    available_sheets: List[str]
    headers: List[str]
    rows: List[List[str]]


@dataclass
class ImportPreview:
    sheet_data: SheetData
    columns: List[ColumnInfo]
    mapping: Dict[str, str]  # header -> target field
    parsed_rows: List[ParsedRow]
    total_rows: int = 0
    valid_email_count: int = 0
    invalid_email_count: int = 0
    valid_phone_count: int = 0
    invalid_phone_count: int = 0
    missing_name_count: int = 0
    missing_contact_count: int = 0
    duplicate_count: int = 0
    invalid_record_count: int = 0


def _cell_to_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return f"{val:g}"
    if hasattr(val, "strftime"):
        try:
            return val.strftime("%Y-%m-%d")
        except Exception:
            pass
    return str(val).strip()


def list_sheets(file_path: str | Path) -> List[str]:
    """Return available sheet names for XLSX, XLS, or CSV."""
    path = Path(file_path)
    ext = path.suffix.lower()
    if ext == ".csv":
        return ["CSV Data"]
    if ext in (".xlsx", ".xlsm"):
        import openpyxl

        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()
    if ext == ".xls":
        import xlrd

        wb = xlrd.open_workbook(str(path), on_demand=True)
        try:
            return list(wb.sheet_names())
        finally:
            wb.release_resources()
    raise ValueError(f"Unsupported spreadsheet format: {ext}. Please upload XLSX, XLS, or CSV.")


def read_sheet(file_path: str | Path, sheet_name: Optional[str] = None) -> SheetData:
    """Read headers and stringified rows from an XLSX, XLS, or CSV file."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    ext = path.suffix.lower()
    sheets = list_sheets(path)
    chosen = sheet_name if sheet_name in sheets else sheets[0]

    raw_rows: List[List[str]] = []
    if ext == ".csv":
        raw_bytes = path.read_bytes()
        text = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = raw_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw_bytes.decode("utf-8", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.reader(io.StringIO(text), dialect)
        raw_rows = [[c.strip() for c in row] for row in reader]
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl

        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        try:
            ws = wb[chosen]
            for row in ws.iter_rows(values_only=True):
                raw_rows.append([_cell_to_str(c) for c in row])
        finally:
            wb.close()
    elif ext == ".xls":
        import xlrd

        wb = xlrd.open_workbook(str(path))
        try:
            ws = wb.sheet_by_name(chosen)
            for r_idx in range(ws.nrows):
                row_vals = [_cell_to_str(ws.cell_value(r_idx, c_idx)) for c_idx in range(ws.ncols)]
                raw_rows.append(row_vals)
        finally:
            wb.release_resources()
    else:
        raise ValueError(f"Unsupported spreadsheet format: {ext}")

    # Drop leading completely blank rows
    non_empty_rows = [r for r in raw_rows if any(cell.strip() for cell in r)]
    if not non_empty_rows:
        return SheetData(
            file_path=str(path),
            file_name=path.name,
            sheet_name=chosen,
            available_sheets=sheets,
            headers=[],
            rows=[],
        )

    header_row = non_empty_rows[0]
    width = max(len(r) for r in non_empty_rows)
    headers: List[str] = []
    used_names: Dict[str, int] = {}
    for idx in range(width):
        raw_h = header_row[idx].strip() if idx < len(header_row) else ""
        if not raw_h:
            raw_h = f"Column {idx + 1}"
        count = used_names.get(raw_h.lower(), 0)
        used_names[raw_h.lower()] = count + 1
        final_h = raw_h if count == 0 else f"{raw_h} ({count + 1})"
        headers.append(final_h)

    data_rows: List[List[str]] = []
    for r in non_empty_rows[1:]:
        padded = r + [""] * (width - len(r))
        if any(cell.strip() for cell in padded[:width]):
            data_rows.append(padded[:width])

    return SheetData(
        file_path=str(path),
        file_name=path.name,
        sheet_name=chosen,
        available_sheets=sheets,
        headers=headers,
        rows=data_rows,
    )


def validate_email_address(email: str) -> Tuple[bool, str]:
    """Validate and normalize email address."""
    cleaned = (email or "").strip()
    if not cleaned:
        return False, ""
    try:
        from email_validator import validate_email as _ev

        info = _ev(cleaned, check_deliverability=False)
        return True, info.normalized.lower()
    except Exception:
        if EMAIL_REGEX.match(cleaned):
            return True, cleaned.lower()
        return False, cleaned.lower()


def validate_phone_number(phone: str, default_region: str = "IN") -> Tuple[bool, str]:
    """Validate phone number and normalize to E.164 format."""
    cleaned = (phone or "").strip()
    if not cleaned:
        return False, ""
    # Strip trailing ".0" artifact from Excel float formatting
    cleaned = re.sub(r"\.0$", "", cleaned)
    try:
        import phonenumbers

        parsed = phonenumbers.parse(cleaned, None if cleaned.startswith("+") else (default_region or "IN"))
        if phonenumbers.is_valid_number(parsed) or phonenumbers.is_possible_number(parsed):
            # Strict check: valid number preferred; accept possible only if length >= 10
            digits = re.sub(r"\D", "", cleaned)
            if phonenumbers.is_valid_number(parsed):
                return True, phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
            if len(digits) >= 10 and phonenumbers.is_possible_number(parsed):
                return True, phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        return False, cleaned
    except Exception:
        digits = re.sub(r"\D", "", cleaned)
        if 10 <= len(digits) <= 15:
            prefix = "+" if cleaned.startswith("+") else ("+91" if default_region == "IN" and len(digits) == 10 else "+")
            return True, f"{prefix}{digits}"
        return False, cleaned


def _detect_column_type(values: Sequence[str]) -> str:
    non_empty = [v.strip() for v in values if v and v.strip()]
    if not non_empty:
        return "empty"
    sample = non_empty[:50]
    email_hits = sum(1 for v in sample if "@" in v and "." in v.split("@")[-1])
    phone_hits = sum(1 for v in sample if 8 <= len(re.sub(r"\D", "", v)) <= 15 and re.fullmatch(r"[\d\s\+\-\(\)\.]+", v))
    num_hits = sum(1 for v in sample if re.fullmatch(r"-?\d+(\.\d+)?", v.replace(",", "")))

    ratio = len(sample)
    if email_hits / ratio >= 0.6:
        return "email"
    if phone_hits / ratio >= 0.6:
        return "phone"
    if num_hits / ratio >= 0.8:
        return "number"
    return "text"


def suggest_column_mapping(header: str, detected_type: str, already_mapped: Set[str]) -> str:
    """Intelligently guess target field from header name and detected data type."""
    norm = normalize_field_key(header)
    # 1. Exact alias match
    for canonical, aliases in CANONICAL_ALIASES.items():
        if canonical in already_mapped:
            continue
        if norm == normalize_field_key(canonical) or norm in aliases:
            return canonical

    # 2. Substring heuristic
    substring_rules = [
        ("Email", ("email", "e-mail", "mail")),
        ("Phone", ("phone", "mobile", "whatsapp", "contact no", "cell", "mob")),
        ("Experience", ("experience", "exp", "years of")),
        ("Name", ("advocate", "full name", "contact name", "recipient", "counsel", "name")),
        ("City", ("city", "town", "district")),
        ("State", ("state", "province")),
        ("Organization", ("organization", "organisation", "company", "firm", "chamber")),
    ]
    for canonical, keywords in substring_rules:
        if canonical in already_mapped:
            continue
        if any(kw in norm for kw in keywords):
            # Avoid mapping "Company Name" to "Name"
            if canonical == "Name" and any(x in norm for x in ("company", "firm", "college", "org", "city", "state")):
                continue
            return canonical

    # 3. Data type fallback
    if detected_type == "email" and "Email" not in already_mapped:
        return "Email"
    if detected_type == "phone" and "Phone" not in already_mapped:
        return "Phone"

    return "Custom"


def analyze_sheet(sheet: SheetData) -> Tuple[List[ColumnInfo], Dict[str, str]]:
    """Inspect all columns, detect types, and propose intelligent mappings."""
    columns: List[ColumnInfo] = []
    mapping: Dict[str, str] = {}
    used_canonical: Set[str] = set()

    for idx, header in enumerate(sheet.headers):
        col_vals = [row[idx] if idx < len(row) else "" for row in sheet.rows]
        non_empty = [v for v in col_vals if v.strip()]
        dtype = _detect_column_type(col_vals)
        suggested = suggest_column_mapping(header, dtype, used_canonical)
        if suggested in ("Name", "Email", "Phone", "Experience", "City", "State", "Organization"):
            used_canonical.add(suggested)
        columns.append(
            ColumnInfo(
                index=idx,
                header=header,
                detected_type=dtype,
                suggested_target=suggested,
                sample_values=non_empty[:5],
                non_empty_count=len(non_empty),
            )
        )
        mapping[header] = suggested

    return columns, mapping


def build_import_preview(
    sheet: SheetData,
    mapping: Dict[str, str],
    *,
    default_region: str = "IN",
    existing_emails: Optional[Set[str]] = None,
    existing_phones: Optional[Set[str]] = None,
) -> ImportPreview:
    """Validate all rows according to mapping and return a complete ImportPreview."""
    columns, _ = analyze_sheet(sheet)
    seen_emails: Set[str] = set(e.lower() for e in (existing_emails or set()) if e)
    seen_phones: Set[str] = set(p for p in (existing_phones or set()) if p)

    parsed_rows: List[ParsedRow] = []
    valid_email_count = 0
    invalid_email_count = 0
    valid_phone_count = 0
    invalid_phone_count = 0
    missing_name_count = 0
    missing_contact_count = 0
    duplicate_count = 0
    invalid_record_count = 0

    for row_idx, cells in enumerate(sheet.rows, start=1):
        raw_dict: Dict[str, str] = {}
        for col_idx, header in enumerate(sheet.headers):
            val = cells[col_idx].strip() if col_idx < len(cells) else ""
            raw_dict[header] = val

        pr = ParsedRow(row_number=row_idx, raw=raw_dict)
        for header, target in mapping.items():
            if target == "ignore":
                continue
            val = raw_dict.get(header, "")
            if target == "Name" and val:
                pr.name = val if not pr.name else f"{pr.name} {val}"
            elif target == "Email" and val and not pr.email:
                ok, norm_email = validate_email_address(val)
                pr.email = norm_email
                pr.email_valid = ok
            elif target == "Phone" and val and not pr.phone_raw:
                ok, norm_phone = validate_phone_number(val, default_region=default_region)
                pr.phone_raw = val
                pr.phone_e164 = norm_phone if ok else ""
                pr.phone_valid = ok
            elif target == "Experience" and val and not pr.experience:
                pr.experience = val
            elif target == "City" and val and not pr.city:
                pr.city = val
            elif target == "State" and val and not pr.state:
                pr.state = val
            elif target == "Organization" and val and not pr.organization:
                pr.organization = val

        # Stats & issues
        if not pr.name:
            missing_name_count += 1
            pr.issues.append("Missing Name")

        if pr.email:
            if pr.email_valid:
                valid_email_count += 1
            else:
                invalid_email_count += 1
                pr.issues.append(f"Invalid email ({pr.email})")

        if pr.phone_raw:
            if pr.phone_valid:
                valid_phone_count += 1
            else:
                invalid_phone_count += 1
                pr.issues.append(f"Invalid phone ({pr.phone_raw})")

        if not pr.email_valid and not pr.phone_valid:
            missing_contact_count += 1
            pr.issues.append("No valid email or phone")

        # Duplicate detection
        dup_reasons: List[str] = []
        if pr.email_valid and pr.email in seen_emails:
            dup_reasons.append(f"Duplicate email ({pr.email})")
        if pr.phone_valid and pr.phone_e164 in seen_phones:
            dup_reasons.append(f"Duplicate phone ({pr.phone_e164})")

        if dup_reasons:
            pr.is_duplicate = True
            pr.duplicate_reason = "; ".join(dup_reasons)
            duplicate_count += 1
        else:
            if pr.email_valid:
                seen_emails.add(pr.email)
            if pr.phone_valid:
                seen_phones.add(pr.phone_e164)

        if pr.issues:
            invalid_record_count += 1

        parsed_rows.append(pr)

    return ImportPreview(
        sheet_data=sheet,
        columns=columns,
        mapping=dict(mapping),
        parsed_rows=parsed_rows,
        total_rows=len(parsed_rows),
        valid_email_count=valid_email_count,
        invalid_email_count=invalid_email_count,
        valid_phone_count=valid_phone_count,
        invalid_phone_count=invalid_phone_count,
        missing_name_count=missing_name_count,
        missing_contact_count=missing_contact_count,
        duplicate_count=duplicate_count,
        invalid_record_count=invalid_record_count,
    )


def commit_import(
    session,
    preview: ImportPreview,
    list_name: str,
    *,
    description: str = "",
    skip_duplicates: bool = True,
    skip_invalid: bool = False,
    whatsapp_consent: bool = True,
    email_consent: bool = True,
    existing_list_id: Optional[int] = None,
) -> Tuple[ContactList, ImportBatch]:
    """Persist validated ImportPreview rows into SQLite transactionally."""
    if existing_list_id is not None:
        clist = session.get(ContactList, existing_list_id)
        if clist is None:
            raise ValueError("Selected contact list does not exist.")
        cols = list(dict.fromkeys(clist.detected_columns + preview.sheet_data.headers))
        clist.detected_columns = cols
        merged_map = dict(clist.column_mapping)
        merged_map.update(preview.mapping)
        clist.column_mapping = merged_map
        clist.source_file = preview.sheet_data.file_name
        clist.source_sheet = preview.sheet_data.sheet_name
    else:
        clean_name = list_name.strip()
        if not clean_name:
            raise ValueError("Contact list name is required.")
        # Ensure unique list name
        suffix = 1
        candidate = clean_name
        while session.query(ContactList).filter(ContactList.name == candidate).first():
            suffix += 1
            candidate = f"{clean_name} ({suffix})"
        clist = ContactList(
            name=candidate,
            description=description.strip(),
            source_file=preview.sheet_data.file_name,
            source_sheet=preview.sheet_data.sheet_name,
            detected_columns_json=json.dumps(preview.sheet_data.headers, ensure_ascii=False),
            column_mapping_json=json.dumps(preview.mapping, ensure_ascii=False),
        )
        session.add(clist)
        session.flush()

    batch = ImportBatch(
        list_id=clist.id,
        file_name=preview.sheet_data.file_name,
        sheet_name=preview.sheet_data.sheet_name,
        total_rows=preview.total_rows,
        duplicate_rows=preview.duplicate_count,
        invalid_rows=preview.invalid_record_count,
    )
    session.add(batch)
    session.flush()

    imported = 0
    skipped = 0
    warnings: List[str] = []

    for pr in preview.parsed_rows:
        if skip_duplicates and pr.is_duplicate:
            skipped += 1
            continue
        if skip_invalid and not pr.email_valid and not pr.phone_valid:
            skipped += 1
            continue

        # Store every non-ignored Excel column verbatim for dynamic personalization
        custom_data = {
            k: v for k, v in pr.raw.items() if preview.mapping.get(k, "Custom") != "ignore"
        }
        contact = Contact(
            list_id=clist.id,
            import_batch_id=batch.id,
            name=pr.name,
            email=pr.email,
            phone_raw=pr.phone_raw,
            phone_e164=pr.phone_e164,
            experience=pr.experience,
            city=pr.city,
            state=pr.state,
            organization=pr.organization,
            custom_fields_json=json.dumps(custom_data, ensure_ascii=False),
            email_valid=pr.email_valid,
            phone_valid=pr.phone_valid,
            whatsapp_consent=whatsapp_consent,
            email_consent=email_consent,
        )
        session.add(contact)
        imported += 1

    if preview.duplicate_count:
        warnings.append(f"{preview.duplicate_count} duplicate row(s) detected.")
    if preview.invalid_email_count:
        warnings.append(f"{preview.invalid_email_count} invalid email address(es).")
    if preview.invalid_phone_count:
        warnings.append(f"{preview.invalid_phone_count} invalid phone number(s).")
    if preview.missing_name_count:
        warnings.append(f"{preview.missing_name_count} row(s) missing Name.")

    batch.imported_rows = imported
    batch.skipped_rows = skipped
    batch.warnings_json = json.dumps(warnings, ensure_ascii=False)
    session.flush()
    return clist, batch
