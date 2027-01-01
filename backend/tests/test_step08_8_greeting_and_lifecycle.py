"""Step 08.8 regression tests:
- trigger_greeting calls send_text_input(..., echo=False) so internal instructions
  NEVER appear in the learner's 'You' transcript bubble.
- trigger_greeting is idempotent (fires exactly once per session).
- pause and resume emit accurate pause_changed acknowledgments.
- Repeated Start -> Greeting -> End sessions stay isolated with zero leaks.
"""
from __future__ import annotations

import asyncio
import json
import pytest
from datetime import datetime, timedelta, timezone
from fastapi import WebSocketDisconnect
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.models.live_guard import LiveAcceptanceRun, LiveAcceptanceSession
from app.models.tutor import Conversation, ConversationMessage
from app.services.voice.base import (
    AudioOutputPayload,
    TranscriptDeltaPayload,
    VoiceDriver,
    VoiceEventType,
    VoiceServerEvent,
)
from app.services.voice.live_ws_bridge import run_live_nova_sonic_session


class _FakeWS:
    def __init__(self, messages: list[dict]):
        self._msgs = list(messages)
        self.sent: list[dict] = []

    async def receive_text(self) -> str:
        if self._msgs:
            await asyncio.sleep(0.01)
            return json.dumps(self._msgs.pop(0))
        await asyncio.sleep(0.05)
        raise WebSocketDisconnect()

    async def send_json(self, obj: dict) -> None:
        self.sent.append(obj)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        pass


class _RecordingDriver(VoiceDriver):
    def __init__(self):
        self.calls: list[tuple[str, bool]] = []
        self.queues: dict[str, asyncio.Queue] = {}

    @property
    def provider_name(self) -> str:
        return "amazon_nova_sonic"

    @property
    def model_id(self) -> str:
        return "amazon.nova-2-sonic-v1:0"

    async def start_session(self, session_id: str, prompt_preamble: str, tools: list, **kwargs) -> None:
        self.queues[session_id] = asyncio.Queue()

    async def send_audio_chunk(self, session_id: str, audio_bytes: bytes) -> None:
        pass

    async def send_text_input(self, session_id: str, text: str, *, echo: bool = True) -> None:
        self.calls.append((text, echo))
        q = self.queues[session_id]
        if echo:
            await q.put(VoiceServerEvent(
                event_type=VoiceEventType.TRANSCRIPT_DELTA,
                session_id=session_id,
                transcript_payload=TranscriptDeltaPayload(role="user", delta=text, is_final=True),
            ))
        await q.put(VoiceServerEvent(
            event_type=VoiceEventType.TRANSCRIPT_DELTA,
            session_id=session_id,
            data={"partial_turn": False, "turn_complete": True},
            transcript_payload=TranscriptDeltaPayload(
                role="assistant",
                delta=(
                    "Welcome to JAI AI Technical Voice Tutor. I'm your virtual technical trainer. "
                    "Today, we can learn about Trailer Mechanical Suspension, Trailer Air Suspension, "
                    "or Trailer Axle. Which product would you like to explore?"
                ),
                is_final=True,
                turn_id=f"{session_id}_g",
            ),
        ))
        await q.put(VoiceServerEvent(
            event_type=VoiceEventType.AUDIO_OUTPUT,
            session_id=session_id,
            audio_payload=AudioOutputPayload(audio_bytes=b"\x01\x00" * 400, sample_rate=24000),
        ))

    async def send_tool_result(self, session_id: str, tool_use_id: str, result: dict, is_error: bool = False) -> None:
        pass

    async def interrupt(self, session_id: str) -> None:
        pass

    async def receive_events(self, session_id: str):
        q = self.queues[session_id]
        while True:
            yield await q.get()

    async def end_session(self, session_id: str) -> None:
        self.queues.pop(session_id, None)


def _setup_db(max_sessions: int = 10):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        LiveAcceptanceRun.__table__,
        LiveAcceptanceSession.__table__,
        Conversation.__table__,
        ConversationMessage.__table__,
    ])
    Session = sessionmaker(bind=engine)
    db = Session()
    db.add(LiveAcceptanceRun(
        run_id="default-live-acceptance",
        is_authorized=True,
        max_sessions=max_sessions,
        max_session_seconds=120,
        max_total_seconds=1200,
        max_concurrent_sessions=5,
        max_auto_retries=0,
        max_budget_usd=1.00,
        emergency_stop=False,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        mock_mode_restored=False,
    ))
    db.commit()
    db.close()
    return engine, Session


def test_trigger_greeting_echo_false_and_idempotent():
    engine, Session = _setup_db()
    orig_mock, orig_appr = settings.USE_MOCK_VOICE, settings.LIVE_TEST_APPROVED
    try:
        settings.USE_MOCK_VOICE = False
        settings.LIVE_TEST_APPROVED = True
        drv = _RecordingDriver()
        ws = _FakeWS([
            {"type": "trigger_greeting"},
            {"type": "trigger_greeting"},  # duplicate MUST be ignored
            {"type": "pause", "paused": True},
            {"type": "resume"},
            {"type": "end_session"},
        ])
        summary = asyncio.run(run_live_nova_sonic_session(
            websocket=ws,
            session_id="guest_088_greet_1",
            driver=drv,
            session_factory=Session,
            max_duration_seconds=15,
            require_env_flags=True,
        ))
        assert summary["errors"] == 0
        # Greeting fired EXACTLY ONCE and with echo=False
        assert len(drv.calls) == 1
        assert drv.calls[0][1] is False
        assert "Trailer Air Suspension" in drv.calls[0][0]
        # NEVER echoed as a user transcript
        assert not any(e.get("event") == "user_transcript" for e in ws.sent)
        assert any(e.get("event") == "assistant_response" for e in ws.sent)
        assert any(e.get("event") == "audio_output" for e in ws.sent)
        pause_evs = [e for e in ws.sent if e.get("event") == "pause_changed"]
        assert len(pause_evs) == 2
        assert pause_evs[0]["paused"] is True
        assert pause_evs[1]["paused"] is False
    finally:
        settings.USE_MOCK_VOICE, settings.LIVE_TEST_APPROVED = orig_mock, orig_appr
        engine.dispose()


def test_repeated_sequential_sessions_isolated():
    engine, Session = _setup_db(max_sessions=5)
    orig_mock, orig_appr = settings.USE_MOCK_VOICE, settings.LIVE_TEST_APPROVED
    try:
        settings.USE_MOCK_VOICE = False
        settings.LIVE_TEST_APPROVED = True
        drv = _RecordingDriver()
        for idx in range(3):
            ws = _FakeWS([{"type": "trigger_greeting"}, {"type": "end_session"}])
            summary = asyncio.run(run_live_nova_sonic_session(
                websocket=ws,
                session_id=f"guest_088_seq_{idx}",
                driver=drv,
                session_factory=Session,
                max_duration_seconds=15,
                require_env_flags=True,
            ))
            assert summary["errors"] == 0
        assert len(drv.calls) == 3
        assert len(drv.queues) == 0  # zero leaked queues
    finally:
        settings.USE_MOCK_VOICE, settings.LIVE_TEST_APPROVED = orig_mock, orig_appr
        engine.dispose()
