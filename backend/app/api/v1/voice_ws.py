"""Real-time Voice AI WebSocket Endpoint (Step 17).

Handles bidirectional JSON events & PCM audio metadata over /api/v1/ws/voice/{session_id}.
Supports:
- automatic greeting
- text & transcribed speech input
- language switching (en-IN / hi-IN)
- interruption / barge-in signal
- validated technical tutor responses + source references + suggested options
- mock synthetic 24kHz PCM audio confirmation payload
"""
from __future__ import annotations

import base64
import json
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.db.session import SessionLocal
from app.services.tutor.engine import process_tutor_turn
from app.services.voice.factory import get_voice_driver
from app.services.voice.languages import resolve_language

logger = logging.getLogger("voice_ws")
router = APIRouter()


@router.websocket("/ws/voice/{session_id}")
async def voice_websocket(websocket: WebSocket, session_id: str):
    await websocket.accept()
    driver = get_voice_driver()
    lang_cfg = resolve_language("en-IN")
    mode = "guided"

    await websocket.send_json(
        {
            "event": "session_started",
            "session_id": session_id,
            "driver": driver.provider_name,
            "model_id": driver.model_id,
            "language": lang_cfg.locale,
            "greeting": lang_cfg.greeting,
        }
    )

    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            ev_type = msg.get("type", "text_input")

            if ev_type == "ping":
                await websocket.send_json({"event": "pong", "session_id": session_id})
                continue

            if ev_type == "set_language":
                lang_cfg = resolve_language(msg.get("language"))
                await websocket.send_json(
                    {
                        "event": "language_changed",
                        "session_id": session_id,
                        "language": lang_cfg.locale,
                        "greeting": lang_cfg.greeting,
                    }
                )
                continue

            if ev_type == "set_mode":
                mode = msg.get("mode", "guided")
                await websocket.send_json({"event": "mode_changed", "session_id": session_id, "mode": mode})
                continue

            if ev_type == "interrupt":
                await websocket.send_json({"event": "interrupted", "session_id": session_id})
                continue

            if ev_type == "text_input" or ev_type == "user_transcript":
                text = str(msg.get("text", "")).strip()
                if not text:
                    continue
                if msg.get("language"):
                    lang_cfg = resolve_language(msg.get("language"))
                if msg.get("mode"):
                    mode = msg.get("mode")

                await websocket.send_json({"event": "thinking", "session_id": session_id})
                db = SessionLocal()
                try:
                    result = process_tutor_turn(
                        db,
                        session_id=session_id,
                        user_text=text,
                        language=lang_cfg.locale,
                        mode=mode,
                    )
                finally:
                    db.close()

                lang_cfg = resolve_language(result["language"])
                await websocket.send_json(
                    {
                        "event": "assistant_response",
                        "session_id": session_id,
                        **result,
                    }
                )

                # Emit lightweight mock PCM audio cue when running in offline mock mode
                if driver.provider_name == "mock":
                    pcm = driver.synthesize_tone_pcm(duration_ms=220, sample_rate=24000)
                    await websocket.send_json(
                        {
                            "event": "audio_output",
                            "session_id": session_id,
                            "sample_rate": 24000,
                            "format": "pcm_s16le",
                            "audio_b64": base64.b64encode(pcm).decode("ascii"),
                        }
                    )
                continue

            if ev_type == "end_session":
                await websocket.send_json({"event": "session_ended", "session_id": session_id})
                await websocket.close()
                break
    except WebSocketDisconnect:
        logger.info("Voice WS disconnected: %s", session_id)
    except Exception as exc:
        logger.exception("Voice WS error in %s: %s", session_id, exc)
        try:
            await websocket.send_json({"event": "error", "message": str(exc)})
        except Exception:
            pass
