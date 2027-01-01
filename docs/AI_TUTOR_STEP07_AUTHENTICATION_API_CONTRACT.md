# Brainmagic AI Tutor Voice AI — Step 07 Authentication API Contract

**Base Prefix:** `/api/v1/auth` · **Public Registration:** Disabled (provision via `backend/scripts/provision_user.py`)

| Method & Path | Auth | Request Body | Response | Notes |
| --- | --- | --- | --- | --- |
| `POST /login` | Public (rate-limited `10/min`) | `{ email, password }` | `200` `{ access_token, token_type, expires_in, refresh_token, user }` | Generic `401` on unknown/wrong password; sets `HttpOnly` refresh cookie (`SameSite=lax`, `Path=/api/v1/auth`). |
| `POST /refresh` | Refresh token (body or cookie) | `{ refresh_token? }` | `200` rotated pair | Atomic rotation; replay revokes entire token family (`401`). |
| `POST /logout` | Bearer JWT | `{ refresh_token? }` | `200` `{ status: "logged_out" }` | Revokes refresh token family + active user sessions + clears cookie. |
| `GET /me` | Bearer JWT | — | `200` `{ id, email, is_active, last_login_at }` | Rejects expired/invalid/disabled accounts (`401`). |
| `POST /ws-ticket` | Bearer JWT (rate-limited `30/min`) | `{ session_id? }` | `200` `{ ticket, session_id, expires_in }` | Issues 30 s single-use ticket bound to `(user_id, session_id)`. Returns `403` on cross-user session. |
| `WS /api/v1/ws/voice/{session_id}?ticket=...` | Single-use ticket (when `AUTH_ENABLED=true`) | JSON events | WS stream | Atomically consumes ticket; closes `1008` on missing/invalid/expired/replayed/wrong-user/wrong-session ticket or disallowed `Origin`. |
