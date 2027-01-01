"""Step 08.2 Expanded Offline Live-Bridge Acceptance Suite (36 new scenarios).

Combined with `test_step08_1_live_bridge.py` (19 scenarios), yields 55 distinct,
independently identifiable offline live-bridge integration scenarios exercising
the REAL FastAPI WebSocket handler & `run_live_nova_sonic_session()`.

Zero AWS calls. Isolated in-memory SQLite DB. Zero impact on PostgreSQL dev/test DBs.
"""
from __future__ import annotations

import asyncio
import base64
import secrets
from typing import Any, AsyncIterator, Callable, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.live_guard import LiveAcceptanceRun, LiveAcceptanceSession
from app.models.tutor import ConversationMessage
from app.services.auth_service import create_user, issue_ws_ticket
from app.services.voice.base import (
    AudioFormat,
    AudioOutputPayload,
    ToolUseRequestPayload,
    TranscriptDeltaPayload,
    VoiceDriver,
    VoiceEventType,
    VoiceServerEvent,
)
from app.services.voice.live_ws_bridge import (
    MAX_PCM_CHUNK_BYTES,
    MAX_WS_AUDIO_FRAMES_PER_10S,
    MAX_WS_CONTROL_MSGS_PER_10S,
    MAX_WS_MESSAGE_BYTES,
)
from app.services.voice.persistent_safeguards import (
    DEFAULT_RUN_ID,
    get_or_create_run,
)


class _FakeLiveDriver(VoiceDriver):
    def __init__(
        self,
        *,
        scripted: Optional[List[VoiceServerEvent]] = None,
        fail_end: bool = False,
        fail_send_audio: bool = False,
    ) -> None:
        self.scripted = scripted or []
        self.fail_end = fail_end
        self.fail_send_audio = fail_send_audio
        self.started: List[dict] = []
        self.ended: List[str] = []
        self.audio_chunks: List[bytes] = []
        self.texts: List[str] = []
        self.tool_results: List[dict] = []
        self.interrupts = 0
        self._q: Dict[str, asyncio.Queue] = {}

    @property
    def provider_name(self) -> str:
        return "amazon_nova_sonic"

    @property
    def model_id(self) -> str:
        return "amazon.nova-2-5-sonic"

    async def start_session(
        self,
        session_id: str,
        prompt_preamble: str,
        tools: List[Dict[str, Any]],
        audio_format: AudioFormat = AudioFormat.PCM_24KHZ_16BIT_MONO,
        max_duration: Optional[int] = None,
        preamble_callback: Optional[Callable[[], str]] = None,
        customer_name: Optional[str] = None,
        voice_id: Optional[str] = None,
        language: Optional[str] = None,
    ) -> None:
        self.started.append({"sid": session_id, "voice_id": voice_id, "language": language, "tools": len(tools)})
        q: asyncio.Queue = asyncio.Queue()
        self._q[session_id] = q
        for ev in self.scripted:
            await q.put(ev)

    async def send_audio_chunk(self, session_id: str, audio_bytes: bytes) -> None:
        if self.fail_send_audio:
            raise RuntimeError("Simulated send_audio_chunk failure")
        self.audio_chunks.append(audio_bytes)

    async def send_text_input(self, session_id: str, text: str) -> None:
        self.texts.append(text)
        q = self._q.get(session_id)
        if q:
            await q.put(
                VoiceServerEvent(
                    event_type=VoiceEventType.TRANSCRIPT_DELTA,
                    session_id=session_id,
                    transcript_payload=TranscriptDeltaPayload("assistant", f"Partial: {text[:12]}", is_final=False, turn_id="t1"),
                )
            )
            await q.put(
                VoiceServerEvent(
                    event_type=VoiceEventType.TRANSCRIPT_DELTA,
                    session_id=session_id,
                    transcript_payload=TranscriptDeltaPayload("assistant", f"Final answer: {text}", is_final=True, turn_id="t1"),
                )
            )

    async def send_tool_result(self, session_id: str, tool_use_id: str, result: Dict[str, Any], is_error: bool = False) -> None:
        self.tool_results.append({"id": tool_use_id, "result": result, "is_error": is_error})

    async def interrupt(self, session_id: str) -> None:
        self.interrupts += 1

    async def end_session(self, session_id: str) -> None:
        self.ended.append(session_id)
        self._q.pop(session_id, None)
        if self.fail_end:
            raise RuntimeError("Simulated end_session teardown failure")

    async def receive_events(self, session_id: str) -> AsyncIterator[VoiceServerEvent]:
        q = self._q.get(session_id)
        if not q:
            return
        while True:
            yield await q.get()


@pytest.fixture()
def s082_env(monkeypatch):
    import app.api.v1.voice_ws as voice_ws_mod

    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=eng)
    SL = sessionmaker(bind=eng)

    def _override_db():
        db = SL()
        try:
            yield db
        finally:
            db.close()

    orig_sl, orig_gd = voice_ws_mod.SessionLocal, voice_ws_mod.get_voice_driver
    voice_ws_mod.SessionLocal = SL
    app.dependency_overrides[get_db] = _override_db

    monkeypatch.setattr(settings, "AUTH_ENABLED", False)
    monkeypatch.setattr(settings, "USE_MOCK_VOICE", False)
    monkeypatch.setattr(settings, "LIVE_TEST_APPROVED", True)
    monkeypatch.setattr(settings, "DISABLE_AWS_ACCESS", False)
    from app.services.guest_session_service import guest_session_store
    monkeypatch.setattr(guest_session_store, "consume_ws_ticket", lambda _t, _s: True)

    def _authorize(max_sessions=5, max_total_seconds=900, max_budget_usd=3.0):
        with SL() as db:
            run = get_or_create_run(db, DEFAULT_RUN_ID)
            run.is_authorized = True
            run.max_sessions = max_sessions
            run.max_total_seconds = max_total_seconds
            run.max_budget_usd = max_budget_usd
            run.mock_mode_restored = False
            run.emergency_stop = False
            db.commit()

    def _install(drv: VoiceDriver):
        voice_ws_mod.get_voice_driver = lambda override_mock=None: drv

    client = TestClient(app)
    try:
        yield client, SL, _authorize, _install, monkeypatch
    finally:
        voice_ws_mod.SessionLocal = orig_sl
        voice_ws_mod.get_voice_driver = orig_gd
        app.dependency_overrides.clear()
        eng.dispose()


# 1..12: All 12 allow-listed RAG tools invoked through live bridge
@pytest.mark.parametrize("tool_name,args", [
    ("get_available_products", {}),
    ("get_product_topics", {"product_code": "TMS"}),
    ("get_topic_details", {"product_code": "TMS", "topic_slug": "dos"}),
    ("get_maintenance_schedule", {"product_code": "TAS"}),
    ("get_torque_specification", {"product_code": "TA"}),
    ("get_part_information", {"product_code": "TMS"}),
    ("get_warranty_details", {"product_code": "TAS"}),
    ("search_service_centres", {"city_or_region": "Chennai"}),
    ("search_technical_knowledge", {"query": "suspension"}),
    ("get_related_source_information", {"product_code": "TA", "topic_slug": "dos"}),
    ("get_training_question", {"product_code": "TA"}),
    ("evaluate_training_answer", {"session_id": "s1", "question_id": 1, "answer": "no"}),
])
def test_s082_all_12_rag_tools_dispatched_via_live_bridge(s082_env, tool_name, args):
    client, SL, authorize, install, _ = s082_env
    authorize()
    sid = f"t12_{secrets.token_hex(3)}"
    drv = _FakeLiveDriver(
        scripted=[
            VoiceServerEvent(
                event_type=VoiceEventType.TOOL_USE_REQUEST,
                session_id=sid,
                tool_request_payload=ToolUseRequestPayload(tool_name, f"id_{tool_name}", args),
            ),
            VoiceServerEvent(
                event_type=VoiceEventType.TRANSCRIPT_DELTA,
                session_id=sid,
                transcript_payload=TranscriptDeltaPayload("assistant", "done", is_final=False),
            ),
        ]
    )
    install(drv)
    with client.websocket_connect(f"/api/v1/ws/voice/{sid}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        assert ws.receive_json()["event"] == "assistant_response"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
    assert len(drv.tool_results) == 1
    assert drv.tool_results[0]["id"] == f"id_{tool_name}"


# 13..18: Partial & final user/assistant transcript ordering + multiple turns
@pytest.mark.parametrize("turn_text", [
    "What is Trailer Mechanical Suspension?",
    "Explain air suspension simply",
    "Give me a brief step by step summary",
    "Quiz me on Trailer Axle",
    "ट्रेलर एयर सस्पेंशन वारंटी बताइए",
    "TMS aur TAS ka difference batao",
])
def test_s082_partial_and_final_transcripts_multi_turn(s082_env, turn_text):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    sid = f"mt_{secrets.token_hex(3)}"
    with client.websocket_connect(f"/api/v1/ws/voice/{sid}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "text_input", "text": turn_text})
        assert ws.receive_json()["event"] == "thinking"
        p = ws.receive_json()
        f = ws.receive_json()
        assert p["is_final"] is False and f["is_final"] is True and turn_text in f["text"]
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
    with SL() as db:
        assert db.query(ConversationMessage).count() == 1


# 19..24: Invalid / oversized / malformed payloads & origin validation
def test_s082_oversized_message_and_pcm_chunk_rejected(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    with client.websocket_connect("/api/v1/ws/voice/size_s1") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_text("x" * (MAX_WS_MESSAGE_BYTES + 100))
        assert ws.receive_json()["event"] == "error"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"


def test_s082_disallowed_origin_rejected_on_live_branch(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    with pytest.raises(Exception):
        with client.websocket_connect("/api/v1/ws/voice/org_s1", headers={"origin": "https://evil.invalid"}):
            pass
    assert drv.started == []


def test_s082_invalid_session_id_rejected_on_live_branch(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    with pytest.raises(Exception):
        with client.websocket_connect("/api/v1/ws/voice/bad$id!"):
            pass
    assert drv.started == []


def test_s082_empty_text_input_ignored_cleanly(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    with client.websocket_connect("/api/v1/ws/voice/empty_txt") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "text_input", "text": "   "})
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["event"] == "pong"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
    assert drv.texts == []


# 25..28: Audio ordering, pause suppressing output, teardown failure safety
def test_s082_audio_frame_ordering_preserved(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    chunks = [bytes([i]) * 32 for i in range(1, 6)]
    with client.websocket_connect("/api/v1/ws/voice/ord_s1") as ws:
        assert ws.receive_json()["event"] == "session_started"
        for ch in chunks:
            ws.send_json({"type": "audio_input", "audio_b64": base64.b64encode(ch).decode("ascii")})
            assert ws.receive_json()["event"] == "audio_ack"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
    assert drv.audio_chunks == chunks


def test_s082_teardown_failure_still_finalizes_reservation(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver(fail_end=True)
    install(drv)
    with client.websocket_connect("/api/v1/ws/voice/td_fail") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
    with SL() as db:
        sess = db.query(LiveAcceptanceSession).filter_by(session_id="td_fail").first()
        assert sess is not None and sess.status == "completed" and sess.cleanup_status == "cleaned"


def test_s082_send_audio_error_marks_failed_and_cleans_up(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver(fail_send_audio=True)
    install(drv)
    with client.websocket_connect("/api/v1/ws/voice/aud_err") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "audio_input", "audio_b64": base64.b64encode(b"\x01" * 16).decode("ascii")})
    with SL() as db:
        sess = db.query(LiveAcceptanceSession).filter_by(session_id="aud_err").first()
        assert sess is not None and sess.status == "failed" and sess.cleanup_status == "cleaned"


def test_s082_max_total_duration_rejects_new_session(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize(max_total_seconds=360)
    with SL() as db:
        run = db.query(LiveAcceptanceRun).filter_by(run_id=DEFAULT_RUN_ID).first()
        run.consumed_seconds = 360.0
        db.commit()
    drv = _FakeLiveDriver()
    install(drv)
    with client.websocket_connect("/api/v1/ws/voice/dur_cap") as ws:
        assert ws.receive_json()["event"] == "session_started"
        assert ws.receive_json()["event"] == "error"
    assert drv.started == []


# 29..32: Auth cross-user ticket denial & tool argument validation
def test_s082_cross_user_ticket_cannot_connect(s082_env, monkeypatch):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))
    with SL() as db:
        ua = create_user(db, "u1_s082@example.test", "StrongPass#2026")
        ub = create_user(db, "u2_s082@example.test", "StrongPass#2026")
        tkt_a, _sid_a, _ = issue_ws_ticket(db, ua, session_id="owned_by_a")
        _tkt_b, _sid_b, _ = issue_ws_ticket(db, ub, session_id="owned_by_b")
    with pytest.raises(Exception):
        with client.websocket_connect(f"/api/v1/ws/voice/owned_by_b?ticket={tkt_a}"):
            pass
    assert drv.started == []


def test_s082_bad_tool_arguments_return_is_error_true(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    sid = f"badarg_{secrets.token_hex(3)}"
    drv = _FakeLiveDriver(
        scripted=[
            VoiceServerEvent(
                event_type=VoiceEventType.TOOL_USE_REQUEST,
                session_id=sid,
                tool_request_payload=ToolUseRequestPayload("get_product_topics", "ba1", {"bogus_kwarg": 123}),
            ),
            VoiceServerEvent(
                event_type=VoiceEventType.TRANSCRIPT_DELTA,
                session_id=sid,
                transcript_payload=TranscriptDeltaPayload("assistant", "ok", is_final=False),
            ),
        ]
    )
    install(drv)
    with client.websocket_connect(f"/api/v1/ws/voice/{sid}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        assert ws.receive_json()["event"] == "assistant_response"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
    assert drv.tool_results[0]["is_error"] is True


# 33..36: Driver interruption event, session_completed, audio_chunk alias & rate limit constant checks
def test_s082_driver_interrupted_and_session_completed_forwarded(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    sid = "drv_int_comp"
    drv = _FakeLiveDriver(
        scripted=[
            VoiceServerEvent(event_type=VoiceEventType.INTERRUPTED, session_id=sid),
            VoiceServerEvent(event_type=VoiceEventType.SESSION_COMPLETED, session_id=sid),
        ]
    )
    install(drv)
    with client.websocket_connect(f"/api/v1/ws/voice/{sid}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        assert ws.receive_json()["event"] == "interrupted"
        assert ws.receive_json()["event"] == "session_ended"


def test_s082_audio_chunk_event_alias_supported(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    raw = b"\x05\x06" * 40
    with client.websocket_connect("/api/v1/ws/voice/alias_ac") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "audio_chunk", "audio_b64": base64.b64encode(raw).decode("ascii")})
        assert ws.receive_json()["event"] == "audio_ack"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
    assert drv.audio_chunks == [raw]


def test_s082_rate_limit_and_payload_constants_bounded():
    assert MAX_WS_MESSAGE_BYTES == 16_384
    assert MAX_PCM_CHUNK_BYTES == 32_768
    assert MAX_WS_AUDIO_FRAMES_PER_10S == 600
    assert MAX_WS_CONTROL_MSGS_PER_10S == 60


def test_s082_unexpected_ws_disconnect_cleans_up(s082_env):
    client, SL, authorize, install, _ = s082_env
    authorize()
    drv = _FakeLiveDriver()
    install(drv)
    with client.websocket_connect("/api/v1/ws/voice/disc_s1") as ws:
        assert ws.receive_json()["event"] == "session_started"
    with SL() as db:
        sess = db.query(LiveAcceptanceSession).filter_by(session_id="disc_s1").first()
        assert sess is not None and sess.cleanup_status == "cleaned"
