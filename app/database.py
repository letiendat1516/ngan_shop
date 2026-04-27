"""SQLAlchemy engine + session factory."""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from .config import settings

# check_same_thread=False so SQLite can be used by PTB worker threads safely
# (we still wrap mutating operations in transactions / SELECT FOR UPDATE-like locks).
engine_kwargs = {"future": True}
if settings.database_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.database_url, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    """Create all tables (idempotent) and apply lightweight migrations."""
    from . import models  # noqa: F401  -- ensure models are imported
    models.Base.metadata.create_all(engine)
    _migrate()


def _migrate() -> None:
    """Apply additive schema changes that create_all() cannot perform.

    SQLAlchemy's create_all only creates *missing* tables — it never adds new
    columns to existing tables. We do those ALTERs here, swallowing the
    'duplicate column' error which means migration already ran.
    """
    from sqlalchemy import text
    additions = [
        # (table, column_name, ALTER SQL)
        ("products", "category_id",
         "ALTER TABLE products ADD COLUMN category_id INTEGER REFERENCES categories(id)"),
        ("users", "language",
         "ALTER TABLE users ADD COLUMN language VARCHAR(8) NOT NULL DEFAULT 'vi'"),
        ("users", "is_banned",
         "ALTER TABLE users ADD COLUMN is_banned BOOLEAN NOT NULL DEFAULT 0"),
    ]
    with engine.begin() as conn:
        for table, col, sql in additions:
            try:
                cols = [r[1] for r in conn.exec_driver_sql(f"PRAGMA table_info({table})")]
                if col not in cols:
                    conn.exec_driver_sql(sql)
            except Exception:
                # Non-SQLite backends or other errors: ignore — operator can run
                # proper migration tooling (alembic) for production.
                pass


def get_session() -> Session:
    return SessionLocal()

