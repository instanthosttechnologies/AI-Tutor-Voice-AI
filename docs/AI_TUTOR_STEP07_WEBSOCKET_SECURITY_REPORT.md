# Brainmagic AI Tutor Voice AI — Step 07 WebSocket Security Report

- **Ticket Enforcement:** Short-lived (`30 s`), single-use opaque ticket (SHA-256 hashed at rest in `auth_ws_tickets`), atomically consumed on connect (`consumed_at IS NULL`), bound to `(user_id, session_id, purpose="voice_ws")`. No long-lived JWTs in WebSocket URLs.
- **Session Ownership:** `auth_voice_sessions` enforces strict user-to-session binding; cross-user ticket requests return `403 Forbidden`.
- **Preserved Existing Protections:** `session_id` regex (`^[a-zA-Z0-9_-]{3,80}$`), `Origin` allowlist (`ALLOWED_WS_ORIGINS`), `16,384`-byte payload limit, malformed/non-object JSON guards, separate audio (`600 frames / 10 s`) & control (`60 msgs / 10 s`) rate limits.
- **Multi-Worker Production Note:** Process-local sliding-window rate limiters should move to Redis before scaling to multiple API workers.
