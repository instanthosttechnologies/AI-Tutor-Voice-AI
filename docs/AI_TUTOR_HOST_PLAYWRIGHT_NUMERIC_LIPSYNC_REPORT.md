# JAI AI Tutor Voice AI — Host-Side Chrome CDP Numeric Lip-Sync Report (Step 08.7 Phase A)

**Date:** 31 December 2026  
**Browser:** `HeadlessChrome/159.0.0.0` (installed Google Chrome via native CDP; zero large package downloads)  
**URL:** `http://localhost:3005/` · **Mode:** **Offline Replay** (zero AWS calls, `$0.00`)  
**Raw Evidence:** [step08_7_phase_a_cdp_evidence.json](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/docs/step08_7_phase_a_cdp_evidence.json)

## 1. Actual Rendered Three.js Robot Telemetry & FPS

- **Actual `requestAnimationFrame` FPS:** **`60.66 FPS`** (`92` frames in `1,500 ms`; target `>= 30 FPS` — **PASS**)
- **Frame `dt` (ms):** `min=0.0`, `median=16.7`, `p95=16.7`, `max=16.8`, `mean=16.48`
- **Actual `mouthMesh.scale` (`window.__JAI_ROBOT_DIAG__`):**
  - `IDLE`: `mouthScaleX=0.8`, `mouthScaleY=0.2`, `audioLevel=0`, `mouthOpen=0`, `viseme="sil"` (**PASS**)
  - `LISTENING` (`6/6` samples): `mouthScaleX=0.8`, `mouthScaleY=0.2`, `audioLevel=0`, `mouthOpen=0`, `viseme="sil"` (**PASS**)
  - `PAUSED`: `mouthScaleX=0.8`, `mouthScaleY=0.2`, `audioLevel=0`, `mouthOpen=0`, `viseme="sil"` (**PASS**)
  - `RESUMED -> LISTENING`: `mouthScaleX=0.8`, `mouthScaleY=0.2`, `audioLevel=0`, `mouthOpen=0` (**PASS**)
  - `ENDED -> IDLE`: `mouthScaleX=0.8`, `mouthScaleY=0.2`, `audioLevel=0`, `mouthOpen=0` (**PASS**)

## 2. Real Browser `AudioContext` + `AnalyserNode` Offline Replay (Both Genuine AWS `arjun` Fixtures)

| Fixture | Duration | Sample Rate | Clock Progressed | First Speech (ms) | Active / Silence (`30 ms` samples) | RMS Mean / P95 / Max | Mouth Open Mean / P95 / Max |
|---|---:|---:|---|---:|---|---|---|
| `live_s2_arjun_24k.pcm` | `12.00 s` | `24,000 Hz` | `true` | `931.3` | `94 / 56` (`150` total) | `0.1716 / 0.4912 / 0.5937` | `0.2689 / 0.8627 / 1.0000` |
| `live_s085_multi_arjun_24k.pcm` | `5.40 s` | `24,000 Hz` | `true` | `126.4` | `95 / 55` (`150` total) | `0.1507 / 0.4009 / 0.5074` | `0.2259 / 0.6760 / 0.8969` |

*Note: Speaker-level physical acoustic latency is not claimed; measurements use the browser `AudioContext.currentTime` and `AnalyserNode` clock with `gain=0.0`.*
