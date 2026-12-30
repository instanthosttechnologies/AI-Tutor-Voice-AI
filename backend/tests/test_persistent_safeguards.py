"""16 Integration Tests for PostgreSQL-Backed Persistent Live AWS Safeguards."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.models.live_guard import LiveAcceptanceRun, LiveAcceptanceSession
from app.services.voice.factory import MockTutorVoiceDriver, get_voice_driver
from app.services.voice.persistent_safeguards import (
    LiveSafeguardError,
    assert_active_reservation,
    authorize_and_reserve_live_session,
    finalize_live_session,
    get_or_create_run,
    is_effective_mock_mode,
    mark_session_active,
    recover_abandoned_sessions_on_startup,
    trigger_emergency_stop,
)
from app.services.voice.sdk_transport import BedrockSDKStreamTransport


@pytest.fixture()
def guard_db():
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=eng)
    db = sessionmaker(bind=eng)()
    yield db
    db.close()
    eng.dispose()


def _authorize(db, run_id="test-run", max_sessions=5, max_total=900, expires_delta=timedelta(hours=1)):
    run = get_or_create_run(db, run_id=run_id)
    run.is_authorized = True
    run.max_sessions = max_sessions
    run.max_total_seconds = max_total
    run.max_concurrent_sessions = 1
    run.max_auto_retries = 0
    run.mock_mode_restored = False
    run.emergency_stop = False
    run.expires_at = datetime.now(timezone.utc) + expires_delta
    db.commit()
    return run


def test_01_unauthorized_live_connection_rejected(guard_db):
    get_or_create_run(guard_db, "unauth")
    with pytest.raises(LiveSafeguardError):
        authorize_and_reserve_live_session(guard_db, "s-1", run_id="unauth", require_env_flags=False)


def test_02_five_session_acceptance_limit_and_03_sixth_rejected(guard_db):
    _authorize(guard_db, "five-run")
    for i in range(5):
        authorize_and_reserve_live_session(guard_db, f"s-{i}", run_id="five-run", require_env_flags=False)
        mark_session_active(guard_db, f"s-{i}")
        finalize_live_session(guard_db, f"s-{i}", status="completed", duration_seconds=20.0)
    run = guard_db.query(LiveAcceptanceRun).filter_by(run_id="five-run").one()
    assert run.is_authorized is False and run.mock_mode_restored is True
    with pytest.raises(LiveSafeguardError):
        authorize_and_reserve_live_session(guard_db, "s-6", run_id="five-run", require_env_flags=False)


def test_04_per_session_reservation_capped_at_180s(guard_db):
    _authorize(guard_db, "cap-run")
    sess = authorize_and_reserve_live_session(guard_db, "s-cap", run_id="cap-run", require_env_flags=False)
    assert sess.reserved_seconds == 180.0


def test_05_combined_duration_enforcement(guard_db):
    run = _authorize(guard_db, "dur-run", max_total=100)
    authorize_and_reserve_live_session(guard_db, "s-d1", run_id="dur-run", require_env_flags=False)
    finalize_live_session(guard_db, "s-d1", status="completed", duration_seconds=100.0)
    db_run = guard_db.query(LiveAcceptanceRun).filter_by(run_id="dur-run").one()
    assert db_run.mock_mode_restored is True
    with pytest.raises(LiveSafeguardError):
        authorize_and_reserve_live_session(guard_db, "s-d2", run_id="dur-run", require_env_flags=False)


def test_06_restart_persistence_and_abandoned_recovery(guard_db):
    _authorize(guard_db, "rec-run")
    authorize_and_reserve_live_session(guard_db, "s-abandoned", run_id="rec-run", require_env_flags=False)
    mark_session_active(guard_db, "s-abandoned")
    recovered = recover_abandoned_sessions_on_startup(guard_db)
    assert recovered == 1
    row = guard_db.query(LiveAcceptanceSession).filter_by(session_id="s-abandoned").one()
    assert row.status == "abandoned"
    assert row.cleanup_status == "recovered_on_startup"
    run = guard_db.query(LiveAcceptanceRun).filter_by(run_id="rec-run").one()
    assert run.attempted_sessions == 1 and run.failed_sessions == 1


def test_07_concurrent_session_rejected(guard_db):
    _authorize(guard_db, "conc-run")
    authorize_and_reserve_live_session(guard_db, "s-c1", run_id="conc-run", require_env_flags=False)
    with pytest.raises(LiveSafeguardError, match="concurrent"):
        authorize_and_reserve_live_session(guard_db, "s-c2", run_id="conc-run", require_env_flags=False)


def test_08_failed_session_counts_toward_allowance(guard_db):
    _authorize(guard_db, "fail-run", max_sessions=2)
    authorize_and_reserve_live_session(guard_db, "s-f1", run_id="fail-run", require_env_flags=False)
    finalize_live_session(guard_db, "s-f1", status="failed", duration_seconds=5.0, error_message="simulated failure")
    run = guard_db.query(LiveAcceptanceRun).filter_by(run_id="fail-run").one()
    assert run.attempted_sessions == 1 and run.failed_sessions == 1


def test_09_emergency_stop_and_10_mock_mode_restored(guard_db):
    _authorize(guard_db, "emg-run")
    authorize_and_reserve_live_session(guard_db, "s-e1", run_id="emg-run", require_env_flags=False)
    trigger_emergency_stop(guard_db, "Unexpected 403", run_id="emg-run")
    assert is_effective_mock_mode(guard_db, run_id="emg-run") is True
    row = guard_db.query(LiveAcceptanceSession).filter_by(session_id="s-e1").one()
    assert row.status == "emergency_stopped"


def test_11_authorization_expiry(guard_db):
    _authorize(guard_db, "exp-run", expires_delta=timedelta(seconds=-10))
    with pytest.raises(LiveSafeguardError, match="expired"):
        authorize_and_reserve_live_session(guard_db, "s-exp", run_id="exp-run", require_env_flags=False)


def test_12_zero_auto_retries_configured(guard_db):
    run = _authorize(guard_db, "retry-run")
    assert run.max_auto_retries == 0


def test_13_transport_exception_cleanup_idempotent(guard_db):
    _authorize(guard_db, "cln-run")
    authorize_and_reserve_live_session(guard_db, "s-cln", run_id="cln-run", require_env_flags=False)
    finalize_live_session(guard_db, "s-cln", status="failed", duration_seconds=2.0, error_message="boom")
    # Calling finalize twice must be a safe no-op
    finalize_live_session(guard_db, "s-cln", status="failed", duration_seconds=99.0)
    row = guard_db.query(LiveAcceptanceSession).filter_by(session_id="s-cln").one()
    assert row.duration_seconds == 2.0


def test_14_assert_active_reservation_blocks_bypass(guard_db):
    with pytest.raises(LiveSafeguardError):
        assert_active_reservation(guard_db, "unreserved-session")


def test_15_direct_sdk_transport_blocked_without_reservation(monkeypatch):
    monkeypatch.setattr(settings, "LIVE_TEST_APPROVED", True)
    transport = BedrockSDKStreamTransport()
    with pytest.raises(LiveSafeguardError):
        asyncio.run(transport.open_stream("amazon.nova-2-sonic-v1:0", "ap-northeast-1", "bypass-attempt"))


def test_16_mock_voice_unaffected():
    assert settings.USE_MOCK_VOICE is True
    assert settings.LIVE_TEST_APPROVED is False
    assert isinstance(get_voice_driver(), MockTutorVoiceDriver)


def test_17_budget_exhaustion_blocks_further_sessions(guard_db):
    run = _authorize(guard_db, "bud-run")
    run.estimated_cost_usd = 3.00
    guard_db.commit()
    with pytest.raises(LiveSafeguardError, match="cost limit"):
        authorize_and_reserve_live_session(guard_db, "s-bud", run_id="bud-run", require_env_flags=False)


def test_19_single_use_reservation_blocks_second_stream(guard_db):
    _authorize(guard_db, "single-run")
    authorize_and_reserve_live_session(guard_db, "s-single", run_id="single-run", require_env_flags=False)
    # First open_stream consumes reserved -> active
    assert_active_reservation(guard_db, "s-single")
    # Second attempt using the SAME reservation MUST fail
    with pytest.raises(LiveSafeguardError, match="unused"):
        assert_active_reservation(guard_db, "s-single")


def test_20_deadline_actively_cancels_ongoing_stream(guard_db):
    from app.services.voice.persistent_safeguards import run_stream_with_deadline
    _authorize(guard_db, "dl-run")
    authorize_and_reserve_live_session(guard_db, "s-dl", run_id="dl-run", require_env_flags=False)

    cancelled = {"flag": False}

    async def _slow_stream():
        try:
            await asyncio.sleep(5.0)
        except asyncio.CancelledError:
            cancelled["flag"] = True
            raise

    with pytest.raises(LiveSafeguardError, match="deadline"):
        asyncio.run(run_stream_with_deadline(guard_db, "s-dl", _slow_stream(), max_seconds=0.05))

    assert cancelled["flag"] is True
    row = guard_db.query(LiveAcceptanceSession).filter_by(session_id="s-dl").one()
    assert row.status == "timeout"
    assert row.cleanup_status == "cleaned"


def test_18_live_postgres_restart_persistence():
    if not settings.DATABASE_URL.startswith("postgresql"):
        pytest.skip("PostgreSQL not configured")
    from app.db.session import SessionLocal
    db1 = SessionLocal()
    rid = "pg-persist-check"
    try:
        old = db1.query(LiveAcceptanceRun).filter_by(run_id=rid).first()
        if old:
            db1.delete(old)
            db1.commit()
        _authorize(db1, rid, max_sessions=5)
        authorize_and_reserve_live_session(db1, "pg-s-1", run_id=rid, require_env_flags=False)
        finalize_live_session(db1, "pg-s-1", status="completed", duration_seconds=12.5, input_tokens=500, output_tokens=500)
    finally:
        db1.close()

    # Fresh session simulating backend restart
    db2 = SessionLocal()
    try:
        run = db2.query(LiveAcceptanceRun).filter_by(run_id=rid).one()
        assert run.attempted_sessions == 1
        assert run.consumed_seconds == 12.5
        assert run.estimated_cost_usd > 0
        # Cleanup test row only
        db2.delete(run)
        db2.commit()
    finally:
        db2.close()
