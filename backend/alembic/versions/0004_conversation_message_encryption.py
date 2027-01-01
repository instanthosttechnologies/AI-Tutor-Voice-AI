"""Reversible AES-256-GCM transcript encryption for conversation_messages.

Revision ID: 0004_transcript_encryption
Revises: 0003_auth_and_session_ownership
Create Date: 2026-12-31

IMPORTANT:
- Fail-closed: requires a valid 256-bit ENCRYPTION_MASTER_KEY before modifying rows.
- Preserves plaintext column `content` (scrubbed to "") so downgrade is lossless.
- Uses unique 12-byte random nonce + canonical AAD per row.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.core.config import settings
from app.core.security import (
    _get_encryption_key,
    build_transcript_aad,
    decrypt_transcript,
    encrypt_transcript,
)

revision = "0004_transcript_encryption"
down_revision = "0003_auth_and_session_ownership"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Fail closed before any DDL/DML if encryption key is missing or invalid.
    _get_encryption_key()

    op.add_column("conversation_messages", sa.Column("content_encrypted", sa.Text(), nullable=True))
    op.add_column(
        "conversation_messages",
        sa.Column("encryption_key_version", sa.String(length=16), nullable=True),
    )

    conn = op.get_bind()
    key_ver = settings.ENCRYPTION_KEY_VERSION
    rows = conn.execute(
        sa.text(
            "SELECT id, conversation_id, role, content FROM conversation_messages "
            "WHERE content_encrypted IS NULL ORDER BY id ASC"
        )
    ).mappings().all()

    for row in rows:
        plaintext = row["content"] or ""
        aad = build_transcript_aad(row["id"], row["conversation_id"], row["role"], key_ver)
        envelope = encrypt_transcript(plaintext, associated_data=aad) if plaintext else ""
        conn.execute(
            sa.text(
                "UPDATE conversation_messages "
                "SET content_encrypted = :enc, encryption_key_version = :ver, content = '' "
                "WHERE id = :mid"
            ),
            {"enc": envelope, "ver": key_ver, "mid": row["id"]},
        )


def downgrade() -> None:
    # Fail closed before dropping columns if key is missing or invalid.
    _get_encryption_key()

    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            "SELECT id, conversation_id, role, content_encrypted, encryption_key_version "
            "FROM conversation_messages WHERE content_encrypted IS NOT NULL ORDER BY id ASC"
        )
    ).mappings().all()

    for row in rows:
        enc = row["content_encrypted"] or ""
        if enc:
            ver = row["encryption_key_version"] or settings.ENCRYPTION_KEY_VERSION
            aad = build_transcript_aad(row["id"], row["conversation_id"], row["role"], ver)
            plaintext = decrypt_transcript(enc, associated_data=aad)
        else:
            plaintext = ""
        conn.execute(
            sa.text(
                "UPDATE conversation_messages SET content = :pt WHERE id = :mid"
            ),
            {"pt": plaintext, "mid": row["id"]},
        )

    op.drop_column("conversation_messages", "encryption_key_version")
    op.drop_column("conversation_messages", "content_encrypted")
