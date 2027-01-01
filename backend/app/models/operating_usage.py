"""Additive SQLAlchemy models for persistent multi-worker Continuous Operating Policy."""
from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, Integer, String, UniqueConstraint

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class OperatingPolicyReservation(Base):
    __tablename__ = "operating_policy_reservations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(128), unique=True, nullable=False, index=True)
    status = Column(String(32), nullable=False, default="active", index=True)  # active|finalized|expired|failed
    day_key = Column(String(10), nullable=False, index=True)   # YYYY-MM-DD (UTC)
    month_key = Column(String(7), nullable=False, index=True)  # YYYY-MM (UTC)
    max_duration_seconds = Column(Integer, nullable=False, default=300)
    reserved_usd = Column(Float, nullable=False, default=0.0)
    actual_usd = Column(Float, nullable=False, default=0.0)
    duration_seconds = Column(Float, nullable=False, default=0.0)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    last_activity_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    ended_at = Column(DateTime(timezone=True), nullable=True)


class OperatingBudgetCounter(Base):
    __tablename__ = "operating_budget_counters"
    __table_args__ = (
        UniqueConstraint("period_type", "period_key", name="uq_op_budget_period"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    period_type = Column(String(16), nullable=False)  # day | month
    period_key = Column(String(16), nullable=False)   # YYYY-MM-DD | YYYY-MM
    spent_usd = Column(Float, nullable=False, default=0.0)
    sessions_completed = Column(Integer, nullable=False, default=0)
    sessions_failed = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
