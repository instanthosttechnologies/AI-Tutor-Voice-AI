"""Step 08.11 tests for DB-backed PersistentOperatingPolicy (restart-safe, idempotent)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.operating_usage import OperatingBudgetCounter, OperatingPolicyReservation
from app.services.voice.operating_policy import (
    OperatingPolicyConfig,
    OperatingPolicyError,
    estimate_cost_for_duration,
)
from app.services.voice.persistent_operating_policy import PersistentOperatingPolicy


def _make_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[OperatingPolicyReservation.__table__, OperatingBudgetCounter.__table__])
    return engine, sessionmaker(bind=engine)


def test_restart_recovery_and_idempotent_finalize():
    engine, Session = _make_session()
    cfg = OperatingPolicyConfig(enabled=True, max_concurrent_sessions=2, daily_budget_usd=1.0, monthly_budget_usd=5.0)
    t0 = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    try:
        # Worker 1 reserves session
        db1 = Session()
        p1 = PersistentOperatingPolicy(cfg)
        p1.reserve(db1, "pers_s1", now_dt=t0)
        db1.close()

        # Simulate full process restart -> new instance sees active reservation
        db2 = Session()
        p2 = PersistentOperatingPolicy(cfg)
        assert p2.snapshot(db2, t0)["active_sessions"] == 1
        with pytest.raises(OperatingPolicyError, match="already has"):
            p2.reserve(db2, "pers_s1", now_dt=t0)

        # Finalize twice -> charged ONLY once
        p2.finalize(db2, "pers_s1", status="completed", actual_usd=0.05, now_dt=t0 + timedelta(seconds=30))
        p2.finalize(db2, "pers_s1", status="completed", actual_usd=0.05, now_dt=t0 + timedelta(seconds=35))
        snap = p2.snapshot(db2, t0)
        assert snap["active_sessions"] == 0
        assert snap["daily_spent_usd"] == 0.05
        assert snap["monthly_spent_usd"] == 0.05
        db2.close()
    finally:
        engine.dispose()


def test_persistent_daily_monthly_and_idle_recovery():
    engine, Session = _make_session()
    unit = estimate_cost_for_duration(300)
    cfg = OperatingPolicyConfig(
        enabled=True,
        max_concurrent_sessions=2,
        idle_timeout_seconds=30,
        daily_budget_usd=unit * 1.5,
        monthly_budget_usd=unit * 2.5,
    )
    t0 = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    db = Session()
    try:
        p = PersistentOperatingPolicy(cfg)
        p.reserve(db, "idle_s1", now_dt=t0)
        with pytest.raises(OperatingPolicyError, match="Daily allocation"):
            p.reserve(db, "idle_s2", now_dt=t0 + timedelta(seconds=5))

        # Idle timeout recovery frees capacity after 35s
        p.reserve(db, "idle_s3", now_dt=t0 + timedelta(seconds=35))
        p.finalize(db, "idle_s3", status="completed", actual_usd=unit, now_dt=t0 + timedelta(seconds=60))

        # Next day allows fresh daily spend while carrying monthly total
        t1 = t0 + timedelta(days=1)
        p.reserve(db, "day2_s1", now_dt=t1)
        p.finalize(db, "day2_s1", status="completed", actual_usd=unit, now_dt=t1 + timedelta(seconds=10))

        # Day 3 exceeds monthly allocation (2.0 + 1.0 > 2.5)
        t2 = t0 + timedelta(days=2)
        with pytest.raises(OperatingPolicyError, match="Monthly allocation"):
            p.reserve(db, "day3_s1", now_dt=t2)
    finally:
        db.close()
        engine.dispose()


def test_persistent_concurrent_cap_enforcement():
    engine, Session = _make_session()
    cfg = OperatingPolicyConfig(enabled=True, max_concurrent_sessions=5, daily_budget_usd=5.0, monthly_budget_usd=10.0)
    t0 = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    db = Session()
    try:
        p = PersistentOperatingPolicy(cfg)
        for i in range(5):
            p.reserve(db, f"conc_{i}", now_dt=t0)
        with pytest.raises(OperatingPolicyError, match="Concurrent session limit"):
            p.reserve(db, "conc_5", now_dt=t0)
        assert p.snapshot(db, t0)["active_sessions"] == 5
        p.finalize(db, "conc_0", status="completed", now_dt=t0 + timedelta(seconds=10))
        assert p.snapshot(db, t0)["active_sessions"] == 4
        p.reserve(db, "conc_5", now_dt=t0 + timedelta(seconds=11))
        assert p.snapshot(db, t0)["active_sessions"] == 5
    finally:
        db.close()
        engine.dispose()
