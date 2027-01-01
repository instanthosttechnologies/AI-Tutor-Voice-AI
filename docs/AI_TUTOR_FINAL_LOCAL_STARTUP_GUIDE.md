# JAI AI Technical Voice Tutor — Final Local Startup Guide

**Direct Customer URL:** `http://localhost:3005/` (no login page required)  
**Backend Health URL:** `http://127.0.0.1:8005/api/v1/health`

## 1. Prerequisites
- PostgreSQL `18` running on `127.0.0.1:5432` with `pgvector 1.0.0` (`jai_ai_tutor_dev`)
- Backend venv: `backend\.venv_nova_sdk` (Python `3.12.16`)
- Frontend Node.js: `v26.13.0`

## 2. Start Backend (Offline Safe Mode with English Speech Fixture)

```powershell
$env:MOCK_SPEECH_FIXTURE_PCM = "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\backend\storage\audio_fixtures\en_demo_speech_24k.pcm"
$env:USE_MOCK_VOICE = "true"
$env:LIVE_TEST_APPROVED = "false"
$env:DISABLE_AWS_ACCESS = "true"
Set-Location "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\backend"
& ".\.venv_nova_sdk\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8005
```

## 3. Start Frontend

```powershell
Set-Location "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\frontend"
npm run start
```

## 4. Verify Running Application
- Health check: `Invoke-RestMethod http://127.0.0.1:8005/api/v1/health` (`status: "ok"`, `embedding_warmed: true`)
- Open **`http://localhost:3005/`** directly in Chrome or Edge.
