# AI Tutor Voice AI — Step 07 Transcript Migration Rollback Report

**Date:** 31 December 2026  
**Migration:** `backend/alembic/versions/0004_conversation_message_encryption.py`  
**Revision ID:** `0004_transcript_encryption` (shortened from 36 chars to fit PostgreSQL `alembic_version.version_num VARCHAR(32)`)  
**Parent Revision:** `0003_auth_and_session_ownership`

## 1. Roundtrip Verification on Isolated `jai_ai_tutor_test`

| Step | Action | Expected | Actual | Status |
|---|---|---|---|---|
| 1 | Seed 6 diverse plaintext rows at `0003` (EN, Hindi Unicode, Hinglish, multiline, repeated identical ×2, 4,000+ char long) | 6 plaintext rows stored | 6 plaintext rows stored | **PASS** |
| 2 | `alembic upgrade 0004_transcript_encryption` | `content == ""`, `content_encrypted` starts with `v1:`, no plaintext substrings | All 6 rows encrypted & scrubbed | **PASS** |
| 3 | Uniqueness check on identical repeated messages | `envelope[3] != envelope[4]` | Distinct ciphertexts confirmed | **PASS** |
| 4 | Wrong-AAD decryption check | Raises `ValueError` | Raised `ValueError` | **PASS** |
| 5 | Runtime write while on `0004` (`Runtime encrypted हिन्दी check`) | Immediately encrypted at rest (`content == ""`) | Verified encrypted & decrypted | **PASS** |
| 6 | `alembic downgrade 0003_auth_and_session_ownership` | All 7 rows restored bit-for-bit to exact plaintext; encryption columns dropped | Exact match across all 7 rows | **PASS** |
| 7 | Re-upgrade `alembic upgrade 0004_transcript_encryption` & cleanup synthetic rows | Schema clean at `0004_transcript_encryption` | Confirmed clean (`msgs=0`) | **PASS** |

## 2. Database Isolation Check

- **`jai_ai_tutor_dev`:** Revision `0003_auth_and_session_ownership`, `products=3`, `knowledge_chunks=25`, `documents=1`, `conversation_messages=1322` (**UNTOUCHED**).
- **`jai_ai_tutor_test`:** Revision `0004_transcript_encryption`, `products=0`, `knowledge_chunks=0`, `documents=0`, `conversation_messages=0` (**CLEAN**).

## 3. Fail-Closed Defect Fixed During Execution

- Initial revision string `0004_conversation_message_encryption` (36 chars) failed on PostgreSQL `alembic_version.version_num VARCHAR(32)` with `StringDataRightTruncation`.
- Renamed to `0004_transcript_encryption` (26 chars) and re-verified full `0003 -> 0004 -> 0003 -> 0004` roundtrip cleanly.
