"""PostgreSQL-backed Persistent Continuous Operating Policy (Step 08.11).

Provides cross-worker, restart-safe atomic reservations and daily/monthly USD
budget accounting using existing PostgreSQL infrastructure (no Redis required).
Historical testing ledgers (`live_acceptance_runs`) remain completely separate.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session

from app.models.operating_usage import OperatingBudgetCounter, OperatingPolicyReservation
from app.services.voice.operating_policy import (
    OperatingPolicyConfig,
    OperatingPolicyError,
    estimate_cost_for_duration,
)


def _utc_now(now: Optional[datetime] = None) -> datetime:
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class PersistentOperatingPolicy:
    """Database-backed reusable operating policy safe across workers and restarts."""

    def __init__(self, config: Optional[OperatingPolicyConfig] = None):
        self.config = config or OperatingPolicyConfig()

    def _get_or_create_counter(self, db: Session, period_type: str, period_key: str) -> OperatingBudgetCounter:
        q = db.query(OperatingBudgetCounter).filter(
            OperatingBudgetCounter.period_type == period_type,
            OperatingBudgetCounter.period_key == period_key,
        )
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            q = q.with_for_update()
        row = q.first()
        if row is None:
            row = OperatingBudgetCounter(
                period_type=period_type,
                period_key=period_key,
                spent_usd=0.0,
                sessions_completed=0,
                sessions_failed=0,
                updated_at=_utc_now(),
            )
            db.add(row)
            db.flush()
        return row

    def _recover_expired_locked(self, db: Session, now: datetime) -> int:
        q = db.query(OperatingPolicyReservation).filter(OperatingPolicyReservation.status == "active")
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            q = q.with_for_update()
        recovered = 0
        for row in q.all():
            elapsed = max(0.0, (now - _as_utc(row.started_at)).total_seconds())
            idle = max(0.0, (now - _as_utc(row.last_activity_at)).total_seconds())
            if elapsed >= self.config.reservation_ttl_seconds or idle >= self.config.idle_timeout_seconds:
                charged = estimate_cost_for_duration(elapsed)
                row.status = "expired"
                row.duration_seconds = round(elapsed, 3)
                row.actual_usd = charged
                row.ended_at = now
                day_c = self._get_or_create_counter(db, "day", row.day_key)
                mon_c = self._get_or_create_counter(db, "month", row.month_key)
                day_c.spent_usd = round(day_c.spent_usd + charged, 6)
                day_c.sessions_failed += 1
                day_c.updated_at = now
                mon_c.spent_usd = round(mon_c.spent_usd + charged, 6)
                mon_c.sessions_failed += 1
                mon_c.updated_at = now
                recovered += 1
        return recovered

    def reserve(
        self,
        db: Session,
        session_id: str,
        *,
        requested_duration_seconds: Optional[int] = None,
        now_dt: Optional[datetime] = None,
    ) -> OperatingPolicyReservation:
        if not self.config.enabled:
            raise OperatingPolicyError("Continuous live operating policy is disabled (administrator activation required).")
        if not session_id or not str(session_id).strip():
            raise OperatingPolicyError("Session identifier is required.")

        now = _utc_now(now_dt)
        day_key = now.strftime("%Y-%m-%d")
        month_key = now.strftime("%Y-%m")

        # Lock day & month counters first to serialize concurrent reservations on PostgreSQL
        day_c = self._get_or_create_counter(db, "day", day_key)
        mon_c = self._get_or_create_counter(db, "month", month_key)
        self._recover_expired_locked(db, now)

        existing = db.query(OperatingPolicyReservation).filter(
            OperatingPolicyReservation.session_id == session_id
        ).first()
        if existing is not None:
            db.rollback()
            raise OperatingPolicyError(f"Session '{session_id}' already has a persistent operating reservation.")

        active_rows = db.query(OperatingPolicyReservation).filter(
            OperatingPolicyReservation.status == "active"
        ).all()
        if len(active_rows) >= self.config.max_concurrent_sessions:
            db.rollback()
            raise OperatingPolicyError(
                f"Concurrent session limit reached ({len(active_rows)}/{self.config.max_concurrent_sessions})."
            )

        dur = min(
            int(requested_duration_seconds or self.config.max_session_duration_seconds),
            self.config.max_session_duration_seconds,
        )
        dur = max(1, dur)
        reserve_usd = estimate_cost_for_duration(dur)

        day_reserved = sum(r.reserved_usd for r in active_rows if r.day_key == day_key)
        mon_reserved = sum(r.reserved_usd for r in active_rows if r.month_key == month_key)

        if (day_c.spent_usd + day_reserved + reserve_usd) > self.config.daily_budget_usd:
            db.rollback()
            raise OperatingPolicyError(
                f"Daily allocation reached (${day_c.spent_usd + day_reserved:.4f} / ${self.config.daily_budget_usd:.2f})."
            )
        if (mon_c.spent_usd + mon_reserved + reserve_usd) > self.config.monthly_budget_usd:
            db.rollback()
            raise OperatingPolicyError(
                f"Monthly allocation reached (${mon_c.spent_usd + mon_reserved:.4f} / ${self.config.monthly_budget_usd:.2f})."
            )

        row = OperatingPolicyReservation(
            session_id=session_id,
            status="active",
            day_key=day_key,
            month_key=month_key,
            max_duration_seconds=dur,
            reserved_usd=reserve_usd,
            started_at=now,
            last_activity_at=now,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    def touch_activity(self, db: Session, session_id: str, now_dt: Optional[datetime] = None) -> None:
        now = _utc_now(now_dt)
        row = db.query(OperatingPolicyReservation).filter(
            OperatingPolicyReservation.session_id == session_id,
            OperatingPolicyReservation.status == "active",
        ).first()
        if row is not None:
            row.last_activity_at = now
            db.commit()

    def finalize(
        self,
        db: Session,
        session_id: str,
        *,
        status: str = "completed",
        actual_usd: Optional[float] = None,
        now_dt: Optional[datetime] = None,
    ) -> Optional[OperatingPolicyReservation]:
        now = _utc_now(now_dt)
        q = db.query(OperatingPolicyReservation).filter(
            OperatingPolicyReservation.session_id == session_id
        )
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            q = q.with_for_update()
        row = q.first()
        if row is None or row.status != "active":
            return row  # Idempotent: double finalize never double-charges

        elapsed = max(0.0, (now - _as_utc(row.started_at)).total_seconds())
        charged = estimate_cost_for_duration(elapsed) if actual_usd is None else max(0.0, float(actual_usd))

        row.status = "finalized" if status == "completed" else "failed"
        row.duration_seconds = round(elapsed, 3)
        row.actual_usd = round(charged, 6)
        row.ended_at = now

        day_c = self._get_or_create_counter(db, "day", row.day_key)
        mon_c = self._get_or_create_counter(db, "month", row.month_key)
        day_c.spent_usd = round(day_c.spent_usd + charged, 6)
        mon_c.spent_usd = round(mon_c.spent_usd + charged, 6)
        if status == "completed":
            day_c.sessions_completed += 1
            mon_c.sessions_completed += 1
        else:
            day_c.sessions_failed += 1
            mon_c.sessions_failed += 1
        day_c.updated_at = now
        mon_c.updated_at = now

        db.commit()
        db.refresh(row)
        return row

    def snapshot(self, db: Session, now_dt: Optional[datetime] = None) -> dict:
        now = _utc_now(now_dt)
        day_key = now.strftime("%Y-%m-%d")
        month_key = now.strftime("%Y-%m")
        day_c = db.query(OperatingBudgetCounter).filter_by(period_type="day", period_key=day_key).first()
        mon_c = db.query(OperatingBudgetCounter).filter_by(period_type="month", period_key=month_key).first()
        active_rows = db.query(OperatingPolicyReservation).filter_by(status="active").all()
        return {
            "enabled": self.config.enabled,
            "active_sessions": len(active_rows),
            "max_concurrent_sessions": self.config.max_concurrent_sessions,
            "daily_spent_usd": round(day_c.spent_usd if day_c else 0.0, 6),
            "daily_reserved_usd": round(sum(r.reserved_usd for r in active_rows if r.day_key == day_key), 6),
            "daily_budget_usd": self.config.daily_budget_usd,
            "monthly_spent_usd": round(mon_c.spent_usd if mon_c else 0.0, 6),
            "monthly_reserved_usd": round(sum(r.reserved_usd for r in active_rows if r.month_key == month_key), 6),
            "monthly_budget_usd": self.config.monthly_budget_usd,
        }
