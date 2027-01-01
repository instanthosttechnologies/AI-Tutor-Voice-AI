# AI Tutor Voice AI — Browser Audio & 3D Robot Geometry Acceptance Report

**Date:** 31 December 2026  
**Preview URL:** `http://localhost:3005/avatar3d-preview`

## 1. Fixture Distinction (Honest Reporting)

| Source | Duration / Format | Verified Evidence |
|---|---|---|
| Local SAPI English Fixture (`en_demo_speech_24k.pcm`) | `12.1 s`, `24 kHz pcm_s16le` mono (`580,664` bytes) | Live browser `SPEAKING`, **`Mouth Open: 0 → 0.71 → 0.94 → 0`**, cyan mouth visually open, automatic return to `LISTENING`, `0` console errors |
| Dynamic Mocked Live-Driver PCM (`test_step08_1` / `test_step08_2`) | `24 kHz pcm_s16le` via `live_ws_bridge.py` | Verified full WS event framing, `audio_source="nova_sonic_live"`, mute/pause suppression, interruption |
| Genuine AWS Nova Sonic EN & HI Audio | Live Bedrock stream | **`NOT VERIFIED`** (stopped safely at `$0.00` pending Step 08.3 approval) |

## 2. Manual Owner Listening Steps

1. Open `http://localhost:3005/avatar3d-preview` with speakers/headphones unmuted.
2. Click **Start Conversation** → submit an English question (e.g. `What are the Do's for Air Suspension?`).
3. Confirm audible `12.1 s` English speech, visible robot mouth sync, silence closure, **Mute/Unmute**, **Pause/Resume**, and **End Conversation**.
