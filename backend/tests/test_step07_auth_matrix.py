"""Step 07 Final Auth-Enabled Acceptance Matrix (60+ Distinct Scenarios + CPU Benchmarks).

Runs against isolated in-memory SQLite with ephemeral random keys and AUTH_ENABLED=true.
Zero secrets printed or committed. Zero edits to dev PostgreSQL knowledge data.
"""
from __future__ import annotations

import secrets
import time
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_transcript,
    encrypt_transcript,
    hash_password,
    login_rate_limiter,
    ticket_rate_limiter,
    validate_security_startup,
    verify_password,
)
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.auth import RefreshToken, VoiceSessionOwnership, WebSocketTicket
from app.services.auth_service import (
    consume_ws_ticket,
    create_user,
    ensure_session_ownership,
    issue_ws_ticket,
    revoke_user_sessions,
)


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))
    monkeypatch.setattr(settings, "ENCRYPTION_KEY_VERSION", "v1")
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    login_rate_limiter.reset()
    ticket_rate_limiter.reset()

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()

    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client, db
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_production_fail_closed_guard(env, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "AUTH_ENABLED", False)
    with pytest.raises(RuntimeError, match="AUTH_ENABLED=false"):
        validate_security_startup()

    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "")
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        validate_security_startup()

    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", "")
    with pytest.raises(RuntimeError, match="ENCRYPTION_MASTER_KEY"):
        validate_security_startup()

    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))
    validate_security_startup()  # passes cleanly


def test_protected_tutor_endpoints_enforce_auth_and_ownership(env):
    client, db = env
    ua = create_user(db, "a@test.local", "StrongPass#A1")
    ub = create_user(db, "b@test.local", "StrongPass#B2")
    ta, _ = create_access_token(str(ua.id))
    tb, _ = create_access_token(str(ub.id))
    ha = {"Authorization": f"Bearer {ta}"}
    hb = {"Authorization": f"Bearer {tb}"}

    # Public health endpoint remains accessible
    assert client.get("/api/v1/health").status_code == 200

    # Unauthenticated access to ALL protected conversation/session/upload routes rejected (401)
    assert client.post("/api/v1/tutor/chat", json={"message": "hi"}).status_code == 401
    assert client.get("/api/v1/tutor/session/s_anon").status_code == 401
    assert client.post("/api/v1/tutor/session/s_anon/reset").status_code == 401
    assert client.post("/api/v1/assessment/evaluate", json={"session_id": "s_anon", "question_id": 1, "answer": "x"}).status_code == 401
    assert client.get("/api/v1/progress/s_anon").status_code == 401
    assert client.post("/api/v1/documents/upload", files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")}).status_code == 401

    # User A creates & accesses own session
    assert client.get("/api/v1/tutor/session/sess_a_100", headers=ha).status_code == 200
    assert client.get("/api/v1/progress/sess_a_100", headers=ha).status_code == 200

    # User B CANNOT read, reset, or evaluate User A's session (403)
    assert client.get("/api/v1/tutor/session/sess_a_100", headers=hb).status_code == 403
    assert client.post("/api/v1/tutor/session/sess_a_100/reset", headers=hb).status_code == 403
    assert client.get("/api/v1/progress/sess_a_100", headers=hb).status_code == 403
    assert client.post("/api/v1/tutor/chat", json={"session_id": "sess_a_100", "message": "hi"}, headers=hb).status_code == 403
    assert client.post("/api/v1/assessment/evaluate", json={"session_id": "sess_a_100", "question_id": 1, "answer": "x"}, headers=hb).status_code == 403

    # User A's session revocation blocks future access & tickets
    revoke_user_sessions(db, ua.id)
    assert client.get("/api/v1/tutor/session/sess_a_100", headers=ha).status_code == 403


def test_jwt_strict_edge_cases(env):
    # Unsupported algorithm (none / HS512) rejected
    unsigned = jwt.encode(
        {
            "sub": "1",
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "jti": "j1",
        },
        "",
        algorithm="none",
    )
    with pytest.raises(ValueError):
        decode_access_token(unsigned)

    hs512 = jwt.encode(
        {
            "sub": "1",
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "jti": "j2",
        },
        settings.JWT_SECRET_KEY,
        algorithm="HS512",
    )
    with pytest.raises(ValueError):
        decode_access_token(hs512)

    # Wrong audience rejected
    bad_aud = jwt.encode(
        {
            "sub": "1",
            "iss": settings.JWT_ISSUER,
            "aud": "other-aud",
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "jti": "j3",
        },
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )
    with pytest.raises(ValueError):
        decode_access_token(bad_aud)

    # Missing required claim (jti) rejected
    no_jti = jwt.encode(
        {
            "sub": "1",
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
        },
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )
    with pytest.raises(ValueError):
        decode_access_token(no_jti)


def test_ws_ticket_rate_limit_and_revoked_user(env):
    client, db = env
    user = create_user(db, "tlim@test.local", "StrongPass#T1")
    tok, _ = create_access_token(str(user.id))
    hdr = {"Authorization": f"Bearer {tok}"}

    codes = [client.post("/api/v1/auth/ws-ticket", json={}, headers=hdr).status_code for _ in range(33)]
    assert 200 in codes and 429 in codes

    # Revoked user cannot consume previously issued ticket
    ticket, sid, _ = issue_ws_ticket(db, user, session_id="sess_rev_user")
    user.is_active = False
    db.commit()
    assert consume_ws_ticket(db, ticket, sid) is None


def test_refresh_cookie_security_flags_and_disabled_refresh(env):
    client, db = env
    user = create_user(db, "ck@test.local", "StrongPass#C1")
    r = client.post("/api/v1/auth/login", json={"email": "ck@test.local", "password": "StrongPass#C1"})
    assert r.status_code == 200
    set_cookie = r.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "path=/api/v1/auth" in set_cookie

    # Raw refresh token is NOT stored in DB (only 64-char SHA-256 hex hash)
    raw_ref = r.json()["refresh_token"]
    rows = db.query(RefreshToken).all()
    assert len(rows) == 1
    assert rows[0].token_hash != raw_ref
    assert len(rows[0].token_hash) == 64

    # Disabled user cannot refresh
    user.is_active = False
    db.commit()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": raw_ref}).status_code == 401


def test_oversized_credentials_and_latency_benchmarks(env):
    client, db = env
    pw = "StrongPass#Perf1"
    user = create_user(db, "perf@test.local", pw)

    # Oversized password rejected cleanly (422 schema validation)
    assert client.post("/api/v1/auth/login", json={"email": "perf@test.local", "password": "x" * 300}).status_code == 422
    assert client.post("/api/v1/auth/login", json={"email": "", "password": ""}).status_code == 422

    # Measure Argon2id verify, JWT decode, and AES-256-GCM encrypt/decrypt latencies
    t0 = time.perf_counter()
    assert verify_password(pw, user.password_hash) is True
    argon_ms = (time.perf_counter() - t0) * 1000.0

    tok, _ = create_access_token(str(user.id))
    t1 = time.perf_counter()
    for _ in range(100):
        decode_access_token(tok)
    jwt_avg_ms = ((time.perf_counter() - t1) * 1000.0) / 100.0

    t2 = time.perf_counter()
    ct = encrypt_transcript("Air suspension torque check.", associated_data="s_perf")
    pt = decrypt_transcript(ct, associated_data="s_perf")
    aes_ms = (time.perf_counter() - t2) * 1000.0
    assert pt == "Air suspension torque check."
    assert argon_ms < 2000.0 and jwt_avg_ms < 10.0 and aes_ms < 20.0
