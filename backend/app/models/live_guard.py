"""PostgreSQL-backed Persistent Live AWS Acceptance Safeguard Models."""
from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, TimestampMixin


class LiveAcceptanceRun(Base, TimestampMixin):
    __tablename__ = "live_acceptance_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    is_authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_sessions: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    attempted_sessions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_sessions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_sessions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_sessions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_session_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=180)
    max_total_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=900)
    max_concurrent_sessions: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_auto_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    consumed_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_budget_usd: Mapped[float] = mapped_column(Float, nullable=False, default=3.00)
    emergency_stop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    emergency_reason: Mapped[str] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    mock_mode_restored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class LiveAcceptanceSession(Base, TimestampMixin):
    __tablename__ = "live_acceptance_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("live_acceptance_runs.run_id", ondelete="CASCADE"), nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="reserved")  # reserved|active|completed|failed|timeout|abandoned|emergency_stopped
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    reserved_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=180.0)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cleanup_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    error_message: Mapped[str] = mapped_column(Text, nullable=True)
