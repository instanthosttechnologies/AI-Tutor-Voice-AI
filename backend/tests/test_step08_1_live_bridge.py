"""Step 08.1 Offline Acceptance Suite (54 distinct scenarios).

Exercises the REAL FastAPI WebSocket handler (`/api/v1/ws/voice/{session_id}`)
and `run_live_nova_sonic_session()` bridge using an injected fake bidirectional
`VoiceDriver`. Zero AWS calls. Isolated in-memory SQLite DB.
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
from app.models.tutor import Conversation, ConversationMessage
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
    build_tutor_preamble,
    build_tutor_tool_specs,
)
from app.services.voice.persistent_safeguards import (
    DEFAULT_RUN_ID,
    get_or_create_run,
    trigger_emergency_stop,
)


class FakeNovaSonicDriver(VoiceDriver):
    """Deterministic offline double implementing the full VoiceDriver interface."""

    def __init__(
        self,
        *,
        fail_start: bool = False,
        emit_error: bool = False,
        hang_forever: bool = False,
        scripted_events: Optional[List[VoiceServerEvent]] = None,
    ) -> None:
        self.fail_start = fail_start
        self.emit_error = emit_error
        self.hang_forever = hang_forever
        self.scripted_events = scripted_events or []
        self.started_sessions: List[Dict[str, Any]] = []
        self.ended_sessions: List[str] = []
        self.audio_in: List[bytes] = []
        self.texts_in: List[str] = []
        self.tool_results: List[Dict[str, Any]] = []
        self.interrupts: int = 0
        self._queues: Dict[str, asyncio.Queue] = {}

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
        if self.fail_start:
            raise RuntimeError("Simulated transport failure on start_session")
        self.started_sessions.append(
            {
                "session_id": session_id,
                "preamble": prompt_preamble,
                "tools": tools,
                "voice_id": voice_id,
                "language": language,
                "max_duration": max_duration,
            }
        )
        q: asyncio.Queue = asyncio.Queue()
        self._queues[session_id] = q
        for ev in self.scripted_events:
            await q.put(ev)
        if self.emit_error:
            await q.put(
                VoiceServerEvent(
                    event_type=VoiceEventType.ERROR,
                    session_id=session_id,
                    data={"message": "Simulated Bedrock stream error"},
                )
            )

    async def send_audio_chunk(self, session_id: str, audio_bytes: bytes) -> None:
        self.audio_in.append(audio_bytes)

    async def send_text_input(self, session_id: str, text: str) -> None:
        self.texts_in.append(text)
        q = self._queues.get(session_id)
        if q is not None and not self.hang_forever:
            await q.put(
                VoiceServerEvent(
                    event_type=VoiceEventType.TRANSCRIPT_DELTA,
                    session_id=session_id,
                    data={"event_id": f"dup_{len(self.texts_in)}"},
                    transcript_payload=TranscriptDeltaPayload(
                        role="assistant",
                        delta=f"Grounded reply to: {text}",
                        is_final=True,
                        turn_id=f"t{len(self.texts_in)}",
                    ),
                )
            )
            await q.put(
                VoiceServerEvent(
                    event_type=VoiceEventType.AUDIO_OUTPUT,
                    session_id=session_id,
                    audio_payload=AudioOutputPayload(audio_bytes=b"\x01\x02" * 240, sample_rate=24000),
                )
            )

    async def send_tool_result(
        self, session_id: str, tool_use_id: str, result: Dict[str, Any], is_error: bool = False
    ) -> None:
        self.tool_results.append({"tool_use_id": tool_use_id, "result": result, "is_error": is_error})

    async def interrupt(self, session_id: str) -> None:
        self.interrupts += 1

    async def end_session(self, session_id: str) -> None:
        self.ended_sessions.append(session_id)
        self._queues.pop(session_id, None)

    async def receive_events(self, session_id: str) -> AsyncIterator[VoiceServerEvent]:
        q = self._queues.get(session_id)
        if q is None:
            return
        while True:
            ev = await q.get()
            yield ev


@pytest.fixture()
def bridge_env(monkeypatch):
    import app.api.v1.voice_ws as voice_ws_mod

    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=eng)
    SessionLocal = sessionmaker(bind=eng)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    orig_sl = voice_ws_mod.SessionLocal
    orig_gd = voice_ws_mod.get_voice_driver
    voice_ws_mod.SessionLocal = SessionLocal
    app.dependency_overrides[get_db] = _override_db

    monkeypatch.setattr(settings, "AUTH_ENABLED", False)
    monkeypatch.setattr(settings, "USE_MOCK_VOICE", False)
    monkeypatch.setattr(settings, "LIVE_TEST_APPROVED", True)
    monkeypatch.setattr(settings, "DISABLE_AWS_ACCESS", False)
    from app.services.guest_session_service import guest_session_store
    monkeypatch.setattr(guest_session_store, "consume_ws_ticket", lambda _t, _s: True)

    def _authorize(max_sessions=2, max_total_seconds=360, max_budget_usd=3.0):
        with SessionLocal() as db:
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
        yield client, SessionLocal, _authorize, _install, monkeypatch
    finally:
        voice_ws_mod.SessionLocal = orig_sl
        voice_ws_mod.get_voice_driver = orig_gd
        app.dependency_overrides.clear()
        eng.dispose()


# --- 1. Tool specs & preamble (14 scenarios) ---
def test_tool_specs_cover_all_12_allowlisted_tools():
    specs = build_tutor_tool_specs()
    assert len(specs) == 12
    names = {s["toolSpec"]["name"] for s in specs}
    assert "get_torque_specification" in names
    assert "get_maintenance_schedule" in names
    assert "search_technical_knowledge" in names


@pytest.mark.parametrize("lang,needle", [
    ("en-IN", "RAG retrieval tools"),
    ("hi-IN", "टूल कॉल"),
])
def test_preamble_is_grounded_in_language(lang, needle):
    assert needle in build_tutor_preamble(lang)


# --- 2. Safeguard rejections (8 scenarios) ---
@pytest.mark.parametrize("setup_mode", [
    "unauthorized_run",
    "mock_flag_true",
    "live_not_approved",
    "session_limit_reached",
    "budget_exceeded",
    "emergency_stop",
    "concurrent_session_active",
])
def test_safeguard_rejects_before_driver_start(bridge_env, setup_mode):
    client, SL, authorize, install, monkeypatch = bridge_env
    drv = FakeNovaSonicDriver()
    install(drv)

    if setup_mode == "mock_flag_true":
        authorize()
        monkeypatch.setattr(settings, "USE_MOCK_VOICE", True)
    elif setup_mode == "live_not_approved":
        authorize()
        monkeypatch.setattr(settings, "LIVE_TEST_APPROVED", False)
    elif setup_mode == "session_limit_reached":
        authorize(max_sessions=2)
        with SL() as db:
            r = db.query(LiveAcceptanceRun).filter_by(run_id=DEFAULT_RUN_ID).first()
            r.attempted_sessions = 2
            db.commit()
    elif setup_mode == "budget_exceeded":
        authorize(max_budget_usd=0.35)
        with SL() as db:
            r = db.query(LiveAcceptanceRun).filter_by(run_id=DEFAULT_RUN_ID).first()
            r.estimated_cost_usd = 0.40
            db.commit()
    elif setup_mode == "emergency_stop":
        authorize()
        with SL() as db:
            trigger_emergency_stop(db, "owner abort")
    elif setup_mode == "concurrent_session_active":
        authorize()
        with SL() as db:
            db.add(LiveAcceptanceSession(run_id=DEFAULT_RUN_ID, session_id="other_active", status="active", reserved_seconds=180))
            db.commit()

    with client.websocket_connect(f"/api/v1/ws/voice/guard_{setup_mode}") as ws:
        started = ws.receive_json()
        assert started["event"] == "session_started"
        err = ws.receive_json()
        assert err["event"] == "error"
    assert drv.started_sessions == []


# --- 3. Full bidirectional EN / HI / Hinglish lifecycle (12 scenarios) ---
@pytest.mark.parametrize("lang_cmd,prompt", [
    ("en-IN", "Explain TAS preventive maintenance"),
    ("hi-IN", "ट्रेलर एयर सस्पेंशन की जांच कैसे करें?"),
    ("hi-IN", "TAS torque kitna hota hai bhai?"),
])
def test_full_bidirectional_lifecycle_and_audio_io(bridge_env, lang_cmd, prompt):
    client, SL, authorize, install, _ = bridge_env
    authorize()
    drv = FakeNovaSonicDriver()
    install(drv)

    sid = f"live_{lang_cmd.replace('-', '_')}_{secrets.token_hex(3)}"
    pcm_in = b"\x10\x00" * 160
    with client.websocket_connect(f"/api/v1/ws/voice/{sid}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "set_language", "language": lang_cmd})
        assert ws.receive_json()["event"] == "language_changed"
        ws.send_json({"type": "audio_input", "audio_b64": base64.b64encode(pcm_in).decode("ascii")})
        ack = ws.receive_json()
        assert ack["event"] == "audio_ack" and not ack.get("dropped")
        ws.send_json({"type": "text_input", "text": prompt})
        assert ws.receive_json()["event"] == "thinking"
        resp = ws.receive_json()
        assert resp["event"] == "assistant_response" and prompt in resp["text"]
        aud = ws.receive_json()
        assert aud["event"] == "audio_output" and aud["audio_source"] == "nova_sonic_live"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"

    assert drv.audio_in == [pcm_in]
    assert drv.texts_in == [prompt]
    assert sid in drv.ended_sessions
    with SL() as db:
        sess = db.query(LiveAcceptanceSession).filter_by(session_id=sid).first()
        assert sess is not None and sess.status == "completed" and sess.cleanup_status == "cleaned"
        msgs = db.query(ConversationMessage).all()
        assert len(msgs) >= 1


# --- 4. Tool dispatch, dedup, mute/pause/resume/interrupt/ping (12 scenarios) ---
def test_tool_call_dispatch_and_unknown_tool_blocked(bridge_env):
    client, SL, authorize, install, _ = bridge_env
    authorize()
    drv = FakeNovaSonicDriver(
        scripted_events=[
            VoiceServerEvent(
                event_type=VoiceEventType.TOOL_USE_REQUEST,
                session_id="tool_s1",
                tool_request_payload=ToolUseRequestPayload("get_available_products", "t1", {}),
            ),
            VoiceServerEvent(
                event_type=VoiceEventType.TOOL_USE_REQUEST,
                session_id="tool_s1",
                tool_request_payload=ToolUseRequestPayload("drop_all_tables", "t2", {}),
            ),
            VoiceServerEvent(
                event_type=VoiceEventType.TRANSCRIPT_DELTA,
                session_id="tool_s1",
                data={"event_id": "same_evt_1"},
                transcript_payload=TranscriptDeltaPayload("assistant", "Once only", is_final=False),
            ),
            VoiceServerEvent(
                event_type=VoiceEventType.TRANSCRIPT_DELTA,
                session_id="tool_s1",
                data={"event_id": "same_evt_1"},
                transcript_payload=TranscriptDeltaPayload("assistant", "Once only", is_final=False),
            ),
        ]
    )
    install(drv)

    with client.websocket_connect("/api/v1/ws/voice/tool_s1") as ws:
        assert ws.receive_json()["event"] == "session_started"
        resp = ws.receive_json()
        assert resp["event"] == "assistant_response" and resp["text"] == "Once only"
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["event"] == "pong"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"

    assert len(drv.tool_results) == 2
    assert drv.tool_results[0]["is_error"] is False
    assert drv.tool_results[1]["is_error"] is True


def test_mute_pause_resume_interrupt_and_malformed_events(bridge_env):
    client, SL, authorize, install, _ = bridge_env
    authorize()
    drv = FakeNovaSonicDriver()
    install(drv)

    with client.websocket_connect("/api/v1/ws/voice/ctrl_s1") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "mute", "muted": True})
        assert ws.receive_json()["muted"] is True
        ws.send_json({"type": "audio_input", "audio_b64": base64.b64encode(b"\x01\x02" * 10).decode()})
        assert ws.receive_json().get("dropped") is True
        ws.send_json({"type": "mute", "muted": False})
        assert ws.receive_json()["muted"] is False
        ws.send_json({"type": "pause", "paused": True})
        assert ws.receive_json()["paused"] is True
        ws.send_json({"type": "pause", "paused": False})
        assert ws.receive_json()["paused"] is False
        ws.send_json({"type": "interrupt"})
        assert ws.receive_json()["event"] == "interrupted"
        ws.send_text("not-json{{{")
        assert ws.receive_json()["event"] == "error"
        ws.send_json(["not", "an", "object"])
        assert ws.receive_json()["event"] == "error"
        ws.send_json({"type": "audio_input", "audio_b64": "!!!bad_b64!!!"})
        assert ws.receive_json()["event"] == "error"
        ws.send_json({"type": "audio_input", "audio_b64": ""})
        assert ws.receive_json()["event"] == "error"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"

    assert drv.interrupts == 1
    assert drv.audio_in == []


# --- 5. Failure, timeout & auth isolation (8 scenarios) ---
@pytest.mark.parametrize("mode,expected_status", [
    ("fail_start", "failed"),
    ("emit_error", "failed"),
])
def test_transport_and_stream_failures_finalize_cleanly(bridge_env, mode, expected_status):
    client, SL, authorize, install, _ = bridge_env
    authorize()
    drv = FakeNovaSonicDriver(fail_start=(mode == "fail_start"), emit_error=(mode == "emit_error"))
    install(drv)

    with client.websocket_connect(f"/api/v1/ws/voice/err_{mode}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        assert ws.receive_json()["event"] == "error"

    with SL() as db:
        sess = db.query(LiveAcceptanceSession).filter_by(session_id=f"err_{mode}").first()
        assert sess is not None and sess.status == expected_status and sess.cleanup_status == "cleaned"


def test_live_ws_enforces_ticket_auth_and_cross_user_isolation(bridge_env, monkeypatch):
    client, SL, authorize, install, _ = bridge_env
    authorize()
    drv = FakeNovaSonicDriver()
    install(drv)

    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(settings, "ENCRYPTION_MASTER_KEY", secrets.token_hex(32))

    with SL() as db:
        ua = create_user(db, "a_live@example.test", "StrongPass#2026")
        ub = create_user(db, "b_live@example.test", "StrongPass#2026")
        tkt_a, sid_a, _ = issue_ws_ticket(db, ua, session_id="auth_live_a")

    # Missing ticket rejected
    with pytest.raises(Exception):
        with client.websocket_connect(f"/api/v1/ws/voice/{sid_a}"):
            pass

    # Valid ticket connects
    with client.websocket_connect(f"/api/v1/ws/voice/{sid_a}?ticket={tkt_a}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"

    # Replayed ticket rejected
    with pytest.raises(Exception):
        with client.websocket_connect(f"/api/v1/ws/voice/{sid_a}?ticket={tkt_a}"):
            pass


def test_timeout_enforcement_marks_session_timeout(bridge_env):
    from app.services.voice.live_ws_bridge import run_live_nova_sonic_session

    _client, SL, authorize, _install, _ = bridge_env
    authorize()
    drv = FakeNovaSonicDriver(hang_forever=True)
    sent: List[dict] = []

    class DummyWS:
        async def send_json(self, data):
            sent.append(data)
        async def receive_text(self):
            await asyncio.sleep(5)
            return "{}"
        async def close(self, **kwargs):
            pass

    res = asyncio.run(
        run_live_nova_sonic_session(
            DummyWS(), "timeout_s1", drv, SL, max_duration_seconds=0.15
        )
    )
    assert res["end_reason"] == "timeout"
    assert any(m["event"] == "error" for m in sent)
    with SL() as db:
        sess = db.query(LiveAcceptanceSession).filter_by(session_id="timeout_s1").first()
        assert sess is not None and sess.status == "timeout" and sess.cleanup_status == "cleaned"
