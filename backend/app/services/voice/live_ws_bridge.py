"""Bidirectional Live WebSocket Bridge for Amazon Nova Sonic (Step 08.1).

Connects FastAPI `/api/v1/ws/voice/{session_id}` directly to `AmazonNovaSonicDriver`
while preserving:
- Mandatory PostgreSQL persistent live reservation before any stream opens
- 12 allow-listed RAG tool calls (zero unrestricted SQL or invented specs)
- English (`en-IN`, matthew/tiffany) & Hindi (`hi-IN`, kiara/arjun) locales
- Bounded memory, rate limiting, duplicate/stale event filtering
- Hard session timeout enforcement (180 s default)
- Guaranteed cancellation of async tasks & reservation finalization on exit
- Zero changes to existing MockTutorVoiceDriver offline mode
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
from collections import deque
from typing import Any, Callable, Dict, List, Optional

from fastapi import WebSocket, WebSocketDisconnect

from app.core.config import settings
from app.services.tutor.tools import TOOL_REGISTRY
from app.services.tutor.transcript_crypto import add_conversation_message
from app.services.voice.base import AudioFormat, VoiceDriver, VoiceEventType
from app.services.voice.languages import UNIFIED_MULTILINGUAL_VOICE_ID, resolve_language
from app.services.voice.persistent_safeguards import (
    DEFAULT_RUN_ID,
    LiveSafeguardError,
    authorize_and_reserve_live_session,
    finalize_live_session,
    mark_session_active,
)
from app.services.voice.tutor_tool_bridge import execute_nova_tool_call

logger = logging.getLogger("live_ws_bridge")

MAX_WS_MESSAGE_BYTES = 16_384
MAX_WS_CONTROL_MSGS_PER_10S = 60
MAX_WS_AUDIO_FRAMES_PER_10S = 600
MAX_PCM_CHUNK_BYTES = 32_768
MAX_SEEN_EVENT_IDS = 256


def build_tutor_tool_specs() -> List[Dict[str, Any]]:
    """Builds minimal Nova Sonic tool specifications for the 12 allow-listed RAG tools."""
    descriptions = {
        "get_available_products": "List available products in order (TMS, TAS, TA).",
        "get_product_topics": "List available technical topics for a product code.",
        "get_topic_details": "Get Do's, Don'ts, or technical instructions for a product topic.",
        "get_maintenance_schedule": "Get preventive maintenance schedule or checklist items.",
        "get_torque_specification": "Get exact tightening torque specifications.",
        "get_part_information": "Get parts list and descriptions for a product.",
        "get_warranty_details": "Get warranty coverage, terms, and exclusions.",
        "search_service_centres": "Search authorised service centres by city or region.",
        "search_technical_knowledge": "Run Hybrid RAG search across technical handbook chunks.",
        "get_related_source_information": "Get printed page and PDF source citations.",
        "get_training_question": "Fetch an assessment question grounded in the handbook.",
        "evaluate_training_answer": "Evaluate a learner's answer to an active assessment question.",
    }
    return [
        {
            "toolSpec": {
                "name": name,
                "description": descriptions.get(name, f"Execute validated tutor tool {name}."),
                "inputSchema": {"json": {"type": "object", "properties": {}, "additionalProperties": True}},
            }
        }
        for name in TOOL_REGISTRY.keys()
    ]


def build_tutor_preamble(language_locale: str) -> str:
    if language_locale.lower().startswith("hi"):
        return (
            "आप एक तकनीकी AI ट्यूटर हैं। हमेशा केवल अधिकृत टूल कॉल से प्राप्त जानकारी के आधार पर उत्तर दें। "
            "कभी भी टॉर्क, वारंटी या मेंटेनेंस मान अपनी ओर से न गढ़ें। उत्तर संक्षिप्त, स्पष्ट और स्वाभाविक हिंदी में दें।"
        )
    return (
        "You are a technical AI voice tutor. Always answer grounded strictly in the authorized "
        "RAG retrieval tools provided. Never fabricate torque values, maintenance intervals, "
        "or warranty specifications. Keep spoken responses clear, accurate, and concise."
    )


async def run_live_nova_sonic_session(
    websocket: WebSocket,
    session_id: str,
    driver: VoiceDriver,
    session_factory: Callable[[], Any],
    *,
    initial_language: str = "en-IN",
    max_duration_seconds: Optional[int] = None,
    require_env_flags: bool = True,
) -> Dict[str, Any]:
    """Runs one complete bidirectional live Nova Sonic WebSocket session.

    Returns a summary dict for telemetry/testing (never contains credentials).
    """
    lang_cfg = resolve_language(initial_language)
    max_dur = int(max_duration_seconds or getattr(settings, "MAX_LIVE_SESSION_SECONDS", 180))
    reservation = None
    driver_started = False
    summary: Dict[str, Any] = {
        "session_id": session_id,
        "provider": driver.provider_name,
        "model_id": driver.model_id,
        "language": lang_cfg.locale,
        "audio_chunks_in": 0,
        "audio_chunks_out": 0,
        "tool_calls": 0,
        "transcripts_emitted": 0,
        "interruptions": 0,
        "errors": 0,
        "end_reason": "normal",
    }

    # 1. Mandatory persistent reservation BEFORE opening any remote stream
    policy_mode = str(getattr(settings, "VOICE_POLICY_MODE", "acceptance")).strip().lower()
    use_continuous = policy_mode == "continuous"
    if use_continuous:
        from app.services.voice.operating_policy import OperatingPolicyConfig, OperatingPolicyError
        from app.services.voice.persistent_operating_policy import PersistentOperatingPolicy
        op_policy = PersistentOperatingPolicy(
            OperatingPolicyConfig(
                enabled=bool(getattr(settings, "OPERATING_POLICY_ENABLED", False)),
                max_concurrent_sessions=int(getattr(settings, "OPERATING_MAX_CONCURRENT_SESSIONS", 5)),
                max_session_duration_seconds=int(getattr(settings, "OPERATING_MAX_SESSION_SECONDS", 300)),
                idle_timeout_seconds=int(getattr(settings, "OPERATING_IDLE_TIMEOUT_SECONDS", 60)),
                daily_budget_usd=float(getattr(settings, "OPERATING_DAILY_BUDGET_USD", 0.50)),
                monthly_budget_usd=float(getattr(settings, "OPERATING_MONTHLY_BUDGET_USD", 5.00)),
                max_auto_retries=0,
            )
        )
        db_op = session_factory()
        try:
            op_policy.reserve(db_op, session_id, requested_duration_seconds=max_dur)
        except OperatingPolicyError as exc:
            summary["errors"] += 1
            summary["end_reason"] = "operating_policy_rejected"
            await websocket.send_json({"event": "error", "session_id": session_id, "message": str(exc)})
            await websocket.close(code=1008, reason="Operating policy rejected")
            return summary
        finally:
            db_op.close()
    else:
        db_res = session_factory()
        try:
            reservation = authorize_and_reserve_live_session(
                db_res,
                session_id=session_id,
                run_id=os.environ.get("LIVE_ACCEPTANCE_RUN_ID") or DEFAULT_RUN_ID,
                require_env_flags=require_env_flags,
            )
        except LiveSafeguardError as exc:
            summary["errors"] += 1
            summary["end_reason"] = "safeguard_rejected"
            await websocket.send_json({"event": "error", "session_id": session_id, "message": str(exc)})
            await websocket.close(code=1008, reason="Live session safeguard rejected")
            return summary
        finally:
            db_res.close()

    paused = False
    muted = False
    greeting_triggered = False
    started_at = time.monotonic()
    seen_ids: deque[str] = deque(maxlen=MAX_SEEN_EVENT_IDS)
    seen_set: set[str] = set()
    control_ts: deque[float] = deque(maxlen=MAX_WS_CONTROL_MSGS_PER_10S + 5)
    audio_ts: deque[float] = deque(maxlen=MAX_WS_AUDIO_FRAMES_PER_10S + 5)
    stop_event = asyncio.Event()

    def _is_duplicate(event_id: str) -> bool:
        if not event_id:
            return False
        if event_id in seen_set:
            return True
        if len(seen_ids) >= MAX_SEEN_EVENT_IDS:
            old = seen_ids.popleft()
            seen_set.discard(old)
        seen_ids.append(event_id)
        seen_set.add(event_id)
        return False

    def _persist_final(role: str, content: str) -> None:
        if not content.strip():
            return
        db_p = session_factory()
        try:
            from app.models.tutor import Conversation

            conv = db_p.query(Conversation).filter(Conversation.session_id == session_id).first()
            if not conv:
                conv = Conversation(session_id=session_id, language=lang_cfg.locale, mode="guided")
                db_p.add(conv)
                db_p.flush()
            add_conversation_message(db_p, conversation_id=conv.id, role=role, content=content)
            db_p.commit()
        except Exception:
            db_p.rollback()
            logger.exception("Failed persisting live transcript turn for %s", session_id)
        finally:
            db_p.close()

    async def _downstream_loop() -> None:
        try:
            async for ev in driver.receive_events(session_id):
                if stop_event.is_set():
                    break
                etype = ev.event_type
                ev_id = str(ev.data.get("event_id", "")) if ev.data else ""
                if ev_id and _is_duplicate(ev_id):
                    continue

                if etype == VoiceEventType.AUDIO_OUTPUT and ev.audio_payload:
                    if not paused and ev.audio_payload.audio_bytes:
                        summary["audio_chunks_out"] += 1
                        await websocket.send_json(
                            {
                                "event": "audio_output",
                                "session_id": session_id,
                                "sample_rate": ev.audio_payload.sample_rate,
                                "format": ev.audio_payload.format,
                                "audio_source": "nova_sonic_live",
                                "audio_b64": base64.b64encode(ev.audio_payload.audio_bytes).decode("ascii"),
                            }
                        )
                elif etype == VoiceEventType.TRANSCRIPT_DELTA and ev.transcript_payload:
                    tp = ev.transcript_payload
                    summary["transcripts_emitted"] += 1
                    out_ev = "user_transcript" if tp.role == "user" else "assistant_response"
                    await websocket.send_json(
                        {
                            "event": out_ev,
                            "session_id": session_id,
                            "role": tp.role,
                            "text": tp.delta,
                            "answer": tp.delta if tp.role == "assistant" else None,
                            "is_final": tp.is_final,
                            "turn_id": tp.turn_id,
                            "partial_turn": bool((ev.data or {}).get("partial_turn", False)),
                            "turn_complete": bool((ev.data or {}).get("turn_complete", False)),
                            "language": lang_cfg.locale,
                        }
                    )
                    if tp.is_final:
                        _persist_final(tp.role, tp.delta)
                elif etype == VoiceEventType.TOOL_USE_REQUEST and ev.tool_request_payload:
                    tr = ev.tool_request_payload
                    summary["tool_calls"] += 1
                    db_t = session_factory()
                    try:
                        res = execute_nova_tool_call(db_t, tr.tool_name, tr.arguments)
                    finally:
                        db_t.close()
                    await driver.send_tool_result(
                        session_id=session_id,
                        tool_use_id=tr.tool_use_id,
                        result=res,
                        is_error=bool(res.get("is_error", False)),
                    )
                elif etype == VoiceEventType.SESSION_WARNING and (ev.data or {}).get("turn_boundary") == "audio_end_turn":
                    await websocket.send_json(
                        {
                            "event": "turn_audio_complete",
                            "session_id": session_id,
                            "turn_id": ev.data.get("turn_id"),
                            "stop_reason": ev.data.get("stop_reason"),
                        }
                    )
                elif etype == VoiceEventType.INTERRUPTED:
                    summary["interruptions"] += 1
                    await websocket.send_json({"event": "interrupted", "session_id": session_id})
                elif etype == VoiceEventType.ERROR:
                    summary["errors"] += 1
                    summary["end_reason"] = "driver_error"
                    await websocket.send_json(
                        {
                            "event": "error",
                            "session_id": session_id,
                            "message": str(ev.data.get("message", "Voice stream error.")),
                        }
                    )
                    stop_event.set()
                    break
                elif etype in (VoiceEventType.SESSION_ENDED, VoiceEventType.SESSION_COMPLETED):
                    summary["end_reason"] = "driver_ended"
                    await websocket.send_json({"event": "session_ended", "session_id": session_id})
                    stop_event.set()
                    break
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            summary["errors"] += 1
            summary["end_reason"] = "downstream_exception"
            logger.exception("Downstream Nova Sonic loop failed for %s: %s", session_id, exc)
            try:
                await websocket.send_json({"event": "error", "session_id": session_id, "message": str(exc)})
            except Exception:
                pass
            stop_event.set()

    async def _upstream_loop() -> None:
        nonlocal paused, muted, lang_cfg, greeting_triggered
        try:
            while not stop_event.is_set():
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
                now_mono = time.monotonic()

                if ev_type in ("audio_input", "audio_chunk"):
                    while audio_ts and (now_mono - audio_ts[0]) > 10.0:
                        audio_ts.popleft()
                    if len(audio_ts) >= MAX_WS_AUDIO_FRAMES_PER_10S:
                        await websocket.send_json({"event": "error", "message": "Audio rate limit exceeded."})
                        continue
                    audio_ts.append(now_mono)
                    if muted or paused:
                        await websocket.send_json({"event": "audio_ack", "session_id": session_id, "dropped": True})
                        continue
                    b64 = str(msg.get("audio_b64", ""))
                    if not b64:
                        await websocket.send_json({"event": "error", "message": "Missing audio_b64 payload."})
                        continue
                    try:
                        pcm_bytes = base64.b64decode(b64, validate=True)
                    except Exception:
                        await websocket.send_json({"event": "error", "message": "Invalid base64 audio payload."})
                        continue
                    if len(pcm_bytes) > MAX_PCM_CHUNK_BYTES:
                        await websocket.send_json({"event": "error", "message": "Audio chunk exceeds maximum size."})
                        continue
                    await driver.send_audio_chunk(session_id, pcm_bytes)
                    summary["audio_chunks_in"] += 1
                    await websocket.send_json({"event": "audio_ack", "session_id": session_id})
                    continue

                while control_ts and (now_mono - control_ts[0]) > 10.0:
                    control_ts.popleft()
                if len(control_ts) >= MAX_WS_CONTROL_MSGS_PER_10S:
                    await websocket.send_json({"event": "error", "message": "Control rate limit exceeded."})
                    continue
                control_ts.append(now_mono)

                if ev_type == "ping":
                    await websocket.send_json({"event": "pong", "session_id": session_id})
                elif ev_type == "set_language":
                    lang_cfg = resolve_language(msg.get("language"))
                    summary["language"] = lang_cfg.locale
                    summary["voice_id"] = UNIFIED_MULTILINGUAL_VOICE_ID
                    await websocket.send_json(
                        {
                            "event": "language_changed",
                            "session_id": session_id,
                            "language": lang_cfg.locale,
                            "voice_id": UNIFIED_MULTILINGUAL_VOICE_ID,
                            "greeting": lang_cfg.greeting,
                        }
                    )
                elif ev_type == "mute":
                    muted = bool(msg.get("muted", True))
                    await websocket.send_json({"event": "mute_changed", "session_id": session_id, "muted": muted})
                elif ev_type == "pause":
                    paused = bool(msg.get("paused", True))
                    await websocket.send_json({"event": "pause_changed", "session_id": session_id, "paused": paused})
                elif ev_type == "resume":
                    paused = False
                    await websocket.send_json({"event": "pause_changed", "session_id": session_id, "paused": False})
                elif ev_type == "trigger_greeting":
                    if greeting_triggered:
                        continue
                    greeting_triggered = True
                    opening_prompt = (
                        "Start the session now by speaking this exact introduction aloud in English, "
                        "without reading any instructions: "
                        "Welcome to JAI AI Technical Voice Tutor. I'm your virtual technical trainer. "
                        "Today, we can learn about Trailer Mechanical Suspension, Trailer Air Suspension, "
                        "or Trailer Axle. Which product would you like to explore?"
                    )
                    # echo=False prevents internal instruction from appearing in the learner's "You" bubble
                    try:
                        await driver.send_text_input(session_id, opening_prompt, echo=False)
                    except TypeError:
                        await driver.send_text_input(session_id, opening_prompt)
                elif ev_type == "interrupt":
                    summary["interruptions"] += 1
                    await driver.interrupt(session_id)
                    await websocket.send_json({"event": "interrupted", "session_id": session_id})
                elif ev_type in ("text_input", "user_transcript"):
                    text_in = str(msg.get("text", "")).strip()
                    if not text_in:
                        continue
                    echo_flag = bool(msg.get("echo", True))
                    await websocket.send_json({"event": "thinking", "session_id": session_id})
                    try:
                        await driver.send_text_input(session_id, text_in, echo=echo_flag)
                    except TypeError:
                        await driver.send_text_input(session_id, text_in)
                elif ev_type == "end_session":
                    summary["end_reason"] = "client_ended"
                    await websocket.send_json({"event": "session_ended", "session_id": session_id})
                    stop_event.set()
                    break
        except WebSocketDisconnect:
            summary["end_reason"] = "ws_disconnect"
            stop_event.set()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            summary["errors"] += 1
            summary["end_reason"] = "upstream_exception"
            logger.exception("Upstream live WS loop failed for %s: %s", session_id, exc)
            stop_event.set()

    downstream_task: Optional[asyncio.Task] = None
    upstream_task: Optional[asyncio.Task] = None
    final_status = "completed"
    error_reason: Optional[str] = None

    try:
        await driver.start_session(
            session_id=session_id,
            prompt_preamble=build_tutor_preamble(lang_cfg.locale),
            tools=build_tutor_tool_specs(),
            audio_format=AudioFormat.PCM_24KHZ_16BIT_MONO,
            max_duration=max_dur,
            voice_id=UNIFIED_MULTILINGUAL_VOICE_ID,
            language=lang_cfg.provider_locale,
        )
        driver_started = True

        if not use_continuous:
            db_act = session_factory()
            try:
                mark_session_active(db_act, session_id)
            finally:
                db_act.close()

        downstream_task = asyncio.create_task(_downstream_loop())
        upstream_task = asyncio.create_task(_upstream_loop())
        stopper = asyncio.create_task(stop_event.wait())
        _done, pending = await asyncio.wait(
            {downstream_task, upstream_task, stopper},
            timeout=max_dur,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if not stop_event.is_set() and not _done:
            summary["end_reason"] = "timeout"
            final_status = "timeout"
            error_reason = f"Exceeded max session duration ({max_dur}s)"
            try:
                await websocket.send_json({"event": "error", "session_id": session_id, "message": error_reason})
            except Exception:
                pass
        for t in pending:
            t.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        if summary["errors"] > 0 and final_status == "completed":
            final_status = "failed"
            error_reason = summary["end_reason"]
    except Exception as exc:
        summary["errors"] += 1
        summary["end_reason"] = "start_failed"
        final_status = "failed"
        error_reason = str(exc)
        try:
            await websocket.send_json({"event": "error", "session_id": session_id, "message": str(exc)})
        except Exception:
            pass
    finally:
        stop_event.set()
        for t in (downstream_task, upstream_task):
            if t and not t.done():
                t.cancel()
        if driver_started:
            try:
                await driver.end_session(session_id)
            except Exception:
                logger.debug("Ignoring error during driver.end_session(%s)", session_id, exc_info=True)
        consumed_s = max(0.0, time.monotonic() - started_at)
        summary["duration_s"] = round(consumed_s, 3)
        if use_continuous:
            db_op_fin = session_factory()
            try:
                op_policy.finalize(db_op_fin, session_id, status=final_status)
            except Exception:
                logger.exception("Failed finalizing persistent operating policy session %s", session_id)
            finally:
                db_op_fin.close()
        else:
            db_fin = session_factory()
            try:
                finalize_live_session(
                    db_fin,
                    session_id=session_id,
                    status=final_status,
                    duration_seconds=consumed_s,
                    error_message=error_reason,
                )
            except Exception:
                logger.exception("Failed finalizing persistent safeguard session %s", session_id)
            finally:
                db_fin.close()

    return summary
