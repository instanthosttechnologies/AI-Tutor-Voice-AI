# AI Tutor Voice AI — Step 08.3 Pre-Live Readiness Report & Runbook

**Date:** 31 December 2026  
**Status:** **`READY FOR OWNER APPROVAL — ZERO PAID CALLS MADE`**

## 1. Model Comparison (`us-east-1`)

| Field | `amazon.nova-2-sonic-v1:0` (Official Nova 2 Sonic) | `amazon.nova-2-5-sonic` (Configured in `.env`) |
|---|---|---|
| Region | `us-east-1` | `us-east-1` |
| Hindi (`hi-IN`) Native Support | **Confirmed** (`arjun` male default / `kiara` female alternate — **unified polyglot voice**) | Verify account enablement |
| English (`en-IN`/`en-US`) | **Confirmed** (`arjun` male default / `kiara` female alternate — **same voice ID, zero switching**) | Verify account enablement |
| API Operation | `InvokeModelWithBidirectionalStream` | `InvokeModelWithBidirectionalStream` |
| Official IAM Action | **`bedrock:InvokeModel`** | **`bedrock:InvokeModel`** |
| Pricing (`us-east-1`) | Audio In `$3.00/1M` · Audio Out `$12.00/1M` · Text In `$0.33/1M` · Text Out `$2.75/1M` | Same published tier |

## 2. Exact Least-Privilege IAM Policy JSON (DO NOT APPLY AUTOMATICALLY)

Attach to `AITutorVoiceAI-NovaSonic` (`arn:aws:iam::576489585561:user/AITutorVoiceAI-NovaSonic`) **only after owner review**:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowNovaSonicBidirectionalInvoke",
      "Effect": "Allow",
      "Action": "bedrock:InvokeModel",
      "Resource": "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-2-sonic-v1:0"
    }
  ]
}
```

## 3. Controlled Step 08.3 Runbook (Proposed Limits)

- **Sessions:** Max **`2`** (`1` English + `1` Hindi, **both using unified polyglot voice `arjun`** + mid-session EN↔HI switch check)
- **Duration:** Max **`180 s`** / session (`360 s` combined max)
- **Concurrency:** Max **`1`** · **Retries:** **`0`**
- **Budget / Safeguard:** App cap **`$3.00`**, AWS budget alert **`$5.00`** (`50%` / `$2.50`), initial allocation **`$0.35`** (estimated expected `~$0.10 USD`)
- **Mandatory restoration immediately after test/error/timeout:**
  - `USE_MOCK_VOICE=true`
  - `LIVE_TEST_APPROVED=false`
  - `DISABLE_AWS_ACCESS=true`

## 4. Owner Confirmations Required Before First Paid Call
1. Confirm previously exposed AWS credentials have been revoked/rotated.
2. Confirm `Brainmagic-AITutor-NovaSonic-Access` v2 grants **`bedrock:InvokeModel`** on the exact model ID you approve (`amazon.nova-2-sonic-v1:0` recommended per official docs).
3. Explicitly authorize Step 08.3 execution.
