# API & WebSocket Documentation — AI Tutor Voice AI

Base URL (local default): `http://127.0.0.1:8005`  
OpenAPI / Swagger UI: `http://127.0.0.1:8005/docs`  
API Prefix: `/api/v1`

## REST Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/health` | Service status, active `database_dialect`, `embedding_provider`, `embedding_model`, `voice_mode`, `products`, `chunks`, `documents`. |
| `GET` | `/api/v1/languages` | Supported voice/UI locales (`en-IN`, `hi-IN`). |
| `GET` | `/api/v1/products` | Active products in approved sequence (`TMS`, `TAS`, `TA`). |
| `GET` | `/api/v1/products/{product_code}/topics` | Dynamic topic list for a product. |
| `GET` | `/api/v1/products/{product_code}/topics/{topic_slug}` | Topic details (supports `?interval=` for maintenance schedules). |
| `GET` | `/api/v1/torque/{product_code}` | Tightening torque specs (optional `?component=`). |
| `GET` | `/api/v1/maintenance/{product_code}` | Maintenance schedules & intervals (optional `?interval=`). |
| `GET` | `/api/v1/parts/{product_code}` | Parts descriptions (optional `?variant=`, `?q=`). |
| `GET` | `/api/v1/warranty/{product_code}` | Warranty coverage, exclusions & terms. |
| `GET` | `/api/v1/service-centres` | Authorised service centres lookup (optional `?q=`). |
| `GET` | `/api/v1/search` | Hybrid RAG search (`?q=`, optional `product`, `topic`, `top_k`). |
| `GET` | `/api/v1/conflicts` | Flagged specification discrepancies from active handbook. |
| `POST` | `/api/v1/tutor/chat` | Conversational turn (`{ session_id, message, language, mode }`). |
| `GET` | `/api/v1/tutor/session/{session_id}` | Retrieve conversation history & progress for a session. |
| `POST` | `/api/v1/tutor/session/{session_id}/reset` | Clear session memory & progress. |
| `GET` | `/api/v1/assessment/question` | Fetch grounded assessment question (`?product=`, `?topic=`). |
| `POST` | `/api/v1/assessment/evaluate` | Evaluate answer & update mastery (`{ session_id, question_id, answer, language }`). |
| `GET` | `/api/v1/progress/{session_id}` | Topic mastery & quiz statistics for a session. |
| `POST` | `/api/v1/documents/upload` | Upload PDF manual (`.pdf` + `%PDF-` magic byte check + 50 MB limit + path sanitization). |

## WebSocket Endpoint

**URL:** `ws://127.0.0.1:8005/api/v1/ws/voice/{session_id}`

### Client → Server Messages
- `{"type": "text_input", "text": "...", "language": "en-IN"|"hi-IN", "mode": "guided"|"quick_qa"|"assessment"}`
- `{"type": "set_language", "language": "en-IN"|"hi-IN"}`
- `{"type": "set_mode", "mode": "guided"|"quick_qa"|"assessment"}`
- `{"type": "interrupt"}`
- `{"type": "ping"}`
- `{"type": "end_session"}`

### Server → Client Events
- `session_started` — `{ session_id, driver, model_id, language, greeting }`
- `thinking` — emitted while processing a turn
- `assistant_response` — full tutor payload (`answer`, `intent`, `language`, `selected_product_code`, `selected_topic_slug`, `preferred_style`, `current_point_index`, `total_points`, `sources`, `tools_used`, `suggested_options`, `conflicts`, `validation_passed`, `latency_ms`)
- `audio_output` — mock 24 kHz 16-bit mono PCM audio cue (base64)
- `interrupted`, `language_changed`, `mode_changed`, `pong`, `session_ended`, `error`
