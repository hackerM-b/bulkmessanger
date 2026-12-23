"""Database initialization, Alembic migration runner, session helpers, backup & restore."""

from __future__ import annotations

import logging
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from counselreach.config import get_backups_dir, get_database_path, get_resource_path
from counselreach.core.models import ActivityLog, AppSetting, Base, Notification

logger = logging.getLogger(__name__)

_engine: Optional[Engine] = None
_SessionFactory: Optional[sessionmaker[Session]] = None
_current_db_path: Optional[Path] = None


def _configure_sqlite_pragmas(dbapi_conn, _connection_record) -> None:
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=10000;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.close()


def get_engine(db_path: Optional[Path] = None) -> Engine:
    global _engine, _SessionFactory, _current_db_path
    if db_path is None and _engine is not None:
        return _engine
    target = Path(db_path) if db_path else get_database_path()
    if _engine is not None and _current_db_path == target:
        return _engine

    if _engine is not None:
        _engine.dispose()

    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{target.as_posix()}"
    _engine = create_engine(
        url,
        future=True,
        connect_args={"check_same_thread": False, "timeout": 15},
    )
    event.listen(_engine, "connect", _configure_sqlite_pragmas)
    _SessionFactory = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False, future=True)
    _current_db_path = target
    return _engine


def run_migrations(db_path: Optional[Path] = None) -> str:
    """Apply Alembic migrations programmatically; fall back safely if alembic dir is absent."""
    target = Path(db_path) if db_path else get_database_path()
    engine = get_engine(target)
    alembic_ini = get_resource_path("alembic.ini")
    alembic_dir = get_resource_path("alembic")

    if alembic_ini.exists() and alembic_dir.exists():
        try:
            from alembic import command
            from alembic.config import Config

            cfg = Config(str(alembic_ini))
            cfg.set_main_option("script_location", str(alembic_dir))
            cfg.set_main_option("sqlalchemy.url", f"sqlite:///{target.as_posix()}")
            command.upgrade(cfg, "head")
            logger.info("Alembic migrations applied cleanly at %s", target)
            return get_schema_version(engine)
        except Exception as exc:
            logger.warning("Alembic upgrade encountered issue (%s); ensuring schema via metadata.", exc)

    Base.metadata.create_all(engine)
    return get_schema_version(engine)


def get_schema_version(engine: Optional[Engine] = None) -> str:
    eng = engine or get_engine()
    try:
        with eng.connect() as conn:
            res = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
            return str(res) if res else "metadata-v1"
    except Exception:
        return "metadata-v1"


def init_database(db_path: Optional[Path] = None) -> Engine:
    """Initialize DB, apply migrations, and seed essential default settings."""
    target = Path(db_path) if db_path else get_database_path()
    engine = get_engine(target)
    run_migrations(target)

    defaults = {
        "org_name": "Apaka Legal",
        "sender_display_name": "Apaka Legal Team",
        "default_country_code": "IN",
        "default_email_provider": "smtp",
        "default_wa_provider": "wa_web",
        "smtp_host": "smtp.gmail.com",
        "smtp_port": "587",
        "smtp_security": "starttls",
        "smtp_email": "",
        "default_email_rate_per_minute": "20",
        "default_wa_rate_per_minute": "1",
        "email_delay_min_sec": "5",
        "email_delay_max_sec": "15",
        "wa_delay_min_sec": "60",
        "wa_delay_max_sec": "120",
        "default_max_retries": "2",
        "wa_api_version": "v21.0",
        "wa_phone_number_id": "",
        "wa_business_account_id": "",
        "gmail_sender_email": "",
        "ms_graph_sender_email": "",
        "ms_graph_tenant_id": "common",
        "ms_graph_client_id": "",
        "profile_name": "Admin",
        "profile_email": "",
        "ui_density": "comfortable",
    }
    with session_scope() as session:
        existing_keys = {k for (k,) in session.query(AppSetting.key).all()}
        for k, v in defaults.items():
            if k not in existing_keys:
                session.add(AppSetting(key=k, value=v))
        if not session.query(Notification.id).first():
            session.add(
                Notification(
                    title="Welcome to Apaka Legal Bulk Messenger",
                    message=(
                        "1) Connect WhatsApp (QR Web or Cloud API) and Email under Settings & Accounts. "
                        "2) Import your Excel file in Contacts. 3) Compose & launch your real campaign."
                    ),
                    level="info",
                )
            )
    return engine


def reset_engine() -> None:
    """Dispose current engine (useful for tests and database restore)."""
    global _engine, _SessionFactory, _current_db_path
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionFactory = None
    _current_db_path = None


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional SQLAlchemy session context manager."""
    if _SessionFactory is None:
        get_engine()
    assert _SessionFactory is not None
    session = _SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_setting(key: str, default: str = "") -> str:
    with session_scope() as session:
        row = session.get(AppSetting, key)
        return row.value if row else default


def set_setting(key: str, value: str) -> None:
    with session_scope() as session:
        row = session.get(AppSetting, key)
        if row:
            row.value = value
        else:
            session.add(AppSetting(key=key, value=value))


def log_activity(
    message: str,
    *,
    level: str = "info",
    category: str = "system",
    channel: str = "",
    campaign_id: Optional[int] = None,
    recipient_name: str = "",
    recipient_target: str = "",
    details: Optional[dict] = None,
) -> None:
    import json

    try:
        with session_scope() as session:
            session.add(
                ActivityLog(
                    level=level,
                    category=category,
                    channel=channel,
                    campaign_id=campaign_id,
                    recipient_name=recipient_name,
                    recipient_target=recipient_target,
                    message=message,
                    details_json=json.dumps(details or {}, ensure_ascii=False),
                )
            )
    except Exception as exc:
        logger.error("Failed to record activity log: %s", exc)


def add_notification(title: str, message: str, level: str = "info") -> None:
    try:
        with session_scope() as session:
            session.add(Notification(title=title, message=message, level=level))
    except Exception as exc:
        logger.error("Failed to add notification: %s", exc)


def backup_database(destination: Optional[Path] = None) -> Path:
    """Create a consistent SQLite hot backup using the SQLite backup API."""
    src_path = _current_db_path or get_database_path()
    if destination is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = get_backups_dir() / f"counselreach_backup_{stamp}.db"
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    src = sqlite3.connect(str(src_path))
    dst = sqlite3.connect(str(destination))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    log_activity(f"Database backup created: {destination.name}", level="success", category="database")
    return destination


def restore_database(backup_file: Path) -> Path:
    """Validate and restore a SQLite backup safely (takes a pre-restore safety snapshot)."""
    backup_file = Path(backup_file)
    if not backup_file.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_file}")

    # Integrity check before touching live DB
    check_conn = sqlite3.connect(str(backup_file))
    try:
        result = check_conn.execute("PRAGMA integrity_check;").fetchone()
        if not result or result[0] != "ok":
            raise ValueError("Selected backup file failed SQLite integrity check.")
        tables = {
            r[0]
            for r in check_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "contacts" not in tables and "app_settings" not in tables:
            raise ValueError("Selected file does not appear to be a CounselReach database backup.")
    finally:
        check_conn.close()

    target = _current_db_path or get_database_path()
    safety_copy = backup_database(get_backups_dir() / f"pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db")
    reset_engine()

    # Remove stale WAL/SHM files before replacing
    for suffix in ("-wal", "-shm"):
        p = Path(str(target) + suffix)
        if p.exists():
            p.unlink(missing_ok=True)

    shutil.copy2(str(backup_file), str(target))
    init_database(target)
    log_activity(
        f"Database restored from {backup_file.name} (safety backup: {safety_copy.name})",
        level="warning",
        category="database",
    )
    return safety_copy
