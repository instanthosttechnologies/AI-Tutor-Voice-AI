"""Step 08.6 regression tests: PARTIAL_TURN assistant transcripts, audio-end sync,
barge-in interruption, and idempotent persistent safeguard lifecycle.

NOTE: Provider event sequences below are sanitized replays shaped from actual
Step 08.5 `live_s085_multi_db4fa2ee` [NovaEventDiag] wire observations
(with contentName omitted on unnamed blocks).
"""
from __future__ import annotations

import json
import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.live_guard import LiveAcceptanceRun, LiveAcceptanceSession
from app.services.voice.base import VoiceEventType
from app.services.voice.bedrock_streaming import BedrockNovaSonicParser
from app.services.voice.persistent_safeguards import (
    LiveSafeguardError,
    assert_active_reservation,
    authorize_and_reserve_live_session,
    finalize_live_session,
    mark_session_active,
)


def test_partial_turn_assistant_text_not_clobbered_by_audio_content_start():
    """Replays exact Step 08.5 sequence where contentName=None on TEXT and AUDIO."""
    roles: dict[str, str] = {}
    buffers: dict[str, str] = {}
    sid = "step086-replay-hi"

    # 1. contentStart(ASSISTANT, TEXT, contentName=None)
    assert BedrockNovaSonicParser.parse_event(
        {"event": {"contentStart": {"role": "ASSISTANT", "type": "TEXT"}}},
        sid, roles, buffers,
    ) is None

    # 2. textOutput(ASSISTANT) in Hindi Devanagari
    hindi_text = "एयर सस्पेंशन में एयर बैग और लीक की जांच रोज़ करें।"
    ev_delta = BedrockNovaSonicParser.parse_event(
        {"event": {"textOutput": {"role": "ASSISTANT", "content": hindi_text}}},
        sid, roles, buffers,
    )
    assert ev_delta is not None
    assert ev_delta.event_type == VoiceEventType.TRANSCRIPT_DELTA
    assert ev_delta.transcript_payload.role == "assistant"
    assert ev_delta.transcript_payload.delta == hindi_text
    assert ev_delta.transcript_payload.is_final is False

    # 3. contentStart(ASSISTANT, AUDIO, contentName=None) MUST NOT clobber TEXT buffer
    assert BedrockNovaSonicParser.parse_event(
        {"event": {"contentStart": {"role": "ASSISTANT", "type": "AUDIO"}}},
        sid, roles, buffers,
    ) is None

    # 4. contentEnd(TEXT, stopReason=PARTIAL_TURN) emits non-final reconciled assistant text
    ev_partial = BedrockNovaSonicParser.parse_event(
        {"event": {"contentEnd": {"type": "TEXT", "stopReason": "PARTIAL_TURN"}}},
        sid, roles, buffers,
    )
    assert ev_partial is not None
    assert ev_partial.event_type == VoiceEventType.TRANSCRIPT_DELTA
    assert ev_partial.transcript_payload.role == "assistant"
    assert ev_partial.transcript_payload.delta == hindi_text
    assert ev_partial.transcript_payload.is_final is False
    assert ev_partial.data["partial_turn"] is True


def test_partial_turn_then_end_turn_reconciles_without_duplication():
    roles: dict[str, str] = {}
    buffers: dict[str, str] = {}
    sid = "step086-reconcile"

    BedrockNovaSonicParser.parse_event(
        {"event": {"contentStart": {"role": "ASSISTANT", "type": "TEXT"}}}, sid, roles, buffers
    )
    BedrockNovaSonicParser.parse_event(
        {"event": {"textOutput": {"role": "ASSISTANT", "content": "Check air bags daily."}}}, sid, roles, buffers
    )
    ev1 = BedrockNovaSonicParser.parse_event(
        {"event": {"contentEnd": {"type": "TEXT", "stopReason": "PARTIAL_TURN"}}}, sid, roles, buffers
    )
    assert ev1 is not None and ev1.transcript_payload.is_final is False

    # Follow-up END_TURN with empty buffer finalizes previous partial without duplicating
    BedrockNovaSonicParser.parse_event(
        {"event": {"contentStart": {"role": "ASSISTANT", "type": "TEXT"}}}, sid, roles, buffers
    )
    ev2 = BedrockNovaSonicParser.parse_event(
        {"event": {"contentEnd": {"type": "TEXT", "stopReason": "END_TURN"}}}, sid, roles, buffers
    )
    assert ev2 is not None
    assert ev2.transcript_payload.is_final is True
    assert ev2.transcript_payload.delta == "Check air bags daily."
    assert ev2.data["turn_complete"] is True


def test_speculative_assistant_text_remains_suppressed():
    roles: dict[str, str] = {}
    buffers: dict[str, str] = {}
    sid = "step086-speculative"

    BedrockNovaSonicParser.parse_event(
        {
            "event": {
                "contentStart": {
                    "role": "ASSISTANT",
                    "type": "TEXT",
                    "additionalModelFields": json.dumps({"generationStage": "SPECULATIVE"}),
                }
            }
        },
        sid, roles, buffers,
    )
    assert BedrockNovaSonicParser.parse_event(
        {"event": {"textOutput": {"role": "ASSISTANT", "content": "Draft speculative text"}}},
        sid, roles, buffers,
    ) is None
    assert BedrockNovaSonicParser.parse_event(
        {"event": {"contentEnd": {"type": "TEXT", "stopReason": "PARTIAL_TURN"}}},
        sid, roles, buffers,
    ) is None


def test_interrupted_partial_turn_discards_buffered_assistant_text():
    roles: dict[str, str] = {}
    buffers: dict[str, str] = {}
    sid = "step086-interrupt"

    BedrockNovaSonicParser.parse_event(
        {"event": {"contentStart": {"role": "ASSISTANT", "type": "TEXT"}}}, sid, roles, buffers
    )
    BedrockNovaSonicParser.parse_event(
        {"event": {"textOutput": {"role": "ASSISTANT", "content": "Interrupted reply"}}}, sid, roles, buffers
    )
    ev_end = BedrockNovaSonicParser.parse_event(
        {"event": {"contentEnd": {"type": "TEXT", "stopReason": "INTERRUPTED"}}}, sid, roles, buffers
    )
    assert ev_end is None
    assert "__assistant_partial__" not in buffers


def test_audio_end_turn_emits_turn_boundary_signal():
    roles: dict[str, str] = {}
    buffers: dict[str, str] = {}
    sid = "step086-audio-end"

    BedrockNovaSonicParser.parse_event(
        {"event": {"contentStart": {"role": "ASSISTANT", "type": "AUDIO"}}}, sid, roles, buffers
    )
    ev = BedrockNovaSonicParser.parse_event(
        {"event": {"contentEnd": {"type": "AUDIO", "stopReason": "END_TURN"}}}, sid, roles, buffers
    )
    assert ev is not None
    assert ev.data.get("turn_boundary") == "audio_end_turn"


def test_hinglish_unicode_and_multilingual_partial_turn():
    roles: dict[str, str] = {}
    buffers: dict[str, str] = {}
    sid = "step086-hinglish"

    text = "Daily check me air leak और suspension mounting bolts zaroor inspect karein."
    BedrockNovaSonicParser.parse_event(
        {"event": {"contentStart": {"role": "ASSISTANT", "type": "TEXT"}}}, sid, roles, buffers
    )
    BedrockNovaSonicParser.parse_event(
        {"event": {"textOutput": {"role": "ASSISTANT", "content": text}}}, sid, roles, buffers
    )
    ev = BedrockNovaSonicParser.parse_event(
        {"event": {"contentEnd": {"type": "TEXT", "stopReason": "PARTIAL_TURN"}}}, sid, roles, buffers
    )
    assert ev is not None
    assert ev.transcript_payload.delta == text
    assert "और" in ev.transcript_payload.delta


def test_persistent_safeguard_single_use_and_idempotent_mark_active():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[LiveAcceptanceRun.__table__, LiveAcceptanceSession.__table__])
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        run = LiveAcceptanceRun(
            run_id="step086-iso-guard",
            is_authorized=True,
            max_sessions=1,
            max_session_seconds=60,
            max_total_seconds=60,
            max_concurrent_sessions=1,
            max_auto_retries=0,
            max_budget_usd=0.20,
            emergency_stop=False,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            mock_mode_restored=False,
        )
        db.add(run)
        db.commit()

        # Unreserved session must stay blocked
        with pytest.raises(LiveSafeguardError):
            assert_active_reservation(db, "unreserved-session")

        # Reserve -> transport consumes atomically -> mark_session_active is idempotent
        authorize_and_reserve_live_session(db, "valid-s1", run_id="step086-iso-guard", require_env_flags=False)
        assert_active_reservation(db, "valid-s1")
        mark_session_active(db, "valid-s1")  # must NOT raise or double-increment started_sessions

        db.refresh(run)
        assert run.started_sessions == 1

        # Reusing already-active reservation MUST stay blocked
        with pytest.raises(LiveSafeguardError):
            assert_active_reservation(db, "valid-s1")

        finalize_live_session(db, "valid-s1", status="completed", duration_seconds=5.0)
        db.refresh(run)
        assert run.attempted_sessions == 1
        assert run.completed_sessions == 1
        assert run.is_authorized is False or run.attempted_sessions >= run.max_sessions
    finally:
        db.close()
        engine.dispose()
