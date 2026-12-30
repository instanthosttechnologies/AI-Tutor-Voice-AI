"""Add persistent live AWS acceptance safeguard tables.

Revision ID: 0002_live_acceptance_safeguards
Revises: 0001_initial_schema
Create Date: 2026-12-30
"""
from alembic import op
from app.db.base import Base
import app.models  # noqa: F401

revision = "0002_live_acceptance_safeguards"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_table("live_acceptance_sessions")
    op.drop_table("live_acceptance_runs")
