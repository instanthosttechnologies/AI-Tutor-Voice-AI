# JAI AI Tutor Voice AI — Actual Browser Lip-Sync Measurements Report

**Date:** 31 December 2026  
**AWS Spend:** **`$0.00`**

## 1. Acoustic Envelope of Genuine Captured AWS `arjun` Audio

| Fixture | Format | Duration | Bytes | Peak | Speech Frames (`50 ms`) | Silence Frames (`50 ms`) | RMS Avg / Max |
|---|---|---:|---:|---:|---:|---:|---|
| [live_s2_arjun_24k.pcm](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/storage/audio_fixtures/live_s2_arjun_24k.pcm) | `24 kHz pcm_s16le` | `12.00 s` | `576,000` | `0.5199` | `168` (`70.0%`) | `72` (`30.0%`) | `0.0480` / `0.1787` |
| [live_s085_multi_arjun_24k.pcm](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/backend/storage/audio_fixtures/live_s085_multi_arjun_24k.pcm) | `24 kHz pcm_s16le` | `5.40 s` | `259,200` | `0.4977` | `67` (`62.0%`) | `41` (`38.0%`) | `0.0469` / `0.1492` |

## 2. Robot Animation Fine-Tuning Applied

- [ReusedRealEstateRobot3D.tsx](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/frontend/src/avatar3d/components/ReusedRealEstateRobot3D.tsx):
  - Mouth and soundwave now close **cleanly** whenever `mouthOpen < 0.025 && audioLevel < 0.025` (removed prior constant `0.25` / `0.3` floor that wiggled during silence inside `SPEAKING`).
  - Added explicit `PAUSED` mouth/soundwave rest closure.
  - Added localhost-only, **non-visual** telemetry hook `window.__JAI_ROBOT_DIAG__` (never rendered in the DOM or customer UI).
- [AudioVisemeEngine.ts](file:///D:/Brain%20Magic/JAI_AI_Tutor_Voice_AI/frontend/src/avatar3d/engines/AudioVisemeEngine.ts):
  - Tuned `silenceThreshold=0.025`, `smoothingAttack=0.72`, `smoothingDecay=0.24` for faster onset and mouth closure (`<= 200 ms`).

## 3. Actual Browser Verification Results (`http://localhost:3005/`)

- **Visual State & Closure Verification (`webview_browser`):** **PASS** — `Ready` → `Listening` → `Paused` → `Listening` → `Ready` with robot mouth visually closed during idle, listening, pause, and end; `<canvas data-engine="three.js r169">` rendered cleanly at `320×320`; `0` console errors; `0` failed requests; `0` horizontal overflow at `1280×800`; zero visible diagnostics in customer UI.
- **Programmatic `window.__JAI_ROBOT_DIAG__` Numeric Sampling & `rAF` FPS:** **NOT VERIFIED via `webview_browser`** (isolated Web Worker does not expose `page.evaluate`). Can be captured via a host-side Playwright/Puppeteer script if desired.
- **Node Runtime PCM→RMS→Mouth Test (`avatar3d_runtime.test.mjs`):** **PASS** (`22/22` tests).
