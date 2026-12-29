from pathlib import Path
from typing import Generator
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from app.core.config import settings


def _make_engine(database_url: str):
    url = database_url
    if "postgresql+asyncpg" in url:
        url = url.replace("postgresql+asyncpg", "postgresql+psycopg2")

    connect_args = {}
    pool_kwargs = {}
    is_sqlite = url.startswith("sqlite")
    is_memory = is_sqlite and (url.endswith(":memory:") or url in ("sqlite://", "sqlite+pysqlite://"))

    if is_sqlite:
        if not is_memory:
            db_path = url.replace("sqlite:///", "", 1)
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        connect_args["check_same_thread"] = False
        connect_args["timeout"] = 30
        if is_memory:
            pool_kwargs["poolclass"] = StaticPool

    engine = create_engine(url, connect_args=connect_args, **pool_kwargs)

    if is_sqlite and not is_memory:
        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _conn_record):
            cur = dbapi_conn.cursor()
            try:
                cur.execute("PRAGMA busy_timeout=30000")
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA foreign_keys=ON")
            finally:
                cur.close()

    return engine


engine = _make_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def ensure_pgvector_extension(target_engine=None) -> bool:
    """Enables pgvector on PostgreSQL; returns True if PostgreSQL pgvector is active."""
    eng = target_engine or engine
    if eng.dialect.name != "postgresql":
        return False
    with eng.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    return True


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
