# JAI AI Tutor Voice AI — Final Cleanup Inventory (READ-ONLY — ZERO DELETIONS)

**Date:** 31 December 2026  
**Status:** **`PREPARED ONLY — DO NOT DELETE UNTIL 100% ACCEPTANCE + VERIFIED BACKUP + EXPLICIT OWNER APPROVAL`**

## 1. Inactive Experimental Neural Avatar Components (Candidate for Post-Acceptance Removal)

| Exact Path | Measured Size | Referenced by Active Runtime? | Risk / Recovery |
|---|---:|---|---|
| `D:\Brain Magic\JAI_AI_Tutor_Voice_AI\avatar_engine` *(total)* | **`22,274.3 MB`** | **No** (verified zero imports in `frontend/src/avatar3d` & backend active path) | Back up externally before any removal |
| `avatar_engine\.venv_avatar` | `5,087.0 MB` | No | Recreable from requirements if ever needed |
| `avatar_engine\.venv_musetalk` | `5,359.6 MB` | No (used only by archived 23 neural tests) | Recreable; archive test evidence first |
| `avatar_engine\generated` | `0.9 MB` | No | Preserve sample clips in backup |
| `avatar_engine\.tmp` | `77.8 MB` | No (pytest `--basetemp` scratch) | Safe to clear after acceptance |
| Remaining `avatar_engine` subdirs (weights/repos) | `~11,749.0 MB` | No | Back up weights/manifests externally before removal |

## 2. Active CPU-Only Runtime Components (KEEP)

| Exact Path | Measured Size | Purpose |
|---|---:|---|
| `backend\.venv_nova_sdk` | `1,187.0 MB` | Active Python `3.12.16` FastAPI + PostgreSQL + MiniLM + Nova Sonic SDK runtime |
| `frontend\node_modules` | `519.3 MB` | Active Next.js `16.5.3` + Three.js + React runtime |
| `frontend\.next` | `26.9 MB` | Compiled production frontend bundle |

- **Estimated Recoverable Disk Space (Post-Acceptance Approved Cleanup):** **`~22.3 GB`**
- **Files Deleted Today:** **`0` (`0 MB`)**
