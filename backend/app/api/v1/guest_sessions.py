"""Secure No-Login Guest Session API Endpoints.

Endpoints:
- POST /api/v1/guest/session                  -> issue unpredictable session_id + HttpOnly owner cookie + 30s WS ticket
- POST /api/v1/guest/session/{id}/ws-ticket   -> issue fresh single-use 30s WS ticket (owner-verified)
- POST /api/v1/guest/session/{id}/end         -> revoke guest session & clear cookie (owner-verified)
"""
from __future__ import annotations

from fastapi import APIRouter, Cookie, Header, HTTPException, Request, Response, status
from pydantic import BaseModel

from app.core.config import settings
from app.core.security import SlidingWindowRateLimiter
from app.services.guest_session_service import (
    GUEST_WS_TICKET_TTL_SECONDS,
    guest_session_store,
)

router = APIRouter(prefix="/guest", tags=["guest"])

_GUEST_COOKIE_NAME = "ai_tutor_guest_token"
guest_create_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60.0)


class GuestSessionResponse(BaseModel):
    session_id: str
    ws_ticket: str
    expires_in: int
    ws_ticket_expires_in: int


class GuestWsTicketResponse(BaseModel):
    session_id: str
    ws_ticket: str
    expires_in: int


def _extract_token(header_token: str | None, cookie_token: str | None) -> str:
    return (header_token or cookie_token or "").strip()


@router.post("/session", response_model=GuestSessionResponse)
def create_guest_session(request: Request, response: Response):
    client_ip = request.client.host if request.client else "unknown"
    if not guest_create_limiter.allow(f"guest_create:{client_ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many guest session requests. Please wait a moment.",
        )
    sid, raw_token, raw_ticket, ttl_s = guest_session_store.create_session()
    response.set_cookie(
        key=_GUEST_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.SECURE_COOKIES,
        samesite="lax",
        max_age=ttl_s,
        path=f"{settings.API_V1_STR}/guest",
    )
    return GuestSessionResponse(
        session_id=sid,
        ws_ticket=raw_ticket,
        expires_in=ttl_s,
        ws_ticket_expires_in=GUEST_WS_TICKET_TTL_SECONDS,
    )


@router.post("/session/{session_id}/ws-ticket", response_model=GuestWsTicketResponse)
def issue_guest_ws_ticket(
    session_id: str,
    x_guest_token: str | None = Header(default=None, alias="X-Guest-Token"),
    cookie_token: str | None = Cookie(default=None, alias=_GUEST_COOKIE_NAME),
):
    token = _extract_token(x_guest_token, cookie_token)
    res = guest_session_store.issue_ws_ticket(session_id, token)
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guest session ownership verification failed.",
        )
    raw_ticket, ttl_s = res
    return GuestWsTicketResponse(session_id=session_id, ws_ticket=raw_ticket, expires_in=ttl_s)


@router.post("/session/{session_id}/end")
def end_guest_session(
    session_id: str,
    response: Response,
    x_guest_token: str | None = Header(default=None, alias="X-Guest-Token"),
    cookie_token: str | None = Cookie(default=None, alias=_GUEST_COOKIE_NAME),
):
    token = _extract_token(x_guest_token, cookie_token)
    revoked = guest_session_store.revoke_session(session_id, token)
    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guest session ownership verification failed.",
        )
    response.delete_cookie(key=_GUEST_COOKIE_NAME, path=f"{settings.API_V1_STR}/guest")
    return {"status": "ended", "session_id": session_id}
