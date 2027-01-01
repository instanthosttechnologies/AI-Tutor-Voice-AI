# AI Tutor Voice AI — AWS Nova 2 Sonic Preflight Verification Report

**Date:** 31 December 2026  
**AWS Profile:** `ai-tutor-novasonic` (updated in gitignored `backend/.env`; zero secrets printed)  
**Status:** **`PREFLIGHT_COMPLETE — STOPPED FOR OWNER APPROVAL (TWO BLOCKERS TO CONFIRM)`**

## 1. Identity & Safety Configuration

- **STS `get-caller-identity` (`--profile ai-tutor-novasonic --region us-east-1`):** **PASS**
  - Account: `576489585561`
  - IAM User: `AITutorVoiceAI-NovaSonic`
  - ARN: `arn:aws:iam::576489585561:user/AITutorVoiceAI-NovaSonic`
- **Offline safety latches maintained:**
  - `USE_MOCK_VOICE=true`
  - `LIVE_TEST_APPROVED=false`
  - `DISABLE_AWS_ACCESS=true`
- **Paid AWS model calls made:** **`0`**

## 2. SDK & Bidirectional Streaming Compatibility

- **Python:** `3.12.16` (`backend\.venv_nova_sdk`)
- **SDK:** `aws-sdk-bedrock-runtime==0.13.1`
- **`AsyncBedrockRuntimeClient.invoke_model_with_bidirectional_stream`:** **`True`**
- **`AsyncBedrockRuntimeConfig.resolve`:** **`True`**
- **Input/Output models (`InvokeModelWithBidirectionalStreamOperationInput`, `BidirectionalInputPayloadPart`, `InvokeModelWithBidirectionalStreamInputChunk`):** **`OK`**
- **Note:** `BedrockRuntimeClient` (sync) does **not** expose `invoke_model_with_bidirectional_stream`; [sdk_transport.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/services/voice/sdk_transport.py) correctly uses `AsyncBedrockRuntimeClient`.

## 3. Critical IAM & Model ID Findings (Confirm Before Live Test)

> [!WARNING]
> **Action Required — IAM Permission Mismatch:**  
> Your prompt lists `bedrock:InvokeModelWithResponseStream`, but **Amazon Nova Sonic bidirectional streaming (`InvokeModelWithBidirectionalStream`) requires `bedrock:InvokeModelWithBidirectionalStream`** (a separate IAM action). Please confirm `bedrock:InvokeModelWithBidirectionalStream` is attached to `AITutorVoiceAI-NovaSonic` before approving live testing.

- **Model ID check:** Official AWS docs distinguish:
  - `amazon.nova-2-sonic-v1:0` — Amazon Nova 2 Sonic
  - `amazon.nova-2-5-sonic` — Amazon Nova 2.5 Sonic (currently configured in `backend/.env`)
  - Verify which exact model ID is enabled in account `576489585561` (`us-east-1`).

## 4. Read-Only Discovery API Limitations (Expected Least-Privilege)

| API Call | Result |
|---|---|
| `bedrock:ListFoundationModels` | `AccessDeniedException` (documented; no unrestricted IAM requested) |
| `iam:ListAttachedUserPolicies` | `AccessDenied` (documented) |
| `iam:ListUserPolicies` | `AccessDenied` (documented) |

## 5. Controlled 2-Session Live Test Plan & Cost Estimate

- **Proposed initial limit (narrowed from default `5` / `900s`):**
  - Maximum live sessions: **`2`** (`1` English + `1` Hindi)
  - Maximum duration per session: **`180 s`** (`360 s` combined max)
  - Concurrent live sessions: **`1`**
  - Automatic retries: **`0`**
- **Official `us-east-1` on-demand pricing (Amazon Nova 2 / 2.5 Sonic):**
  - Audio Input: **`$3.00 / 1M tokens`**
  - Audio Output: **`$12.00 / 1M tokens`**
  - Text Input: **`$0.33 / 1M tokens`**
  - Text Output: **`$2.75 / 1M tokens`**
- **Conservative 2-session × 3-minute estimate:** **`~$0.30 – $0.60 USD`** (well under the persistent safeguard ceiling of **`$3.00 USD`**; note persistent safeguards are application-level and NOT a guaranteed AWS billing cap — confirm an AWS Budgets alert in the console).

## 6. Readiness Checklist

- [x] Dedicated AWS profile `ai-tutor-novasonic` verified via STS.
- [x] `backend/.env` updated to `AWS_PROFILE=ai-tutor-novasonic` (not Real Estate or `ai-tutor-test`).
- [x] `aws-sdk-bedrock-runtime 0.13.1` async bidirectional transport verified.
- [x] Persistent safeguards enforced at transport level (`sdk_transport.py` calls `assert_active_reservation`).
- [ ] **Owner confirmation needed:** Confirm `bedrock:InvokeModelWithBidirectionalStream` IAM action & exact model ID (`amazon.nova-2-5-sonic` vs `amazon.nova-2-sonic-v1:0`).
- [ ] **Owner confirmation needed:** Confirm AWS Budgets alert is enabled.
- [ ] **Owner approval needed:** Explicit sign-off to flip `USE_MOCK_VOICE=false`, `LIVE_TEST_APPROVED=true`, `DISABLE_AWS_ACCESS=false` for the 2-session (EN + HI) live test.
