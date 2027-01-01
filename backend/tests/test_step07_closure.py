"""Step 07 Final Security Closure, Transcript Encryption, Upload Guard & PG Concurrency Tests.

All PostgreSQL tests run STRICTLY against the isolated `jai_ai_tutor_test` database.
The development database `jai_ai_tutor_dev` is never altered.
"""
from __future__ import annotations

import base64
import concurrent.futures
import os
import secrets
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.security import (
    _get_encryption_key,
    build_transcript_aad,
    create_access_token,
    decode_access_token,
    decrypt_transcript,
    encrypt_transcript,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.main import app
from app.models.auth import AuthUser, RefreshToken, VoiceSessionOwnership, WebSocketTicket
from app.models.tutor import Conversation, ConversationMessage
from app.services.auth_service import (
    consume_ws_ticket,
    create_user,
    issue_token_pair,
    issue_ws_ticket,
    rotate_refresh_token,
)
from app.services.tutor.transcript_crypto import (
    add_conversation_message,
    clear_schema_cache,
    read_message_content,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _get_test_pg_url() -> str:
    env_url = os.environ.get("TEST_DATABASE_URL") or settings.TEST_DATABASE_URL
    if env_url and env_url.startswith("postgresql"):
        return env_url
    if settings.DATABASE_URL.startswith("postgresql"):
        return settings.DATABASE_URL.replace("jai_ai_tutor_dev", "jai_ai_tutor_test")
    pytest.skip("PostgreSQL TEST_DATABASE_URL not configured.")


def test_encryption_key_validation_and_separation(monkeypatch):
    valid_hex = secrets.token_hex(32)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", valid_hex)
    assert len(_get_encryption_key()) == 32

    # Valid 256-bit base64 key accepted
    valid_b64 = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", valid_b64)
    assert len(_get_encryption_key()) == 32

    # Short / invalid length keys rejected
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", "too-short-key")
    with pytest.raises(RuntimeError):
        _get_encryption_key()

    # Non-32-byte base64 rejected
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", base64.b64encode(b"x" * 24).decode("ascii"))
    with pytest.raises(RuntimeError):
        _get_encryption_key()

    # Key reuse with JWT_SECRET_KEY rejected
    shared = secrets.token_hex(32)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", shared)
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", shared)
    with pytest.raises(RuntimeError):
        _get_encryption_key()


def test_document_upload_fail_closed_when_auth_enabled(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))

    # Override auth dependency cleanly to simulate authenticated ordinary tutor user
    from app.api.dependencies.auth import get_auth_user_if_enabled

    dummy = AuthUser(id=999, email="ordinary@example.com", password_hash="x", is_active=True)
    app.dependency_overrides[get_auth_user_if_enabled] = lambda: dummy
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/documents/upload",
            files={"file": ("test.pdf", b"%PDF-1.4\n%test\n", "application/pdf")},
        )
        assert resp.status_code == 403
        assert "restricted" in resp.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_production_refuses_missing_0004_schema_and_plaintext_write(monkeypatch):
    from sqlalchemy import create_engine as ce
    from app.core.security import validate_security_startup

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "AUTH_ENABLED", False)
    with pytest.raises(RuntimeError, match="AUTH_ENABLED=false"):
        validate_security_startup()

    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))

    # Build an unmigrated 0003-like SQLite table without content_encrypted
    eng = ce("sqlite:///:memory:")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE conversation_messages (id INTEGER PRIMARY KEY, conversation_id INTEGER, role TEXT, content TEXT)"))
    clear_schema_cache()
    with pytest.raises(RuntimeError, match="0004_transcript_encryption"):
        validate_security_startup(eng)

    with sessionmaker(bind=eng)() as db:
        with pytest.raises(RuntimeError, match="0004_transcript_encryption"):
            add_conversation_message(db, conversation_id=1, role="user", content="must-not-write")
        db.rollback()
    eng.dispose()


def test_pg_0004_reversible_transcript_encryption_roundtrip(monkeypatch):
    pg_url = _get_test_pg_url()
    assert "jai_ai_tutor_test" in pg_url, "Refusing to run 0004 migration on non-test DB!"

    enc_key = secrets.token_hex(32)
    monkeypatch.setattr(settings, "DATABASE_URL", pg_url)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", enc_key)
    monkeypatch.setattr(settings, "ENCRYPTION_KEY_VERSION", "v1")
    clear_schema_cache()

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", pg_url)

    engine = create_engine(pg_url)
    SessionLocal = sessionmaker(bind=engine)

    # Check whether existing rows encrypted under another key (e.g. soak evidence) exist.
    with SessionLocal() as db:
        existing_enc = db.execute(
            text("SELECT COUNT(*) FROM conversation_messages WHERE content_encrypted IS NOT NULL AND content_encrypted != ''")
        ).scalar() or 0

    samples = [
        ("user", "What is the preventive maintenance schedule for Air Suspension?"),
        ("assistant", "एयर सस्पेंशन की जांच हर 50,000 किमी पर करें। Line 2.\nLine 3: torque & bolts!"),
        ("user", "Hinglish query: bhai TAS ka warranty kitna hai? #1 @test"),
        ("assistant", "Repeated identical message."),
        ("assistant", "Repeated identical message."),
        ("assistant", "Long payload: " + ("ABC123-" * 600)),
    ]

    conv_id = None
    try:
        if existing_enc > 0:
            # Verify fail-closed downgrade refuses to destroy ciphertext encrypted under another key.
            with pytest.raises(ValueError, match="Decryption failed"):
                command.downgrade(alembic_cfg, "0003_auth_and_session_ownership")

            # Verify live encrypted write/read & AAD binding on the real PG 0004 table without touching soak rows.
            with SessionLocal() as db:
                conv = Conversation(session_id=f"enc_live_{secrets.token_hex(6)}", language="en-IN", mode="guided")
                db.add(conv)
                db.flush()
                conv_id = conv.id
                envelopes = []
                for role, text_val in samples:
                    m = add_conversation_message(db, conversation_id=conv.id, role=role, content=text_val)
                    db.flush()
                    raw = db.execute(
                        text("SELECT content, content_encrypted, encryption_key_version FROM conversation_messages WHERE id = :mid"),
                        {"mid": m.id},
                    ).mappings().first()
                    assert raw["content"] == ""
                    assert raw["content_encrypted"].startswith("v1:")
                    assert raw["encryption_key_version"] == "v1"
                    assert read_message_content(db, m) == text_val
                    envelopes.append((m.id, role, raw["content_encrypted"]))
                db.commit()
                # Repeated identical messages MUST produce distinct ciphertexts.
                assert envelopes[3][2] != envelopes[4][2]
                wrong_aad = build_transcript_aad(envelopes[0][0], conv_id, "assistant", "v1")
                with pytest.raises(ValueError):
                    decrypt_transcript(envelopes[0][2], associated_data=wrong_aad)
            return

        # Clean DB path: execute full 0003 -> 0004 -> 0003 -> 0004 roundtrip.
        command.downgrade(alembic_cfg, "0003_auth_and_session_ownership")
        clear_schema_cache()
        with SessionLocal() as db:
            conv = Conversation(session_id=f"enc_test_{secrets.token_hex(6)}", language="en-IN", mode="guided")
            db.add(conv)
            db.flush()
            conv_id = conv.id
            for role, text_val in samples:
                db.add(ConversationMessage(conversation_id=conv.id, role=role, content=text_val))
            db.commit()

        command.upgrade(alembic_cfg, "0004_transcript_encryption")
        clear_schema_cache()
        with SessionLocal() as db:
            raw_rows = db.execute(
                text("SELECT id, role, content, content_encrypted, encryption_key_version FROM conversation_messages WHERE conversation_id = :cid ORDER BY id ASC"),
                {"cid": conv_id},
            ).mappings().all()
            assert len(raw_rows) == len(samples)
            envelopes = []
            for r, (_exp_role, exp_text) in zip(raw_rows, samples):
                assert r["content"] == ""
                assert r["content_encrypted"].startswith("v1:")
                assert r["encryption_key_version"] == "v1"
                orm_msg = db.get(ConversationMessage, r["id"])
                assert read_message_content(db, orm_msg) == exp_text
                envelopes.append(r["content_encrypted"])
            assert envelopes[3] != envelopes[4]

        command.downgrade(alembic_cfg, "0003_auth_and_session_ownership")
        clear_schema_cache()
        with SessionLocal() as db:
            restored = db.execute(
                text("SELECT role, content FROM conversation_messages WHERE conversation_id = :cid ORDER BY id ASC"),
                {"cid": conv_id},
            ).mappings().all()
            for r, (exp_role, exp_text) in zip(restored, samples):
                assert r["role"] == exp_role and r["content"] == exp_text

        command.upgrade(alembic_cfg, "0004_transcript_encryption")
        clear_schema_cache()
    finally:
        if conv_id is not None:
            with SessionLocal() as db:
                db.execute(text("DELETE FROM conversation_messages WHERE conversation_id = :cid"), {"cid": conv_id})
                db.execute(text("DELETE FROM conversations WHERE id = :cid"), {"cid": conv_id})
                db.commit()
        engine.dispose()


def test_pg_concurrent_refresh_rotation_and_ws_ticket_atomicity(monkeypatch):
    pg_url = _get_test_pg_url()
    assert "jai_ai_tutor_test" in pg_url
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))

    engine = create_engine(pg_url, pool_size=10, max_overflow=5)
    SessionLocal = sessionmaker(bind=engine)
    email = f"conc_{secrets.token_hex(4)}@example.com"
    uid = None
    try:
        with SessionLocal() as db:
            user = create_user(db, email, "StrongPass#2026")
            uid = user.id
            _acc, _ttl, raw_refresh = issue_token_pair(db, user)
            raw_ticket, sid, _exp = issue_ws_ticket(db, user, session_id=f"conc_ws_{secrets.token_hex(4)}")

        def _try_rotate(_):
            with SessionLocal() as db:
                try:
                    rotate_refresh_token(db, raw_refresh)
                    return True
                except ValueError:
                    return False

        def _try_consume(_):
            with SessionLocal() as db:
                return consume_ws_ticket(db, raw_ticket, sid) is not None

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
            rot_results = list(ex.map(_try_rotate, range(5)))
            tkt_results = list(ex.map(_try_consume, range(5)))

        assert sum(rot_results) == 1, f"Expected exactly 1 refresh rotation success, got {rot_results}"
        assert sum(tkt_results) == 1, f"Expected exactly 1 WS ticket consumption success, got {tkt_results}"
    finally:
        if uid is not None:
            with SessionLocal() as db:
                db.execute(text("DELETE FROM auth_audit_events WHERE user_id = :u"), {"u": uid})
                db.execute(text("DELETE FROM auth_ws_tickets WHERE user_id = :u"), {"u": uid})
                db.execute(text("DELETE FROM auth_voice_sessions WHERE user_id = :u"), {"u": uid})
                db.execute(text("DELETE FROM auth_refresh_tokens WHERE user_id = :u"), {"u": uid})
                db.execute(text("DELETE FROM auth_users WHERE id = :u"), {"u": uid})
                db.commit()
        engine.dispose()
