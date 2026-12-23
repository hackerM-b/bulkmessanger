"""Tests for DB backup/restore, Alembic migrations, and secure credential helper."""

from __future__ import annotations

from pathlib import Path

from counselreach.core.database import (
    backup_database,
    get_schema_version,
    init_database,
    reset_engine,
    restore_database,
    session_scope,
)
from counselreach.core.models import ContactList
from counselreach.core.security import mask_secret


def test_db_backup_and_restore(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("COUNSELREACH_DATA_DIR", str(tmp_path / "data"))
    reset_engine()
    db_path = tmp_path / "data" / "test.db"
    init_database(db_path)
    try:
        ver = get_schema_version()
        assert ver == "0001"

        with session_scope() as session:
            session.add(ContactList(name="Before Backup"))

        bk = backup_database(tmp_path / "backup.db")
        assert bk.exists()

        with session_scope() as session:
            session.add(ContactList(name="After Backup"))
            session.flush()
            assert session.query(ContactList).count() == 2

        restore_database(bk)
        with session_scope() as session:
            names = [cl.name for cl in session.query(ContactList).all()]
            assert names == ["Before Backup"]
    finally:
        reset_engine()


def test_mask_secret():
    assert mask_secret(None) == "Not configured"
    assert mask_secret("EAAG1234567890ABCD").endswith("ABCD")
    assert "1234567890" not in mask_secret("EAAG1234567890ABCD")
