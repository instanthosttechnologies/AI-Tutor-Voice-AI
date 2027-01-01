# JAI AI Tutor Voice AI — Master Deployment Readiness Report (CPU-Only)

**Date:** 31 December 2026  
**Status:** **`PREPARATION ONLY — NOT DEPLOYED (OWNER APPROVAL REQUIRED)`**

## 1. Recommended CPU-Only Production Architecture

- **No server GPU required:** 3D robot renders client-side via WebGL; backend runs `paraphrase-multilingual-MiniLM-L12-v2` on CPU (`247.9 MB` RAM measured).
- **Suggested Initial Host Sizing (single-node pilot):** `2 vCPU`, `4 GB RAM`, `30 GB SSD`, Ubuntu LTS (adjust after real multi-user load testing).
- **Components:** Nginx/Caddy HTTPS + WSS reverse proxy → Uvicorn/FastAPI (`backend\.venv_nova_sdk` / Python 3.12) + Next.js `16.5.3` (`:3005`) + PostgreSQL `18` (`pgvector 1.0`).
- **Mandatory Prod Env Flags:** `ENVIRONMENT=production`, `AUTH_ENABLED=true`, `SECURE_COOKIES=true`, distinct 256-bit `JWT_SECRET_KEY` & `ENCRYPTION_MASTER_KEY`, migration `0004_transcript_encryption` applied **after verified `pg_dump` backup**.

## 2. Step 13 Cleanup Inventory (PROHIBITED UNTIL FINAL APPROVAL)

Preserved untouched until 100% acceptance + verified backup + explicit owner approval:
- `avatar_engine/` (`LivePortrait`, `MuseTalk 1.5`, `.venv_avatar`, `.venv_musetalk`, model weights, generated clips)
- All historical reports in `docs/`
- All automated tests & scripts
