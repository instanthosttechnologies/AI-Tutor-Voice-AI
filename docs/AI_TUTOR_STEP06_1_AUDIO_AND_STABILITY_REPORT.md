# Brainmagic AI Tutor Voice AI — Step 06.1 Audio, Load & Stability Report

**Status:** `PARTIAL` *(Sustained concurrent load `180/180` passed with `0` errors; 30-minute wall-clock soak script created and ready to run asynchronously outside interactive turns.)*  
**Date:** 2026-12-30

---

## 1. Sustained Concurrent Load Matrix (`5` requests/session, `180` total)

| Concurrency | Requests | Errors | Wall (s) | Throughput (RPS) | P50 (ms) | P95 (ms) | Max (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **1** | 5 / 5 | 0 | — | `33.00` | `28.70` | `30.60` | `31.62` |
| **5** | 25 / 25 | 0 | — | `35.05` | `136.10` | `150.70` | `150.89` |
| **10** | 50 / 50 | 0 | — | `40.03` | `232.56` | `288.70` | `297.67` |
| **20** | 100 / 100 | 0 | — | **`44.04`** | `424.23` | `531.14` | `531.43` |

## 2. 30-Minute Wall-Clock Soak Test

- **Interactive status:** `NOT_EXECUTED_IN_INTERACTIVE_TURN` (1,800 s exceeds interactive turn execution budget; no fake accelerated loop substituted).
- **Prepared script:** `backend/scripts/run_30min_soak_test.py` (`DURATION_S = 1800`, EN/HI cycling, 5 s interval, logs every 10 cycles).

## 3. Audio Path Status
- 24 kHz `pcm_s16le` base64 decoding + Web Audio `AnalyserNode` routing verified in `TutorVoiceWebSocketClient.ts`.
- Visible 3D robot animation (`Mouth Open > 0` during speaking, `0` on pause/interrupt/end) verified on integrated AMD Radeon Graphics across all 7 resolutions (`0` console errors).
- Native Hindi acoustic articulation remains pending a genuine authorized Hindi speech sample.
