# Brainmagic AI Tutor Voice AI — Step 07 Security Acceptance Report

Executed in `backend/tests/test_step07_auth.py` (isolated in-memory SQLite + ephemeral random keys):
1. **Argon2id Hashing & Verification:** Unique salt per hash, `$argon2id$` prefix, rejects wrong password & `< 8` char password.
2. **JWT Validation:** Claims (`sub`, `iss`, `aud`, `iat`, `exp`, `jti`) validated; rejects expired, bad signature, wrong issuer, malformed, and fails closed when secret is missing.
3. **Login / Me / Refresh Rotation / Replay / Logout:** Email normalized, generic `401` on unknown/wrong password, no `password_hash` exposed, atomic rotation, **replay revokes entire token family**, logout revokes refresh token & sessions.
4. **Disabled User:** Valid JWT immediately rejected (`401`) once `is_active=False`.
5. **Login Rate Limiting:** Returns `429` after exceeding `AUTH_LOGIN_RATE_LIMIT_PER_MIN`.
6. **WS Tickets & Cross-User Isolation:** Single-use consumption, replay rejected, wrong session rejected, expired ticket rejected, User B receives `403` attempting User A's session.
7. **AES-256-GCM Transcript Encryption:** Versioned envelope (`v1:...`), unique 12-byte random nonce per call, wrong AAD rejected, tampered ciphertext rejected, wrong key rejected.
