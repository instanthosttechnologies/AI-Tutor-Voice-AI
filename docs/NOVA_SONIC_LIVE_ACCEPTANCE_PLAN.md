# Amazon Nova Sonic Live Acceptance Plan (AWS Preflight Complete)

> **Safety Notice:** Paid live AWS Bedrock calls remain **DISABLED** (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`) until explicit owner authorization and AWS credentials are provided.

## 1. Model ID, Region & IAM Requirements
| Item | Verified Value / Note |
|---|---|
| Official Current-Gen Model ID (`ap-northeast-1`) | **`amazon.nova-2-sonic-v1:0`** |
| Legacy Configured Alias | `amazon.nova-2-5-sonic` *(verify account support before invocation — do NOT assume alias is valid)* |
| AWS Region | `ap-northeast-1` (Tokyo, in-region endpoint) |
| API / Transport | `InvokeModelWithBidirectionalStream` (`BedrockSDKStreamTransport`) |
| Required IAM Permission | `bedrock:InvokeModelWithBidirectionalStream` scoped to the Nova Sonic model ARN in `ap-northeast-1` |
| Audio Format | Input `16 kHz` 16-bit mono PCM / Output `24 kHz` 16-bit mono PCM |
| Dedicated Runtime | `backend\.venv_nova_sdk` (Python `3.12.16`, `aws-sdk-bedrock-runtime==0.13.1`) |

## 2. Official Pricing & Billing Caveat
- **Reference Rates (`ap-northeast-1`):** ~\$0.396 USD / 1M input tokens, ~\$3.311 USD / 1M output tokens *(combined audio/text token accounting per AWS Bedrock pricing)*
- **Proposed Authorization:** **\$3.00 USD maximum** (estimated bounded test spend: **< \$1.00 USD**)
- **Important Billing Limitation:** Application-enforced limits cap *session count and duration*, **NOT** a hard AWS billing cutoff. Always configure an **AWS Budgets alert** before enabling live testing.

## 3. Application-Enforced Live Testing Safeguards (`live_safeguards.py`)
- Maximum **5 live conversations**
- Maximum **3 minutes (180 s)** per session
- Maximum **15 minutes (900 s)** combined session duration
- **`MAX_AUTO_RETRIES = 0`** (no uncontrolled automatic retries)
- Immediate termination on unexpected errors
- Automatic restoration of `USE_MOCK_VOICE=true` and `LIVE_TEST_APPROVED=false` after testing or cap breach

## 4. Exact Owner Actions Required to Authorize Live Testing
1. Verify AWS credentials & IAM permission (`bedrock:InvokeModelWithBidirectionalStream`) locally (never share keys in chat).
2. Confirm exact invokable model ID in `ap-northeast-1` (`amazon.nova-2-sonic-v1:0`).
3. Set an AWS Budgets alert (e.g. \$3.00 USD).
4. Explicitly approve live testing and set `USE_MOCK_VOICE=false` + `LIVE_TEST_APPROVED=true` locally for the bounded 5-session run.
