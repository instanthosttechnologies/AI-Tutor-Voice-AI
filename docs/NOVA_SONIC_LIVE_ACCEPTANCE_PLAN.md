# Amazon Nova Sonic Live Acceptance Plan (Step 27)

> **Safety Notice:** Paid live AWS Bedrock calls remain **DISABLED** (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`) until explicit owner authorization and AWS credentials are provided.

## 1. Verified Pre-Flight Status
| Item | Status | Notes |
|---|---|---|
| `AmazonNovaSonicDriver` & SDK Transport | **Reused** | Copied from reference project into `backend/app/services/voice/` |
| Tool Specifications ↔ Registry Match | **PASS** | All 12 `JAI_TUTOR_TOOL_SPECS` match `TOOL_REGISTRY` 1-to-1 |
| Controlled Tool Bridge (`tutor_tool_bridge.py`) | **PASS** | Rejects unknown tools & invalid args; never allows unrestricted SQL |
| Model & Region Config | **Configured** | `amazon.nova-2-5-sonic`, region `ap-northeast-1`, input `16kHz`, output `24kHz` |
| `boto3` / `botocore` / `awscrt` | **Installed** | `1.44.2` / `1.44.2` / `0.38.1` |
| `aws-sdk-bedrock-runtime` | **Missing in global Python** | Install `aws-sdk-bedrock-runtime==0.15.0` inside a dedicated `.venv` before live testing |

## 2. Live Acceptance Scenarios (After Authorization)
1. **English Greeting & Guided Navigation:** Greet → select TMS → dynamic topic list → maintenance interval clarification.
2. **English Technical Question & Conflict Transparency:** Ask torque query with known discrepancy → verify spoken answer mentions both values & source pages.
3. **Adaptive Teaching Voice Flow:** Ask for precautions → *"I didn't understand, explain step by step"* → *"Next point"* → *"Tell me briefly"*.
4. **Hindi Voice Conversation (`hi-IN`, voice `kiara`):** Switch to Hindi → ask warranty & precautions in Hindi → verify accurate technical numbers & units.
5. **Mixed-Language (Hinglish) Conversation:** Ask *"TA warranty kitna hai?"* → verify session stays in Hindi without unwanted flip.
6. **Interactive Assessment & Hint:** Request question → ask for a hint → give wrong answer → verify correction → give right answer.
7. **Barge-In / Interruption & Reconnection:** Interrupt mid-speech → verify audio cancels cleanly and session context persists across reconnect.

## 3. Estimated Testing Scope & AWS Cost (Before Owner Approval)
- **Session Cap:** 15–20 short turns (~10–15 minutes total live audio across EN, HI, and Hinglish)
- **Concurrency:** `MAX_CONCURRENT_LIVE_SESSIONS=1`
- **Approximate Expected Cost:** Under **\$1–\$3 USD** (depends on exact Amazon Bedrock Nova Sonic regional token/audio pricing at execution time; stop immediately if unexpected errors or retries occur).
