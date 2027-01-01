"""Protect Stripe entitlement state from out-of-order webhooks.

Revision ID: 0011_stripe_event_ordering
Revises: 0010_auth_sessions
"""

from alembic import op
import sqlalchemy as sa

revision = "0011_stripe_event_ordering"
down_revision = "0010_auth_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("stripe_latest_event_created", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.add_column("users", sa.Column("stripe_latest_event_id", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "stripe_latest_event_id")
    op.drop_column("users", "stripe_latest_event_created")
