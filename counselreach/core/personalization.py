"""Advanced Dynamic Personalization Engine for CounselReach.

Supports both placeholder formats:
- Bracket syntax:   [Name], [Experience], [City], [Registration Number]
- Mustache syntax:  {{Name}}, {{Experience}}, {{City}}, {{Registration Number}}

Features:
- Case-insensitive & whitespace-tolerant matching
- Canonical alias resolution (e.g. 'Full Name' / 'Advocate Name' -> [Name])
- Automatic placeholder extraction from template text/HTML
- Unknown placeholder detection (never send unresolved tokens!)
- Missing / empty recipient value checks
- Safe HTML escaping for email bodies (while preserving markup outside tokens)
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

# Matches either {{Field Name}} or [Field Name]
# Avoids matching CSS attribute selectors / JS arrays / long prose in brackets by constraining chars.
PLACEHOLDER_PATTERN = re.compile(
    r"(\{\{\s*([A-Za-z0-9_][A-Za-z0-9_\s\-/\.]*?)\s*\}\}|\[([A-Za-z][A-Za-z0-9_\s\-/\.]*?)\])"
)

# Common Excel column aliases mapped to canonical field names
CANONICAL_ALIASES: Dict[str, Tuple[str, ...]] = {
    "Name": (
        "name",
        "full name",
        "fullname",
        "advocate name",
        "contact name",
        "recipient name",
        "counsel name",
        "client name",
        "person name",
        "candidate name",
        "lawyer name",
        "first name",
        "member name",
    ),
    "Email": (
        "email",
        "email address",
        "e-mail",
        "e-mail address",
        "mail",
        "mail id",
        "email id",
        "work email",
        "official email",
    ),
    "Phone": (
        "phone",
        "phone number",
        "mobile",
        "mobile number",
        "whatsapp",
        "whatsapp number",
        "contact number",
        "cell",
        "tel",
        "telephone",
        "number",
        "mob",
        "mob no",
        "ph",
        "ph no",
    ),
    "Experience": (
        "experience",
        "exp",
        "years of experience",
        "total experience",
        "work experience",
        "practice years",
        "standing",
        "years",
    ),
    "City": (
        "city",
        "town",
        "location",
        "district",
        "place",
        "bar city",
    ),
    "State": (
        "state",
        "province",
        "region",
        "territory",
    ),
    "Organization": (
        "organization",
        "organisation",
        "company",
        "firm",
        "law firm",
        "chamber",
        "chambers",
        "institution",
        "office",
        "bar council",
    ),
}


def normalize_field_key(name: str) -> str:
    """Normalize a column header or placeholder name for fuzzy matching."""
    return re.sub(r"\s+", " ", (name or "").strip().lower().replace("_", " "))


@dataclass
class PlaceholderToken:
    raw: str
    field_name: str
    normalized: str
    style: str  # 'bracket' or 'mustache'


@dataclass
class ValidationIssue:
    severity: str  # 'error' or 'warning'
    code: str
    message: str
    field_name: str = ""
    recipient_name: str = ""


@dataclass
class ValidationReport:
    used_placeholders: List[str] = field(default_factory=list)
    unknown_placeholders: List[str] = field(default_factory=list)
    missing_value_counts: Dict[str, int] = field(default_factory=dict)
    issues: List[ValidationIssue] = field(default_factory=list)
    invalid_recipient_indices: Set[int] = field(default_factory=set)

    @property
    def has_errors(self) -> bool:
        return any(i.severity == "error" for i in self.issues)

    @property
    def has_warnings(self) -> bool:
        return any(i.severity == "warning" for i in self.issues)


def extract_placeholders(text: str) -> List[PlaceholderToken]:
    """Return unique placeholders found in text, preserving appearance order."""
    if not text:
        return []
    seen: Set[str] = set()
    tokens: List[PlaceholderToken] = []
    for match in PLACEHOLDER_PATTERN.finditer(text):
        raw = match.group(0)
        mustache_name = match.group(2)
        bracket_name = match.group(3)
        name = (mustache_name if mustache_name is not None else bracket_name).strip()
        style = "mustache" if mustache_name is not None else "bracket"
        norm = normalize_field_key(name)
        if not norm:
            continue
        # Ignore common HTML/CSS/prose tokens if accidental
        if norm in {"a", "b", "i", "u", "p", "br"} and style == "bracket":
            continue
        if norm not in seen:
            seen.add(norm)
            tokens.append(PlaceholderToken(raw=raw, field_name=name, normalized=norm, style=style))
    return tokens


def _build_lookup(merge_data: Dict[str, object]) -> Dict[str, str]:
    """Build case-insensitive lookup dictionary including canonical aliases."""
    lookup: Dict[str, str] = {}
    for k, v in merge_data.items():
        val = "" if v is None else str(v).strip()
        norm_k = normalize_field_key(str(k))
        if norm_k:
            lookup[norm_k] = val

    # Populate canonical keys if missing and an alias is present
    for canonical, aliases in CANONICAL_ALIASES.items():
        canon_norm = normalize_field_key(canonical)
        if not lookup.get(canon_norm):
            for alias in aliases:
                if lookup.get(alias):
                    lookup[canon_norm] = lookup[alias]
                    break
    return lookup


def get_available_field_names(column_names: Iterable[str]) -> List[str]:
    """Return ordered list of standard + custom fields suitable for the Dynamic Fields panel."""
    standard_order = ["Name", "Experience", "Email", "Phone", "City", "State", "Organization"]
    result: List[str] = []
    seen: Set[str] = set()

    col_list = [str(c).strip() for c in column_names if str(c).strip()]
    col_norms = {normalize_field_key(c) for c in col_list}

    # Include standard fields first
    for std in standard_order:
        norm = normalize_field_key(std)
        if norm not in seen:
            result.append(std)
            seen.add(norm)

    # Append all custom Excel columns
    for col in col_list:
        norm = normalize_field_key(col)
        if norm and norm not in seen:
            # Skip obvious aliases already represented by canonical names unless exact
            result.append(col)
            seen.add(norm)

    return result


def resolve_placeholder_value(field_name: str, lookup: Dict[str, str]) -> Tuple[bool, str]:
    """Look up a field value in the normalized merge dict. Returns (found, value)."""
    norm = normalize_field_key(field_name)
    if norm in lookup:
        return True, lookup[norm]

    # Check if placeholder itself is an alias for a canonical key
    for canonical, aliases in CANONICAL_ALIASES.items():
        canon_norm = normalize_field_key(canonical)
        if norm == canon_norm or norm in aliases:
            if canon_norm in lookup:
                return True, lookup[canon_norm]
            for alias in aliases:
                if alias in lookup:
                    return True, lookup[alias]
    return False, ""


def render_template(
    template: str,
    merge_data: Dict[str, object],
    *,
    is_html: bool = False,
    strict: bool = False,
) -> Tuple[str, List[str]]:
    """Render placeholders in template using merge_data.

    Returns: (rendered_text, unresolved_placeholders)
    When strict=True, raises ValueError if any placeholder cannot be resolved or is empty.
    """
    if not template:
        return "", []
    lookup = _build_lookup(merge_data)
    unresolved: List[str] = []

    def _replace(match: re.Match[str]) -> str:
        raw = match.group(0)
        mustache_name = match.group(2)
        bracket_name = match.group(3)
        name = (mustache_name if mustache_name is not None else bracket_name).strip()
        norm = normalize_field_key(name)
        if norm in {"a", "b", "i", "u", "p", "br"} and bracket_name is not None:
            return raw

        found, value = resolve_placeholder_value(name, lookup)
        if not found:
            if raw not in unresolved:
                unresolved.append(raw)
            return raw
        if not value:
            if raw not in unresolved:
                unresolved.append(raw)
            return ""
        return html.escape(value) if is_html else value

    rendered = PLACEHOLDER_PATTERN.sub(_replace, template)
    if strict and unresolved:
        raise ValueError(f"Unresolved or empty placeholders: {', '.join(unresolved)}")
    return rendered, unresolved


def has_unresolved_placeholders(text: str) -> List[str]:
    """Detect any remaining [Placeholder] or {{Placeholder}} tokens after rendering."""
    return [t.raw for t in extract_placeholders(text)]


def validate_template_for_recipients(
    templates: Sequence[str],
    available_columns: Sequence[str],
    recipients: Sequence[Dict[str, object]],
    *,
    require_name: bool = True,
) -> ValidationReport:
    """Validate placeholders against known columns and actual recipient records."""
    report = ValidationReport()
    known_norms: Set[str] = {normalize_field_key(c) for c in available_columns if str(c).strip()}
    for std, aliases in CANONICAL_ALIASES.items():
        known_norms.add(normalize_field_key(std))
        for a in aliases:
            known_norms.add(a)

    # Extract all used tokens across provided template strings (subject, HTML, WhatsApp)
    used_tokens: List[PlaceholderToken] = []
    seen_norms: Set[str] = set()
    for tmpl in templates:
        for tok in extract_placeholders(tmpl or ""):
            if tok.normalized not in seen_norms:
                seen_norms.add(tok.normalized)
                used_tokens.append(tok)
                report.used_placeholders.append(tok.raw)

    # Check unknown placeholders against actual data columns + canonical keys
    sample_lookup_keys: Set[str] = {normalize_field_key(c) for c in available_columns if str(c).strip()}
    # Canonical fields are always recognized if recipients have any data for them
    canonical_present: Set[str] = set()
    for r in recipients:
        lu = _build_lookup(r)
        for k, v in lu.items():
            if v:
                canonical_present.add(k)

    for tok in used_tokens:
        is_known = tok.normalized in sample_lookup_keys or tok.normalized in canonical_present
        if not is_known:
            # Check alias match against available columns
            for canonical, aliases in CANONICAL_ALIASES.items():
                cn = normalize_field_key(canonical)
                if tok.normalized == cn or tok.normalized in aliases:
                    if cn in sample_lookup_keys or any(a in sample_lookup_keys for a in aliases) or cn in canonical_present:
                        is_known = True
                        break
        if not is_known:
            # Still distinguish completely unknown vs empty-in-all-rows
            if tok.normalized not in known_norms:
                report.unknown_placeholders.append(tok.raw)
                report.issues.append(
                    ValidationIssue(
                        severity="error",
                        code="unknown_placeholder",
                        field_name=tok.field_name,
                        message=f"Unknown placeholder {tok.raw} — not found in the selected Excel columns.",
                    )
                )

    # Per-recipient checks
    for idx, rec in enumerate(recipients):
        lu = _build_lookup(rec)
        rec_name = lu.get("name") or f"Row {idx + 1}"
        if require_name and not lu.get("name"):
            report.invalid_recipient_indices.add(idx)
            report.issues.append(
                ValidationIssue(
                    severity="warning",
                    code="empty_name",
                    field_name="Name",
                    recipient_name=rec_name,
                    message=f"Recipient #{idx + 1} has an empty Name field.",
                )
            )
        for tok in used_tokens:
            if tok.raw in report.unknown_placeholders:
                continue
            found, val = resolve_placeholder_value(tok.field_name, lu)
            if not found or not val:
                report.missing_value_counts[tok.raw] = report.missing_value_counts.get(tok.raw, 0) + 1
                report.invalid_recipient_indices.add(idx)

    for raw_tok, count in report.missing_value_counts.items():
        report.issues.append(
            ValidationIssue(
                severity="warning",
                code="missing_value",
                field_name=raw_tok,
                message=f"{count} recipient(s) are missing a value for {raw_tok}.",
            )
        )

    return report


def html_to_plain_text(html_content: str) -> str:
    """Convert basic HTML from the rich-text editor into clean plain text fallback."""
    if not html_content:
        return ""
    text = html_content
    text = re.sub(r"(?i)<style[^>]*>.*?</style>", "", text, flags=re.DOTALL)
    text = re.sub(r"(?i)<script[^>]*>.*?</script>", "", text, flags=re.DOTALL)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|h[1-6]|tr)>", "\n\n", text)
    text = re.sub(r"(?i)<li[^>]*>", "• ", text)
    text = re.sub(r"(?i)</li>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
