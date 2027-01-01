"""PostgreSQL-Backed Persistent Live AWS Streaming Safeguard Service.

Enforces hard persistent caps across restarts and concurrent requests:
- Maximum live session attempts: 5 (failed/interrupted attempts count!)
- Maximum duration per session: 180 seconds
- Maximum combined duration: 900 seconds
- Maximum concurrent live sessions: 1
- Maximum automatic retries: 0
- Estimated spending ceiling: USD 3.00 (NOT a guaranteed AWS billing cap!)

Every live AWS Bedrock stream path MUST call `authorize_and_reserve_live_session()`
before opening a network connection.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.live_guard import LiveAcceptanceRun, LiveAcceptanceSession

DEFAULT_RUN_ID = "default-live-acceptance"
AUDIO_IN_USD_PER_M = 3.60
AUDIO_OUT_USD_PER_M = 14.40


class LiveSafeguardError(PermissionError):
    """Raised whenever a live AWS stream violates persistent safeguard limits."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _lock_run_query(db: Session, run_id: str):
    q = db.query(LiveAcceptanceRun).filter(LiveAcceptanceRun.run_id == run_id)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        q = q.with_for_update()
    return q


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return round(
        (max(0, input_tokens) * AUDIO_IN_USD_PER_M + max(0, output_tokens) * AUDIO_OUT_USD_PER_M) / 1_000_000.0,
        6,
    )


def get_or_create_run(db: Session, run_id: str = DEFAULT_RUN_ID) -> LiveAcceptanceRun:
    run = db.query(LiveAcceptanceRun).filter(LiveAcceptanceRun.run_id == run_id).first()
    if run is None:
        run = LiveAcceptanceRun(
            run_id=run_id,
            is_authorized=False,
            max_sessions=5,
            max_session_seconds=180,
            max_total_seconds=900,
            max_concurrent_sessions=1,
            max_auto_retries=0,
            max_budget_usd=3.00,
            emergency_stop=False,
            mock_mode_restored=True,
        )
        db.add(run)
        db.commit()
        db.refresh(run)
    return run


def authorize_and_reserve_live_session(
    db: Session,
    session_id: str,
    run_id: str = DEFAULT_RUN_ID,
    require_env_flags: bool = True,
) -> LiveAcceptanceSession:
    """Atomically verifies ALL persistent limits and reserves a single live session slot."""
    if require_env_flags:
        if settings.USE_MOCK_VOICE or not settings.LIVE_TEST_APPROVED:
            raise LiveSafeguardError(
                "Live AWS streaming blocked: USE_MOCK_VOICE must be False and LIVE_TEST_APPROVED must be True."
            )

    run = _lock_run_query(db, run_id).first()
    if run is None or not run.is_authorized:
        raise LiveSafeguardError("Live AWS streaming blocked: no authorized acceptance run exists.")

    now = _utc_now()
    if run.emergency_stop:
        raise LiveSafeguardError(f"Live AWS streaming blocked: emergency stop active ({run.emergency_reason}).")

    exp = _ensure_utc(run.expires_at)
    if exp is not None and now >= exp:
        run.is_authorized = False
        run.mock_mode_restored = True
        db.commit()
        raise LiveSafeguardError("Live AWS streaming blocked: acceptance authorization has expired.")

    if run.attempted_sessions >= run.max_sessions:
        run.is_authorized = False
        run.mock_mode_restored = True
        db.commit()
        raise LiveSafeguardError(f"Live AWS streaming blocked: session limit reached ({run.attempted_sessions}/{run.max_sessions}).")

    active_count = (
        db.query(LiveAcceptanceSession)
        .filter(
            LiveAcceptanceSession.run_id == run_id,
            LiveAcceptanceSession.status.in_(["reserved", "active"]),
        )
        .count()
    )
    if active_count >= run.max_concurrent_sessions:
        raise LiveSafeguardError(f"Live AWS streaming blocked: concurrent live session cap reached ({active_count}/{run.max_concurrent_sessions}).")

    remaining_seconds = run.max_total_seconds - run.consumed_seconds - run.reserved_seconds
    if remaining_seconds <= 0:
        run.is_authorized = False
        run.mock_mode_restored = True
        db.commit()
        raise LiveSafeguardError(f"Live AWS streaming blocked: combined duration cap exhausted ({run.consumed_seconds:.1f}/{run.max_total_seconds}s).")

    if run.estimated_cost_usd >= run.max_budget_usd:
        run.is_authorized = False
        run.mock_mode_restored = True
        db.commit()
        raise LiveSafeguardError(f"Live AWS streaming blocked: estimated cost limit reached (${run.estimated_cost_usd:.4f}/${run.max_budget_usd:.2f}).")

    reserve_secs = float(min(run.max_session_seconds, remaining_seconds))
    run.attempted_sessions += 1
    run.reserved_seconds += reserve_secs
    run.mock_mode_restored = False

    sess = LiveAcceptanceSession(
        run_id=run_id,
        session_id=session_id,
        status="reserved",
        started_at=now,
        reserved_seconds=reserve_secs,
        cleanup_status="pending",
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return sess


def mark_session_active(db: Session, session_id: str) -> None:
    sess = db.query(LiveAcceptanceSession).filter(LiveAcceptanceSession.session_id == session_id).first()
    if sess is None:
        raise LiveSafeguardError(f"No safeguard reservation found for session '{session_id}'.")
    # Idempotent: assert_active_reservation() in sdk_transport atomically promotes reserved -> active.
    if sess.status == "active":
        return
    if sess.status != "reserved":
        raise LiveSafeguardError(
            f"Cannot mark session '{session_id}' active from status '{sess.status}'."
        )
    run = _lock_run_query(db, sess.run_id).first()
    sess.status = "active"
    sess.started_at = _utc_now()
    if run is not None:
        run.started_sessions += 1
    db.commit()


def finalize_live_session(
    db: Session,
    session_id: str,
    status: str = "completed",
    duration_seconds: float | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    error_message: str | None = None,
) -> None:
    sess = db.query(LiveAcceptanceSession).filter(LiveAcceptanceSession.session_id == session_id).first()
    if sess is None:
        return
    if sess.status in ("completed", "failed", "timeout", "abandoned", "emergency_stopped"):
        return

    now = _utc_now()
    started = _ensure_utc(sess.started_at) or now
    actual_secs = float(duration_seconds) if duration_seconds is not None else max(0.0, (now - started).total_seconds())
    cost = estimate_cost_usd(input_tokens, output_tokens)

    run = _lock_run_query(db, sess.run_id).first()
    if run is not None:
        run.reserved_seconds = max(0.0, run.reserved_seconds - sess.reserved_seconds)
        run.consumed_seconds += actual_secs
        run.input_tokens += max(0, input_tokens)
        run.output_tokens += max(0, output_tokens)
        run.estimated_cost_usd = round(run.estimated_cost_usd + cost, 6)
        if status == "completed":
            run.completed_sessions += 1
        else:
            run.failed_sessions += 1
        if (
            run.attempted_sessions >= run.max_sessions
            or run.consumed_seconds >= run.max_total_seconds
            or run.estimated_cost_usd >= run.max_budget_usd
            or run.emergency_stop
        ):
            run.is_authorized = False
            run.mock_mode_restored = True

    sess.status = status
    sess.ended_at = now
    sess.duration_seconds = actual_secs
    sess.input_tokens = max(0, input_tokens)
    sess.output_tokens = max(0, output_tokens)
    sess.estimated_cost_usd = cost
    sess.cleanup_status = "cleaned"
    sess.error_message = error_message
    db.commit()


def trigger_emergency_stop(db: Session, reason: str, run_id: str = DEFAULT_RUN_ID) -> None:
    run = _lock_run_query(db, run_id).first()
    if run is None:
        return
    run.emergency_stop = True
    run.emergency_reason = reason
    run.is_authorized = False
    run.mock_mode_restored = True
    now = _utc_now()
    active_rows = (
        db.query(LiveAcceptanceSession)
        .filter(
            LiveAcceptanceSession.run_id == run_id,
            LiveAcceptanceSession.status.in_(["reserved", "active"]),
        )
        .all()
    )
    for row in active_rows:
        started = _ensure_utc(row.started_at) or now
        row.duration_seconds = max(0.0, (now - started).total_seconds())
        row.ended_at = now
        row.status = "emergency_stopped"
        row.cleanup_status = "emergency_closed"
        row.error_message = reason
        run.reserved_seconds = max(0.0, run.reserved_seconds - row.reserved_seconds)
        run.consumed_seconds += row.duration_seconds
        run.failed_sessions += 1
    db.commit()


def recover_abandoned_sessions_on_startup(db: Session) -> int:
    """Marks any leftover reserved/active live sessions from a prior crash/restart as abandoned."""
    now = _utc_now()
    abandoned = (
        db.query(LiveAcceptanceSession)
        .filter(LiveAcceptanceSession.status.in_(["reserved", "active"]))
        .all()
    )
    count = 0
    for row in abandoned:
        run = _lock_run_query(db, row.run_id).first()
        started = _ensure_utc(row.started_at) or now
        elapsed = max(0.0, (now - started).total_seconds())
        row.status = "abandoned"
        row.ended_at = now
        row.duration_seconds = elapsed
        row.cleanup_status = "recovered_on_startup"
        row.error_message = "Abandoned by backend restart or unexpected termination."
        if run is not None:
            run.reserved_seconds = max(0.0, run.reserved_seconds - row.reserved_seconds)
            run.consumed_seconds += elapsed
            run.failed_sessions += 1
            if run.attempted_sessions >= run.max_sessions or run.consumed_seconds >= run.max_total_seconds:
                run.is_authorized = False
                run.mock_mode_restored = True
        count += 1

    # Also deactivate any expired authorized runs on startup
    for run in db.query(LiveAcceptanceRun).filter(LiveAcceptanceRun.is_authorized.is_(True)).all():
        exp = _ensure_utc(run.expires_at)
        if (exp is not None and now >= exp) or run.emergency_stop or run.attempted_sessions >= run.max_sessions:
            run.is_authorized = False
            run.mock_mode_restored = True
    db.commit()
    return count


def is_effective_mock_mode(db: Session, run_id: str = DEFAULT_RUN_ID) -> bool:
    if settings.USE_MOCK_VOICE or not settings.LIVE_TEST_APPROVED:
        return True
    run = db.query(LiveAcceptanceRun).filter(LiveAcceptanceRun.run_id == run_id).first()
    if run is None or not run.is_authorized or run.emergency_stop or run.mock_mode_restored:
        return True
    exp = _ensure_utc(run.expires_at)
    if exp is not None and _utc_now() >= exp:
        return True
    if run.attempted_sessions >= run.max_sessions or run.consumed_seconds >= run.max_total_seconds:
        return True
    return False


def assert_active_reservation(db: Session, session_id: str) -> None:
    """Hard single-use transport gate: atomically consumes a `reserved` row -> `active`
    so one reservation can NEVER authorize multiple concurrent or sequential streams.
    """
    q = db.query(LiveAcceptanceSession).filter(LiveAcceptanceSession.session_id == session_id)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        q = q.with_for_update()
    row = q.first()
    if row is None or row.status != "reserved":
        raise LiveSafeguardError(
            f"Direct AWS transport blocked: session '{session_id}' has no unused 'reserved' safeguard slot."
        )
    row.status = "active"
    row.started_at = _utc_now()
    run = _lock_run_query(db, row.run_id).first()
    if run is not None:
        run.started_sessions += 1
    db.commit()


async def run_stream_with_deadline(db: Session, session_id: str, stream_coro, max_seconds: float = 180.0):
    """Actively cancels an ongoing stream coroutine if it exceeds the configured deadline."""
    import asyncio
    try:
        return await asyncio.wait_for(stream_coro, timeout=max_seconds)
    except asyncio.TimeoutError:
        finalize_live_session(
            db,
            session_id,
            status="timeout",
            duration_seconds=max_seconds,
            error_message=f"Stream actively cancelled after {max_seconds}s deadline.",
        )
        raise LiveSafeguardError(f"Live stream '{session_id}' exceeded {max_seconds}s deadline and was cancelled.")
    except Exception as exc:
        finalize_live_session(db, session_id, status="failed", error_message=str(exc))
        raise
