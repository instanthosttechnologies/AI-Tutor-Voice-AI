# JAI AI Tutor Voice AI — Live Voice Not Speaking Root-Cause Report

**Date:** 31 December 2026  
**AWS Attempts Consumed During Failure:** **`0 / 2`** (`step08_7_owner_mic_live`: `attempted=0, started=0, consumed=0.0 s`, **`$0.00` spent**).  
**Historical Ledgers Preserved:** `step08_3_live_acceptance` (`2/2`, locked), `step08_5_hindi_hinglish_live` (`2/2`, locked).

## 1. Exact Root Causes Confirmed from Source Code

1. **Missing Microphone PCM Capture & WebSocket Uplink (`CRITICAL`):**  
   `TutorConversationWorkspace.tsx` called `navigator.mediaDevices.getUserMedia({ audio: true })` and stored the stream, **but never connected an `AudioContext` / processor, never resampled to 16 kHz `pcm_s16le`, and never sent audio frames**. `TutorVoiceWebSocketClient.ts` had no `sendAudioChunk()` method. Result: Amazon Nova 2 Sonic received **zero bytes of user microphone audio**.
2. **Streaming `audio_output` Chunks Clobbered Each Other (`CRITICAL`):**  
   `TutorVoiceWebSocketClient.playPcmBase64()` called `this.stopPlayback()` at the start of every incoming chunk, killing each prior audio chunk before it finished playing.
3. **Hardcoded `"Live (Mock)"` / `"simulated offline"` UI Labels (`CRITICAL`):**  
   `LiveConversationTranscript.tsx` hardcoded `"Live (Mock)"` and `"Active session • Progressive text events (simulated offline)"` even when backend `/api/v1/health` reported `voice_mode: "nova_sonic"`.
4. **Hardcoded Local Greeting Never Spoken (`CRITICAL`):**  
   `TutorConversationWorkspace.tsx` injected a static local greeting directly into the transcript without asking Nova Sonic to speak it out loud.
5. **Dropped `user_transcript` Events (`HIGH`):**  
   `TutorVoiceWebSocketClient.handleIncoming()` ignored `ev === "user_transcript"` and had no `onUserTranscript` callback.
6. **Cross-Host `localhost` vs `127.0.0.1` Cookie Mismatch (`HIGH`):**  
   Customer UI opened at `http://localhost:3005/` while fetches targeted `http://127.0.0.1:8005`, causing Chromium `SameSite=Lax` cookie rejection on `/end`.

## 2. Actual Code Fixes Applied

- [TutorVoiceWebSocketClient.ts](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/frontend/src/avatar3d/adapters/TutorVoiceWebSocketClient.ts): added `encodeFloat32ToPcm16LeBase64()`, `sendAudioChunk()`, `unlockAudio()`, gapless `nextPlayTime` streaming queue (`scheduledSources` Set — no chunk clobbering), `onUserTranscript`, `onTurnAudioComplete`, and `pause`/`resume` WS signaling.
- [LiveConversationTranscript.tsx](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/frontend/src/avatar3d/components/LiveConversationTranscript.tsx): added `voiceMode?: "live" | "mock"` prop displaying accurate `"Live"` / `"Active session • Real-time multilingual voice conversation"` when live.
- [TutorConversationWorkspace.tsx](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/frontend/src/avatar3d/components/TutorConversationWorkspace.tsx): same-host backend origin resolution (`window.location.hostname`), real `voice_mode` detection via `/api/v1/health`, synchronous `AudioContext` unlock on click, live 16 kHz `pcm_s16le` mic capture via silent `GainNode(0)` (zero speaker echo), live spoken greeting request to Nova Sonic (`arjun`), and in-place `turn_id` transcript reconciliation for both user and assistant messages.
