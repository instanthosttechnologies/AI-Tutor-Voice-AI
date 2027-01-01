"""Runtime helper for AES-256-GCM transcript encryption at rest (Step 07).

Automatically detects whether the active database schema has the additive
`0004_transcript_encryption` columns (`content_encrypted`, `encryption_key_version`).
- On migrated schemas (e.g., `jai_ai_tutor_test`): encrypts on write with unique
  12-byte random nonce + canonical AAD and scrubs plaintext `content` to "".
  Decrypts transparently on read.
- On unmigrated schemas (e.g., `jai_ai_tutor_dev` pinned at `0003`): reads/writes
  plaintext `content` without altering the schema.
"""
from __future__ import annotations

import weakref
from typing import Optional

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import build_transcript_aad, decrypt_transcript, encrypt_transcript
from app.models.tutor import ConversationMessage

_SCHEMA_CACHE: "weakref.WeakKeyDictionary[object, bool]" = weakref.WeakKeyDictionary()


def clear_schema_cache() -> None:
    _SCHEMA_CACHE.clear()


def has_encryption_columns(db: Session) -> bool:
    bind = db.get_bind()
    try:
        if bind in _SCHEMA_CACHE:
            return _SCHEMA_CACHE[bind]
    except TypeError:
        pass
    # Inspect on the session's active connection so we never disturb an open transaction.
    conn = db.connection()
    cols = {c["name"] for c in inspect(conn).get_columns("conversation_messages")}
    present = "content_encrypted" in cols and "encryption_key_version" in cols
    try:
        _SCHEMA_CACHE[bind] = present
    except TypeError:
        pass
    return present


def add_conversation_message(
    db: Session,
    *,
    conversation_id: int,
    role: str,
    content: str,
    intent: Optional[str] = None,
    teaching_style: Optional[str] = None,
    sources_json: Optional[list] = None,
    tools_used_json: Optional[list] = None,
    validation_passed: bool = True,
    latency_ms: Optional[float] = None,
) -> ConversationMessage:
    encrypted_schema = has_encryption_columns(db)
    if not encrypted_schema and settings.ENVIRONMENT.strip().lower() == "production":
        raise RuntimeError(
            "Refusing to persist plaintext conversation transcript in production: "
            "migration 0004_transcript_encryption is required."
        )
    msg = ConversationMessage(
        conversation_id=conversation_id,
        role=role,
        content="" if encrypted_schema else content,
        intent=intent,
        teaching_style=teaching_style,
        sources_json=sources_json,
        tools_used_json=tools_used_json,
        validation_passed=validation_passed,
        latency_ms=latency_ms,
    )
    db.add(msg)
    if encrypted_schema:
        db.flush()  # Populate msg.id for canonical AAD binding
        key_ver = settings.ENCRYPTION_KEY_VERSION
        aad = build_transcript_aad(msg.id, conversation_id, role, key_ver)
        envelope = encrypt_transcript(content, associated_data=aad)
        db.execute(
            text(
                "UPDATE conversation_messages "
                "SET content = :empty, content_encrypted = :enc, encryption_key_version = :ver "
                "WHERE id = :mid"
            ),
            {"empty": "", "enc": envelope, "ver": key_ver, "mid": msg.id},
        )
    return msg


def read_message_content(db: Session, msg: ConversationMessage) -> str:
    if not has_encryption_columns(db):
        return msg.content
    row = db.execute(
        text(
            "SELECT content, content_encrypted, encryption_key_version "
            "FROM conversation_messages WHERE id = :mid"
        ),
        {"mid": msg.id},
    ).mappings().first()
    if not row:
        return msg.content
    enc = row.get("content_encrypted")
    if enc:
        ver = row.get("encryption_key_version") or settings.ENCRYPTION_KEY_VERSION
        aad = build_transcript_aad(msg.id, msg.conversation_id, msg.role, ver)
        return decrypt_transcript(enc, associated_data=aad)
    return row.get("content") or ""
