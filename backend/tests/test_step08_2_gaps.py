"""Targeted Step 08.2 gap tests completing 50/50 mandatory live-bridge mapping."""
from __future__ import annotations

import asyncio
import base64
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
from app.models.tutor import ConversationMessage
from app.services.voice.base import (
    AudioFormat,
    AudioOutputPayload,
    TranscriptDeltaPayload,
    VoiceDriver,
    VoiceEventType,
    VoiceServerEvent,
)
from app.services.voice.live_ws_bridge import (
    MAX_WS_AUDIO_FRAMES_PER_10S,
    MAX_WS_CONTROL_MSGS_PER_10S,
)
from app.services.voice.persistent_safeguards import DEFAULT_RUN_ID, get_or_create_run


class _GapFakeDriver(VoiceDriver):
    def __init__(self, scripted: Optional[List[VoiceServerEvent]] = None) -> None:
        self.scripted = scripted or []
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
        q: asyncio.Queue = asyncio.Queue()
        self._q[session_id] = q
        for ev in self.scripted:
            await q.put(ev)

    async def send_audio_chunk(self, session_id: str, audio_bytes: bytes) -> None:
        return None

    async def send_text_input(self, session_id: str, text: str) -> None:
        return None

    async def send_tool_result(self, session_id: str, tool_use_id: str, result: Dict[str, Any], is_error: bool = False) -> None:
        return None

    async def interrupt(self, session_id: str) -> None:
        return None

    async def end_session(self, session_id: str) -> None:
        self._q.pop(session_id, None)

    async def receive_events(self, session_id: str) -> AsyncIterator[VoiceServerEvent]:
        q = self._q.get(session_id)
        if not q:
            return
        while True:
            yield await q.get()


@pytest.fixture()
def gap_env(monkeypatch):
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

    with SL() as db:
        run = get_or_create_run(db, DEFAULT_RUN_ID)
        run.is_authorized = True
        run.max_sessions = 5
        run.max_total_seconds = 900
        run.max_budget_usd = 3.0
        run.mock_mode_restored = False
        run.emergency_stop = False
        db.commit()

    client = TestClient(app)
    try:
        yield client, SL, lambda d: setattr(voice_ws_mod, "get_voice_driver", lambda override_mock=None: d)
    finally:
        voice_ws_mod.SessionLocal = orig_sl
        voice_ws_mod.get_voice_driver = orig_gd
        app.dependency_overrides.clear()
        eng.dispose()


def test_gap_user_partial_and_final_transcript_emitted_and_persisted(gap_env):
    client, SL, install = gap_env
    sid = "gap_user_tx"
    install(
        _GapFakeDriver(
            scripted=[
                VoiceServerEvent(
                    event_type=VoiceEventType.TRANSCRIPT_DELTA,
                    session_id=sid,
                    transcript_payload=TranscriptDeltaPayload("user", "Air sus...", is_final=False, turn_id="u1"),
                ),
                VoiceServerEvent(
                    event_type=VoiceEventType.TRANSCRIPT_DELTA,
                    session_id=sid,
                    transcript_payload=TranscriptDeltaPayload("user", "Air suspension maintenance", is_final=True, turn_id="u1"),
                ),
            ]
        )
    )
    with client.websocket_connect(f"/api/v1/ws/voice/{sid}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        p = ws.receive_json()
        f = ws.receive_json()
        assert p["event"] == "user_transcript" and p["is_final"] is False
        assert f["event"] == "user_transcript" and f["is_final"] is True
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
    with SL() as db:
        rows = db.query(ConversationMessage).all()
        assert len(rows) == 1 and rows[0].role == "user"


def test_gap_live_branch_control_rate_limit_enforced(gap_env):
    client, _SL, install = gap_env
    install(_GapFakeDriver())
    saw_error = False
    with client.websocket_connect("/api/v1/ws/voice/gap_ctrl_rl") as ws:
        assert ws.receive_json()["event"] == "session_started"
        for _ in range(MAX_WS_CONTROL_MSGS_PER_10S + 5):
            ws.send_json({"type": "ping"})
            m = ws.receive_json()
            if m.get("event") == "error" and "rate limit" in m.get("message", "").lower():
                saw_error = True
                break
        ws.send_json({"type": "end_session"})
    assert saw_error is True


def test_gap_live_branch_audio_rate_limit_enforced(gap_env):
    client, _SL, install = gap_env
    install(_GapFakeDriver())
    b64 = base64.b64encode(b"\x01\x02" * 8).decode("ascii")
    saw_error = False
    with client.websocket_connect("/api/v1/ws/voice/gap_aud_rl") as ws:
        assert ws.receive_json()["event"] == "session_started"
        for _ in range(MAX_WS_AUDIO_FRAMES_PER_10S + 5):
            ws.send_json({"type": "audio_input", "audio_b64": b64})
            m = ws.receive_json()
            if m.get("event") == "error" and "rate limit" in m.get("message", "").lower():
                saw_error = True
                break
        ws.send_json({"type": "end_session"})
    assert saw_error is True


def test_gap_paused_suppresses_downstream_audio_output(gap_env):
    client, _SL, install = gap_env
    sid = "gap_pause_aud"
    drv = _GapFakeDriver()
    install(drv)
    with client.websocket_connect(f"/api/v1/ws/voice/{sid}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "pause", "paused": True})
        assert ws.receive_json()["paused"] is True
        q = drv._q[sid]
        q.put_nowait(
            VoiceServerEvent(
                event_type=VoiceEventType.AUDIO_OUTPUT,
                session_id=sid,
                audio_payload=AudioOutputPayload(audio_bytes=b"\x03\x04" * 50, sample_rate=24000),
            )
        )
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["event"] == "pong"  # audio_output suppressed while paused!
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
