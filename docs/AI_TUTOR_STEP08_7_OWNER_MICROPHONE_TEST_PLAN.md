# JAI AI Tutor Voice AI — Step 08.7 Owner-Operated Live Microphone Test Plan

**Status:** **PREPARED — NOT AUTHORIZED / NOT EXECUTED** (requires separate explicit owner approval)

## 1. Purpose

Execute the final genuine **owner-operated live microphone** acceptance through the actual customer UI (`http://localhost:3005/`), using unified voice **`arjun`** on `amazon.nova-2-sonic-v1:0` (`us-east-1`, profile `ai-tutor-novasonic`).

## 2. Proposed Bounded Authorization (New Separate Ledger Row)

- **New Run ID:** `step08_7_owner_mic_live` (keep `step08_3_live_acceptance` and `step08_5_hindi_hinglish_live` locked forever)
- **Max Attempts:** `2` (`1` English + Hindi/Hinglish live conversation, `1` reserve buffer)
- **Max Duration:** `120 s` per session (`240 s` combined max)
- **Max Concurrent:** `1` · **Auto-Retries:** `0`
- **Proposed Allocation:** **`$0.25 USD`** (expected actual **`~$0.02 – $0.06 USD`**)

## 3. Owner Scripted Prompts (Speak Naturally into Microphone)

1. **English:** *"Explain preventive maintenance for Trailer Air Suspension briefly."*
2. *(Wait for full response + robot mouth closure.)*
3. **Hindi:** *"ट्रेलर एयर सस्पेंशन की नियमित जांच कैसे करनी चाहिए?"*
4. *(Wait for full response + robot mouth closure.)*
5. **Hinglish:** *"Daily workshop check ke liye do important safety points bataiye."*
6. **Interruption Check:** Speak briefly while `arjun` is responding to verify barge-in stops audio and mouth movement immediately, then click **End**.

## 4. Pre-Live Readiness Checklist

- [ ] Browser microphone permission allowed & speakers/headset connected.
- [ ] `backend/.env` kept at safe defaults after test finishes (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true`).
- [ ] Point live backend process at the approved `run_id="step08_7_owner_mic_live"` ledger row.
- [ ] Confirm `PARTIAL_TURN` Devanagari/English/Hinglish text appears live in the right-side transcript panel.
