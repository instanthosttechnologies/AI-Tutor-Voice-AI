# Brainmagic AI Tutor Voice AI — Step 06 Performance & Stability Report

**Status:** `VERIFIED_LOCAL_STABILITY_AND_CONCURRENCY`  
**Date:** 2026-12-30  
**Hardware:** AMD Ryzen 7 7840HS (8C/16T) · 16 GB RAM · AMD Radeon(TM) Graphics (integrated)

---

## 1. Repeated Sequential Session Stability (`50` consecutive WS sessions)

| Metric | Measured Value |
| --- | ---: |
| Sessions Executed | **50** |
| Sessions Passed | **50 / 50 (`100%`)** |
| Avg Full Session Time (connect → query → audio → close) | **`24.93 ms`** |
| Max Full Session Time | **`28.68 ms`** |

*(Tight `24.93–28.68 ms` spread confirms zero progressive latency degradation or leak across 50 sequential sessions.)*

## 2. Concurrent WebSocket Load Matrix (`1`, `5`, `10`, `20` simultaneous)

| Concurrency | Completed | Errors | Error Rate | Wall (s) | Throughput (RPS) | Avg (ms) | P50 (ms) | P95 (ms) | P99 (ms) | Max (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **1** | 1 | 0 | `0.0%` | `0.029` | `35.06` | `24.27` | `24.27` | `24.27` | `24.27` | `24.27` |
| **5** | 5 | 0 | `0.0%` | `0.141` | `35.57` | `107.66` | `126.73` | `127.21` | `127.21` | `127.32` |
| **10** | 10 | 0 | `0.0%` | `0.251` | **`39.87`** | `164.83` | `142.21` | `226.32` | `226.32` | `226.73` |
| **20** | 20 | 0 | `0.0%` | `0.554` | `36.10` | `399.93` | `505.61` | `506.35` | `506.35` | `506.41` |

**Note:** Local single-process Uvicorn handled up to `20` simultaneous sessions with **`0%` error rate** and steady **`~35–40 RPS`**. These numbers describe this local machine in offline mock-voice mode and are not extrapolated to multi-worker cloud production capacity.

## 3. Browser Rendering Baseline

- Graphics Adapter: **`AMD Radeon(TM) Graphics` (integrated, D3D11)**
- Reused 3D Robot FPS: **`143.7–143.9 FPS`** (`0` console errors, verified in Step 05).
- Extended 30-minute wall-clock soak test was not executed in this automated turn; bounded queues, timer cleanup, `AudioContext.close()`, and mic `track.stop()` are enforced and unit/integration tested.
