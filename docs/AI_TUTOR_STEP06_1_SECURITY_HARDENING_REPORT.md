# Brainmagic AI Tutor Voice AI — Step 06.1 Security Hardening Report

**Status:** `VERIFIED_LOCAL_OFFLINE_MODE`  
**Date:** 2026-12-30

---

## 1. Hardening Controls in `backend/app/api/v1/voice_ws.py`

| Control | Implementation | Live Verification |
| --- | --- | --- |
| `session_id` format validation | Regex `^[a-zA-Z0-9_-]{3,80}$`; invalid IDs closed with WS `1008` | **PASS** (Step 06) |
| Origin allowlist (CSWSH guard) | `_is_origin_allowed()` checks `Origin` against `ALLOWED_WS_ORIGINS` (defaults to local `localhost:3005`/`127.0.0.1:3005`/`3000`; empty origin allowed for local CLI tests) | **PASS** (`https://evil.example` rejected) |
| Per-connection message rate limit | Sliding window `MAX_WS_MSGS_PER_10S = 100` | **PASS** (burst of `110` pings throttled) |
| Max payload size | `MAX_WS_MESSAGE_BYTES = 16_384` | **PASS** (20 KB blocked) |
| Malformed / non-object JSON | Explicit `JSONDecodeError` and `isinstance(msg, dict)` guards | **PASS** |
| XSS / SQLi / Prompt-Injection safety | React plain-text render, parameterized SQLAlchemy, no secret leaks | **PASS** |

*Production Note:* Before exposing the backend to the public internet, pair `ALLOWED_WS_ORIGINS` with JWT/token session ownership authentication.
