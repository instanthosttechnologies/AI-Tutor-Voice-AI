# JAI AI Tutor Voice AI — Two-Browser Security Acceptance Report

**Date:** 31 December 2026  
**Target:** Live local backend `http://127.0.0.1:8005/` (`USE_MOCK_VOICE=true`, `AUTH_ENABLED=false`, guest-session mode)

## 1. Executed Checks & Results

| Security Check | Result | Observed Evidence |
|---|---|---|
| Two independent guest sessions | **PASS** | `200`, `200`, distinct `session_id`s |
| `HttpOnly` cookie flag | **PASS** | Present on both sessions |
| `SameSite=Lax` cookie flag | **PASS** | Present on both sessions |
| Cross-session WS ticket request | **PASS** | `403`, `403` |
| Missing WS ticket on `guest_*` | **PASS** | Rejected (`HTTP 403`) |
| Forged WS ticket on `guest_*` | **PASS** | Rejected (`HTTP 403`) |
| Wrong-session WS ticket | **PASS** | Rejected (`HTTP 403`) |
| Disallowed Origin (`https://evil.example.com`) | **PASS** | Rejected (`HTTP 403`) |
| Valid single-use ticket connects | **PASS** | Received `session_started` |
| Ticket replay rejected | **PASS** | Rejected (`HTTP 403`) |
| Cross-session guest `end` rejected | **PASS** | `403` |
| Post-revocation ticket issuance rejected | **PASS** | `403` |
| Cross-session REST messages / reset (`AUTH_ENABLED=false`) | **Note** | `404` (routes not mounted under `/conversations/{sid}/...` in guest mode) |

## 2. Safeguard Guard Verification (`sdk_transport.py:125`)

- **Root Cause of Step 08.5 Attempt 1 Local Block:** `assert_active_reservation()` promotes `reserved -> active` inside `sdk_transport.open_stream()`. Attempt 1 called `mark_session_active()` *before* `open_stream()` and pointed `app.db.session.SessionLocal` at `jai_ai_tutor_dev` instead of `jai_ai_tutor_test`. Zero AWS packets were sent (`$0.00`).
- **Fix Applied:** Made `mark_session_active()` idempotent when `status == "active"` in [persistent_safeguards.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/services/voice/persistent_safeguards.py) without weakening `assert_active_reservation()`. Verified by `test_persistent_safeguard_single_use_and_idempotent_mark_active`.
