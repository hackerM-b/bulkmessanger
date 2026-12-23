"""Application paths, runtime resource resolution, and configuration helpers."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

APP_DATA_FOLDER_NAME = "ApakaLegalBulkMessenger"


def is_frozen() -> bool:
    """Return True when running from a PyInstaller executable."""
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def get_bundle_dir() -> Path:
    """Return base directory for read-only bundled assets."""
    if is_frozen():
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def get_resource_path(*parts: str) -> Path:
    """Resolve a read-only resource path inside the bundle or source tree."""
    return get_bundle_dir().joinpath(*parts)


def get_user_data_dir() -> Path:
    """Return the writable Windows user-data directory for Apaka Legal Bulk Messenger."""
    override = os.environ.get("COUNSELREACH_DATA_DIR") or os.environ.get("APAKA_DATA_DIR")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        appdata = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if appdata:
            base = Path(appdata) / APP_DATA_FOLDER_NAME
        else:
            base = Path.home() / "AppData" / "Local" / APP_DATA_FOLDER_NAME
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_DATA_FOLDER_NAME
    else:
        base = Path.home() / f".{APP_DATA_FOLDER_NAME.lower()}"
    base.mkdir(parents=True, exist_ok=True)
    return base


def open_path_in_file_manager(path: Path) -> None:
    """Open a directory in Windows Explorer, macOS Finder, or Linux file manager."""
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def get_database_path() -> Path:
    db_dir = get_user_data_dir() / "data"
    db_dir.mkdir(parents=True, exist_ok=True)
    return db_dir / "apaka_legal.db"


def get_attachments_dir() -> Path:
    d = get_user_data_dir() / "attachments"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_backups_dir() -> Path:
    d = get_user_data_dir() / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_logs_dir() -> Path:
    d = get_user_data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_oauth_tokens_dir() -> Path:
    d = get_user_data_dir() / "auth"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_wa_web_profile_dir() -> Path:
    """Persistent Chromium profile directory so WhatsApp Web QR login stays signed in."""
    d = get_user_data_dir() / "wa_web_profile"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_exports_dir() -> Path:
    d = get_user_data_dir() / "exports"
    d.mkdir(parents=True, exist_ok=True)
    return d
