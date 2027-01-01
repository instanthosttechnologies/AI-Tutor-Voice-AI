"""Regression tests enforcing ONE consistent multilingual voice personality (arjun)
across English (en-IN), Hindi (hi-IN), and Hinglish code-switching.
"""
from __future__ import annotations

import asyncio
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
from app.services.voice.base import AudioFormat, VoiceDriver, VoiceServerEvent
from app.services.voice.languages import (
    UNIFIED_ALTERNATE_VOICE_ID,
    UNIFIED_MULTILINGUAL_VOICE_ID,
    list_languages,
    resolve_language,
)
from app.services.voice.persistent_safeguards import DEFAULT_RUN_ID, get_or_create_run


def test_single_polyglot_voice_across_all_locales():
    assert UNIFIED_MULTILINGUAL_VOICE_ID == "arjun"
    assert UNIFIED_ALTERNATE_VOICE_ID == "kiara"
    assert settings.NOVA_SONIC_VOICE_ID == "arjun"
    en = resolve_language("en-IN")
    hi = resolve_language("hi-IN")
    hinglish = resolve_language("hinglish")
    assert en.default_voice_id == hi.default_voice_id == hinglish.default_voice_id == "arjun"
    assert en.alternate_voice_id == hi.alternate_voice_id == "kiara"
    assert en.provider_locale == "en-IN"
    assert hi.provider_locale == "hi-IN"
    assert {item["default_voice_id"] for item in list_languages()} == {"arjun"}


def test_live_bridge_keeps_same_voice_id_across_en_hi_en_switch(monkeypatch):
    import app.api.v1.voice_ws as voice_ws_mod

    started: List[Dict[str, Any]] = []
    ended: List[str] = []

    class _VoiceSpyDriver(VoiceDriver):
        @property
        def provider_name(self) -> str:
            return "amazon_nova_sonic"

        @property
        def model_id(self) -> str:
            return "amazon.nova-2-sonic-v1:0"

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
            started.append({"session_id": session_id, "voice_id": voice_id, "language": language})

        async def send_audio_chunk(self, session_id: str, audio_bytes: bytes) -> None:
            return None

        async def send_text_input(self, session_id: str, text: str) -> None:
            return None

        async def send_tool_result(self, session_id: str, tool_use_id: str, result: Dict[str, Any], is_error: bool = False) -> None:
            return None

        async def interrupt(self, session_id: str) -> None:
            return None

        async def end_session(self, session_id: str) -> None:
            ended.append(session_id)

        async def receive_events(self, session_id: str) -> AsyncIterator[VoiceServerEvent]:
            while True:
                await asyncio.sleep(10)
                if False:
                    yield  # pragma: no cover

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
    voice_ws_mod.get_voice_driver = lambda override_mock=None: _VoiceSpyDriver()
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
        run.max_sessions = 2
        run.max_total_seconds = 360
        run.max_budget_usd = 3.0
        run.mock_mode_restored = False
        run.emergency_stop = False
        db.commit()

    try:
        client = TestClient(app)
        with client.websocket_connect("/api/v1/ws/voice/voice_cons_01") as ws:
            assert ws.receive_json()["event"] == "session_started"
            ws.send_json({"type": "set_language", "language": "hi-IN"})
            ev_hi = ws.receive_json()
            assert ev_hi["event"] == "language_changed" and ev_hi["voice_id"] == "arjun"
            ws.send_json({"type": "set_language", "language": "en-IN"})
            ev_en = ws.receive_json()
            assert ev_en["event"] == "language_changed" and ev_en["voice_id"] == "arjun"
            ws.send_json({"type": "end_session"})
            assert ws.receive_json()["event"] == "session_ended"
        # Session was NOT restarted during language switching, and started with arjun!
        assert len(started) == 1
        assert started[0]["voice_id"] == "arjun"
        assert len(ended) == 1
    finally:
        voice_ws_mod.SessionLocal = orig_sl
        voice_ws_mod.get_voice_driver = orig_gd
        app.dependency_overrides.clear()
        eng.dispose()
