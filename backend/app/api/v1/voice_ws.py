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
import os
import re
import time
from collections import deque
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

MAX_WS_MESSAGE_BYTES = 16_384
MAX_WS_CONTROL_MSGS_PER_10S = 60
MAX_WS_AUDIO_FRAMES_PER_10S = 600
SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{3,80}$")
_DEFAULT_ALLOWED_ORIGINS = {
    "http://localhost:3005",
    "http://127.0.0.1:3005",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
}


def _is_origin_allowed(origin: str | None) -> bool:
    if not origin:
        # Allow local CLI / test clients without Origin header
        return True
    env_raw = os.getenv("ALLOWED_WS_ORIGINS", "")
    allowed = (
        {o.strip().rstrip("/") for o in env_raw.split(",") if o.strip()}
        if env_raw.strip()
        else _DEFAULT_ALLOWED_ORIGINS
    )
    return origin.rstrip("/") in allowed

from app.db.session import SessionLocal
from app.services.tutor.engine import process_tutor_turn
from app.services.voice.factory import get_voice_driver
from app.services.voice.languages import resolve_language

logger = logging.getLogger("voice_ws")
router = APIRouter()


@router.websocket("/ws/voice/{session_id}")
async def voice_websocket(websocket: WebSocket, session_id: str):
    if not SESSION_ID_RE.match(session_id):
        await websocket.close(code=1008, reason="Invalid session_id format")
        return
    origin = websocket.headers.get("origin")
    if not _is_origin_allowed(origin):
        await websocket.close(code=1008, reason="Disallowed WebSocket origin")
        return

    # Step 07: Enforce single-use ticket & session ownership when AUTH_ENABLED=true
    from app.core.config import settings
    auth_user_id: int | None = None
    if settings.AUTH_ENABLED:
        ticket = websocket.query_params.get("ticket", "")
        db_auth = SessionLocal()
        try:
            from app.services.auth_service import consume_ws_ticket
            authed_user = consume_ws_ticket(db_auth, ticket, session_id)
            if not authed_user:
                await websocket.close(code=1008, reason="Unauthorized WebSocket ticket")
                return
            auth_user_id = authed_user.id
        finally:
            db_auth.close()
    elif session_id.startswith("guest_"):
        # Enforce server-issued single-use WS tickets for guest sessions even when AUTH_ENABLED=false
        ticket = websocket.query_params.get("ticket", "")
        from app.services.guest_session_service import guest_session_store
        if not guest_session_store.consume_ws_ticket(ticket, session_id):
            await websocket.close(code=1008, reason="Unauthorized guest WebSocket ticket")
            return
    elif not settings.USE_MOCK_VOICE:
        # Defense-in-depth: never allow arbitrary non-guest session IDs to bypass ticket auth on paid live voice
        ticket = websocket.query_params.get("ticket", "")
        from app.services.guest_session_service import guest_session_store
        if not guest_session_store.consume_ws_ticket(ticket, session_id):
            await websocket.close(code=1008, reason="Live voice requires an authorized user or guest ticket")
            return

    await websocket.accept()
    try:
        driver = get_voice_driver()
    except (PermissionError, Exception) as exc:
        logger.warning("Voice driver initialization rejected for %s: %s", session_id, exc)
        try:
            await websocket.send_json(
                {
                    "event": "error",
                    "session_id": session_id,
                    "message": str(exc),
                }
            )
            await websocket.close(code=1008, reason="Voice driver unavailable")
        except Exception:
            pass
        return
    lang_cfg = resolve_language("en-IN")
    mode = "guided"
    control_timestamps: deque[float] = deque(maxlen=MAX_WS_CONTROL_MSGS_PER_10S + 5)
    audio_timestamps: deque[float] = deque(maxlen=MAX_WS_AUDIO_FRAMES_PER_10S + 5)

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

    # Step 08.1: Route non-mock live drivers through the full bidirectional Nova Sonic bridge.
    if driver.provider_name != "mock":
        from app.services.voice.live_ws_bridge import run_live_nova_sonic_session

        await run_live_nova_sonic_session(
            websocket=websocket,
            session_id=session_id,
            driver=driver,
            session_factory=SessionLocal,
            initial_language=lang_cfg.locale,
        )
        return

    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw.encode("utf-8")) > MAX_WS_MESSAGE_BYTES:
                await websocket.send_json({"event": "error", "message": "Payload exceeds maximum allowed size."})
                continue
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"event": "error", "message": "Malformed JSON payload."})
                continue
            if not isinstance(msg, dict):
                await websocket.send_json({"event": "error", "message": "Payload must be a JSON object."})
                continue
            ev_type = str(msg.get("type", "text_input"))

            # Separate sliding-window buckets: high-frequency audio frames vs control/text messages
            now_mono = time.monotonic()
            if ev_type in ("audio_input", "audio_chunk"):
                while audio_timestamps and (now_mono - audio_timestamps[0]) > 10.0:
                    audio_timestamps.popleft()
                if len(audio_timestamps) >= MAX_WS_AUDIO_FRAMES_PER_10S:
                    await websocket.send_json({"event": "error", "message": "Audio rate limit exceeded."})
                    continue
                audio_timestamps.append(now_mono)
                await websocket.send_json({"event": "audio_ack", "session_id": session_id})
                continue

            while control_timestamps and (now_mono - control_timestamps[0]) > 10.0:
                control_timestamps.popleft()
            if len(control_timestamps) >= MAX_WS_CONTROL_MSGS_PER_10S:
                await websocket.send_json({"event": "error", "message": "Control rate limit exceeded. Slow down."})
                continue
            control_timestamps.append(now_mono)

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

                # Emit real local speech PCM fixture when explicitly configured via
                # MOCK_SPEECH_FIXTURE_PCM (isolated offline acceptance); otherwise preserve
                # the existing 220 ms synthetic tone cue so all baseline tests stay unchanged.
                if driver.provider_name == "mock":
                    from pathlib import Path

                    fixture_path = os.getenv("MOCK_SPEECH_FIXTURE_PCM", "").strip()
                    pcm = b""
                    audio_source = "mock_tone"
                    if fixture_path and lang_cfg.locale.lower().startswith("en"):
                        fp = Path(fixture_path)
                        if fp.is_file():
                            pcm = fp.read_bytes()
                            audio_source = "local_sapi_en_fixture"
                    if not pcm:
                        pcm = driver.synthesize_tone_pcm(duration_ms=220, sample_rate=24000)
                    await websocket.send_json(
                        {
                            "event": "audio_output",
                            "session_id": session_id,
                            "sample_rate": 24000,
                            "format": "pcm_s16le",
                            "audio_source": audio_source,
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
