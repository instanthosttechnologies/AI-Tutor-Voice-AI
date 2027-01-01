"""Authentication, Token Rotation, Session Ownership & WS Ticket Service (Step 07)."""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    needs_password_rehash,
    verify_password,
)
from app.models.auth import (
    AuthAuditEvent,
    AuthUser,
    RefreshToken,
    VoiceSessionOwnership,
    WebSocketTicket,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def record_audit(
    db: Session,
    event_type: str,
    user_id: Optional[int] = None,
    session_id: Optional[str] = None,
    detail: Optional[str] = None,
) -> None:
    db.add(AuthAuditEvent(user_id=user_id, event_type=event_type, session_id=session_id, detail=detail))
    db.commit()


def create_user(db: Session, email: str, password: str, is_active: bool = True) -> AuthUser:
    norm = normalize_email(email)
    if "@" not in norm or len(norm) < 5:
        raise ValueError("A valid email address is required.")
    existing = db.query(AuthUser).filter(AuthUser.email == norm).first()
    if existing:
        raise ValueError("User already exists.")
    user = AuthUser(email=norm, password_hash=hash_password(password), is_active=is_active)
    db.add(user)
    db.commit()
    db.refresh(user)
    record_audit(db, "user_provisioned", user_id=user.id)
    return user


def authenticate_user(db: Session, email: str, password: str) -> Optional[AuthUser]:
    norm = normalize_email(email)
    user = db.query(AuthUser).filter(AuthUser.email == norm).first()
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        record_audit(db, "login_failed", user_id=user.id)
        return None
    if needs_password_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = _utcnow()
    db.commit()
    db.refresh(user)
    return user


def issue_token_pair(db: Session, user: AuthUser, family_id: Optional[str] = None) -> tuple[str, int, str]:
    access_token, expires_in = create_access_token(subject=str(user.id))
    raw_refresh = generate_opaque_token(32)
    refresh_hash = hash_opaque_token(raw_refresh)
    fam = family_id or uuid.uuid4().hex
    exp = _utcnow() + timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS)
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=fam,
            token_hash=refresh_hash,
            expires_at=exp,
        )
    )
    db.commit()
    return access_token, expires_in, raw_refresh


def revoke_token_family(db: Session, family_id: str) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_utcnow())
    )
    db.commit()


def rotate_refresh_token(db: Session, raw_refresh: str) -> tuple[AuthUser, str, int, str]:
    if not raw_refresh:
        raise ValueError("Missing refresh token.")
    t_hash = hash_opaque_token(raw_refresh)
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
    if not row:
        raise ValueError("Invalid refresh token.")

    now = _utcnow()
    # Replay detection: if already revoked/rotated, revoke entire token family
    if row.revoked_at is not None or row.replaced_by_hash is not None:
        revoke_token_family(db, row.family_id)
        record_audit(db, "refresh_replay_detected", user_id=row.user_id, detail=f"family={row.family_id}")
        raise ValueError("Refresh token replay detected; session family revoked.")

    if _as_utc(row.expires_at) <= now:
        row.revoked_at = now
        db.commit()
        raise ValueError("Refresh token expired.")

    user = db.query(AuthUser).filter(AuthUser.id == row.user_id).first()
    if not user or not user.is_active:
        revoke_token_family(db, row.family_id)
        raise ValueError("User account is disabled.")

    new_raw = generate_opaque_token(32)
    new_hash = hash_opaque_token(new_raw)
    # Atomic conditional update prevents concurrent double-rotation
    res = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.id == row.id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.replaced_by_hash.is_(None),
        )
        .values(revoked_at=now, replaced_by_hash=new_hash)
    )
    if res.rowcount != 1:
        revoke_token_family(db, row.family_id)
        raise ValueError("Concurrent refresh rejected; family revoked.")

    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=row.family_id,
            token_hash=new_hash,
            expires_at=now + timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS),
        )
    )
    db.commit()
    access_token, expires_in = create_access_token(subject=str(user.id))
    record_audit(db, "refresh_rotated", user_id=user.id)
    return user, access_token, expires_in, new_raw


def revoke_refresh_token(db: Session, raw_refresh: str) -> None:
    if not raw_refresh:
        return
    t_hash = hash_opaque_token(raw_refresh)
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
    if row:
        revoke_token_family(db, row.family_id)
        record_audit(db, "logout", user_id=row.user_id)


def revoke_user_sessions(db: Session, user_id: int) -> None:
    now = _utcnow()
    db.execute(
        update(VoiceSessionOwnership)
        .where(VoiceSessionOwnership.user_id == user_id, VoiceSessionOwnership.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()


def ensure_session_ownership(
    db: Session,
    user: AuthUser,
    session_id: Optional[str] = None,
    ttl_minutes: int = 120,
) -> VoiceSessionOwnership:
    now = _utcnow()
    sid = (session_id or f"s_{secrets.token_urlsafe(16)}").strip()
    existing = db.query(VoiceSessionOwnership).filter(VoiceSessionOwnership.session_id == sid).first()
    if existing:
        if existing.user_id != user.id:
            record_audit(db, "cross_user_session_denied", user_id=user.id, session_id=sid)
            raise PermissionError("Session is not owned by this user.")
        if existing.revoked_at is not None or _as_utc(existing.expires_at) <= now:
            raise PermissionError("Session has expired or been revoked.")
        return existing

    own = VoiceSessionOwnership(
        session_id=sid,
        user_id=user.id,
        expires_at=now + timedelta(minutes=ttl_minutes),
    )
    db.add(own)
    db.commit()
    db.refresh(own)
    return own


def issue_ws_ticket(db: Session, user: AuthUser, session_id: Optional[str] = None) -> tuple[str, str, int]:
    own = ensure_session_ownership(db, user, session_id=session_id)
    raw_ticket = generate_opaque_token(24)
    t_hash = hash_opaque_token(raw_ticket)
    ttl_s = settings.WS_TICKET_TTL_SECONDS
    db.add(
        WebSocketTicket(
            ticket_hash=t_hash,
            user_id=user.id,
            session_id=own.session_id,
            purpose="voice_ws",
            expires_at=_utcnow() + timedelta(seconds=ttl_s),
        )
    )
    db.commit()
    record_audit(db, "ws_ticket_issued", user_id=user.id, session_id=own.session_id)
    return raw_ticket, own.session_id, ttl_s


def consume_ws_ticket(db: Session, raw_ticket: str, session_id: str) -> Optional[AuthUser]:
    if not raw_ticket or not session_id:
        return None
    now = _utcnow()
    t_hash = hash_opaque_token(raw_ticket)
    row = db.query(WebSocketTicket).filter(WebSocketTicket.ticket_hash == t_hash).first()
    if not row:
        return None
    if row.session_id != session_id or row.purpose != "voice_ws":
        record_audit(db, "ws_ticket_mismatch", user_id=row.user_id, session_id=session_id)
        return None
    if row.consumed_at is not None or _as_utc(row.expires_at) <= now:
        record_audit(db, "ws_ticket_replayed_or_expired", user_id=row.user_id, session_id=session_id)
        return None

    # Atomic single-use consumption
    res = db.execute(
        update(WebSocketTicket)
        .where(WebSocketTicket.ticket_hash == t_hash, WebSocketTicket.consumed_at.is_(None))
        .values(consumed_at=now)
    )
    if res.rowcount != 1:
        return None

    own = db.query(VoiceSessionOwnership).filter(VoiceSessionOwnership.session_id == session_id).first()
    if not own or own.user_id != row.user_id or own.revoked_at is not None or _as_utc(own.expires_at) <= now:
        db.commit()
        return None

    user = db.query(AuthUser).filter(AuthUser.id == row.user_id).first()
    if not user or not user.is_active:
        db.commit()
        return None

    db.commit()
    record_audit(db, "ws_ticket_consumed", user_id=user.id, session_id=session_id)
    return user
