"""Core Security Engine (Step 07 — adapted from Real Estate Voice AI reference).

Provides:
- Argon2id password hashing, verification & rehash detection
- Short-lived JWT access tokens (HS256, explicit iss/aud/sub/iat/exp/jti)
- Cryptographically secure refresh tokens & single-use WS tickets (SHA-256 hashed at rest)
- AES-256-GCM transcript encryption with unique 12-byte random nonce & optional AAD
- Thread-safe sliding-window login rate limiter

Never uses hardcoded production secrets — fails closed if required keys are missing.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

# Argon2id OWASP-aligned work factors
_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=65536,  # 64 MiB
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def hash_password(password: str) -> str:
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 256:
        raise ValueError("Password exceeds maximum allowed length (256).")
    return _HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if not password or not password_hash:
        return False
    try:
        return _HASHER.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_password_rehash(password_hash: str) -> bool:
    try:
        return _HASHER.check_needs_rehash(password_hash)
    except Exception:
        return False


def hash_opaque_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def _get_jwt_secret() -> str:
    key = (settings.JWT_SECRET_KEY or "").strip()
    if len(key) < 32:
        raise RuntimeError("JWT_SECRET_KEY must be configured with at least 32 characters.")
    return key


def create_access_token(
    subject: str,
    expires_minutes: Optional[int] = None,
    extra_claims: Optional[Dict[str, Any]] = None,
) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    ttl_min = expires_minutes if expires_minutes is not None else settings.JWT_ACCESS_TTL_MINUTES
    exp = now + timedelta(minutes=ttl_min)
    payload: Dict[str, Any] = {
        "sub": str(subject),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    if extra_claims:
        for k, v in extra_claims.items():
            if k not in ("sub", "iss", "aud", "iat", "exp", "jti"):
                payload[k] = v
    token = jwt.encode(payload, _get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)
    return token, int(ttl_min * 60)


def decode_access_token(token: str) -> Dict[str, Any]:
    if not token or not isinstance(token, str):
        raise ValueError("Missing or invalid token.")
    allowed_algs = [settings.JWT_ALGORITHM]
    try:
        claims = jwt.decode(
            token,
            _get_jwt_secret(),
            algorithms=allowed_algs,
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={"require": ["sub", "iss", "aud", "iat", "exp", "jti"]},
        )
    except jwt.PyJWTError as exc:
        raise ValueError(f"Invalid access token: {exc}") from exc
    if not claims.get("sub"):
        raise ValueError("Token missing subject claim.")
    return claims


# -----------------------------------------------------------------------------
# AES-256-GCM Transcript Encryption (reused pattern with key versioning & AAD)
# -----------------------------------------------------------------------------

def _get_encryption_key() -> bytes:
    """Validate and return an exact 256-bit (32-byte) AES-GCM master key.

    Accepts:
    - 64 hexadecimal characters (32 decoded bytes), OR
    - Standard/URL-safe Base64 that decodes to exactly 32 bytes.
    Rejects reuse of JWT_SECRET_KEY.
    """
    raw = (settings.ENCRYPTION_MASTER_KEY or "").strip()
    if not raw:
        raise RuntimeError("ENCRYPTION_MASTER_KEY must be configured with a 256-bit key.")
    jwt_key = (settings.JWT_SECRET_KEY or "").strip()
    if jwt_key and secrets.compare_digest(raw, jwt_key):
        raise RuntimeError("ENCRYPTION_MASTER_KEY must be distinct from JWT_SECRET_KEY.")

    if len(raw) == 64:
        try:
            decoded_hex = bytes.fromhex(raw)
            if len(decoded_hex) == 32:
                return decoded_hex
        except ValueError:
            pass

    for decoder in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            padded = raw + "=" * (-len(raw) % 4)
            decoded_b64 = decoder(padded.encode("ascii"))
            if len(decoded_b64) == 32:
                return decoded_b64
        except Exception:
            continue

    raise RuntimeError(
        "ENCRYPTION_MASTER_KEY must decode to exactly 32 bytes (64-char hex or 256-bit base64)."
    )


def build_transcript_aad(
    message_id: int,
    conversation_id: int,
    role: str,
    key_version: Optional[str] = None,
) -> str:
    """Canonical AAD binding ciphertext to its exact row identity and envelope version."""
    ver = key_version or settings.ENCRYPTION_KEY_VERSION
    return f"msg:{int(message_id)}|conv:{int(conversation_id)}|role:{role}|ver:{ver}"


def encrypt_transcript(plaintext: str, associated_data: Optional[str] = None) -> str:
    """Returns versioned envelope: '<version>:<base64url(nonce12 + ciphertext + tag16)>'."""
    if not plaintext:
        return ""
    aesgcm = AESGCM(_get_encryption_key())
    nonce = os.urandom(12)
    aad = associated_data.encode("utf-8") if associated_data else None
    ct = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad)
    blob = base64.urlsafe_b64encode(nonce + ct).decode("ascii")
    return f"{settings.ENCRYPTION_KEY_VERSION}:{blob}"


def decrypt_transcript(envelope: str, associated_data: Optional[str] = None) -> str:
    if not envelope:
        return ""
    if ":" not in envelope:
        raise ValueError("Invalid encrypted transcript envelope (missing key version).")
    _ver, blob = envelope.split(":", 1)
    try:
        raw = base64.urlsafe_b64decode(blob.encode("ascii"))
    except Exception as exc:
        raise ValueError(f"Invalid Base64 ciphertext: {exc}") from exc
    if len(raw) < 28:
        raise ValueError("Ciphertext payload too short for AES-256-GCM.")
    nonce, ct = raw[:12], raw[12:]
    aad = associated_data.encode("utf-8") if associated_data else None
    try:
        pt = AESGCM(_get_encryption_key()).decrypt(nonce, ct, aad)
        return pt.decode("utf-8")
    except Exception as exc:
        raise ValueError("Decryption failed or payload tampered.") from exc


class SlidingWindowRateLimiter:
    """Process-local sliding-window rate limiter (use Redis in multi-worker production)."""

    def __init__(self, max_requests: int = 10, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._events: Dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._events.get(key, [])
            bucket = [t for t in bucket if (now - t) <= self.window_seconds]
            if len(bucket) >= self.max_requests:
                self._events[key] = bucket
                return False
            bucket.append(now)
            self._events[key] = bucket
            return True

    def reset(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key is None:
                self._events.clear()
            else:
                self._events.pop(key, None)


login_rate_limiter = SlidingWindowRateLimiter(
    max_requests=settings.AUTH_LOGIN_RATE_LIMIT_PER_MIN, window_seconds=60.0
)
ticket_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60.0)


def validate_security_startup(engine: Optional[Any] = None) -> None:
    """Fail-closed startup check ensuring production never runs unauthenticated, without keys, or without 0004."""
    is_prod = settings.ENVIRONMENT.strip().lower() == "production"
    if is_prod and not settings.AUTH_ENABLED:
        raise RuntimeError("Refusing to start in production with AUTH_ENABLED=false.")
    if settings.AUTH_ENABLED or is_prod:
        _get_jwt_secret()
        _get_encryption_key()
    if is_prod and engine is not None:
        from sqlalchemy import inspect as sa_inspect

        cols = {c["name"] for c in sa_inspect(engine).get_columns("conversation_messages")}
        if "content_encrypted" not in cols or "encryption_key_version" not in cols:
            raise RuntimeError(
                "Refusing to start in production: conversation_messages is missing "
                "required encryption columns (apply 0004_transcript_encryption)."
            )

