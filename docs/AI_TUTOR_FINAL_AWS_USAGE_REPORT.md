# JAI AI Tutor Voice AI — Final AWS Usage & Cost Report

**Date:** 31 December 2026  
**AWS Account:** `576489585561` · **IAM User:** `AITutorVoiceAI-NovaSonic` · **Profile:** `ai-tutor-novasonic`  
**Region:** `us-east-1` · **Model:** `amazon.nova-2-sonic-v1:0` · **Voice:** `arjun`

| Run ID | `is_authorized` | Attempted / Max | Completed | Failed | Elapsed (s) | Audio Captured (s) | Est. Spend (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `step08_3_live_acceptance` | `False` | `2 / 2` | `1` | `1` | `22.49` | `12.00` | `~$0.01 – $0.02` |
| `step08_5_hindi_hinglish_live` | `False` | `2 / 2` | `1` | `1` | `33.73` | `5.40` | `~$0.01 – $0.02` |
| `step08_7_owner_mic_live` | `False` | `2 / 2` | `2` | `0` | `130.72` | `52.76` | `~$0.04 – $0.08` |
| **Total** | **All Locked** | **`6 / 6`** | **`4`** | **`2`** | **`186.94`** | **`70.16`** | **`~$0.06 – $0.12`** |

All 3 ledgers are permanently locked (`is_authorized=False`, `mock_mode_restored=True`). Safe offline defaults (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true`) are confirmed in `backend/.env`.
