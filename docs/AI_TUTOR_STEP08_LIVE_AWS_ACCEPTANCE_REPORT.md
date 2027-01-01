# AI Tutor Voice AI — Step 08 Live AWS Acceptance Report

**Date:** 31 December 2026  
**Overall Status:** **`STOPPED AT PRE-LIVE GATE (ZERO PAID AWS CALLS MADE)`**  
**Model IDs Checked:** `amazon.nova-2-5-sonic` (configured in `backend/.env`), `amazon.nova-2-sonic-v1:0` (official Nova 2 Sonic doc ID)  
**AWS Profile:** `ai-tutor-novasonic` · **Region:** `us-east-1` · **Account:** `576489585561`

## 1. Mandatory Pre-Live Check Results

| # | Check | Status | Evidence |
|---:|---|---|---|
| 1 | AWS STS identity (`ai-tutor-novasonic`, `us-east-1`) | **PASS** | `arn:aws:iam::576489585561:user/AITutorVoiceAI-NovaSonic` |
| 2 | Official Nova 2 Sonic Hindi (`hi-IN`) & English (`en-IN`) support | **PASS** | Official AWS docs confirm `hi-IN` native voices `kiara` & `arjun` + English code-switching on `amazon.nova-2-sonic-v1:0` |
| 3 | IAM policy resource matches configured model ID | **NOT VERIFIED** | `bedrock:ListFoundationModels` returned `AccessDeniedException` |
| 4 | Bidirectional streaming IAM permission (`bedrock:InvokeModelWithBidirectionalStream`) | **NOT VERIFIED** | `iam:SimulatePrincipalPolicy` returned `AccessDenied` (least-privilege user) |
| 5 | Unrestricted IAM permissions NOT requested | **PASS** | Strictly respected least-privilege policy |
| 6 | Previously exposed credentials revoked | **NOT VERIFIED** | Requires explicit owner confirmation |
| 7 | Persistent safeguard DB state & limits | **PASS** | `live_acceptance_runs=[]`; `$3.00` app cap, `180 s`/session, `1` concurrent, `0` retries ready |
| 8 | Live browser WS -> `AmazonNovaSonicDriver` audio bridge | **FAIL (GAP)** | [voice_ws.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/api/v1/voice_ws.py#L118-L215) currently returns `audio_ack` only on `audio_input` and emits audio only `if driver.provider_name == "mock":` — live bidirectional streaming is NOT yet wired into `/ws/voice/{session_id}` |

## 2. Why Paid Testing Was Stopped (Per Safety Rule #8)

No paid AWS model calls were initiated because:
1. **`voice_ws.py` is not yet wired to forward live bidirectional audio/events** through `AmazonNovaSonicDriver.start_session()` / `send_audio()` / event stream. Flipping `USE_MOCK_VOICE=false` right now would not produce real Nova Sonic audio.
2. IAM policy simulation (`bedrock:InvokeModelWithBidirectionalStream`), account model ID enablement (`amazon.nova-2-5-sonic` vs `amazon.nova-2-sonic-v1:0`), and revocation of previously exposed credentials remain **`NOT VERIFIED`**.

## 3. Safety Configuration Maintained

- `USE_MOCK_VOICE=true`
- `LIVE_TEST_APPROVED=false`
- `DISABLE_AWS_ACCESS=true`
- Paid AWS sessions executed: **`0 / 2`** · Actual AWS spend: **`$0.00 USD`**
