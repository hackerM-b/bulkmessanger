"""Import message bodies from TXT, DOCX, and PDF files.

Preserves formatting (headings, bold, italic, underline, lists) into clean HTML
for Email Composer while also extracting clean plain text for WhatsApp Composer.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ImportedDocument:
    file_name: str
    extension: str
    plain_text: str
    html_content: str
    suggested_subject: str = ""
    warnings: list[str] | None = None


def import_message_file(file_path: str | Path) -> ImportedDocument:
    """Import message content from a TXT, DOCX, or PDF file."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    ext = path.suffix.lower()

    if ext == ".txt":
        return _import_txt(path)
    if ext == ".docx":
        return _import_docx(path)
    if ext == ".pdf":
        return _import_pdf(path)
    raise ValueError(f"Unsupported message file format: {ext}. Allowed: TXT, DOCX, PDF.")


def _import_txt(path: Path) -> ImportedDocument:
    raw = path.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    html_parts = [f"<p>{html.escape(p).replace(chr(10), '<br/>')}</p>" for p in paragraphs]
    subject = ""
    if paragraphs and len(paragraphs[0]) <= 120 and "\n" not in paragraphs[0]:
        subject = paragraphs[0].removeprefix("Subject:").strip() if paragraphs[0].lower().startswith("subject:") else ""
    return ImportedDocument(
        file_name=path.name,
        extension=".txt",
        plain_text=text,
        html_content="\n".join(html_parts) if html_parts else f"<p>{html.escape(text)}</p>",
        suggested_subject=subject,
    )


def _import_docx(path: Path) -> ImportedDocument:
    from docx import Document

    doc = Document(str(path))
    plain_lines: list[str] = []
    html_parts: list[str] = []
    in_list: str | None = None
    suggested_subject = ""

    def _close_list() -> None:
        nonlocal in_list
        if in_list:
            html_parts.append(f"</{in_list}>")
            in_list = None

    def _format_runs(paragraph) -> tuple[str, str]:
        p_txt = []
        p_html = []
        for run in paragraph.runs:
            txt = run.text
            if not txt:
                continue
            p_txt.append(txt)
            escaped = html.escape(txt).replace("\n", "<br/>")
            if run.bold:
                escaped = f"<strong>{escaped}</strong>"
            if run.italic:
                escaped = f"<em>{escaped}</em>"
            if run.underline:
                escaped = f"<u>{escaped}</u>"
            p_html.append(escaped)
        return "".join(p_txt), "".join(p_html)

    for para in doc.paragraphs:
        raw_txt, inner_html = _format_runs(para)
        if not raw_txt.strip():
            _close_list()
            continue

        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading 1" in style_name or style_name == "title":
            _close_list()
            if not suggested_subject:
                suggested_subject = raw_txt.strip()[:120]
            html_parts.append(f"<h1>{inner_html}</h1>")
            plain_lines.append(raw_txt.strip())
        elif "heading 2" in style_name or "subtitle" in style_name:
            _close_list()
            html_parts.append(f"<h2>{inner_html}</h2>")
            plain_lines.append(raw_txt.strip())
        elif "heading" in style_name:
            _close_list()
            html_parts.append(f"<h3>{inner_html}</h3>")
            plain_lines.append(raw_txt.strip())
        elif "list bullet" in style_name:
            if in_list != "ul":
                _close_list()
                html_parts.append("<ul>")
                in_list = "ul"
            html_parts.append(f"<li>{inner_html}</li>")
            plain_lines.append(f"• {raw_txt.strip()}")
        elif "list number" in style_name:
            if in_list != "ol":
                _close_list()
                html_parts.append("<ol>")
                in_list = "ol"
            html_parts.append(f"<li>{inner_html}</li>")
            plain_lines.append(f"- {raw_txt.strip()}")
        else:
            _close_list()
            html_parts.append(f"<p>{inner_html}</p>")
            plain_lines.append(raw_txt.strip())

    _close_list()
    return ImportedDocument(
        file_name=path.name,
        extension=".docx",
        plain_text="\n\n".join(plain_lines),
        html_content="\n".join(html_parts),
        suggested_subject=suggested_subject,
    )


def _import_pdf(path: Path) -> ImportedDocument:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages_text: list[str] = []
    warnings: list[str] = []
    for i, page in enumerate(reader.pages):
        try:
            txt = (page.extract_text() or "").strip()
            if txt:
                pages_text.append(txt)
        except Exception as exc:
            warnings.append(f"Page {i + 1}: {exc}")

    full_text = "\n\n".join(pages_text).strip()
    if not full_text:
        warnings.append("No selectable text found in PDF (it may be a scanned image).")
    paragraphs = [p.strip() for p in full_text.split("\n\n") if p.strip()]
    html_parts = [f"<p>{html.escape(p).replace(chr(10), '<br/>')}</p>" for p in paragraphs]
    return ImportedDocument(
        file_name=path.name,
        extension=".pdf",
        plain_text=full_text,
        html_content="\n".join(html_parts),
        warnings=warnings or None,
    )
