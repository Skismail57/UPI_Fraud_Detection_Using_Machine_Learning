"""Database engine, session factory and schema bootstrap."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

_settings = get_settings()

# SQLite needs check_same_thread disabled because sessions may be used from
# the worker threads managed by the ASGI server.
_connect_args = (
    {"check_same_thread": False} if _settings.database_url.startswith("sqlite") else {}
)

engine = create_engine(
    _settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Declarative base for every ORM model."""


def init_db() -> None:
    """Create all tables. Safe to call repeatedly."""
    from . import models  # noqa: F401  (import registers the mappings)

    Base.metadata.create_all(bind=engine)
    _ensure_new_columns()


# Columns added after the first schema release, applied in place for existing
# SQLite databases (create_all does not alter existing tables).
_ADDED_COLUMNS: dict[str, dict[str, str]] = {
    "audit_logs": {
        "prev_hash": "VARCHAR(64)",
        "entry_hash": "VARCHAR(64)",
    },
}


def _ensure_new_columns() -> None:
    """Add post-release columns to existing SQLite tables when missing."""
    if not _settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            existing = {
                row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")
            }
            if not existing:
                continue  # table not present yet; create_all handled it
            for name, ddl in columns.items():
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a scoped :class:`Session`."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional session context manager for background tasks."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
