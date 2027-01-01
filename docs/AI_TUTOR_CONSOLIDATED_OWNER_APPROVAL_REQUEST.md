# JAI AI Tutor Voice AI — Consolidated Owner Approval Request & Guest Store Architecture

**Date:** 31 December 2026  
**Latest Verified Baseline:** **`430 passed, 0 failed, 0 skipped`** (`385` backend + `23` neural avatar + `22` frontend `avatar3d`, `tsc --noEmit` PASS, `next build` PASS).  
**Actual AWS Spend:** **`$0.00 USD`** (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true`).

## 1. Bounded In-Memory Guest Session Registry — Architecture & Limitations

- **Implementation:** [guest_session_service.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/services/guest_session_service.py) + enforced in [voice_ws.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/api/v1/voice_ws.py#L81-L87) even when `AUTH_ENABLED=false` (any `guest_*` WS connection requires a valid, unexpired, single-use, session-bound ticket).
- **Process restart behavior:** In-memory store clears on restart — active guest sessions must start a new conversation (zero stale session hijack).
- **Multi-worker limitation:** Process-local memory is intended for single-worker local/pilot deployment; horizontal multi-worker production requires moving the store to Redis or PostgreSQL.
- **Expiry, capacity & memory:** `2 h` session TTL, `30 s` ticket TTL, max `10,000` sessions with oldest-eviction & auto-pruning (~few MB max RAM).
- **Concurrent ticket consumption:** Protected by `threading.Lock()` — strictly single-use.

## 2. Single Consolidated Owner Approval Checklist

1. **Step 08.3 Controlled Live AWS Nova Sonic Test (`2` sessions max, `180 s`/session, `360 s` total, `1` concurrent, `0` retries, `$0.35` alloc, unified voice `arjun`):**
   - Confirm previously exposed AWS credentials have been **revoked/rotated**.
   - Confirm `Brainmagic-AITutor-NovaSonic-Access` v2 grants **`bedrock:InvokeModel`** on your approved model ARN (`amazon.nova-2-sonic-v1:0` recommended per official docs; `us-east-1`, profile `ai-tutor-novasonic`).
   - Reply explicitly approving execution of the 2-session live test (Session 1: `EN → HI → Hinglish → EN`; Session 2: `HI → EN → Hinglish → HI`; both using **`arjun`**).
2. **Manual English Listening Sign-Off:** Confirm audible `12.1 s` English speech & visible mouth sync at `http://localhost:3005/`.
3. **Step 09 Original 40-Page Handbook PDF:** Supply authorized PDF to validate pp. 9/19/28 maintenance images & resolve TMS U-bolt torque conflict.
4. **Step 11 Dev DB `0004` Migration:** Approve verified `pg_dump` backup + migration on `jai_ai_tutor_dev`.
5. **Step 13 Legacy Cleanup, Git Push & Step 14 Production Deployment:** Separately approved future phases only.
