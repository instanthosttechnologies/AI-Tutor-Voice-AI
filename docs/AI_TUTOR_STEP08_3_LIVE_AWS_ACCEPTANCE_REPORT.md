# JAI AI Tutor Voice AI — Step 08.3 Live AWS Nova Sonic Acceptance Report

**Date:** 31 December 2026  
**AWS Account:** `576489585561` · **IAM User:** `AITutorVoiceAI-NovaSonic` · **Profile:** `ai-tutor-novasonic`  
**Region:** `us-east-1` · **Model ID:** **`amazon.nova-2-sonic-v1:0`** · **Voice ID:** **`arjun`**  
**Overall Status:** **`LIVE_ENGLISH_SPEECH_VERIFIED — 2 / 2 APPROVED ATTEMPTS CONSUMED (ZERO ADDITIONAL PAID CALLS)`**

## 1. Execution Summary

| Attempt | Session ID | Status | Input Audio | Output Audio (`arjun`) | First Event | First Audio | Elapsed |
|---:|---|---|---:|---:|---:|---:|---:|
| **1 / 2** | `live_s1_852ea15f` | `failed` (`modelStreamErrorException` after `textInput` missing `interactive: false`) | `0` bytes | `0` bytes | `1,888.63 ms` | `null` | `2.45 s` |
| **2 / 2** | `live_s2_1bed1e44` | **`completed`** (`error: null`) | **`256,000` bytes** (`16 kHz pcm_s16le`) | **`576,000` bytes (`12.00 s`, `24 kHz pcm_s16le`)** | **`1,675.90 ms`** | **`9,423.17 ms`** | **`20.04 s`** |

- **Total Paid Duration:** **`22.49 s / 360 s`** approved.
- **IAM `bedrock:InvokeModel`:** **CONFIRMED WORKING LIVE** (zero `AccessDeniedException`).
- **Model `amazon.nova-2-sonic-v1:0` in `us-east-1`:** **CONFIRMED ENABLED & STREAMING**.
- **Voice `arjun`:** **CONFIRMED ACCEPTED & GENERATED `12.00 s` OF REAL SPEECH** (saved to `backend/storage/audio_fixtures/live_s2_arjun_24k.pcm` & `live_s2_arjun.wav` for zero-cost offline replay).
- **Live Speech Recognition Verified:**
  - `"welcome to the ai technical tutor"` (`is_final=True`)
  - `"for trailer air suspension preventive maintenance in"` (`is_final=True`)
- **Bugs Found & Fixed Before/Between Paid Attempts:**
  1. `live_ws_bridge.py`: Wrapped `build_tutor_tool_specs()` items in `{"toolSpec": {...}}` (prevented a wasted `ValidationException`).
  2. `bedrock_streaming.py`: Updated `serialize_prompt_start` default `voice_id` from `"matthew"` → **`"arjun"`**.
  3. `nova_sonic_driver.py`: Added `"interactive": False` and `"textInputConfiguration": {"mediaType": "text/plain"}` to `send_text_input()`.
  4. `backend/.env`: Updated `BEDROCK_MODEL_ID` from `amazon.nova-2-5-sonic` → **`amazon.nova-2-sonic-v1:0`**.

## 2. Safe Configuration Restored

- `USE_MOCK_VOICE=true`
- `LIVE_TEST_APPROVED=false`
- `DISABLE_AWS_ACCESS=true`

## 3. Honestly Unverified Items (Requires Separate Bounded Approval If Desired)

- Live **Hindi (`hi-IN`)** and **Hinglish mid-session switching** acoustic verification was not reached within the 2/2 initial attempts (Attempt 1 stopped on the `textInput` bug before Hindi turn; Attempt 2 verified full English bidirectional speech-to-speech).
- Assistant text transcript parsing note: `contentStart(ASSISTANT, TEXT)` + `textOutput` fired cleanly, while `parsed=None` on `PARTIAL_TURN` warrants a minor parser refinement offline before Session 3.
