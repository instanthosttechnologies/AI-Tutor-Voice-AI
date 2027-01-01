# JAI AI Tutor Voice AI — Step 08.4 Real Arjun Voice & Lip-Sync Fine-Tuning Report

**Date:** 31 December 2026  
**AWS Spend This Step:** **`$0.00 USD`** (reused captured real AWS `arjun` audio fixture; **2 / 2 prior paid attempts locked, zero new AWS calls**).

## 1. Acoustic Analysis of Real Captured AWS `arjun` Speech (`live_s2_arjun_24k.pcm`)

- **Format:** `24 kHz`, 16-bit mono `pcm_s16le` (`576,000` bytes, `288,000` samples, **`12.00 s`**)
- **Playable WAV:** [live_s2_arjun.wav](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/storage/audio_fixtures/live_s2_arjun.wav) (`576,078` bytes)
- **Peak Amplitude:** **`0.5199`** (clean headroom, zero clipping)
- **50 ms Window Envelope (`239` windows):**
  - Speech frames (`RMS >= 0.015`): **`168` (`70.3%`)**
  - Silence frames (`RMS < 0.015`): **`71` (`29.7%`)** — natural speech pauses for robot mouth closure
  - `RMS_MIN = 0.00003` · `RMS_AVG = 0.0482` · `RMS_MAX = 0.1787`
- **Active Local Replay:** Backend `:8005` restarted with `MOCK_SPEECH_FIXTURE_PCM=backend\storage\audio_fixtures\live_s2_arjun_24k.pcm` (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true`).

## 2. `PARTIAL_TURN` & Hindi Devanagari Parser Verification

- Verified `BedrockNovaSonicParser` handles `contentStart(ASSISTANT, TEXT)` → `textOutput` (Hindi Devanagari Unicode) → `contentEnd(END_TURN, is_final=True)` cleanly while safely suppressing speculative/partial blocks.
- Added [test_step08_4_arjun_parser.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/tests/test_step08_4_arjun_parser.py) (`2` new tests).

## 3. Proposed Next Bounded Live Plan — Hindi & Hinglish (REQUIRES SEPARATE OWNER APPROVAL)

- **Model:** `amazon.nova-2-sonic-v1:0` · **Region:** `us-east-1` · **Voice:** **`arjun`** (unified polyglot)
- **Max Sessions:** **`2`** (`1` native Hindi `hi-IN` + `1` mid-session `EN → HI → Hinglish → EN` switch)
- **Duration Caps:** Max `90 s` / session (`180 s` combined max) · `1` concurrent · `0` automatic retries
- **Proposed Allocation:** **`$0.20 USD`** (estimated expected `~$0.02 – $0.05 USD` at official `us-east-1` rates)
- **Persistent Safeguard Action:** Keep `step08_3_live_acceptance` ledger locked forever (`attempted=2/2`). Any newly approved run uses a separate new `run_id` (`step08_5_hindi_hinglish_live`).

## 4. Clean Regression Baseline

- Backend (`backend\.venv_nova_sdk`, Python `3.12.16`): **`388 passed`** (confirming task exit code `0`)
- Preserved Neural Avatar: **`23 passed`** · Frontend `avatar3d`: **`22 passed`**
- **Grand Total:** **`433 passed, 0 failed, 0 skipped`**
