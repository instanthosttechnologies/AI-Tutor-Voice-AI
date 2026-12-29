# STEP 01 — EXISTING ARCHITECTURE AUDIT & REUSE MATRIX

## Reference Project
- Path: `D:\Brain Magic\RealEstate_Voice_AI_English_Hindi_Development` (preserved unchanged, read-only audit)
- New Project: `D:\Brain Magic\JAI_AI_Tutor_Voice_AI`

## Verified Existing Runtime & SDK Versions
| Component | Verified Value |
|---|---|
| Backend Framework | FastAPI (`>=0.110.0`, installed `0.162.0`) |
| ASGI Server | Uvicorn (`>=0.29.0`, installed `0.54.0`) |
| ORM / Migrations | SQLAlchemy (`>=2.0.29`, installed `2.1.6`), Alembic (`>=1.13.1`, installed `1.20.1`) |
| PostgreSQL Drivers | `psycopg2-binary==2.9.13`, `asyncpg==0.32.0`, Python `pgvector==0.5.1` |
| PDF Processing | `pymupdf` (`2.1`, installed), `pdfplumber` (optional fallback; PyMuPDF + structured table parser implemented) |
| Voice Model ID | `amazon.nova-2-5-sonic` (`BEDROCK_MODEL_ID`) |
| Reasoning Model ID | `amazon.nova-2-lite-v1:0` (`COMPANY_AWS_PLANNER_MODEL` / `COMPANY_AWS_REVIEWER_MODEL`) |
| AWS Region Default | `ap-northeast-1` |
| AWS Bedrock SDK | `aws-sdk-bedrock-runtime==0.15.0`, `boto3==1.44.2`, `awscrt>=0.20.0` |
| Audio Format | Input `16000 Hz` 16-bit mono PCM, Output `24000 Hz` 16-bit mono PCM |
| Endpointing | `MEDIUM` (~2.0s pause) |
| Languages | `en-IN` (provider `en-US`, voices `matthew`/`tiffany`), `hi-IN` (provider `hi-IN`, voices `kiara`/`arjun`) |
| Safety Latches | `USE_MOCK_VOICE=True`, `LIVE_TEST_APPROVED=False`, `DISABLE_AWS_ACCESS=True` |
| Frontend | Next.js `16.5.3`, React `18.3.1`, TypeScript `5.6.3`, Tailwind CSS `3.4.15`, `three` `0.187.0`, `lucide-react` `0.454.0`, `jspdf` `4.2.1` |
| Testing | `pytest==9.2.0`, `pytest-asyncio==1.4.1.post1`, `httpx==0.28.1` |

## Architecture Reuse Matrix
| Component | Source Path | Classification | Action for JAI AI Tutor |
|---|---|---|---|
| Voice abstract contract (`VoiceDriver`, events, audio payloads) | `backend/app/services/voice/base.py` | **Reusable** | Copy & reuse cleanly |
| Language registry (`en-IN` / `hi-IN`) | `backend/app/services/voice/languages.py` | **Modifiable** | Reuse registry & voices; replace Real Estate greetings/prompts with JAI AI Tutor English & Hindi text |
| Voice driver factory & safety latches | `backend/app/services/voice/factory.py` | **Modifiable** | Reuse safety latch pattern (`USE_MOCK_VOICE`, `LIVE_TEST_APPROVED`); bind to JAI Tutor Mock & Nova Sonic drivers |
| Nova Sonic SDK transport | `backend/app/services/voice/sdk_transport.py` | **Reusable** | Reuse verbatim (with `LIVE_TEST_APPROVED` guard) |
| Nova Sonic driver | `backend/app/services/voice/nova_sonic_driver.py` | **Reusable / Modifiable** | Reuse streaming contract; connect to JAI Tutor tool specs & validation gate |
| Mock voice driver | `backend/app/services/voice/mock_driver.py` | **Modifiable** | Replace real-estate NLU/tools with JAI Tutor adaptive engine & synthetic 24kHz PCM audio |
| Core settings (`config.py`) | `backend/app/core/config.py` | **Modifiable** | Reuse security/voice/AWS fields; configure PostgreSQL+pgvector dev/test URLs & JAI Tutor settings |
| DB base & session | `backend/app/db/base.py`, `session.py` | **Modifiable** | Reuse SQLAlchemy 2.x setup; add PostgreSQL+pgvector support & dual-mode SQLite fallback for offline tests |
| Voice WebSocket endpoint | `backend/app/api/v1/voice_ws.py` | **Modifiable** | Replace property/booking events with tutor events (product, topic, source refs, diagrams, teaching mode, assessment) |
| Real estate business logic | `backend/app/services/real_estate/*`, property/booking/visit/offer models & APIs | **Removable** | Completely excluded from new project |
| Auth / OTP / Super-owner portal | `appointments.py`, `super_owner.py`, `booking_otp.py`, `branded_email.py` | **Removable** | Excluded from core Tutor MVP to keep independent, clean, low-friction training app |
| Document ingestion pipeline | New (`backend/app/services/ingestion/`) | **New** | PDF upload, PyMuPDF/pdfplumber/OCR extraction, page mapping, conflict flagging, versioning |
| Structured technical DB schema | New (`backend/app/models/handbook.py`, `tutor.py`) | **New** | 18+ tables covering products, topics, torque, maintenance, parts, warranty, ASCs, chunks, vectors, sessions, assessments |
| Hybrid RAG engine | New (`backend/app/services/rag/`) | **New** | Structured SQL + exact pgvector cosine similarity + keyword/full-text + metadata filter + RRF ranking |
| Controlled Tutor tool layer | New (`backend/app/services/tutor/tools.py`) | **New** | 11 read-only/validated backend tools; zero arbitrary SQL |
| Intent, Guided Navigation, Clarification, Adaptive Teaching, Memory, Assessment, Validation Gate | New (`backend/app/services/tutor/`) | **New** | Complete adaptive human-like technical trainer engine |
| Frontend AI Tutor UI | New (`frontend/src/`) | **New (reusing Next.js/Tailwind/VoiceClient patterns)** | Voice-first robot UI, product cards (TMS→TAS→TA), dynamic topics, diagrams, source refs, EN/HI, modes, progress |

## Environment Verification Notes
- `D:\Brain Magic\RealEstate_Voice_AI_English_Hindi_Development`: Accessible (untouched).
- `D:\Brain Magic\AI Tutor`: Accessible.
- `C:\Program Files\PostgreSQL\18\bin\psql.exe`: PostgreSQL 18.6 installed; server port `5432` was not responding in this sandbox run, and `vector` extension DLL is not yet installed in `C:\Program Files\PostgreSQL\18\share\extension`.
- JAI Trailer Handbook PDF: All 40 pages verified directly from the supplied PDF screenshots + OCR in session context (`Hand Book/MS/R1/Nov'26`). No external `.pdf` copy exists on disk under `D:\Brain Magic\`.
