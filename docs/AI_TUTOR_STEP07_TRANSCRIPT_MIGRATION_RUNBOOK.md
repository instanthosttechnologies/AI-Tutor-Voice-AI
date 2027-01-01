# AI Tutor Voice AI — Step 07 Transcript Migration Runbook

**Revision:** `0004_transcript_encryption` (from `0003_auth_and_session_ownership`)  
**Status:** Verified on `jai_ai_tutor_test` ONLY. **Do NOT apply to `jai_ai_tutor_dev` or production without explicit owner authorization and backup.**

## 1. Prerequisites

1. Full PostgreSQL `pg_dump` backup taken and stored securely outside Git.
2. Application traffic quiesced (maintenance window) so no concurrent writes occur during backfill.
3. Dedicated 256-bit `ENCRYPTION_MASTER_KEY` generated (64-char hex or 32-byte Base64), **distinct from `JWT_SECRET_KEY`**, stored in secrets manager (never committed to Git).
4. `ENCRYPTION_KEY_VERSION=v1` configured in environment.

## 2. Forward Migration Command

```powershell
Set-Location "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\backend"
$env:DATABASE_URL = "<target_postgres_url>"
$env:ENCRYPTION_MASTER_KEY = "<64_hex_or_32byte_b64_key>"
$env:ENCRYPTION_KEY_VERSION = "v1"
& ".\.venv_nova_sdk\Scripts\python.exe" -m alembic upgrade 0004_transcript_encryption
```

## 3. Post-Migration Verification

```sql
SELECT version_num FROM alembic_version;
SELECT COUNT(*) FROM conversation_messages WHERE content <> '' AND content_encrypted IS NOT NULL; -- expect 0
SELECT COUNT(*) FROM conversation_messages WHERE content_encrypted IS NOT NULL AND content_encrypted LIKE 'v1:%';
```

## 4. Lossless Rollback Procedure

Requires the **exact same** `ENCRYPTION_MASTER_KEY` used during upgrade (fails closed otherwise without dropping columns).

```powershell
& ".\.venv_nova_sdk\Scripts\python.exe" -m alembic downgrade 0003_auth_and_session_ownership
```

## 5. Failure Handling

- If `ENCRYPTION_MASTER_KEY` is missing, wrong length, or equals `JWT_SECRET_KEY`, the migration aborts **before** DDL/DML executes.
- PostgreSQL executes the migration inside transactional DDL; any unexpected error rolls back cleanly.
