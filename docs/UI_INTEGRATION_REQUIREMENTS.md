# UI Integration Requirements (For Separate Design Team)

This document defines the backend contract so the final UI / humanoid avatar / lip-sync redesign can plug in cleanly without changing backend logic.

## 1. Robot Visual States (Map Directly to Avatar Animations)
| State | Trigger Event |
|---|---|
| `idle` | Initial load, after `audio_output` playback ends, or after `interrupt` |
| `listening` | Microphone capture active |
| `thinking` | WebSocket `thinking` event or in-flight `POST /api/v1/tutor/chat` |
| `speaking` | TTS / Nova Sonic audio playback active (feed audio buffer into lip-sync analyser) |

## 2. Required Interactive Surfaces
1. **Product Selector (Approved Sequence):** Render strictly from `GET /api/v1/products` (`sequence_order: 1 → 2 → 3`).
2. **Dynamic Topic Chips:** Load from `GET /api/v1/products/{code}/topics` whenever `selected_product_code` changes.
3. **Mode Switcher:** `guided` | `quick_qa` | `assessment`.
4. **Language Toggle:** `en-IN` (English) and `hi-IN` (हिंदी). Send `set_language` over WebSocket or switch phrase.
5. **Adaptive Teaching Quick Actions:** Send natural utterances: `"Explain simply"`, `"Tell me briefly"`, `"Explain step by step"`, `"Next point"`, `"Give me an example"`, `"Why is this important?"`, `"Ask me a question"`, `"Give me a hint"` (when `active_question` is present).
6. **Evidence & Discrepancy Display:**
   - Render `sources[]` badges showing `label`, `printed_page`, and `physical_pdf_page`.
   - Highlight `conflicts[]` clearly with an amber warning banner whenever non-empty.
7. **Suggested Option Pills:** Render clickable chips from `suggested_options[]` (used for dynamic clarification).
8. **Learning Progress Panel:** Poll or refresh `GET /api/v1/progress/{session_id}` after turns.
9. **Voice Controls:** Start/Stop Mic, Stop/Interrupt Speaking (`{"type":"interrupt"}`), Reset Session (`POST /api/v1/tutor/session/{id}/reset`).
10. **Responsive Layouts:** Support desktop, tablet, and mobile viewports.

## 3. Environment Configuration for Frontend
- `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8005`)
- `NEXT_PUBLIC_WS_BASE_URL` (default `ws://127.0.0.1:8005`)
