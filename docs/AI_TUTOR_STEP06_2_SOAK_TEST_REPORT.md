# Brainmagic AI Tutor Voice AI — Step 06.2 Soak Test Report

**Status:** `NOT_EXECUTED_IN_INTERACTIVE_TURN` *(Script upgraded & ready; cannot block an interactive turn for 1,800 seconds.)*  
**Date:** 2026-12-30  
**Script:** `backend/scripts/run_30min_soak_test.py`  
**Log Output Path:** `docs/soak_test_30min.jsonl`

---

## 1. Scope & Honest Limitation
`run_30min_soak_test.py` tests **backend WebSocket + PostgreSQL/pgvector RAG stability** over 1,800 wall-clock seconds (`EN`/`HI` cycling every 5 seconds, structured JSONL logging every 10 cycles). It does **not** drive a live browser WebGL tab.

## 2. PowerShell Command to Execute Locally

```powershell
Set-Location "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\backend"
& "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\backend\.venv_nova_sdk\Scripts\python.exe" "scripts\run_30min_soak_test.py"
```

Ensure backend `:8005` is running in mock mode (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`, `DISABLE_AWS_ACCESS=true`). After completion (~30 minutes), inspect `docs/soak_test_30min.jsonl` for `soak_complete`, total `cycles`, and `errors`.
