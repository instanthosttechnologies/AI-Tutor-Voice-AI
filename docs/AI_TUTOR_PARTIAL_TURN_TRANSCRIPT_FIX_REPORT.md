# JAI AI Tutor Voice AI — `PARTIAL_TURN` Transcript Fix Report

**Date:** 31 December 2026  
**Status:** **FIXED & VERIFIED (Backend Runtime + Regression Suite)**

## 1. Exact Root Cause (Confirmed from Step 08.5 Wire Evidence)

In `live_s085_multi_db4fa2ee` (`[NovaEventDiag]`):
```
contentStart(contentName=None, role=ASSISTANT, type=TEXT)
textOutput(contentName=None, role=ASSISTANT)
contentStart(contentName=None, role=ASSISTANT, type=AUDIO)
contentEnd(contentName=None, role=None, type=TEXT, stopReason=PARTIAL_TURN) -> parsed=None
```
In [bedrock_streaming.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/services/voice/bedrock_streaming.py):
1. Both unnamed `TEXT` and `AUDIO` blocks shared the single key `"__active__"`.
2. When `contentStart(ASSISTANT, AUDIO)` arrived with `contentName=None`, it overwrote `content_roles["__active__"] = "__speculative__"` and popped `transcript_buffers["__active__"]`, wiping the active assistant text.
3. On `contentEnd(type=TEXT, stopReason=PARTIAL_TURN)`, `role` resolved to `"__speculative__"` / `None` and returned `None`. Even when present, `is_final` was hardcoded to `True`.

## 2. Actual Runtime Fixes Applied

- Namespaced unnamed keys by content type (`"__active_text__"` vs `"__active_audio__"`) so `AUDIO` blocks never clobber active `TEXT` buffers.
- Preserved strict suppression of `additionalModelFields.generationStage == "SPECULATIVE"`.
- On `contentEnd(type=TEXT)` for `assistant`:
  - `PARTIAL_TURN`: emits `TRANSCRIPT_DELTA` with **`is_final=False`**, `data={"stop_reason": ..., "partial_turn": True}` and preserves `"__assistant_partial__"`.
  - `END_TURN`: reconciles with `"__assistant_partial__"` without duplication, emits **`is_final=True`**, `data={"stop_reason": ..., "turn_complete": True}`, and clears the buffer.
  - `INTERRUPTED`: discards buffered partial text cleanly.
- Preserves English, Hindi Devanagari Unicode, and Hinglish text verbatim.
- Updated [live_ws_bridge.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/app/services/voice/live_ws_bridge.py) to forward `partial_turn` and `turn_complete` metadata on `assistant_response` events.

## 3. Verification

- Added [test_step08_6_conversation_engine.py](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/tests/test_step08_6_conversation_engine.py) (`7` tests, including sanitized replay of `live_s085_multi_db4fa2ee`, partial→final reconciliation, speculative suppression, interruption discard, and Hinglish Devanagari Unicode).
- Full backend regression: **`395 passed, 0 failed, 0 skipped`**.
