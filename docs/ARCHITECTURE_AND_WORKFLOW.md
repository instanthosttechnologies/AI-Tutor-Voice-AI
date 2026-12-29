# JAI AI Technical Voice Tutor — Architecture & Workflow

## System Architecture

```mermaid
flowchart LR
    U["User (Voice / Text, EN & HI)"] --> FE["Next.js + React + TypeScript UI (:3005)"]
    FE <-->|WebSocket /api/v1/ws/voice & REST| BE["FastAPI Backend (:8005)"]
    BE --> VA["Voice Driver Factory (Mock / Nova Sonic)"]
    BE --> EN["Adaptive AI Tutor Engine"]
    EN --> IN["Intent & Entity Parser (EN / HI)"]
    EN --> TL["11 Controlled Knowledge Tools"]
    EN --> VG["Technical Validation & Conflict Gate"]
    TL --> RAG["Hybrid RAG (SQL + Exact Cosine Vector + Keyword)"]
    RAG --> DB[("PostgreSQL + pgvector (or SQLite local fallback)")]
    PDF["PDF Upload / Ingestion Pipeline (PyMuPDF + OCR hook)"] --> DB
```

## Adaptive Conversation & Teaching Workflow

```mermaid
flowchart TD
    S["Customer Input"] --> I["Parse Intent, Product, Topic, Interval, Style"]
    I --> C{"Missing required slot?"}
    C -- Yes --> Q["Ask ONLY missing info (clarification)"]
    C -- No --> R["Invoke Controlled Tool / Hybrid RAG"]
    R --> G["Validation Gate (sources, units, conflicts, safety)"]
    G --> A["Format by Teaching Style (balanced/simple/brief/step-by-step/example/why)"]
    A --> M["Persist Conversation Memory & Learning Progress"]
    M --> O["Return Text + Source Refs + Voice Audio"]
```
