"""Application-Enforced Bounded Live AWS Testing Safeguards (Task 4).

Enforces strict caps during authorized live Amazon Nova Sonic acceptance testing:
- Maximum 5 live conversations
- Maximum 180 seconds (3 minutes) per session
- Maximum 900 seconds (15 minutes) combined duration
- Zero automatic retries on unexpected errors

Note: Application caps limit session count and duration; they are NOT a hard
AWS billing cutoff. Always configure an AWS Budgets alert alongside live tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict


MAX_LIVE_SESSIONS = 5
MAX_SECONDS_PER_SESSION = 180
MAX_TOTAL_SECONDS = 900
MAX_AUTO_RETRIES = 0
ESTIMATED_BUDGET_USD = 3.00


@dataclass
class LiveBudgetTracker:
    max_sessions: int = MAX_LIVE_SESSIONS
    max_seconds_per_session: int = MAX_SECONDS_PER_SESSION
    max_total_seconds: int = MAX_TOTAL_SECONDS
    sessions_started: int = 0
    total_seconds_used: float = 0.0
    active_sessions: Dict[str, float] = field(default_factory=dict)
    terminated_reason: str | None = None

    def can_start_session(self) -> bool:
        if self.terminated_reason is not None:
            return False
        if self.sessions_started >= self.max_sessions:
            return False
        if self.total_seconds_used >= self.max_total_seconds:
            return False
        return True

    def register_session_start(self, session_id: str, start_ts: float) -> None:
        if not self.can_start_session():
            raise RuntimeError(
                f"Live AWS session blocked by safeguard cap "
                f"(sessions={self.sessions_started}/{self.max_sessions}, "
                f"seconds={self.total_seconds_used:.1f}/{self.max_total_seconds}, "
                f"reason={self.terminated_reason}). Restore USE_MOCK_VOICE=true."
            )
        self.sessions_started += 1
        self.active_sessions[session_id] = start_ts

    def check_session_elapsed(self, session_id: str, now_ts: float) -> None:
        started = self.active_sessions.get(session_id)
        if started is None:
            return
        elapsed = max(0.0, now_ts - started)
        if elapsed > self.max_seconds_per_session:
            self.terminated_reason = f"Session '{session_id}' exceeded {self.max_seconds_per_session}s cap."
            raise RuntimeError(self.terminated_reason)
        if (self.total_seconds_used + elapsed) > self.max_total_seconds:
            self.terminated_reason = f"Combined live duration exceeded {self.max_total_seconds}s cap."
            raise RuntimeError(self.terminated_reason)

    def register_session_end(self, session_id: str, end_ts: float) -> float:
        started = self.active_sessions.pop(session_id, None)
        if started is None:
            return 0.0
        elapsed = max(0.0, end_ts - started)
        self.total_seconds_used += elapsed
        return elapsed

    def should_restore_mock_mode(self) -> bool:
        return not self.can_start_session()

    def trigger_emergency_stop(self, reason: str) -> None:
        self.terminated_reason = reason
        self.active_sessions.clear()


live_budget_tracker = LiveBudgetTracker()
