"""Step 08.9 tests for ContinuousOperatingPolicy (offline, zero AWS calls).

Verifies normal reusable operating policy is completely separate from the locked
2-attempt historical testing ledgers and enforces concurrency, duration, idle
timeout, daily/monthly UTC allocations, and expired reservation recovery.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import threading
import pytest

from app.services.voice.operating_policy import (
    ContinuousOperatingPolicy,
    OperatingPolicyConfig,
    OperatingPolicyError,
    estimate_cost_for_duration,
)


def test_disabled_by_default_fails_closed():
    policy = ContinuousOperatingPolicy()
    with pytest.raises(OperatingPolicyError, match="disabled"):
        policy.reserve("s1")


def test_repeated_sessions_exceed_two_attempt_test_cap():
    policy = ContinuousOperatingPolicy(OperatingPolicyConfig(enabled=True, max_concurrent_sessions=2))
    now = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    for i in range(10):
        sid = f"customer_{i}"
        policy.reserve(sid, requested_duration_seconds=60, now_dt=now, now_mono=float(i * 100))
        res = policy.finalize(sid, status="completed", now_mono=float(i * 100 + 20))
        assert res is not None and res.status == "finalized"
    snap = policy.snapshot(now)
    assert snap["total_sessions_started"] == 10
    assert snap["total_sessions_finalized"] == 10
    assert snap["active_sessions"] == 0


def test_concurrent_capacity_atomic_enforcement():
    policy = ContinuousOperatingPolicy(OperatingPolicyConfig(enabled=True, max_concurrent_sessions=5, daily_budget_usd=5.0))
    now = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    granted = []
    rejected = []
    lock = threading.Lock()

    def attempt(idx: int):
        try:
            r = policy.reserve(f"c_{idx}", now_dt=now, now_mono=100.0)
            with lock:
                granted.append(r.session_id)
        except OperatingPolicyError:
            with lock:
                rejected.append(idx)

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(granted) == 5
    assert len(rejected) == 7
    # Ending one frees ONLY its slot without affecting the other 4
    policy.finalize(granted[0], now_mono=110.0)
    assert policy.snapshot(now)["active_sessions"] == 4
    policy.reserve("replacement", now_dt=now, now_mono=111.0)
    assert policy.snapshot(now)["active_sessions"] == 5


def test_daily_and_monthly_budget_enforcement_and_rollover():
    unit_cost = estimate_cost_for_duration(300)
    policy = ContinuousOperatingPolicy(
        OperatingPolicyConfig(
            enabled=True,
            max_concurrent_sessions=5,
            daily_budget_usd=unit_cost * 1.5,
            monthly_budget_usd=unit_cost * 2.5,
        )
    )
    day1 = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    policy.reserve("d1_s1", now_dt=day1, now_mono=0.0)
    with pytest.raises(OperatingPolicyError, match="Daily allocation"):
        policy.reserve("d1_s2", now_dt=day1, now_mono=1.0)
    policy.finalize("d1_s1", status="completed", actual_usd=unit_cost, now_mono=300.0)

    # Next UTC day rolls daily budget while keeping monthly spend
    day2 = day1 + timedelta(days=1)
    policy.reserve("d2_s1", now_dt=day2, now_mono=400.0)
    policy.finalize("d2_s1", status="completed", actual_usd=unit_cost, now_mono=700.0)

    # 3rd day hits monthly ceiling (2.0 + 1.0 > 2.5)
    day3 = day2 + timedelta(days=1)
    with pytest.raises(OperatingPolicyError, match="Monthly allocation"):
        policy.reserve("d3_s1", now_dt=day3, now_mono=800.0)


def test_idle_timeout_duration_limit_and_expired_recovery():
    policy = ContinuousOperatingPolicy(
        OperatingPolicyConfig(
            enabled=True,
            max_concurrent_sessions=1,
            max_session_duration_seconds=120,
            idle_timeout_seconds=30,
        )
    )
    now = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    policy.reserve("s_idle", now_dt=now, now_mono=10.0)
    assert policy.check_session_limits("s_idle", now_mono=25.0) is None
    assert policy.check_session_limits("s_idle", now_mono=41.0) == "idle_timeout"
    # Automatic recovery clears orphaned idle reservation so new learner can connect
    recovered = policy.recover_expired(now_mono=45.0)
    assert recovered == 1
    assert policy.snapshot(now)["active_sessions"] == 0
    policy.reserve("s_next", now_dt=now, now_mono=50.0)
    policy.touch_activity("s_next", now_mono=150.0)
    assert policy.check_session_limits("s_next", now_mono=175.0) == "duration_limit"


def test_duplicate_reservation_and_recovery_after_failure():
    policy = ContinuousOperatingPolicy(OperatingPolicyConfig(enabled=True, max_concurrent_sessions=1))
    now = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    policy.reserve("dup_s1", now_dt=now, now_mono=0.0)
    with pytest.raises(OperatingPolicyError, match="already holds"):
        policy.reserve("dup_s1", now_dt=now, now_mono=1.0)
    policy.finalize("dup_s1", status="failed", now_mono=5.0)
    assert policy.snapshot(now)["total_sessions_failed"] == 1
    assert policy.snapshot(now)["active_sessions"] == 0
    policy.reserve("after_fail", now_dt=now, now_mono=6.0)
    policy.finalize("after_fail", status="completed", now_mono=12.0)
    assert policy.snapshot(now)["total_sessions_finalized"] == 1


def test_factory_continuous_policy_gate(monkeypatch):
    from app.core.config import settings
    from app.services.voice.factory import get_voice_driver
    from app.services.voice.nova_sonic_driver import AmazonNovaSonicDriver

    monkeypatch.setattr(settings, "USE_MOCK_VOICE", False)
    monkeypatch.setattr(settings, "LIVE_TEST_APPROVED", True)
    monkeypatch.setattr(settings, "VOICE_POLICY_MODE", "continuous")

    # Fails closed when OPERATING_POLICY_ENABLED=False
    monkeypatch.setattr(settings, "OPERATING_POLICY_ENABLED", False)
    with pytest.raises(OperatingPolicyError, match="disabled"):
        get_voice_driver()

    # Returns AmazonNovaSonicDriver when admin explicitly enables continuous policy
    monkeypatch.setattr(settings, "OPERATING_POLICY_ENABLED", True)
    drv = get_voice_driver()
    assert isinstance(drv, AmazonNovaSonicDriver)

