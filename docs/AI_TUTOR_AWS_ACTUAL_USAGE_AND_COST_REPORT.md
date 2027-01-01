# JAI AI Tutor Voice AI — Cumulative AWS Actual Usage & Cost Report

**Date:** 31 December 2026  
**AWS Account:** `576489585561` · **IAM User:** `AITutorVoiceAI-NovaSonic` · **Profile:** `ai-tutor-novasonic`  
**Region:** `us-east-1` · **Model:** `amazon.nova-2-sonic-v1:0` · **Voice:** `arjun`  
**Monthly AWS Budget:** `$5.00 USD` (email alert at `50%` = `$2.50`; alert-only, not a hard cap)

## 1. Persistent Ledger Summary (`jai_ai_tutor_test.live_acceptance_runs`)

| Milestone Run ID | Attempts Used / Cap | Completed | Failed | Combined Elapsed (s) | Audio Captured (s) | Ledger Locked | `mock_mode_restored` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `step08_3_live_acceptance` | `2 / 2` | `1` | `1` | `22.49 s` | `12.00 s` | `True` (`is_authorized=False`) | `True` |
| `step08_5_hindi_hinglish_live` | `2 / 2` | `1` | `1` | `33.73 s` (`0.74 s` local block + `32.99 s` live) | `5.40 s` | `True` (`is_authorized=False`) | `True` |
| **Cumulative Total** | **`4 / 4`** | **`2`** | **`2`** | **`56.22 s`** | **`17.40 s`** | **`All Locked`** | **`True`** |

## 2. Estimated Spend vs Approved Allocations

- **Step 08.3 Estimated Spend:** `~$0.01 – $0.02 USD` (budget cap `$3.00`)
- **Step 08.5 Attempt 1 (`live_s085_hi_9ebd40c9`):** `$0.00 USD` (blocked locally prior to AWS network open)
- **Step 08.5 Attempt 2 (`live_s085_multi_db4fa2ee`):** `~$0.01 – $0.02 USD` (budget cap `$0.20`)
- **Cumulative Estimated Total:** **`~$0.02 – $0.04 USD`** (exact billed line items appear in AWS Cost Explorer after standard billing lag of ~24 hours).
- **Safe Defaults Active:** `USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true` confirmed in `backend/.env` and live backend `:8005`.
