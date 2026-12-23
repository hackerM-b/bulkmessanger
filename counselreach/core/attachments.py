"""Attachment Manager: validation, channel limits, SHA-256 hashing, and safe storage."""

from __future__ import annotations

import hashlib
import mimetypes
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

from counselreach.config import get_attachments_dir
from counselreach.core.models import Attachment

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt", ".jpg", ".jpeg", ".png"}

# Official provider limits:
# - Gmail API / MS Graph typical practical limit: 25 MB raw (we enforce 20 MB per file safely)
# - Meta WhatsApp Cloud API: images <= 5 MB, documents (PDF/DOCX/DOC/TXT) <= 100 MB
EMAIL_MAX_BYTES = 20 * 1024 * 1024
WA_IMAGE_MAX_BYTES = 5 * 1024 * 1024
WA_DOC_MAX_BYTES = 100 * 1024 * 1024

MIME_MAP = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
    ".txt": "text/plain",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


@dataclass
class AttachmentValidation:
    valid: bool
    reason: str = ""
    extension: str = ""
    mime_type: str = ""
    size_bytes: int = 0
    whatsapp_compatible: bool = False
    email_compatible: bool = False


def format_file_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def validate_attachment_file(file_path: str | Path) -> AttachmentValidation:
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return AttachmentValidation(valid=False, reason="File does not exist.")
    ext = path.suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed_str = ", ".join(sorted(e.upper().lstrip(".") for e in ALLOWED_EXTENSIONS))
        return AttachmentValidation(
            valid=False,
            extension=ext,
            reason=f"Unsupported file type '{ext or 'none'}'. Allowed: {allowed_str}.",
        )
    size = path.stat().st_size
    if size == 0:
        return AttachmentValidation(valid=False, extension=ext, size_bytes=0, reason="File is empty (0 bytes).")

    mime = MIME_MAP.get(ext) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    is_image = ext in {".jpg", ".jpeg", ".png"}

    email_ok = size <= EMAIL_MAX_BYTES
    wa_ok = size <= (WA_IMAGE_MAX_BYTES if is_image else WA_DOC_MAX_BYTES)
    reasons = []
    if not email_ok:
        reasons.append(f"Exceeds email limit ({format_file_size(EMAIL_MAX_BYTES)})")
    if not wa_ok:
        limit = WA_IMAGE_MAX_BYTES if is_image else WA_DOC_MAX_BYTES
        reasons.append(f"Exceeds WhatsApp limit ({format_file_size(limit)})")

    if not email_ok and not wa_ok:
        return AttachmentValidation(
            valid=False,
            extension=ext,
            mime_type=mime,
            size_bytes=size,
            reason="; ".join(reasons),
        )

    return AttachmentValidation(
        valid=True,
        reason="; ".join(reasons) if reasons else "Compatible with both WhatsApp & Email",
        extension=ext,
        mime_type=mime,
        size_bytes=size,
        whatsapp_compatible=wa_ok,
        email_compatible=email_ok,
    )


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def store_attachment(session, file_path: str | Path, notes: str = "") -> Tuple[Attachment, AttachmentValidation]:
    """Validate, copy into user-data attachments storage, and insert DB record."""
    src = Path(file_path)
    validation = validate_attachment_file(src)
    if not validation.valid:
        raise ValueError(validation.reason)

    sha = compute_sha256(src)
    existing = session.query(Attachment).filter(Attachment.sha256 == sha).first()
    if existing and Path(existing.stored_path).exists():
        return existing, validation

    dest_name = f"{uuid.uuid4().hex[:12]}_{src.name}"
    dest_path = get_attachments_dir() / dest_name
    shutil.copy2(str(src), str(dest_path))

    att = Attachment(
        original_name=src.name,
        stored_path=str(dest_path),
        extension=validation.extension,
        mime_type=validation.mime_type,
        size_bytes=validation.size_bytes,
        sha256=sha,
        whatsapp_compatible=validation.whatsapp_compatible,
        email_compatible=validation.email_compatible,
        notes=notes,
    )
    session.add(att)
    session.flush()
    return att, validation


def delete_attachment(session, attachment_id: int) -> bool:
    att = session.get(Attachment, attachment_id)
    if not att:
        return False
    stored = Path(att.stored_path)
    session.delete(att)
    session.flush()
    if stored.exists():
        try:
            stored.unlink()
        except OSError:
            pass
    return True
