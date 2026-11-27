from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Generator, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import BACKEND_ROOT, settings


class Base(DeclarativeBase):
    pass


_pg_server_instance: Any = None
_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker[Session]] = None


def resolve_database_url() -> str:
    global _pg_server_instance
    if settings.DATABASE_URL and settings.DATABASE_URL.strip():
        url = settings.DATABASE_URL.strip()
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    import pgserver

    os.makedirs(settings.EMBEDDED_PG_DATA_DIR, exist_ok=True)
    if _pg_server_instance is None:
        _pg_server_instance = pgserver.get_server(settings.EMBEDDED_PG_DATA_DIR)
    raw_uri = _pg_server_instance.get_uri()
    return raw_uri.replace("postgresql://", "postgresql+psycopg://", 1)


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        db_url = resolve_database_url()
        _engine = create_engine(
            db_url,
            pool_size=20,
            max_overflow=30,
            pool_pre_ping=True,
            future=True,
        )
        _SessionLocal = sessionmaker(
            bind=_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _engine


def reset_engine_for_url(database_url: str) -> Engine:
    """Used by automated tests to point at a fresh isolated PostgreSQL database."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    _engine = create_engine(
        database_url,
        pool_size=20,
        max_overflow=30,
        pool_pre_ping=True,
        future=True,
    )
    _SessionLocal = sessionmaker(
        bind=_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


_ddl_lock = threading.Lock()


def apply_schema_ddl(engine: Optional[Engine] = None, force: bool = False) -> None:
    target_engine = engine or get_engine()
    with _ddl_lock:
        if not force:
            with target_engine.connect() as conn:
                exists = conn.execute(text("SELECT to_regclass('public.system_settings')")).scalar_one_or_none()
                if exists is not None:
                    return
        schema_path = Path(BACKEND_ROOT) / "schema.sql"
        sql_script = schema_path.read_text(encoding="utf-8")
        raw_conn = target_engine.raw_connection()
        try:
            with raw_conn.cursor() as cur:
                cur.execute(sql_script)
            raw_conn.commit()
        finally:
            raw_conn.close()


def database_health() -> dict:
    try:
        eng = get_engine()
        with eng.connect() as conn:
            ver = conn.execute(text("SELECT version()")).scalar_one()
            active_conns = conn.execute(
                text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()")
            ).scalar_one()
        return {
            "status": "online",
            "engine": "postgresql",
            "embedded": not bool(settings.DATABASE_URL.strip()),
            "version": str(ver).split(",")[0],
            "active_connections": int(active_conns or 1),
        }
    except Exception as exc:
        return {"status": "offline", "error": str(exc)}
