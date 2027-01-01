# AI Tutor Voice AI — Final AWS Nova Sonic Pre-Live Readiness Report

**Date:** 31 December 2026  
**AWS Profile:** `ai-tutor-novasonic` · **IAM User:** `AITutorVoiceAI-NovaSonic` · **Account:** `576489585561` · **Region:** `us-east-1`  
**Overall Status:** **`READY FOR OWNER-AUTHORIZED 2-SESSION LIVE TEST`** (two account-level permissions cannot be confirmed read-only due to least-privilege IAM policy; zero paid AWS calls made).

## 1. Requirement-by-Requirement Verification Table

| # | Requirement | Status | Evidence / Notes |
|---:|---|---|---|
| 1 | AWS STS authentication (`--profile ai-tutor-novasonic --region us-east-1`) | **PASS** | `Arn: arn:aws:iam::576489585561:user/AITutorVoiceAI-NovaSonic`, Account `576489585561` |
| 2 | `bedrock:InvokeModelWithBidirectionalStream` permission check | **NOT VERIFIED** | `iam:SimulatePrincipalPolicy` returned `AccessDenied` (least-privilege user); owner confirmed policy `Brainmagic-AITutor-NovaSonic-Access` v2 attached |
| 3 | Account-level Nova Sonic model ID availability in `us-east-1` | **NOT VERIFIED** | `bedrock:ListFoundationModels` returned `AccessDeniedException`; official AWS docs list `amazon.nova-2-sonic-v1:0` (Nova 2 Sonic) & `amazon.nova-2-5-sonic` (Nova 2.5 Sonic, configured in `backend/.env`) |
| 4 | Bidirectional streaming SDK integration | **PASS** | `aws-sdk-bedrock-runtime==0.13.1`, Python `3.12.16`, `AsyncBedrockRuntimeClient.invoke_model_with_bidirectional_stream = True` |
| 5 | Persistent cost safeguards, timeouts, reservation limits & 0 retries | **PASS** | `sdk_transport.py` enforces `LIVE_TEST_APPROVED` + `assert_active_reservation`; DB-backed `LiveAcceptanceRun` enforces `max_concurrent=1`, `max_auto_retries=0`, `max_session_seconds=180`, `max_budget_usd=$3.00` (set `max_sessions=2`, `max_total_seconds=360` when initializing the run) |
| 6 | Controlled 2-session live testing plan (EN + HI) | **PASS** | 1 English + 1 Hindi, max `2` sessions, max `180 s`/session, max `1` concurrent, `0` automatic retries |
| 7 | Cost estimate using official / safeguard pricing | **PASS** | Official `us-east-1` rates (`$3.00/1M` audio in, `$12.00/1M` audio out, `$0.33/1M` text in, `$2.75/1M` text out); app safeguard rates (`$3.60/1M` in, `$14.40/1M` out conservative +20% buffer). For `2 × 180 s` (~30 audio tok/s): **expected `~$0.10 USD`**, **worst-case continuous full-duplex `~$0.19 – $0.35 USD`** (well within `$3.00` app safeguard & `$5.00` budget alert) |
| 8 | Budget & safeguard separation | **PASS** | `$3.00` app safeguard retained; `$5.00` AWS monthly budget (`50%` / `$2.50` email alert, `$0.00` current usage) documented as alert only, not hard cap |
| 9 | Offline safety latches maintained | **PASS** | `USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true` confirmed in `backend/.env` |
| 10 | Credential handling (zero key exposure) | **PASS** | Zero access keys, secret keys, or session tokens read, printed, or copied |

## 2. Controlled Live Testing Plan (Pending Explicit Owner Approval)

| Session | Language | Goal | Max Duration |
|---:|---|---|---:|
| **1** | English (`en-IN`) | Verify live mic → Nova Sonic → RAG tool call → audible EN speech → transcript → robot mouth sync → clean End | `180 s` |
| **2** | Hindi (`hi-IN`) | Verify live mic → Nova Sonic → genuine Hindi audible speech → Devanagari transcript → robot mouth sync → clean End | `180 s` |

- **Post-test automatic restoration:** Immediately flip `USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true` after the 2 sessions complete (or on first error — zero retries).

## 3. Exact Stop Condition

No paid AWS model call has been made. No UI, DB, avatar, reference project, or Git changes were made. **Stopped and awaiting your explicit approval** to authorize and execute the 2-session (EN + HI) live AWS Nova Sonic test.
