# JAI AI Tutor Voice AI — AWS Operating Configuration (Step 08.10)

**Date:** 01 January 2027  
**Status:** **IMPLEMENTED & VERIFIED OFFLINE — AWAITING OWNER APPROVAL TO ENABLE LIVE**

## Implemented Continuous Mode Controls

Wired end-to-end across [operating_policy.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/services/voice/operating_policy.py), [config.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/core/config.py), [factory.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/services/voice/factory.py), and [live_ws_bridge.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/services/voice/live_ws_bridge.py):

| Env Setting | Safe Default | Proposed Live Value |
|---|---|---|
| `USE_MOCK_VOICE` | `true` | `false` |
| `LIVE_TEST_APPROVED` | `false` | `true` |
| `DISABLE_AWS_ACCESS` | `true` | `false` |
| `VOICE_POLICY_MODE` | `acceptance` | `continuous` |
| `OPERATING_POLICY_ENABLED` | `false` | `true` |
| `OPERATING_MAX_CONCURRENT_SESSIONS` | `5` | `5` |
| `OPERATING_MAX_SESSION_SECONDS` | `300` | `300` |
| `OPERATING_IDLE_TIMEOUT_SECONDS` | `60` | `60` |
| `OPERATING_DAILY_BUDGET_USD` | `0.50` | `0.50` |
| `OPERATING_MONTHLY_BUDGET_USD` | `5.00` | `5.00` |
| `AWS_PROFILE` / `AWS_REGION` | `ai-tutor-novasonic` / `us-east-1` | Same |
| `BEDROCK_MODEL_ID` / `NOVA_SONIC_VOICE_ID` | `amazon.nova-2-sonic-v1:0` / `arjun` | Same |

*Note: All 3 historical testing ledgers (`step08_3_live_acceptance`, `step08_5_hindi_hinglish_live`, `step08_7_owner_mic_live`) remain permanently locked and untouched. Multi-worker deployments should back `ContinuousOperatingPolicy` with a shared Redis/PostgreSQL store for cross-worker accounting.*
