# Unified Python 3.12 Runtime Setup

This document describes how to reproduce the verified unified single-process Python `3.12` runtime that runs **FastAPI**, **PostgreSQL 18 + pgvector 1.0.0**, **Hybrid RAG**, **Sentence Transformers**, **PyMuPDF**, and the **Amazon Nova Sonic SDK (`0.13.1`)**.

## 1. Why Python 3.12?
`aws-sdk-bedrock-runtime` is **not available for Python 3.11**. Python `3.12.16` runs the entire backend stack plus the official AWS bidirectional streaming SDK in a single process.

## 2. Create Dedicated Virtual Environment
```powershell
cd backend
uv venv --python 3.12 .venv_nova_sdk
uv pip install --python .venv_nova_sdk\Scripts\python.exe -r requirements.txt
uv pip install --python .venv_nova_sdk\Scripts\python.exe "sentence-transformers" --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
uv pip check --python .venv_nova_sdk\Scripts\python.exe
```

## 3. Verified Core Versions (`105` compatible packages)
| Package | Verified Version |
|---|---|
| Python | `3.12.16` |
| `aws-sdk-bedrock-runtime` | `0.13.1` |
| `awscrt` / `boto3` | `0.38.3` / `1.45.10` |
| `fastapi` / `uvicorn` | `0.170.4` / `0.58.0` |
| `sqlalchemy` / `alembic` | `2.1.10` / `1.20.1` |
| `psycopg2-binary` / `pgvector` | `2.9.13` / `0.5.1` |
| `torch` (CPU) / `sentence-transformers` | `2.16.0+cpu` / `6.3.0` |
| `pymupdf` / `websockets` | `2.3` / `17.4` |

## 4. Startup Commands
- **Safe Mock Mode (Default):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\START_JAI_AI_TUTOR.ps1 -MockOnly
  ```
- **Standard Launcher (reads `backend\.env`, enforces `.venv_nova_sdk` for live mode):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\START_JAI_AI_TUTOR.ps1
  ```
- **Never commit:** `.env`, `.venv_nova_sdk/`, model caches, local databases, or private datasets.
