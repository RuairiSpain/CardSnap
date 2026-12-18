"""Engine and session factory: SQLite locally, Azure SQL with an Entra token in Azure (ADR-0004)."""

from __future__ import annotations

import struct
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings

SQL_COPT_SS_ACCESS_TOKEN = 1256
SQL_TOKEN_SCOPE = "https://database.windows.net/.default"


def _token_struct(token: str) -> bytes:
    raw = token.encode("utf-16-le")
    return struct.pack(f"<I{len(raw)}s", len(raw), raw)


def _install_entra_token(engine: Engine) -> None:
    from azure.identity import DefaultAzureCredential  # lazy: only needed in Azure

    credential = DefaultAzureCredential()

    @event.listens_for(engine, "do_connect")
    def _provide_token(dialect: Any, conn_rec: Any, cargs: Any, cparams: dict[str, Any]) -> None:
        token = credential.get_token(SQL_TOKEN_SCOPE).token
        cparams["attrs_before"] = {SQL_COPT_SS_ACCESS_TOKEN: _token_struct(token)}


def _enable_sqlite_fks(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _fk_pragma(dbapi_conn: Any, conn_rec: Any) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_db_engine(settings: Settings) -> Engine:
    url = sa.make_url(settings.database_url)
    kwargs: dict[str, Any] = {"echo": settings.database_echo}
    if url.get_backend_name() == "sqlite":
        kwargs["connect_args"] = {"check_same_thread": False}
        if url.database in (None, "", ":memory:"):
            kwargs["poolclass"] = StaticPool
        engine = sa.create_engine(url, **kwargs)
        _enable_sqlite_fks(engine)
        return engine
    engine = sa.create_engine(url, pool_pre_ping=True, pool_recycle=1800, **kwargs)
    if settings.database_auth == "entra_token":
        _install_entra_token(engine)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=True)


def install_clock(factory: sessionmaker[Session], now: Callable[[], datetime]) -> None:
    """Stamp created_at/updated_at (and stripe_events.received_at) from the application clock, so time-based
    rules (expiry, retention, monthly windows) use one consistent, testable time source."""

    @event.listens_for(factory, "before_flush")
    def _stamp(session: Session, flush_context: Any, instances: Any) -> None:
        current = now()
        for obj in session.new:
            for attr in ("created_at", "received_at"):
                if hasattr(obj, attr) and getattr(obj, attr) is None:
                    setattr(obj, attr, current)
            if hasattr(obj, "updated_at") and obj.updated_at is None:
                obj.updated_at = current
        for obj in session.dirty:
            if hasattr(obj, "updated_at") and session.is_modified(obj, include_collections=False):
                obj.updated_at = current


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Unit of work: commit on success, rollback on error."""
    session = factory()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
