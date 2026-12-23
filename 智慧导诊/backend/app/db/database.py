from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from ..core.config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    url = get_settings().database_url
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False, "timeout": 30}}
        if ":memory:" in url or url.endswith("sqlite://"):
            kwargs["poolclass"] = StaticPool
        eng = create_engine(url, hide_parameters=True, **kwargs)
        from sqlalchemy import event

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_conn, _):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA busy_timeout=30000")
            if ":memory:" not in url and not url.endswith("sqlite://"):
                cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

        return eng
    if url.startswith("postgresql"):
        return create_engine(url, hide_parameters=True,pool_pre_ping=True,pool_size=10,max_overflow=4,pool_timeout=3,pool_recycle=900,
            connect_args={"connect_timeout":4,"options":"-c statement_timeout=12000 -c lock_timeout=3000"})
    return create_engine(url, hide_parameters=True, pool_pre_ping=True)


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_columns(conn, table: str, additions: list[tuple[str, str]]) -> None:
    cols = {r[1] for r in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()}
    for col, ddl in additions:
        if col not in cols:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


def init_db() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        if engine.dialect.name == "sqlite":
            _ensure_columns(conn, "triage_session", [("ai_state", "JSON DEFAULT '{}'")])
            _ensure_columns(conn, "triage_message", [("meta", "JSON DEFAULT '{}'")])
            _ensure_columns(
                conn,
                "appointment",
                [
                    ("hospital_name", "VARCHAR(128) DEFAULT ''"),
                    ("dept_name", "VARCHAR(64) DEFAULT ''"),
                    ("doctor_name", "VARCHAR(64) DEFAULT ''"),
                    ("status", "VARCHAR(16) DEFAULT 'booked'"),
                    ("channel", "VARCHAR(16) DEFAULT 'in_app'"),
                ],
            )
