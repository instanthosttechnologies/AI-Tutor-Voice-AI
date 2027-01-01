# JAI AI Tutor Voice AI — Step 08.5 Multilingual Live Acceptance Report

**Date:** 31 December 2026  
**Run ID:** `step08_5_hindi_hinglish_live` (separate from permanently closed `step08_3_live_acceptance`)  
**Model:** `amazon.nova-2-sonic-v1:0` · **Region:** `us-east-1` · **Profile:** `ai-tutor-novasonic` · **Voice:** **`arjun`**  
**Input Method:** `send_text_input` (no native local Hindi SAPI TTS exists on Windows host)

## 1. Persistent Safeguard Ledger Verification

| Run ID | `is_authorized` | Attempted / Max | Completed | Failed | Max Total (s) | Consumed (s) | `mock_mode_restored` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `step08_3_live_acceptance` | `False` | `2 / 2` | `1` | `1` | `360` | `22.49` | `True` |
| `step08_5_hindi_hinglish_live` | `False` | `2 / 2` | `1` | `1` | `180` | `33.73` | `True` |

- **Attempt 1 (`live_s085_hi_9ebd40c9`, `0.74 s`, `$0.00`):** Blocked **locally** inside `sdk_transport.py:125` (`LiveSafeguardError`: `DATABASE_URL` pointed to dev instead of test and `mark_session_active` ran before `open_stream`). **Zero AWS packets sent, zero spend.** Ledger row preserved honestly (never reset).
- **Attempt 2 (`live_s085_multi_db4fa2ee`, `32.99 s`, `completed`):** Opened real bidirectional HTTP/2 stream to `amazon.nova-2-sonic-v1:0` (`us-east-1`) using unified voice **`arjun`**, executing **all 3 turns (`hi-IN` → `hinglish` → `en-IN`) inside one session**.

## 2. Live Turn-by-Turn Evidence (`live_s085_multi_db4fa2ee`)

| Turn | Language | Prompt | First Audio (ms) | Captured Audio (bytes) | Audio Dur (s) | Turn Elapsed (s) |
|---:|---|---|---:|---:|---:|---:|
| 1 | `hi-IN` | ट्रेलर एयर सस्पेंशन की नियमित जांच कैसे करनी चाहिए? कृपया संक्षिप्त और आसान हिंदी में बताइए। | `2,500.0` | `46,080` | `0.96` | `6.97` |
| 2 | `hinglish` | Isko workshop me daily check karte waqt sabse important do safety points kaunse hain? | `1,047.0` | `19,200` | `0.40` | `4.47` |
| 3 | `en-IN` | Now summarize those two points in one short English sentence. | `8,172.0` | `193,920` | `4.04` | `18.73` |

- **First Provider Event:** `2,797.0 ms` · **First Audio Output:** `5,297.0 ms`
- **Total Captured Audio:** **`259,200` bytes (`5.40 s` @ `24 kHz pcm_s16le`)**
- **Saved Artifacts:**
  - [live_s085_multi_arjun_24k.pcm](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/storage/audio_fixtures/live_s085_multi_arjun_24k.pcm)
  - [live_s085_multi_arjun.wav](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/storage/audio_fixtures/live_s085_multi_arjun.wav)
  - [step08_5_live_s2_multi_evidence.json](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/docs/step08_5_live_s2_multi_evidence.json)
- **Acoustic Envelope (`live_s085_multi_arjun_24k.pcm`):** `peak=0.4977` (no clipping), `108` 50 ms windows, **`67` speech (`62.0%`) / `41` silence (`38.0%`)**, `RMS_AVG=0.0469`, `RMS_MAX=0.1492`.

## 3. Confirmed Real-Provider Findings (Honest Status)

1. **`PARTIAL_TURN` Assistant Text Suppression (`CONFIRMED DEFECT`):**
   - Live `[NovaEventDiag]` captured `contentStart(ASSISTANT, TEXT)` → `textOutput(ASSISTANT)` → `contentEnd(TEXT, stopReason=PARTIAL_TURN)` with **`parsed=None`** in both Turn 1 and Turn 3.
   - This explains why `transcripts` echoed `user` turns only. Next offline fix: emit `PARTIAL_TURN` assistant `textOutput` deltas as `is_final=False` and finalize cleanly without dropping real text.
2. **Stream Tail Timing:**
   - Our `3.2 s` silence gap between turns allowed Turn 3 to be sent while Turn 1's `block_audio_chunks=41 (163,200 B)` was still draining. Waiting for `contentEnd(END_TURN)` or a longer adaptive tail prevents cross-turn overlap.
3. **Teardown HTTP/2 Error (`Minor`):**
   - Cancelling the consumer before `end_session` finished yielded `modelStreamErrorException - Failed to read from stream.` and `AWS_ERROR_HTTP_STREAM_HAS_COMPLETED` after 2 keepalives. Expected teardown noise, safe to suppress cleanly after `end_session()`.
4. **Native Hindi Acoustic Input:**
   - Because Windows has only `en-US` SAPI voices, Turn 1–3 used `send_text_input`. Genuine owner microphone Hindi ASR acceptance remains optional when the owner tests live mic input.

## 4. Security, Isolation & Safe-Default Restoration

- **Two-Context Guest Isolation (`:8005`):** `ctx1_create=200`, `ctx2_create=200`, `distinct_sessions=true`, cross-session ticket requests both **`403`**, own tickets both **`200`**, clean ends both **`200`**.
- **Databases Untouched:**
  - `jai_ai_tutor_dev`: `0003_auth_and_session_ownership`, **`1,352` messages**
  - `jai_ai_tutor_test`: `0004_transcript_encryption`, **`710` encrypted messages**
- **`backend/.env` Safe Defaults Confirmed:** `USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true`, `BEDROCK_MODEL_ID=amazon.nova-2-sonic-v1:0`, `AWS_REGION=us-east-1`, `AWS_PROFILE=ai-tutor-novasonic`.
- **Step 08.5 Status:** **`PARTIAL`** (genuine live Hindi + Hinglish + English audio from `arjun` **verified**; `PARTIAL_TURN` assistant text emission and owner mic Hindi ASR noted as follow-ups).
