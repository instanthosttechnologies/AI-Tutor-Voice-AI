# Brainmagic AI Tutor Voice AI — Live AWS Nova 2.5 Sonic Acceptance Runbook

> **STATUS: DOCUMENTATION ONLY — DO NOT EXECUTE WITHOUT EXPLICIT OWNER AUTHORIZATION**  
> Maintain `USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, and `DISABLE_AWS_ACCESS=true` until company-managed credentials and budget approval are provided.

---

## 1. Prerequisites & Credential Setup

1. Obtain a **dedicated, least-privilege IAM identity** (do **not** reuse default or Real Estate AWS profiles).
2. Configure via local AWS profile (never commit keys to Git):
   ```powershell
   aws configure --profile ai-tutor-test
   aws sts get-caller-identity --profile ai-tutor-test
   ```
3. Verify required Bedrock IAM permission: `bedrock:InvokeModelWithBidirectionalStream` scoped to the authorized region (`us-east-1` or approved region) and verified invocation model ID.
4. Confirm AWS Budgets alert is active before running any live call.

## 2. Bounded Live Acceptance Limits (Already Enforced in PostgreSQL)

- Maximum live session attempts: **5** (including failed attempts)
- Maximum duration per session: **180 seconds (3 minutes)**
- Maximum combined duration: **900 seconds (15 minutes)**
- Maximum concurrent live sessions: **1**
- Automatic retries: **0**
- Proposed spending authorization ceiling: **USD 3.00** *(application tracking is an estimate, not a hard AWS billing cap)*

## 3. Five Authorized Live Test Scenarios

1. **English Technical Voice:** Ask a TMS/TAS/TA Do's or maintenance schedule question → verify spoken reply, live transcript, RAG accuracy, and audio-driven robot lip-sync.
2. **Hindi Technical Voice:** Speak a Hindi question → verify Devanagari/Hindi transcript, grounded reply, and lip-sync.
3. **Hinglish / Language Switch:** Switch mid-session from Hindi to English and ask a follow-up question → verify context preservation.
4. **Barge-In / Interruption:** Interrupt the AI mid-response → verify immediate audio stop, mouth closure, and clean transition to `LISTENING`.
5. **Pause / Resume / End Call:** Verify Pause freezes playback, Resume restores cleanly, and End terminates the stream and releases microphone + GPU/CPU resources.

## 4. Emergency Stop & Mandatory Post-Test Restoration

- Immediately stop testing on any unexpected error, abnormal latency, or unintended repeated retry.
- After completing the 5 sessions (or aborting), **restore offline safety flags** in `backend/.env`:
  ```env
  USE_MOCK_VOICE=true
  LIVE_TEST_APPROVED=false
  DISABLE_AWS_ACCESS=true
  ```
- Restart backend `:8005` and verify `GET /api/v1/health` reports `"voice_mode": "mock"`.
