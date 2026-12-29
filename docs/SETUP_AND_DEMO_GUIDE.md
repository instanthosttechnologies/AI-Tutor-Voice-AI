# Setup, PostgreSQL/pgvector, and Local Demo Guide

## 1. Prerequisites
- Python 3.11+
- Node.js 18+ (for Next.js frontend)
- PostgreSQL 18 + `pgvector` extension (optional for offline dev; SQLite fallback runs out of the box)

## 2. Backend Setup
```powershell
cd "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\backend"
copy .env.example .env
# Optional: configure DATABASE_URL for PostgreSQL+pgvector
python -m pip install -r requirements.txt
python -m pytest -v tests/test_jai_tutor_suite.py
```

## 3. PostgreSQL + pgvector Setup (When PG18 Service & `vector` DLL Are Installed)
```powershell
powershell -ExecutionPolicy Bypass -File "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\scripts\setup_postgres_pgvector.ps1"
cd "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\backend"
alembic upgrade head
```

## 4. Frontend Setup
```powershell
cd "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\frontend"
copy .env.example .env.local
npm install
npm run dev
```

## 5. One-Click Start & Stop Scripts (Windows PowerShell)
- Start both Backend (`:8005`) and Frontend (`:3005`):
  ```powershell
  powershell -ExecutionPolicy Bypass -File "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\scripts\START_JAI_AI_TUTOR.ps1"
  ```
- Stop both servers:
  ```powershell
  powershell -ExecutionPolicy Bypass -File "D:\Brain Magic\JAI_AI_Tutor_Voice_AI\scripts\STOP_JAI_AI_TUTOR.ps1"
  ```

## 6. Safety & Cloud Cost Controls
- `USE_MOCK_VOICE=true` and `LIVE_TEST_APPROVED=false` by default — zero paid AWS calls occur without explicit owner authorization.
- The reference project `D:\Brain Magic\RealEstate_Voice_AI_English_Hindi_Development` is completely untouched.
