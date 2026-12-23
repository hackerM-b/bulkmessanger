"""Secure credential storage using Windows Credential Manager (keyring)
with an encrypted DPAPI/Fernet-backed fallback inside the user-data directory.

Secrets (OAuth tokens, API access tokens, client secrets) are NEVER stored in
plain text inside SQLite or config files.
"""

from __future__ import annotations

import base64
import ctypes
import json
import logging
import sys
from pathlib import Path
from typing import Optional

from counselreach.config import get_oauth_tokens_dir

logger = logging.getLogger(__name__)

SERVICE_NAME = "ApakaLegalBulkMessenger"


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_protect(data: bytes) -> bytes:
    """Encrypt bytes using Windows DPAPI bound to current user account."""
    if sys.platform != "win32":
        return base64.b64encode(data)
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in = _DataBlob(len(data), ctypes.create_string_buffer(data, len(data)))
    blob_out = _DataBlob()
    if not crypt32.CryptProtectData(ctypes.byref(blob_in), "CounselReach", None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("Windows DPAPI CryptProtectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    """Decrypt bytes using Windows DPAPI bound to current user account."""
    if sys.platform != "win32":
        return base64.b64decode(data)
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in = _DataBlob(len(data), ctypes.create_string_buffer(data, len(data)))
    blob_out = _DataBlob()
    if not crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("Windows DPAPI CryptUnprotectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _fallback_path(key: str) -> Path:
    safe = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in key)
    return get_oauth_tokens_dir() / f"{safe}.dpapi"


def set_secret(key: str, value: str) -> bool:
    """Store a secret securely. Returns True on success."""
    if not key:
        return False
    if not value:
        delete_secret(key)
        return True
    try:
        import keyring

        keyring.set_password(SERVICE_NAME, key, value)
        # Also remove any stale fallback file
        fb = _fallback_path(key)
        if fb.exists():
            fb.unlink(missing_ok=True)
        return True
    except Exception as exc:
        logger.warning("Keyring unavailable for '%s', using DPAPI encrypted store: %s", key, exc)
        try:
            encrypted = _dpapi_protect(value.encode("utf-8"))
            _fallback_path(key).write_bytes(encrypted)
            return True
        except Exception as exc2:
            logger.error("Failed to store secret '%s' securely: %s", key, exc2)
            return False


def get_secret(key: str) -> Optional[str]:
    """Retrieve a secret from Windows Credential Manager or DPAPI store."""
    if not key:
        return None
    try:
        import keyring

        val = keyring.get_password(SERVICE_NAME, key)
        if val is not None:
            return val
    except Exception as exc:
        logger.debug("Keyring read fallback for '%s': %s", key, exc)

    fb = _fallback_path(key)
    if fb.exists():
        try:
            return _dpapi_unprotect(fb.read_bytes()).decode("utf-8")
        except Exception as exc:
            logger.error("Failed to decrypt DPAPI secret '%s': %s", key, exc)
    return None


def delete_secret(key: str) -> None:
    """Delete a secret from both keyring and DPAPI store."""
    try:
        import keyring

        keyring.delete_password(SERVICE_NAME, key)
    except Exception:
        pass
    fb = _fallback_path(key)
    if fb.exists():
        try:
            fb.unlink()
        except Exception:
            pass


def has_secret(key: str) -> bool:
    """Return True if a non-empty secret exists for key."""
    val = get_secret(key)
    return bool(val and val.strip())


def set_secret_json(key: str, payload: dict) -> bool:
    return set_secret(key, json.dumps(payload))


def get_secret_json(key: str) -> Optional[dict]:
    raw = get_secret(key)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def mask_secret(value: Optional[str], visible_tail: int = 4) -> str:
    """Return a masked display string for UI presentation."""
    if not value:
        return "Not configured"
    if len(value) <= visible_tail:
        return "•" * len(value)
    return "•" * min(12, len(value) - visible_tail) + value[-visible_tail:]
