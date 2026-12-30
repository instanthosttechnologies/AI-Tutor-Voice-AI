"""PostgreSQL + Native pgvector Integration Tests (Step 26).

Strictly tests PostgreSQL when `DATABASE_URL` points to `postgresql...`.
Never silently falls back to SQLite — explicitly skips if PostgreSQL is not configured.
"""
from __future__ import annotations

import os
import pytest
from sqlalchemy import create_engine, text

from app.core.config import settings


def _pg_url() -> str | None:
    url = os.environ.get("PG_TEST_DATABASE_URL") or settings.DATABASE_URL
    if url.startswith("postgresql"):
        return url.replace("postgresql+asyncpg", "postgresql+psycopg2")
    return None


pytestmark = pytest.mark.skipif(
    _pg_url() is None,
    reason="PostgreSQL DATABASE_URL not configured (set PG_TEST_DATABASE_URL or backend/.env).",
)


def test_pg_connectivity_and_pgvector_extension():
    eng = create_engine(_pg_url())
    try:
        with eng.connect() as conn:
            ver = conn.execute(text("SELECT version()")).scalar_one()
            assert "PostgreSQL" in ver
            ext = conn.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar_one_or_none()
            assert ext is not None, "pgvector extension is not enabled in PostgreSQL database."
    finally:
        eng.dispose()


def test_pg_native_vector_cosine_similarity():
    eng = create_engine(_pg_url())
    try:
        with eng.begin() as conn:
            conn.execute(text("CREATE TEMP TABLE _vec_probe (id int, emb vector(3))"))
            conn.execute(text("INSERT INTO _vec_probe VALUES (1, '[1,0,0]'), (2, '[0,1,0]')"))
            top = conn.execute(text("SELECT id FROM _vec_probe ORDER BY emb <=> '[0.95,0.05,0]' LIMIT 1")).scalar_one()
            assert top == 1
    finally:
        eng.dispose()
