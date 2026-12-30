# AI Tutor Voice AI

An AI-powered interactive technical voice tutor with real-time conversational learning, adaptive explanations, and dataset-driven knowledge-based assistance. Built as a reusable, modular platform that ingests structured technical handbooks and serves grounded, context-aware answers over voice and text.

## 1. Project Overview

**AI Tutor Voice AI** is designed to behave like a patient, knowledgeable human technical trainer rather than a fixed-menu chatbot or rigid IVR system. It understands natural learner intent, asks targeted clarification questions only when required information is missing, retrieves verified technical evidence before answering, adapts its teaching style on demand, preserves conversation context across turns, and conducts interactive knowledge assessments.

## 2. Key Features

- **Real-Time Voice & WebSocket Interaction:** Bidirectional WebSocket session handling with streaming-ready Amazon Nova Sonic driver architecture, barge-in/interrupt signals, live transcript updates, and safe offline mock voice mode.
- **Adaptive Technical Teaching:** Dynamically reformats explanations without altering technical facts — supports *balanced*, *simple*, *brief summary*, *detailed*, *step-by-step*, *next point*, *example*, *why it matters*, and *re-explain* requests.
- **Dynamic Guided Navigation & Clarification:** Product categories, topics, and maintenance intervals are loaded dynamically from the database. Broad questions trigger targeted clarification for only the missing slot.
- **Hybrid RAG Retrieval:** Combines structured SQL retrieval, semantic vector similarity (`pgvector` / cosine similarity), lexical keyword scoring, and metadata filtering.
- **Technical Validation & Conflict Gate:** Attaches source page references, surfaces conflicting specifications transparently instead of silently merging them, adds safety reminders for safety-critical procedures, and declines unsupported out-of-scope questions honestly.
- **Interactive Training & Assessment Mode:** Generates grounded knowledge-check questions, evaluates spoken or typed responses, corrects misunderstandings, and persists learning progress.
- **Bilingual Support:** Retains full English (`en-IN`) and Hindi (`hi-IN`) language support across intent understanding, semantic retrieval, voice locales, and UI controls.
- **Reusable Document Ingestion Pipeline:** Supports uploading new PDF technical manuals via PyMuPDF with page detection, numeric specification extraction, optional OCR fallback, and versioned knowledge chunking.

## 3. Technologies Used

| Layer | Technology | Role |
|---|---|---|
| Voice AI Model | **Amazon Nova Sonic** (`amazon.nova-2-5-sonic`) | Bidirectional speech-to-speech streaming via Amazon Bedrock (`LIVE_TEST_APPROVED` gated) |
| Backend Framework | **Python**, **FastAPI** | REST APIs, WebSocket server, controlled tool orchestration, validation gate |
| Frontend UI | **Next.js**, **React**, **TypeScript**, Tailwind CSS | Responsive voice-first tutor interface with live robot state animation |
| Relational Database | **PostgreSQL** | Primary structured storage for technical records, sessions, assessments, and progress (with SQLite option for isolated local tests) |
| Vector Search | **pgvector** | Native vector storage and cosine similarity search inside PostgreSQL |
| Knowledge Retrieval | **Hybrid RAG** | Fusion of structured SQL, semantic vector search, keyword matching, and metadata filters |
| Embeddings | **Sentence Transformers** (`paraphrase-multilingual-MiniLM-L12-v2`) | 384-d multilingual semantic embeddings for English and Hindi retrieval |
| Real-Time Transport | **WebSocket** | Low-latency bidirectional session events, transcripts, and audio payloads |
| Document Processing | **PyMuPDF** | PDF text extraction, page mapping, numeric spec detection, and image extraction |

## 4. System Architecture

```mermaid
flowchart LR
    U["Learner (Voice / Text)"] --> FE["Next.js + React + TypeScript UI"]
    FE <-->|"WebSocket & REST"| BE["FastAPI Backend"]
    BE --> VF["Voice Driver Factory (Mock / Amazon Nova Sonic)"]
    BE --> TE["Adaptive AI Tutor Engine"]
    TE --> IP["Intent & Entity Parser"]
    TE --> CT["12 Controlled Knowledge Tools"]
    TE --> VG["Technical Validation & Conflict Gate"]
    CT --> RAG["Hybrid RAG (SQL + Vector + Keyword)"]
    RAG --> ST["Sentence Transformers (384-d Multilingual)"]
    RAG --> DB[("PostgreSQL + pgvector")]
    PDF["PDF Upload Pipeline (PyMuPDF)"] --> DB
```

## 5. Application Workflow

1. **Input Capture:** Learner speaks via microphone or types a natural question through the responsive Next.js interface.
2. **Intent & Context Resolution:** Backend parses intent, product, topic, interval, teaching style, and active assessment state while reading persistent conversation memory.
3. **Clarification or Retrieval:** If a required slot is missing, the tutor asks only for that missing detail; otherwise it invokes the appropriate controlled retrieval tool.
4. **Validation Gate:** Responses are verified for source references, safety notes, specification discrepancies, and out-of-scope limits.
5. **Adaptive Delivery & Progress Tracking:** Output is formatted in the requested teaching style, streamed back with source references, and saved to conversation memory and learning progress.

## 6. Knowledge Retrieval Pipeline

- **Structured SQL Retrieval:** Used for exact tabular lookups such as torque specifications, maintenance schedules, intervals, parts lists, and warranty terms.
- **Semantic Vector Retrieval:** Encodes queries and section-aware handbook chunks with Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`) and ranks via cosine similarity (native `pgvector` on PostgreSQL).
- **Keyword & Metadata Fusion:** Combines lexical overlap with product/topic filtering for high precision on domain terminology and numerical specs.
- **Traceability:** Every chunk retains both printed handbook page numbers and physical PDF page indexes.

## 7. Real-Time Voice Interaction

The voice subsystem wraps streaming providers behind a standardized `VoiceDriver` interface:

- **Amazon Nova Sonic Driver:** Integrated using `aws-sdk-bedrock-runtime` bidirectional EventStream transport with 12 structured tool specifications.
- **Cost & Safety Latches:** Defaults to `USE_MOCK_VOICE=true` and `LIVE_TEST_APPROVED=false` so no paid cloud inference runs without explicit authorization and credentials.
- **Session Controls:** Supports automatic greetings, language switching, interruption/barge-in, transcript display, and graceful fallback to text input.

## 8. Adaptive Learning and Training

- Supports **Guided Learning**, **Quick Q&A**, and **Interactive Assessment** modes.
- Handles natural learning requests including *"Explain simply"*, *"Tell me everything briefly"*, *"Explain step by step"*, *"Next point"*, *"Give me an example"*, *"Why is this important?"*, and *"Ask me a question"*.
- Persists quiz attempts, correctness, feedback, and topic mastery scores per session.

## 9. Project Structure

```text
AI-Tutor-Voice-AI/
├── backend/
│   ├── alembic/                  # Database migrations (pgvector-aware)
│   ├── app/
│   │   ├── api/v1/               # FastAPI REST & WebSocket endpoints
│   │   ├── core/                 # Settings & logging configuration
│   │   ├── db/                   # SQLAlchemy engine, base, portable VectorType
│   │   ├── models/               # Structured handbook, memory & assessment models
│   │   └── services/
│   │       ├── ingestion/        # PyMuPDF PDF pipeline & dataset seeder
│   │       ├── rag/              # Sentence Transformers embeddings & Hybrid RAG
│   │       ├── tutor/            # Intent, tools, validation gate & tutor engine
│   │       └── voice/            # VoiceDriver, Mock & Amazon Nova Sonic transport
│   ├── scripts/                  # Embedding utility scripts
│   └── tests/                    # Automated pytest regression & integration suite
├── frontend/
│   └── src/
│       ├── app/                  # Next.js App Router pages & styles
│       ├── components/           # Animated robot avatar UI component
│       └── lib/                  # REST & WebSocket API client helpers
├── docs/                         # Architecture audit, workflow & setup guides
└── scripts/                      # Windows PowerShell start/stop/DB helper scripts
```

## 10. Local Installation and Setup

### Prerequisites
- Python 3.11+
- Node.js 18+
- PostgreSQL 18 with `pgvector` (optional for isolated offline testing via SQLite)

### Backend
```bash
cd backend
cp .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8005
```

### Frontend
```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

### Database Migrations (PostgreSQL + pgvector)
```bash
# Generic local development & testing database configuration:
# DATABASE_URL=postgresql+psycopg2://tutor_app:YOUR_PASSWORD@127.0.0.1:5432/ai_tutor_dev
# TEST_DATABASE_URL=postgresql+psycopg2://tutor_app:YOUR_PASSWORD@127.0.0.1:5432/ai_tutor_test
# EMBEDDING_PROVIDER=sentence_transformer
# EMBEDDING_DIM=384

cd backend
alembic upgrade head
```

> **Optional Helper:** On Windows with PostgreSQL 18 + `pgvector 1.0.0`, run `scripts/configure_backend_env.ps1` to securely prompt for your local admin password, enable `pgvector` in both databases, provision a dedicated **non-superuser** role, and generate gitignored `backend/.env`.

> **Note:** Proprietary technical handbook datasets are intentionally excluded from this repository. Supply your own authorized PDF manual via `POST /api/v1/documents/upload` or configure a local dataset seeder outside version control.

## 11. Environment Configuration

Copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local`. Never commit `.env` files or credentials.

Key backend variables:
- `DATABASE_URL` / `TEST_DATABASE_URL` — PostgreSQL connection strings (with SQLite fallback for isolated tests)
- `EMBEDDING_PROVIDER` — `sentence_transformer` (384-d multilingual) | `local_hybrid` | `bedrock_titan_v2`
- `USE_MOCK_VOICE` — `true` by default for offline zero-cost development
- `LIVE_TEST_APPROVED` — `false` by default; safety latch required before live AWS Bedrock calls
- `AWS_REGION`, `AWS_PROFILE`, `BEDROCK_MODEL_ID` — Amazon Bedrock configuration

## 12. Testing and Verification

- Backend automated tests (`pytest -v tests/`): covers database schema, PDF ingestion pipeline, Hybrid RAG retrieval, intent understanding, guided navigation, clarification, adaptive teaching, assessment evaluation, validation gate, REST APIs, and WebSocket flows.
- Frontend build verification (`npx tsc --noEmit && npm run build`): TypeScript type checking and Next.js production build.
- Live browser end-to-end verification: validated product/topic navigation, adaptive teaching controls, conflict display, and assessment flows with zero console errors.

## 13. Current Development Status

### Implemented & Verified
- FastAPI backend, 19-table SQLAlchemy schema, and Alembic migrations
- **Native PostgreSQL 18 + `pgvector 1.0.0`** verified with dedicated non-superuser role, `VECTOR(384)` columns, and parameterized `<=>` cosine distance queries (plus automatic SQLite fallback for isolated offline tests)
- Reusable PyMuPDF PDF ingestion pipeline
- Multilingual Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`, 384-d) with bilingual canonicalization and singleton model caching
- Hybrid RAG engine combining native `pgvector` cosine search, keyword scoring, and metadata filtering
- 12 controlled knowledge tools, intent parser, clarification engine, adaptive teaching engine, validation gate, and interactive assessment mode
- Amazon Nova Sonic bidirectional driver integration behind safety latches (`USE_MOCK_VOICE=true`, `LIVE_TEST_APPROVED=false`)
- Responsive Next.js + React + TypeScript voice-first frontend (production build verified)
- Bilingual English and Hindi functionality preserved end-to-end

### Pending Integration & Verification
- Authorized live **Amazon Nova Sonic** speech-to-speech AWS acceptance testing
- Archival ingestion of a full production PDF manual in the target deployment environment

## 14. Upcoming Enhancements

- Complete PostgreSQL + `pgvector` production verification and automated CI pipeline
- Live Amazon Nova Sonic audio acceptance with streaming validation gate
- Rich exploded-view diagram viewer synchronized with spoken explanations
- Multi-document version comparison and automated technical review dashboard
