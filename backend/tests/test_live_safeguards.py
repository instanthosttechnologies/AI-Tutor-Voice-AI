"""Unit tests for bounded live AWS testing safeguards (no AWS calls)."""
from __future__ import annotations

import pytest
from app.services.voice.live_safeguards import (
    ESTIMATED_BUDGET_USD,
    MAX_AUTO_RETRIES,
    MAX_LIVE_SESSIONS,
    MAX_SECONDS_PER_SESSION,
    MAX_TOTAL_SECONDS,
    LiveBudgetTracker,
)


def test_default_limits_enforced():
    assert MAX_LIVE_SESSIONS == 5
    assert MAX_SECONDS_PER_SESSION == 180
    assert MAX_TOTAL_SECONDS == 900
    assert MAX_AUTO_RETRIES == 0
    assert ESTIMATED_BUDGET_USD == 3.00


def test_blocks_after_five_sessions():
    t = LiveBudgetTracker()
    for i in range(5):
        t.register_session_start(f"s-{i}", float(i * 100))
        t.register_session_end(f"s-{i}", float(i * 100 + 30))
    assert t.should_restore_mock_mode() is True
    with pytest.raises(RuntimeError):
        t.register_session_start("s-6", 999.0)


def test_blocks_session_exceeding_3_minutes():
    t = LiveBudgetTracker()
    t.register_session_start("s-long", 0.0)
    with pytest.raises(RuntimeError, match="180s"):
        t.check_session_elapsed("s-long", 181.0)
    assert t.should_restore_mock_mode() is True


def test_blocks_combined_15_minute_limit():
    t = LiveBudgetTracker()
    t.total_seconds_used = 850.0
    t.register_session_start("s-cap", 0.0)
    with pytest.raises(RuntimeError, match="900s"):
        t.check_session_elapsed("s-cap", 60.0)


def test_emergency_stop_restores_mock_mode():
    t = LiveBudgetTracker()
    t.register_session_start("s-err", 0.0)
    t.trigger_emergency_stop("HTTP 403 unauthorized")
    assert t.should_restore_mock_mode() is True
    assert t.active_sessions == {}
    with pytest.raises(RuntimeError):
        t.register_session_start("s-after", 10.0)
