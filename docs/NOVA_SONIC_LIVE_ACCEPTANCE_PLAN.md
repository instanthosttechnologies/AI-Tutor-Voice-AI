# Amazon Nova Sonic Live Acceptance Plan (Phase 5)

> **Safety Notice:** Paid live AWS Bedrock calls remain **DISABLED** (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`) until explicit owner authorization and AWS credentials are provided.

## 1. Verified Dedicated Runtime
| Component | Verified Value |
|---|---|
| Project-Local Virtual Env | `backend\.venv_nova_sdk` (gitignored via `.venv*/`) |
| Python Version | **`3.12.16`** *(required; `aws-sdk-bedrock-runtime` is unavailable on Python 3.11)* |
| `aws-sdk-bedrock-runtime` | **`0.13.1`** *(matched to verified reference runtime)* |
| `smithy-aws-core` / `smithy-http` | `0.16.0` / `0.10.0` |
| Transport | `BedrockSDKStreamTransport` (`InvokeModelWithBidirectionalStream`) |
| Model ID | `amazon.nova-2-5-sonic` (official current-gen ID in `ap-northeast-1`: `amazon.nova-2-sonic-v1:0`; confirm exact account access before run) |
| AWS Region | `ap-northeast-1` (Tokyo, in-region endpoint) |
| Audio Format | Input `16kHz` PCM / Output `24kHz` PCM |

## 2. Official Regional Pricing Estimate (`ap-northeast-1`)
- **Input Tokens:** ~\$0.396 USD per 1M tokens
- **Output Tokens:** ~\$3.311 USD per 1M tokens
- **Bounded Test Scope:** Max **5 short conversations** (15–20 turns total, max **3 min/session**, `MAX_CONCURRENT_LIVE_SESSIONS=1`)
- **Estimated Total Cost:** **< \$1.00 USD** for the bounded acceptance suite (safety buffer: \$3.00 USD)

## 3. Live Acceptance Checklist (Run Only After Owner Approval)
1. Verify AWS credentials (`aws sts get-caller-identity`) and Bedrock model invocation permissions for `ap-northeast-1`.
2. English (`en-IN`, voice `matthew`) voice-to-voice guided flow, torque query & conflict callout.
3. Hindi (`hi-IN`, voice `kiara`) voice-to-voice query & sticky language continuity.
4. Barge-in / interruption mid-speech and clean stream recovery.
5. Native tool invocation (12 allow-listed tools reading from **PostgreSQL 18 + `pgvector 1.0.0`**).
6. Session termination, cleanup, and **automatic restoration of `USE_MOCK_VOICE=true` and `LIVE_TEST_APPROVED=false`**.

## 4. Immediate Stop Conditions
- Unexpected `HTTP 401/403` auth errors, throttling loops, stream renewal loops, or ungrounded technical output.
- Hard cap reached: 5 conversations or 15 cumulative minutes.
