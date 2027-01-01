"""Add persistent continuous operating policy accounting tables (Step 08.11).

Revision ID: 0005_operating_accounting
Revises: 0004_transcript_encryption
Create Date: 2027-01-01
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0005_operating_accounting"
down_revision = "0004_transcript_encryption"
branch_labels = None
depends_on = None


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "operating_policy_reservations" not in existing:
        op.create_table(
            "operating_policy_reservations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("session_id", sa.String(length=128), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
            sa.Column("day_key", sa.String(length=10), nullable=False),
            sa.Column("month_key", sa.String(length=7), nullable=False),
            sa.Column("max_duration_seconds", sa.Integer(), nullable=False, server_default="300"),
            sa.Column("reserved_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("actual_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_op_res_session_id", "operating_policy_reservations", ["session_id"], unique=True)
        op.create_index("ix_op_res_status", "operating_policy_reservations", ["status"], unique=False)
        op.create_index("ix_op_res_day_key", "operating_policy_reservations", ["day_key"], unique=False)
        op.create_index("ix_op_res_month_key", "operating_policy_reservations", ["month_key"], unique=False)

    if "operating_budget_counters" not in existing:
        op.create_table(
            "operating_budget_counters",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("period_type", sa.String(length=16), nullable=False),
            sa.Column("period_key", sa.String(length=16), nullable=False),
            sa.Column("spent_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("sessions_completed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sessions_failed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("period_type", "period_key", name="uq_op_budget_period"),
        )


def downgrade() -> None:
    op.drop_table("operating_budget_counters")
    op.drop_index("ix_op_res_month_key", table_name="operating_policy_reservations")
    op.drop_index("ix_op_res_day_key", table_name="operating_policy_reservations")
    op.drop_index("ix_op_res_status", table_name="operating_policy_reservations")
    op.drop_index("ix_op_res_session_id", table_name="operating_policy_reservations")
    op.drop_table("operating_policy_reservations")
