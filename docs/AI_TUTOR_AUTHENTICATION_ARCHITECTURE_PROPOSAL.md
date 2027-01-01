# Brainmagic AI Tutor Voice AI — Authentication Architecture Proposal

> **STATUS: PROPOSAL ONLY — AWAITING EXPLICIT OWNER APPROVAL BEFORE IMPLEMENTATION**  
> Zero authentication code has been added in Step 06.3. No hardcoded credentials or bypasses exist.

---

## 1. Reusable Patterns Observed in Real Estate Reference Project (Read-Only)

Inspected `RealEstate_Voice_AI_English_Hindi_Development/backend/app/core/security.py` and `api/v1/auth.py`:
- Password hashing: **Argon2** (`argon2-cffi`)
- Tokens: **Short-lived JWT access tokens** (`PyJWT`) + **rotating/revocable refresh tokens**
- Transcript protection: **AES-256-GCM** encryption helper (`cryptography.hazmat.primitives.ciphers.aead.AESGCM`, 12-byte random nonce)
- Rate limiting & audit logging: in-memory/DB login rate limiter + `record_audit_log_sync`
- Gated local dev mode: `development_auth.py` strictly disabled outside local development

## 2. Recommended AI Tutor Architecture

```mermaid
flowchart LR
  U["Browser Client"] -->|"1. POST /api/v1/auth/login"| A["Auth Service (Argon2 + JWT)"]
  A -->|"Short-lived Access JWT (15m) + HttpOnly Refresh Cookie"| U
  U -->|"2. POST /api/v1/voice/ws-ticket (Bearer JWT)"| T["Ticket Service"]
  T -->|"Single-use WS Ticket (30s TTL, bound to user_id + session_id)"| U
  U -->|"3. WS /api/v1/ws/voice/{session_id}?ticket=..."| W["Voice WebSocket"]
  W -->|"Validate Origin + Ticket + Ownership + Audio/Control Rate Limits"| R["Tutor Engine + RAG"]
```

## 3. Proposed Database Schema (Alembic Migration `0003_auth_and_sessions`)

- **`users`**: `id`, `email` (unique), `password_hash` (Argon2), `role` (`learner` | `trainer` | `admin`), `is_active`, `created_at`
- **`refresh_tokens`**: `id`, `user_id` (FK), `token_hash` (SHA-256), `expires_at`, `revoked_at`
- **`ws_tickets`**: `ticket_hash` (PK), `user_id` (FK), `session_id`, `expires_at`, `consumed_at`
- **`conversations`** *(extend existing)*: add nullable `owner_user_id` (FK → `users.id`) for ownership enforcement

## 4. Proposed API Contracts & Token Lifecycle

| Endpoint | Auth | Behavior |
| --- | --- | --- |
| `POST /api/v1/auth/login` | Public (rate-limited) | Verifies Argon2 hash; issues 15-min JWT + 7-day rotating refresh token |
| `POST /api/v1/auth/refresh` | Refresh token | Rotates refresh token; rejects revoked/expired tokens |
| `POST /api/v1/auth/logout` | Bearer JWT | Revokes refresh token |
| `POST /api/v1/voice/ws-ticket` | Bearer JWT | Creates single-use 30 s ticket bound to `(user_id, session_id)` |
| `WS /api/v1/ws/voice/{session_id}?ticket=...` | Single-use ticket | Consumes ticket atomically, enforces `Origin`, `session_id` regex, payload cap (`16 KB`), audio limit (`600 / 10 s`), control limit (`60 / 10 s`) |

## 5. Required Environment Variables (Never Commit)
- `AUTH_ENABLED=true` (keep `false` only in explicit local offline test mode)
- `JWT_SECRET_KEY` (256-bit random secret)
- `JWT_ACCESS_TTL_MINUTES=15`
- `REFRESH_TOKEN_TTL_DAYS=7`
- `WS_TICKET_TTL_SECONDS=30`
- `ALLOWED_WS_ORIGINS` (comma-separated exact origins)
- `ENCRYPTION_MASTER_KEY` (optional, for AES-256-GCM transcript encryption at rest)

## 6. Security Regression Test Plan & Compatibility
1. Unauthenticated WS rejected (`1008`) when `AUTH_ENABLED=true`.
2. Reused/expired WS ticket rejected (`1008`).
3. Cross-user `session_id` access rejected (`403`/`1008`).
4. Disallowed `Origin` rejected (`1008`).
5. Preserve `150/150` audio frame acceptance (`600 / 10 s`) and `60 / 10 s` control throttle.
6. Local mock/offline test suites pass without weakening production enforcement.
