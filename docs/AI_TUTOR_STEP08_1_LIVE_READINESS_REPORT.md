# AI Tutor Voice AI — Step 08.1 Live Readiness Report

**Date:** 31 December 2026  
**Milestone Achieved:** **`AI_TUTOR_STEP08_1_LIVE_BRIDGE_OFFLINE_VERIFIED`**

## 1. Ready Now
- Complete bidirectional `voice_ws.py` → `live_ws_bridge.py` → `AmazonNovaSonicDriver` → `sdk_transport.py` pipeline implemented and offline-verified (`380/380` total automated tests).
- Dedicated AWS profile `ai-tutor-novasonic` (`AITutorVoiceAI-NovaSonic`, `us-east-1`) STS-verified.
- Official AWS docs confirm English (`en-IN`/`en-US`) & Hindi (`hi-IN`, voices `kiara`/`arjun`) support on `amazon.nova-2-sonic-v1:0`.
- Persistent safeguards (`$3.00` app cap, `180 s`/session, `1` concurrent, `0` retries) and AWS budget alert (`$5.00` / `$2.50`) ready.

## 2. Remaining Owner Confirmations Before Paid Live Test
1. Confirm previously exposed AWS credentials have been revoked/rotated.
2. Confirm exact model ID in `Brainmagic-AITutor-NovaSonic-Access` v2 IAM policy resource (`amazon.nova-2-sonic-v1:0` vs `amazon.nova-2-5-sonic`) and that `bedrock:InvokeModelWithBidirectionalStream` is attached.
3. Explicitly authorize flipping `USE_MOCK_VOICE=false`, `LIVE_TEST_APPROVED=true`, `DISABLE_AWS_ACCESS=false` for the 2-session (1 EN + 1 HI) live test.

Stopped — zero paid AWS calls made.
