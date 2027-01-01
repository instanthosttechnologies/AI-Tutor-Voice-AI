"""Continuous AWS Operating Policy Manager (Step 08.9).

Cleanly separates normal reusable customer operation from bounded, locked
acceptance-testing ledgers (`step08_3_live_acceptance`, `step08_5_hindi_hinglish_live`,
`step08_7_owner_mic_live`).

Key guarantees:
- Administrator-controlled activation (`enabled=False` by default).
- Thread-safe atomic reservations (cannot oversubscribe concurrent capacity).
- Separate per-session duration cap, idle timeout, daily USD allocation, and
  monthly USD allocation (with UTC day/month rollover).
- Zero automatic paid retries (`max_auto_retries=0`).
- Conservative pre-reservation cost estimate + reconciliation on finalize.
- Expired reservation recovery so orphaned disconnects never starve capacity.
- Normal sessions are NOT restricted to the 2-attempt historical testing cap.

NOTE: Application allocations are conservative internal controls, NOT a
guaranteed hard AWS billing cutoff. Always keep AWS Budgets alerts configured.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple


# Conservative Amazon Nova 2 Sonic audio pricing estimates (USD per 1M tokens)
EST_INPUT_USD_PER_M = 3.60
EST_OUTPUT_USD_PER_M = 14.40
EST_TOKENS_PER_SEC_IN = 25.0
EST_TOKENS_PER_SEC_OUT = 25.0


class OperatingPolicyError(PermissionError):
    """Raised when a session violates the active continuous operating policy."""


@dataclass
class OperatingPolicyConfig:
    enabled: bool = False
    max_concurrent_sessions: int = 5
    max_session_duration_seconds: int = 300
    idle_timeout_seconds: int = 60
    daily_budget_usd: float = 0.50
    monthly_budget_usd: float = 5.00
    max_auto_retries: int = 0
    reservation_ttl_seconds: int = 360


@dataclass
class OperatingReservation:
    session_id: str
    started_mono: float
    last_activity_mono: float
    max_duration_seconds: int
    reserved_usd: float
    day_key: str
    month_key: str
    status: str = "active"  # active | finalized | expired | failed
    actual_usd: float = 0.0
    duration_seconds: float = 0.0


def estimate_cost_for_duration(duration_seconds: float) -> float:
    """Conservative upper-bound cost estimate for a voice session of `duration_seconds`."""
    secs = max(0.0, float(duration_seconds))
    in_cost = (secs * EST_TOKENS_PER_SEC_IN / 1_000_000.0) * EST_INPUT_USD_PER_M
    out_cost = (secs * EST_TOKENS_PER_SEC_OUT / 1_000_000.0) * EST_OUTPUT_USD_PER_M
    return round(in_cost + out_cost, 6)


def _utc_keys(now: Optional[datetime] = None) -> Tuple[str, str]:
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m")


class ContinuousOperatingPolicy:
    """Thread-safe reusable operating policy engine for ongoing customer conversations."""

    def __init__(self, config: Optional[OperatingPolicyConfig] = None):
        self.config = config or OperatingPolicyConfig()
        self._lock = threading.Lock()
        self._reservations: Dict[str, OperatingReservation] = {}
        self._daily_spent_usd: Dict[str, float] = {}
        self._monthly_spent_usd: Dict[str, float] = {}
        self._total_sessions_started = 0
        self._total_sessions_finalized = 0
        self._total_sessions_failed = 0

    def _recover_expired_locked(self, now_mono: float) -> int:
        recovered = 0
        for sid, res in list(self._reservations.items()):
            if res.status != "active":
                continue
            elapsed = max(0.0, now_mono - res.started_mono)
            idle = max(0.0, now_mono - res.last_activity_mono)
            if elapsed >= self.config.reservation_ttl_seconds or idle >= self.config.idle_timeout_seconds:
                actual = estimate_cost_for_duration(elapsed)
                res.status = "expired"
                res.duration_seconds = round(elapsed, 3)
                res.actual_usd = actual
                self._daily_spent_usd[res.day_key] = self._daily_spent_usd.get(res.day_key, 0.0) + actual
                self._monthly_spent_usd[res.month_key] = self._monthly_spent_usd.get(res.month_key, 0.0) + actual
                self._total_sessions_failed += 1
                self._reservations.pop(sid, None)
                recovered += 1
        return recovered

    def recover_expired(self, now_mono: Optional[float] = None) -> int:
        with self._lock:
            return self._recover_expired_locked(time.monotonic() if now_mono is None else now_mono)

    def _reserved_budget_locked(self, day_key: str, month_key: str) -> Tuple[float, float]:
        day_res = sum(r.reserved_usd for r in self._reservations.values() if r.status == "active" and r.day_key == day_key)
        mon_res = sum(r.reserved_usd for r in self._reservations.values() if r.status == "active" and r.month_key == month_key)
        return day_res, mon_res

    def reserve(
        self,
        session_id: str,
        *,
        requested_duration_seconds: Optional[int] = None,
        now_dt: Optional[datetime] = None,
        now_mono: Optional[float] = None,
    ) -> OperatingReservation:
        if not session_id or not str(session_id).strip():
            raise OperatingPolicyError("Session identifier is required.")
        now_m = time.monotonic() if now_mono is None else now_mono
        day_key, month_key = _utc_keys(now_dt)

        with self._lock:
            if not self.config.enabled:
                raise OperatingPolicyError("Continuous live operating policy is disabled (administrator activation required).")

            self._recover_expired_locked(now_m)

            if session_id in self._reservations:
                raise OperatingPolicyError(f"Session '{session_id}' already holds an active operating reservation.")

            active_count = sum(1 for r in self._reservations.values() if r.status == "active")
            if active_count >= self.config.max_concurrent_sessions:
                raise OperatingPolicyError(
                    f"Concurrent session limit reached ({active_count}/{self.config.max_concurrent_sessions})."
                )

            dur = min(
                int(requested_duration_seconds or self.config.max_session_duration_seconds),
                self.config.max_session_duration_seconds,
            )
            dur = max(1, dur)
            reserve_usd = estimate_cost_for_duration(dur)

            day_res, mon_res = self._reserved_budget_locked(day_key, month_key)
            day_committed = self._daily_spent_usd.get(day_key, 0.0) + day_res
            mon_committed = self._monthly_spent_usd.get(month_key, 0.0) + mon_res

            if (day_committed + reserve_usd) > self.config.daily_budget_usd:
                raise OperatingPolicyError(
                    f"Daily allocation reached (${day_committed:.4f} / ${self.config.daily_budget_usd:.2f})."
                )
            if (mon_committed + reserve_usd) > self.config.monthly_budget_usd:
                raise OperatingPolicyError(
                    f"Monthly allocation reached (${mon_committed:.4f} / ${self.config.monthly_budget_usd:.2f})."
                )

            res = OperatingReservation(
                session_id=session_id,
                started_mono=now_m,
                last_activity_mono=now_m,
                max_duration_seconds=dur,
                reserved_usd=reserve_usd,
                day_key=day_key,
                month_key=month_key,
            )
            self._reservations[session_id] = res
            self._total_sessions_started += 1
            return res

    def touch_activity(self, session_id: str, now_mono: Optional[float] = None) -> None:
        now_m = time.monotonic() if now_mono is None else now_mono
        with self._lock:
            res = self._reservations.get(session_id)
            if res is not None and res.status == "active":
                res.last_activity_mono = now_m

    def check_session_limits(self, session_id: str, now_mono: Optional[float] = None) -> Optional[str]:
        now_m = time.monotonic() if now_mono is None else now_mono
        with self._lock:
            res = self._reservations.get(session_id)
            if res is None:
                return "missing_reservation"
            if (now_m - res.started_mono) >= res.max_duration_seconds:
                return "duration_limit"
            if (now_m - res.last_activity_mono) >= self.config.idle_timeout_seconds:
                return "idle_timeout"
            return None

    def finalize(
        self,
        session_id: str,
        *,
        status: str = "completed",
        actual_usd: Optional[float] = None,
        now_mono: Optional[float] = None,
    ) -> Optional[OperatingReservation]:
        now_m = time.monotonic() if now_mono is None else now_mono
        with self._lock:
            res = self._reservations.pop(session_id, None)
            if res is None:
                return None
            elapsed = max(0.0, now_m - res.started_mono)
            charged = estimate_cost_for_duration(elapsed) if actual_usd is None else max(0.0, float(actual_usd))
            res.status = "finalized" if status == "completed" else "failed"
            res.duration_seconds = round(elapsed, 3)
            res.actual_usd = round(charged, 6)
            self._daily_spent_usd[res.day_key] = round(self._daily_spent_usd.get(res.day_key, 0.0) + charged, 6)
            self._monthly_spent_usd[res.month_key] = round(self._monthly_spent_usd.get(res.month_key, 0.0) + charged, 6)
            if status == "completed":
                self._total_sessions_finalized += 1
            else:
                self._total_sessions_failed += 1
            return res

    def snapshot(self, now_dt: Optional[datetime] = None) -> dict:
        day_key, month_key = _utc_keys(now_dt)
        with self._lock:
            day_res, mon_res = self._reserved_budget_locked(day_key, month_key)
            return {
                "enabled": self.config.enabled,
                "active_sessions": len(self._reservations),
                "max_concurrent_sessions": self.config.max_concurrent_sessions,
                "max_session_duration_seconds": self.config.max_session_duration_seconds,
                "idle_timeout_seconds": self.config.idle_timeout_seconds,
                "day_key": day_key,
                "month_key": month_key,
                "daily_spent_usd": round(self._daily_spent_usd.get(day_key, 0.0), 6),
                "daily_reserved_usd": round(day_res, 6),
                "daily_budget_usd": self.config.daily_budget_usd,
                "monthly_spent_usd": round(self._monthly_spent_usd.get(month_key, 0.0), 6),
                "monthly_reserved_usd": round(mon_res, 6),
                "monthly_budget_usd": self.config.monthly_budget_usd,
                "total_sessions_started": self._total_sessions_started,
                "total_sessions_finalized": self._total_sessions_finalized,
                "total_sessions_failed": self._total_sessions_failed,
            }


_default_policy: Optional[ContinuousOperatingPolicy] = None


def get_operating_policy() -> ContinuousOperatingPolicy:
    """Returns process-wide ContinuousOperatingPolicy configured from settings."""
    global _default_policy
    if _default_policy is None:
        from app.core.config import settings
        _default_policy = ContinuousOperatingPolicy(
            OperatingPolicyConfig(
                enabled=bool(getattr(settings, "OPERATING_POLICY_ENABLED", False)),
                max_concurrent_sessions=int(getattr(settings, "OPERATING_MAX_CONCURRENT_SESSIONS", 5)),
                max_session_duration_seconds=int(getattr(settings, "OPERATING_MAX_SESSION_SECONDS", 300)),
                idle_timeout_seconds=int(getattr(settings, "OPERATING_IDLE_TIMEOUT_SECONDS", 60)),
                daily_budget_usd=float(getattr(settings, "OPERATING_DAILY_BUDGET_USD", 0.50)),
                monthly_budget_usd=float(getattr(settings, "OPERATING_MONTHLY_BUDGET_USD", 5.00)),
                max_auto_retries=0,
            )
        )
    return _default_policy

