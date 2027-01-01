"""Authentication API Endpoints (Step 07 — Zero Public Registration).

Endpoints:
- POST /api/v1/auth/login
- POST /api/v1/auth/refresh
- POST /api/v1/auth/logout
- GET  /api/v1/auth/me
- POST /api/v1/auth/ws-ticket
"""
from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.core.config import settings
from app.core.security import login_rate_limiter, ticket_rate_limiter
from app.db.session import get_db
from app.models.auth import AuthUser
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenResponse,
    UserResponse,
    WsTicketRequest,
    WsTicketResponse,
)
from app.services.auth_service import (
    authenticate_user,
    issue_token_pair,
    issue_ws_ticket,
    record_audit,
    revoke_refresh_token,
    revoke_user_sessions,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_REFRESH_COOKIE_NAME = "ai_tutor_refresh"


def _set_refresh_cookie(response: Response, raw_refresh: str) -> None:
    response.set_cookie(
        key=_REFRESH_COOKIE_NAME,
        value=raw_refresh,
        httponly=True,
        secure=settings.SECURE_COOKIES,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_TTL_DAYS * 86400,
        path=f"{settings.API_V1_STR}/auth",
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    client_key = f"{request.client.host if request.client else 'unknown'}:{payload.email.strip().lower()}"
    if not login_rate_limiter.allow(client_key):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many login attempts.")

    user = authenticate_user(db, payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    access_token, expires_in, raw_refresh = issue_token_pair(db, user)
    _set_refresh_cookie(response, raw_refresh)
    record_audit(db, "login_succeeded", user_id=user.id)
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=raw_refresh,
        user=UserResponse(id=user.id, email=user.email, is_active=user.is_active, last_login_at=user.last_login_at),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    response: Response,
    payload: RefreshRequest = RefreshRequest(),
    cookie_token: str | None = Cookie(default=None, alias=_REFRESH_COOKIE_NAME),
    db: Session = Depends(get_db),
):
    raw = payload.refresh_token or cookie_token or ""
    try:
        user, access_token, expires_in, new_refresh = rotate_refresh_token(db, raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))

    _set_refresh_cookie(response, new_refresh)
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=new_refresh,
        user=UserResponse(id=user.id, email=user.email, is_active=user.is_active, last_login_at=user.last_login_at),
    )


@router.post("/logout")
def logout(
    response: Response,
    payload: LogoutRequest = LogoutRequest(),
    cookie_token: str | None = Cookie(default=None, alias=_REFRESH_COOKIE_NAME),
    current_user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw = payload.refresh_token or cookie_token or ""
    if raw:
        revoke_refresh_token(db, raw)
    revoke_user_sessions(db, current_user.id)
    response.delete_cookie(key=_REFRESH_COOKIE_NAME, path=f"{settings.API_V1_STR}/auth")
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def me(current_user: AuthUser = Depends(get_current_user)):
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        is_active=current_user.is_active,
        last_login_at=current_user.last_login_at,
    )


@router.post("/ws-ticket", response_model=WsTicketResponse)
def create_ws_ticket(
    payload: WsTicketRequest = WsTicketRequest(),
    current_user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not ticket_rate_limiter.allow(f"ticket:{current_user.id}"):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many ticket requests.")
    try:
        ticket, session_id, expires_in = issue_ws_ticket(db, current_user, session_id=payload.session_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    return WsTicketResponse(ticket=ticket, session_id=session_id, expires_in=expires_in)
