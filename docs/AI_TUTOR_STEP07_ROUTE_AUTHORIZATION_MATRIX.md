# AI Tutor Voice AI — Step 07 Route Authorization Matrix

**Date:** 31 December 2026  
**Auth Mode:** `AUTH_ENABLED=true` (enforced via `get_auth_user_if_enabled` / `get_current_user` / `ensure_session_ownership`)

| Route | Method | Auth Required (`AUTH_ENABLED=true`) | Ownership Check | Notes |
|---|---|---|---|---|
| `/api/v1/health` | GET | No (public liveness) | N/A | Exposes dialect, warm-up status & counts only (zero secrets) |
| `/api/v1/languages` | GET | No | N/A | Static supported languages list |
| `/api/v1/products`, `/topics`, `/torque`, `/maintenance`, `/parts`, `/warranty`, `/service-centres`, `/search`, `/conflicts` | GET | No | N/A | Read-only shared technical handbook catalog |
| `/api/v1/auth/login` | POST | No (credentialed) | N/A | Rate-limited (`10/min`), Argon2id verify, sets HttpOnly refresh cookie |
| `/api/v1/auth/refresh` | POST | Refresh token / cookie | Family check | Atomic single-use rotation; replay revokes entire family |
| `/api/v1/auth/logout` | POST | Yes (Bearer JWT) | Self | Revokes refresh token family & owned sessions |
| `/api/v1/auth/me` | GET | Yes (Bearer JWT) | Self | Returns safe user projection (no `password_hash`) |
| `/api/v1/auth/ws-ticket` | POST | Yes (Bearer JWT) | Session owner | Rate-limited (`30/min`), 30 s TTL, single-use |
| `/api/v1/tutor/chat` | POST | Yes (Bearer JWT) | `ensure_session_ownership` | 401 unauthenticated, 403 cross-user |
| `/api/v1/tutor/session/{session_id}` | GET | Yes (Bearer JWT) | `ensure_session_ownership` | Decrypts transcripts when schema at `0004` |
| `/api/v1/tutor/session/{session_id}/reset` | POST | Yes (Bearer JWT) | `ensure_session_ownership` | 401 unauthenticated, 403 cross-user |
| `/api/v1/assessment/question` | GET | No | N/A | Read-only question bank lookup |
| `/api/v1/assessment/evaluate` | POST | Yes (Bearer JWT) | `ensure_session_ownership` | 401 unauthenticated, 403 cross-user |
| `/api/v1/progress/{session_id}` | GET | Yes (Bearer JWT) | `ensure_session_ownership` | 401 unauthenticated, 403 cross-user |
| `/api/v1/documents/upload` | POST | **Fail-Closed (`403`)** | Admin CLI only | Blocks ordinary authenticated users from mutating shared KB when `AUTH_ENABLED=true` |
| `/api/v1/ws/voice/{session_id}` | WS | Single-use `?ticket=` | Ticket + Session owner | Atomic single-use ticket consume, Origin allowlist, separate audio/control rate limits |
