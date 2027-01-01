# JAI AI Tutor Voice AI — Step 08.7 Owner-Operated Live Acceptance Report

**Date:** 31 December 2026  
**Run ID:** `step08_7_owner_mic_live`  
**Model:** `amazon.nova-2-sonic-v1:0` · **Voice:** `arjun` · **Region:** `us-east-1` · **Profile:** `ai-tutor-novasonic`  
**Acceptance Mode:** **Actual Owner-Operated Browser Microphone (`http://localhost:3005/`)**

## 1. Final Persistent Ledger State (`jai_ai_tutor_test.live_acceptance_runs`)

| Run ID | `is_authorized` | Attempted / Max | Completed | Failed | Consumed (s) | `mock_mode_restored` |
|---|---:|---:|---:|---:|---:|---:|
| `step08_3_live_acceptance` | `False` | `2 / 2` | `1` | `1` | `22.49` | `True` |
| `step08_5_hindi_hinglish_live` | `False` | `2 / 2` | `1` | `1` | `33.73` | `True` |
| `step08_7_owner_mic_live` | **`False`** | **`2 / 2`** | **`2`** | **`0`** | **`130.72`** | **`True`** |
| **Cumulative Total** | **All Locked** | **`6 / 6`** | **`4`** | **`2`** | **`186.94`** | **All Restored** |

## 2. Live Session-by-Session Evidence (`task-2512.log`)

### Session 1 — `guest_6c13d6d092d7d3fa11d594efdc1fd354` (`completed`)
- **Browser Mic Uplink:** `350+` chunks (`1,820 B` each, `16 kHz pcm_s16le`) streamed to Bedrock.
- **AWS `arjun` Audio Output:** `1,495,680` bytes (**`31.16 s`** @ `24 kHz pcm_s16le`) across 6 blocks (`201,600` + `399,360` + `188,160` + `312,960` + `259,200` + `134,400 B`).
- **Live ASR:** `userSpeechStart` → `userSpeechEnd` (`role=user, is_final=True`, `18` chars).
- **Assistant Transcripts:** `PARTIAL_TURN` (`is_final=False`) + `END_TURN` (`is_final=True`, `62`, `120`, `59` chars).
- **Barge-In Interruption:** Real `userSpeechStart` → `parsed=interrupted` → `stopReason=INTERRUPTED`.
- **Turn Audio Boundary:** `contentEnd(AUDIO, END_TURN)` → `parsed=session_warning` (`turn_audio_complete`).

### Session 2 — `guest_d21cc0f93bd8eb5b645b5e10b01df3de` (`completed`)
- **Browser Mic Uplink:** `400+` chunks (`1,820 B` each, `16 kHz pcm_s16le`) streamed to Bedrock.
- **AWS `arjun` Audio Output:** `1,036,800` bytes (**`21.60 s`** @ `24 kHz pcm_s16le`) across 3 blocks (`266,880` + `305,280` + `464,640 B`).
- **Live ASR:** `userSpeechStart` → `userSpeechEnd` (`role=user, is_final=True`, `14` chars).
- **Assistant Transcripts:** `is_final=False` → `is_final=True` (`85`, `117` chars).
- **Clean Exit:** `POST /api/v1/guest/session/{id}/end` → `200 OK`.

### Safeguard Enforcement Verification (Live)
- Attempts 3, 4, and 5 (`guest_d7828ff2...`, `guest_6ddf9036...`, `guest_fa3894cf...`) were **all cleanly blocked** by `voice_ws` / `factory.py` with `LiveSafeguardError` (`run_id='step08_7_owner_mic_live' is not authorized or is exhausted in PostgreSQL`). **Zero extra AWS calls occurred.**

## 3. Confirmed Non-Blocking Finding

- **`ENCRYPTION_MASTER_KEY` not set in temporary live env:** `_persist_final` logged `RuntimeError: ENCRYPTION_MASTER_KEY must be configured with a 256-bit key.` when writing to `jai_ai_tutor_test` (rev `0004`). Result: **zero plaintext leaks**, `jai_ai_tutor_test` preserved cleanly at `710` encrypted rows. Set `ENCRYPTION_MASTER_KEY` in the live/production secret manager when enabling DB transcript persistence under migration `0004`.

## 4. Estimated Cost & Database Integrity

- **Step 08.7 Estimated Spend:** `~$0.04 – $0.08 USD` (well inside `$0.25 USD` allocation).
- **Cumulative Estimated Total (Step 08.3 + 08.5 + 08.7):** `~$0.06 – $0.12 USD` (exact billed totals appear in AWS Cost Explorer after standard billing lag).
- **Databases Preserved:** `jai_ai_tutor_dev` (`0003`, **`1,352`** messages) · `jai_ai_tutor_test` (`0004`, **`710`** encrypted messages).
- **Safe Defaults Confirmed:** `USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true`.
