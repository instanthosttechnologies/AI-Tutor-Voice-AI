"""Server-Issued Secure Guest Session & Single-Use WS Ticket Service (No Login Required).

Provides anonymous customer session ownership WITHOUT requiring a login page
and WITHOUT altering existing PostgreSQL database schemas:
- Server generates unpredictable `session_id` (`guest_<32-hex>`) and opaque `session_token`
- Stores ONLY SHA-256 hash of `session_token` and WS tickets (never plaintext tokens)
- Timing-safe verification via `hmac.compare_digest`
- Single-use, short-lived (30 s) WebSocket tickets bound strictly to `session_id`
- Cross-session access denial, expiration, explicit revocation on End, bounded capacity
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, Optional

GUEST_SESSION_TTL_SECONDS = 7200  # 2 hours
GUEST_WS_TICKET_TTL_SECONDS = 30
MAX_ACTIVE_GUEST_SESSIONS = 10_000


def _sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class _GuestTicketRecord:
    ticket_hash: str
    session_id: str
    expires_at: float
    consumed: bool = False


@dataclass
class _GuestSessionRecord:
    session_id: str
    token_hash: str
    created_at: float
    expires_at: float
    revoked: bool = False
    tickets: Dict[str, _GuestTicketRecord] = field(default_factory=dict)


class GuestSessionStore:
    """Thread-safe, bounded server-side guest session registry."""

    def __init__(self, max_sessions: int = MAX_ACTIVE_GUEST_SESSIONS) -> None:
        self._lock = threading.Lock()
        self._sessions: Dict[str, _GuestSessionRecord] = {}
        self._tickets: Dict[str, _GuestTicketRecord] = {}
        self._max_sessions = max_sessions

    def _prune_locked(self, now: float) -> None:
        expired_sids = [
            sid for sid, rec in self._sessions.items() if rec.expires_at <= now or (rec.revoked and (now - rec.created_at) > 300)
        ]
        for sid in expired_sids:
            rec = self._sessions.pop(sid, None)
            if rec:
                for th in list(rec.tickets.keys()):
                    self._tickets.pop(th, None)
        expired_th = [th for th, tr in self._tickets.items() if tr.expires_at <= now]
        for th in expired_th:
            self._tickets.pop(th, None)

    def create_session(self, ttl_seconds: int = GUEST_SESSION_TTL_SECONDS) -> tuple[str, str, str, int]:
        """Returns `(session_id, raw_session_token, raw_ws_ticket, ttl_seconds)`."""
        now = time.time()
        with self._lock:
            self._prune_locked(now)
            if len(self._sessions) >= self._max_sessions:
                # Evict oldest session to keep memory strictly bounded
                oldest_sid = min(self._sessions, key=lambda k: self._sessions[k].created_at)
                old = self._sessions.pop(oldest_sid, None)
                if old:
                    for th in list(old.tickets.keys()):
                        self._tickets.pop(th, None)

            sid = f"guest_{secrets.token_hex(16)}"
            raw_token = secrets.token_urlsafe(32)
            rec = _GuestSessionRecord(
                session_id=sid,
                token_hash=_sha256_hex(raw_token),
                created_at=now,
                expires_at=now + ttl_seconds,
            )
            raw_ticket = secrets.token_urlsafe(24)
            t_hash = _sha256_hex(raw_ticket)
            t_rec = _GuestTicketRecord(
                ticket_hash=t_hash,
                session_id=sid,
                expires_at=now + GUEST_WS_TICKET_TTL_SECONDS,
            )
            rec.tickets[t_hash] = t_rec
            self._sessions[sid] = rec
            self._tickets[t_hash] = t_rec
            return sid, raw_token, raw_ticket, ttl_seconds

    def _verify_owner_locked(self, session_id: str, raw_token: str, now: float) -> Optional[_GuestSessionRecord]:
        if not session_id or not raw_token:
            return None
        rec = self._sessions.get(session_id)
        if rec is None or rec.revoked or rec.expires_at <= now:
            return None
        candidate_hash = _sha256_hex(raw_token)
        if not hmac.compare_digest(rec.token_hash, candidate_hash):
            return None
        return rec

    def verify_owner(self, session_id: str, raw_token: str) -> bool:
        with self._lock:
            return self._verify_owner_locked(session_id, raw_token, time.time()) is not None

    def issue_ws_ticket(self, session_id: str, raw_token: str) -> Optional[tuple[str, int]]:
        now = time.time()
        with self._lock:
            rec = self._verify_owner_locked(session_id, raw_token, now)
            if rec is None:
                return None
            raw_ticket = secrets.token_urlsafe(24)
            t_hash = _sha256_hex(raw_ticket)
            t_rec = _GuestTicketRecord(
                ticket_hash=t_hash,
                session_id=session_id,
                expires_at=now + GUEST_WS_TICKET_TTL_SECONDS,
            )
            rec.tickets[t_hash] = t_rec
            self._tickets[t_hash] = t_rec
            return raw_ticket, GUEST_WS_TICKET_TTL_SECONDS

    def consume_ws_ticket(self, raw_ticket: str, session_id: str) -> bool:
        if not raw_ticket or not session_id:
            return False
        now = time.time()
        t_hash = _sha256_hex(raw_ticket)
        with self._lock:
            t_rec = self._tickets.get(t_hash)
            if t_rec is None or t_rec.consumed or t_rec.expires_at <= now:
                return False
            if t_rec.session_id != session_id:
                return False
            s_rec = self._sessions.get(session_id)
            if s_rec is None or s_rec.revoked or s_rec.expires_at <= now:
                return False
            t_rec.consumed = True
            return True

    def revoke_session(self, session_id: str, raw_token: str) -> bool:
        now = time.time()
        with self._lock:
            rec = self._verify_owner_locked(session_id, raw_token, now)
            if rec is None:
                return False
            rec.revoked = True
            for tr in rec.tickets.values():
                tr.consumed = True
            return True

    def clear_for_tests(self) -> None:
        with self._lock:
            self._sessions.clear()
            self._tickets.clear()


guest_session_store = GuestSessionStore()
