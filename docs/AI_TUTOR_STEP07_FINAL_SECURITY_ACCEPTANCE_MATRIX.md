# AI Tutor Voice AI — Step 07 Final Security Acceptance Matrix

**Date:** 31 December 2026  
**Executed Against:** Isolated PostgreSQL `18.6` + `pgvector 1.0.0` (`jai_ai_tutor_test`, revision `0004_transcript_encryption`) with `AUTH_ENABLED=true`, `USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true`.  
**Machine-Readable Evidence:** [step07_isolated_acceptance_evidence.json](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/docs/step07_isolated_acceptance_evidence.json)

## Summary

- **Total Scenarios:** `64`
- **Executed:** `64`
- **Passed:** **`64`**
- **Failed:** **`0`**
- **Unexecuted:** **`0`**

## Scenario-Level Coverage

| Range | Category | Key Scenarios Executed | Status |
|---|---|---|---|
| `SEC-01` .. `SEC-06` | Password & Argon2id | Argon2id prefix, unique random salt per hash, valid/invalid/empty password verification, `<8`-char password rejected | **6/6 PASS** |
| `SEC-07` .. `SEC-16` | Login & Cookies | Unknown user `401`, bad password `401`, generic anti-enumeration message, disabled user `401`, mixed-case normalization, no `password_hash` leak, `HttpOnly`, `SameSite=lax`, cookie `Path=/api/v1/auth`, second user login | **10/10 PASS** |
| `SEC-17` .. `SEC-26` | JWT Signature & Claims | Required claims (`sub`, `iss`, `aud`, `iat`, `exp`, `jti`), expired JWT rejected, wrong signature rejected, wrong audience rejected, malformed JWT rejected | **10/10 PASS** |
| `SEC-27` .. `SEC-29` | `/me` & Account State | Unauthenticated `/me` -> `401`, valid Bearer -> `200`, disabled user Bearer -> `401` | **3/3 PASS** |
| `SEC-30` .. `SEC-34` | Refresh Rotation, Replay & PG Concurrency | Rotation `200`, new token differs, replay -> `401`, replay revokes full descendant family -> `401`, **5-thread real PG concurrent refresh allows exactly 1 (`wins=1`)** | **5/5 PASS** |
| `SEC-35` .. `SEC-43` | WS Ticket & Handshake | Authenticated ticket `200`, cross-user ticket `403`, unauth ticket `401`, wrong-session ticket rejected, **5-thread real PG concurrent consume allows exactly 1 (`wins=1`)**, replay rejected, expired rejected, ticketless WS rejected, valid single-use WS connects (`session_started`) | **9/9 PASS** |
| `SEC-44` .. `SEC-52` | Route Authorization & Upload Guard | Unauth `401` on `/tutor/chat`, `/tutor/session/{id}`, `/reset`, `/assessment/evaluate`, `/progress/{id}`; cross-user `403` on `/session/{id}`, `/reset`, `/progress/{id}`; **fail-closed `403` on `POST /documents/upload`** | **9/9 PASS** |
| `SEC-53` .. `SEC-60` | Encrypted Runtime Persistence | 6 decrypted messages returned, EN/Hindi Unicode/Hinglish roundtrip preserved, **all persisted DB rows scrubbed `content=""`**, all rows have `v1:` AES-256-GCM envelope, tampered ciphertext rejected, wrong AAD rejected, 32-byte key + JWT separation enforced, User B independent session | **8/8 PASS** |
| `SEC-61` .. `SEC-64` | CSRF/Origin, Logout & Isolation | Disallowed WS Origin rejected, logout `200`, logged-out refresh rejected `401`, **User A logout does NOT terminate User B valid session (`200`)** | **4/4 PASS** |
