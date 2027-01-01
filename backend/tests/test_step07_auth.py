"""Step 07 Comprehensive Authentication, Authorization, Token, Ticket & Encryption Tests.

Uses isolated in-memory SQLite DB and ephemeral random keys (zero secrets committed,
zero edits to dev PostgreSQL knowledge records).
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
    verify_password,
)
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.auth import AuthUser, RefreshToken, WebSocketTicket
from app.services.auth_service import (
    consume_ws_ticket,
    create_user,
    ensure_session_ownership,
    issue_ws_ticket,
    rotate_refresh_token,
)


@pytest.fixture()
def auth_env(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))
    monkeypatch.setattr(settings, "ENCRYPTION_KEY_VERSION", "v1")
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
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


def test_argon2id_hashing_and_verification(auth_env):
    t0 = time.perf_counter()
    h = hash_password("StrongPass#2026")
    hash_ms = (time.perf_counter() - t0) * 1000.0
    assert h.startswith("$argon2id$")
    assert verify_password("StrongPass#2026", h) is True
    assert verify_password("WrongPass#2026", h) is False
    assert h != hash_password("StrongPass#2026")  # unique salt per hash
    assert hash_ms < 2000.0
    with pytest.raises(ValueError):
        hash_password("short")


def test_jwt_lifecycle_and_strict_rejections(auth_env, monkeypatch):
    tok, ttl = create_access_token("42")
    assert ttl == settings.JWT_ACCESS_TTL_MINUTES * 60
    claims = decode_access_token(tok)
    assert claims["sub"] == "42"
    assert claims["iss"] == settings.JWT_ISSUER
    assert claims["aud"] == settings.JWT_AUDIENCE

    # Expired token rejected
    exp_tok, _ = create_access_token("42", expires_minutes=-1)
    with pytest.raises(ValueError):
        decode_access_token(exp_tok)

    # Wrong signature rejected
    bad_sig = jwt.encode(
        {
            "sub": "42",
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "jti": "x",
        },
        "other-secret-that-is-definitely-32-chars-long!!",
        algorithm="HS256",
    )
    with pytest.raises(ValueError):
        decode_access_token(bad_sig)

    # Wrong issuer / audience rejected
    wrong_iss = jwt.encode(
        {
            "sub": "42",
            "iss": "wrong-issuer",
            "aud": settings.JWT_AUDIENCE,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "jti": "x",
        },
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )
    with pytest.raises(ValueError):
        decode_access_token(wrong_iss)

    # Malformed token rejected
    with pytest.raises(ValueError):
        decode_access_token("not.a.jwt")

    # Fails closed when secret missing
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "")
    with pytest.raises(RuntimeError):
        create_access_token("42")


def test_login_me_refresh_rotation_replay_and_logout(auth_env):
    client, db = auth_env
    user = create_user(db, "Trainer@Example.com", "ValidPass!123")
    assert user.email == "trainer@example.com"  # normalized

    # Invalid password & unknown user return generic 401
    r_bad = client.post("/api/v1/auth/login", json={"email": "trainer@example.com", "password": "wrong"})
    assert r_bad.status_code == 401
    assert r_bad.json()["detail"] == "Invalid email or password."
    r_unk = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert r_unk.status_code == 401
    assert r_unk.json()["detail"] == "Invalid email or password."

    # Valid login
    r_ok = client.post("/api/v1/auth/login", json={"email": "trainer@example.com", "password": "ValidPass!123"})
    assert r_ok.status_code == 200
    body = r_ok.json()
    access1 = body["access_token"]
    refresh1 = body["refresh_token"]
    assert "password_hash" not in body["user"]

    # /me succeeds with valid bearer, rejects missing
    assert client.get("/api/v1/auth/me").status_code == 401
    r_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access1}"})
    assert r_me.status_code == 200
    assert r_me.json()["email"] == "trainer@example.com"

    # Rotate refresh token
    r_ref = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert r_ref.status_code == 200
    access2 = r_ref.json()["access_token"]
    refresh2 = r_ref.json()["refresh_token"]
    assert refresh2 != refresh1

    # Replay of refresh1 MUST fail AND revoke refresh2 (token family!)
    r_replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert r_replay.status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh2}).status_code == 401

    # Re-login and logout revokes refresh token
    r_ok2 = client.post("/api/v1/auth/login", json={"email": "trainer@example.com", "password": "ValidPass!123"})
    a3 = r_ok2.json()["access_token"]
    ref3 = r_ok2.json()["refresh_token"]
    r_out = client.post("/api/v1/auth/logout", json={"refresh_token": ref3}, headers={"Authorization": f"Bearer {a3}"})
    assert r_out.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": ref3}).status_code == 401


def test_disabled_user_rejected_even_with_valid_token(auth_env):
    client, db = auth_env
    user = create_user(db, "disabled@example.com", "ValidPass!123")
    tok, _ = create_access_token(str(user.id))
    user.is_active = False
    db.commit()
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_login_rate_limiting(auth_env):
    client, db = auth_env
    create_user(db, "rl@example.com", "ValidPass!123")
    statuses = [
        client.post("/api/v1/auth/login", json={"email": "rl@example.com", "password": "bad"}).status_code
        for _ in range(settings.AUTH_LOGIN_RATE_LIMIT_PER_MIN + 2)
    ]
    assert 429 in statuses


def test_ws_ticket_single_use_expiry_and_cross_user_isolation(auth_env):
    client, db = auth_env
    user_a = create_user(db, "user_a@example.com", "ValidPass!123")
    user_b = create_user(db, "user_b@example.com", "ValidPass!123")
    tok_a, _ = create_access_token(str(user_a.id))
    tok_b, _ = create_access_token(str(user_b.id))

    # User A issues ticket bound to session
    r_t = client.post("/api/v1/auth/ws-ticket", json={"session_id": "sess_user_a_01"}, headers={"Authorization": f"Bearer {tok_a}"})
    assert r_t.status_code == 200
    ticket = r_t.json()["ticket"]
    assert r_t.json()["session_id"] == "sess_user_a_01"

    # User B CANNOT request a ticket for User A's session (403 Forbidden)
    r_b = client.post("/api/v1/auth/ws-ticket", json={"session_id": "sess_user_a_01"}, headers={"Authorization": f"Bearer {tok_b}"})
    assert r_b.status_code == 403

    # Wrong session rejected
    assert consume_ws_ticket(db, ticket, "wrong_session") is None

    # First consumption succeeds
    consumed = consume_ws_ticket(db, ticket, "sess_user_a_01")
    assert consumed is not None and consumed.id == user_a.id

    # Replay rejected
    assert consume_ws_ticket(db, ticket, "sess_user_a_01") is None

    # Expired ticket rejected
    t_exp, s_exp, _ = issue_ws_ticket(db, user_a, session_id="sess_exp_01")
    db.query(WebSocketTicket).filter(WebSocketTicket.session_id == s_exp).update(
        {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=5)}
    )
    db.commit()
    assert consume_ws_ticket(db, t_exp, s_exp) is None

    # Cross-user ownership check raises PermissionError
    with pytest.raises(PermissionError):
        ensure_session_ownership(db, user_b, session_id="sess_user_a_01")


def test_aes256_gcm_transcript_encryption_aad_and_tamper(auth_env, monkeypatch):
    ct1 = encrypt_transcript("Preventive maintenance schedule for Air Suspension.", associated_data="sess_1")
    ct2 = encrypt_transcript("Preventive maintenance schedule for Air Suspension.", associated_data="sess_1")
    assert ct1.startswith("v1:")
    assert ct1 != ct2  # unique 12-byte random nonce per encryption
    assert decrypt_transcript(ct1, associated_data="sess_1") == "Preventive maintenance schedule for Air Suspension."

    # Wrong AAD rejected
    with pytest.raises(ValueError):
        decrypt_transcript(ct1, associated_data="sess_other")

    # Tampered ciphertext rejected
    tampered = ct1[:-4] + ("AAAA" if ct1[-4:] != "AAAA" else "BBBB")
    with pytest.raises(ValueError):
        decrypt_transcript(tampered, associated_data="sess_1")

    # Wrong key rejected
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))
    with pytest.raises(ValueError):
        decrypt_transcript(ct1, associated_data="sess_1")
