# JAI AI Tutor Voice AI — Master Performance & Stability Report

**Date:** 31 December 2026  
**Environment:** Local CPU-only FastAPI (`:8005`, PID `9996`) + Next.js `16.5.3` (`:3005`, PID `25376`) + PostgreSQL `18.6` / `pgvector 1.0.0`.

## 1. Concurrent Read-Only API & Hybrid RAG Load Benchmark (`144 / 144` OK, `0%` Errors)

| Simultaneous Workers | Requests | Errors | Min (ms) | P50 (ms) | P95 (ms) | Max (ms) | Throughput (RPS) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4 | 0 | 19.31 | 55.83 | 205.79 | 205.79 | 11.58 |
| 5 | 20 | 0 | 5.54 | 23.39 | 150.85 | 150.85 | **80.04** |
| 10 | 40 | 0 | 16.90 | 40.64 | 258.24 | 277.43 | **97.09** |
| 20 | 80 | 0 | 25.95 | 137.01 | 383.51 | 398.20 | **98.01** |

## 2. Measured Live Resource Footprint

- **Backend (`:8005`, PID `9996`):** `247.9 MB` RAM, `CPU = 58.97 s` (includes warmed `paraphrase-multilingual-MiniLM-L12-v2`).
- **Frontend (`:3005`, PID `25376`):** `74.3 MB` RAM, `CPU = 0.97 s`.
- **30-Min Authenticated Soak (`docs/soak_test_30min.jsonl`):** `1,800.5 s`, `355` sessions, `0` errors, `P50=61.64 ms`, `P95=105.13 ms`, `MAX=128.21 ms`.
- **Browser 3D Robot:** `104.9–131.8 FPS` during active speech playback, `0` console errors, `0` overflow on mobile (`390×844`).
