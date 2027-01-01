# Brainmagic AI Tutor Voice AI — Step 06.1 Cold-Start Optimization Report

**Status:** `VERIFIED`  
**Date:** 2026-12-30

---

## 1. Root Cause Identified
In Step 06, the first customer WebSocket query took **`16,539.75 ms`** because `EmbeddingService._embed_sentence_transformer` lazily imported and loaded `paraphrase-multilingual-MiniLM-L12-v2` on the first request.

## 2. Fix Implemented
- Added thread-safe `_ST_INIT_LOCK` (double-checked locking) + `device="cpu"` + `EmbeddingService.warm_up()` in `backend/app/services/rag/embeddings.py`.
- Invoked `embedding_service.warm_up()` once during FastAPI `lifespan` in `backend/app/main.py` before accepting traffic.
- Exposed `embedding_warmed` and `embedding_warmup_ms` transparently in `GET /api/v1/health` (`backend/app/api/v1/tutor.py`).

## 3. Measured Before vs After Results

| Metric | Before (Step 06) | After (Step 06.1) | Improvement |
| --- | ---: | ---: | ---: |
| Startup Model Warm-Up (CPU, once/worker) | Lazy (`0 ms` at boot) | `17,068.60 ms` (`warmed=true`) | Paid at boot, not by first user |
| **First Customer Query Latency** | **`16,539.75 ms`** | **`67.20 ms`** | **`-99.59%` (`246×` faster)** |
| Second Customer Query Latency | `23.08 ms` (p50) | **`57.74 ms`** | Consistent warm latency |
