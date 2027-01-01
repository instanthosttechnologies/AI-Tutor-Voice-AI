# AI Tutor Voice AI — Step 07 Transcript Encryption Report

**Date:** 31 December 2026  
**Scope:** Reversible AES-256-GCM transcript encryption for `conversation_messages`  
**Development DB (`jai_ai_tutor_dev`):** **NOT modified** (pinned at `0003_auth_and_session_ownership`, `1,322` plaintext rows untouched)  
**Isolated Test DB (`jai_ai_tutor_test`):** **Migrated and verified** (`0004_transcript_encryption`)

## 1. Encryption Design

- **Algorithm:** AES-256-GCM (`cryptography.hazmat.primitives.ciphers.aead.AESGCM`)
- **Nonce:** Unique cryptographically random 12-byte nonce (`os.urandom(12)`) per message
- **Envelope Format:** `<key_version>:<base64url(nonce12 + ciphertext + tag16)>`
- **Canonical AAD:** `msg:{message_id}|conv:{conversation_id}|role:{role}|ver:{key_version}`
- **Columns Added (Migration `0004_transcript_encryption`):**
  - `content_encrypted` (`TEXT`, nullable)
  - `encryption_key_version` (`VARCHAR(16)`, nullable)
  - Existing `content` column preserved (`NOT NULL`) and scrubbed to `""` on write/migration so downgrade is lossless.

## 2. Key Validation & Separation

`_get_encryption_key()` in `backend/app/core/security.py` now strictly enforces:
- Exact **256-bit (32-byte) decoded key length** (64-character hex OR 32-byte standard/URL-safe Base64).
- Rejects short, malformed, or non-32-byte Base64 keys (`RuntimeError`).
- Rejects reuse of `JWT_SECRET_KEY` (`secrets.compare_digest`).
- Fail-closed startup guard (`validate_security_startup()`) rejects `ENVIRONMENT=production` with `AUTH_ENABLED=false` and validates keys when `AUTH_ENABLED=true`.

## 3. Runtime Read/Write Integration

- **Module:** `backend/app/services/tutor/transcript_crypto.py`
- **Write path:** `backend/app/services/tutor/engine.py` (`add_conversation_message`)
- **Read path:** `backend/app/api/v1/tutor.py` (`read_message_content`)
- Automatically detects schema capability on the session's active connection (`WeakKeyDictionary` cache keyed by bind):
  - **Migrated DB (`0004`):** Inserts with `content=""`, flushes to obtain `id`, encrypts with canonical AAD, updates `content_encrypted` & `encryption_key_version`, decrypts transparently on read.
  - **Unmigrated DB (`0003`, e.g. `jai_ai_tutor_dev`):** Operates normally on `content` without schema errors or unintended DB modifications.

## 4. Measured CPU Benchmarks (`backend\.venv_nova_sdk`, Python 3.12.16)

| Operation | Mean Latency (ms) | Max Latency (ms) |
|---|---:|---:|
| Argon2id password hash (`64 MiB`, `t=2`, `p=2`) | 97.802 | 104.119 |
| Argon2id password verify | 91.555 | 102.001 |
| JWT HS256 issue | 0.068 | 0.457 |
| JWT HS256 verify | 0.099 | 0.191 |
| AES-256-GCM encrypt | 0.008 | 0.082 |
| AES-256-GCM decrypt | 0.018 | 0.499 |

## 5. Verification Evidence

- Test: `backend/tests/test_step07_closure.py::test_encryption_key_validation_and_separation` — **PASS**
- Test: `backend/tests/test_step07_closure.py::test_pg_0004_reversible_transcript_encryption_roundtrip` — **PASS**
- Verified on `jai_ai_tutor_test` with English, Hindi Devanagari Unicode, Hinglish, multiline text, special characters, repeated identical messages (distinct ciphertexts verified), and 4,000+ character long payloads.
- Tamper test & wrong-AAD test both rejected with `ValueError`.
