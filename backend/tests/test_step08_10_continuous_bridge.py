"""Step 08.10 / 08.12 end-to-end tests: PersistentOperatingPolicy wired inside live_ws_bridge."""
from __future__ import annotations

import asyncio
import json
from fastapi import WebSocketDisconnect
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.models.operating_usage import OperatingBudgetCounter, OperatingPolicyReservation
from app.services.voice.base import (
    AudioOutputPayload,
    TranscriptDeltaPayload,
    VoiceDriver,
    VoiceEventType,
    VoiceServerEvent,
)
from app.services.voice.live_ws_bridge import run_live_nova_sonic_session
from app.services.voice.operating_policy import OperatingPolicyConfig
from app.services.voice.persistent_operating_policy import PersistentOperatingPolicy


class _WS:
    def __init__(self, msgs: list[dict]):
        self._msgs = list(msgs)
        self.sent: list[dict] = []
        self.closed = None

    async def receive_text(self) -> str:
        if self._msgs:
            await asyncio.sleep(0.01)
            return json.dumps(self._msgs.pop(0))
        await asyncio.sleep(0.05)
        raise WebSocketDisconnect()

    async def send_json(self, obj: dict) -> None:
        self.sent.append(obj)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = (code, reason)


class _Driver(VoiceDriver):
    def __init__(self, fail_start: bool = False):
        self.fail_start = fail_start
        self.queues: dict[str, asyncio.Queue] = {}

    @property
    def provider_name(self) -> str:
        return "amazon_nova_sonic"

    @property
    def model_id(self) -> str:
        return "amazon.nova-2-sonic-v1:0"

    async def start_session(self, session_id: str, prompt_preamble: str, tools: list, **kwargs) -> None:
        if self.fail_start:
            raise RuntimeError("Simulated provider init failure")
        self.queues[session_id] = asyncio.Queue()

    async def send_audio_chunk(self, session_id: str, audio_bytes: bytes) -> None:
        pass

    async def send_text_input(self, session_id: str, text: str, *, echo: bool = True) -> None:
        q = self.queues[session_id]
        await q.put(VoiceServerEvent(
            event_type=VoiceEventType.TRANSCRIPT_DELTA,
            session_id=session_id,
            transcript_payload=TranscriptDeltaPayload(role="assistant", delta="Welcome!", is_final=True, turn_id="g1"),
        ))
        await q.put(VoiceServerEvent(
            event_type=VoiceEventType.AUDIO_OUTPUT,
            session_id=session_id,
            audio_payload=AudioOutputPayload(audio_bytes=b"\x01\x00" * 200, sample_rate=24000),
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


def _setup_op_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[OperatingPolicyReservation.__table__, OperatingBudgetCounter.__table__])
    return engine, sessionmaker(bind=engine)


def test_continuous_bridge_persists_and_allows_repeated_sessions_beyond_two(monkeypatch):
    monkeypatch.setattr(settings, "VOICE_POLICY_MODE", "continuous")
    monkeypatch.setattr(settings, "OPERATING_POLICY_ENABLED", True)
    monkeypatch.setattr(settings, "OPERATING_MAX_CONCURRENT_SESSIONS", 3)
    monkeypatch.setattr(settings, "OPERATING_DAILY_BUDGET_USD", 2.0)
    monkeypatch.setattr(settings, "OPERATING_MONTHLY_BUDGET_USD", 10.0)

    engine, Session = _setup_op_db()
    drv = _Driver()

    for i in range(5):
        ws = _WS([{"type": "trigger_greeting"}, {"type": "end_session"}])
        summary = asyncio.run(run_live_nova_sonic_session(
            websocket=ws,
            session_id=f"cont_pers_{i}",
            driver=drv,
            session_factory=Session,
            max_duration_seconds=30,
            require_env_flags=False,
        ))
        assert summary["errors"] == 0
        assert not any(e.get("event") == "user_transcript" for e in ws.sent)

    db = Session()
    try:
        rows = db.query(OperatingPolicyReservation).all()
        assert len(rows) == 5
        assert all(r.status == "finalized" for r in rows)
        day_c = db.query(OperatingBudgetCounter).filter_by(period_type="day").first()
        assert day_c is not None and day_c.sessions_completed == 5
        snap = PersistentOperatingPolicy(OperatingPolicyConfig(enabled=True)).snapshot(db)
        assert snap["active_sessions"] == 0
    finally:
        db.close()
        engine.dispose()


def test_continuous_bridge_releases_persistent_reservation_on_provider_failure(monkeypatch):
    monkeypatch.setattr(settings, "VOICE_POLICY_MODE", "continuous")
    monkeypatch.setattr(settings, "OPERATING_POLICY_ENABLED", True)
    monkeypatch.setattr(settings, "OPERATING_MAX_CONCURRENT_SESSIONS", 1)
    monkeypatch.setattr(settings, "OPERATING_DAILY_BUDGET_USD", 2.0)
    monkeypatch.setattr(settings, "OPERATING_MONTHLY_BUDGET_USD", 10.0)

    engine, Session = _setup_op_db()
    ws = _WS([{"type": "end_session"}])
    summary = asyncio.run(run_live_nova_sonic_session(
        websocket=ws,
        session_id="cont_pers_fail_1",
        driver=_Driver(fail_start=True),
        session_factory=Session,
        max_duration_seconds=30,
        require_env_flags=False,
    ))
    assert summary["errors"] == 1
    db = Session()
    try:
        row = db.query(OperatingPolicyReservation).filter_by(session_id="cont_pers_fail_1").first()
        assert row is not None and row.status == "failed"
        snap = PersistentOperatingPolicy(OperatingPolicyConfig(enabled=True)).snapshot(db)
        assert snap["active_sessions"] == 0
    finally:
        db.close()
        engine.dispose()
