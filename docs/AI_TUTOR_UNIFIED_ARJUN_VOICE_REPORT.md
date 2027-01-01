# JAI AI Tutor Voice AI — Unified `arjun` Multilingual Voice Report

**Date:** 31 December 2026  
**Selected Unified Voice ID:** **`arjun`** (alternate verified multilingual option: `kiara`)  
**Model:** `amazon.nova-2-sonic-v1:0` · **Region:** `us-east-1`

## 1. Live Verification Summary

| Session | Languages Tested | Voice ID | Captured Audio | Peak | Speech / Silence | Session Restart on Switch? |
|---|---|---|---:|---:|---:|---|
| `live_s2_1bed1e44` (Step 08.3) | `en-IN` (16 kHz mic-rate PCM input) | `arjun` | `12.00 s` (`576,000 B`) | `0.5199` | `70.0% / 30.0%` | N/A |
| `live_s085_multi_db4fa2ee` (Step 08.5) | `hi-IN` → `hinglish` → `en-IN` | `arjun` | `5.40 s` (`259,200 B`) | `0.4977` | `62.0% / 38.0%` | **No (single continuous stream)** |

## 2. Saved Real Provider Audio Fixtures

- English (`12.00 s`): [live_s2_arjun.wav](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/storage/audio_fixtures/live_s2_arjun.wav) (`576,078 B`)
- Multilingual `hi-IN → hinglish → en-IN` (`5.40 s`): [live_s085_multi_arjun.wav](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/storage/audio_fixtures/live_s085_multi_arjun.wav)

## 3. Notes

- Single consistent speaker identity (`arjun`) is enforced in `config.py`, `languages.py`, `bedrock_streaming.py`, and `live_ws_bridge.py`.
- Zero clipping and natural speech/silence envelopes verified across both captures.
- Follow-up identified: emit `PARTIAL_TURN` `ASSISTANT` `textOutput` deltas cleanly so Devanagari / Hinglish / English text is always surfaced alongside audio in the live transcript.
