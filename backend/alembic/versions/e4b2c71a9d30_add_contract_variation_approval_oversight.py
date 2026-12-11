"""add_contract_variation_approval_oversight

Revision ID: e4b2c71a9d30
Revises: d91f4e8c7a12
Create Date: 2026-12-11 23:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4b2c71a9d30"
down_revision: Union[str, Sequence[str], None] = "d91f4e8c7a12"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Contract Variation & Financial Oversight."""
    op.add_column("contract_changes", sa.Column("proposed_revised_value", sa.Numeric(precision=14, scale=2), nullable=True))
    op.add_column("contract_changes", sa.Column("variation_pct", sa.Numeric(precision=8, scale=2), nullable=True))
    op.add_column(
        "contract_changes",
        sa.Column("approval_status", sa.String(length=40), server_default=sa.text("'approved'"), nullable=False),
    )
    op.add_column("contract_changes", sa.Column("requested_by", sa.String(length=150), nullable=True))
    op.add_column("contract_changes", sa.Column("decision_reason", sa.Text(), nullable=True))
    op.add_column("contract_changes", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("contract_changes", sa.Column("supporting_doc_name", sa.String(length=255), nullable=True))
    op.add_column("contract_changes", sa.Column("supporting_doc_checksum", sa.String(length=64), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("contract_changes", "supporting_doc_checksum")
    op.drop_column("contract_changes", "supporting_doc_name")
    op.drop_column("contract_changes", "decided_at")
    op.drop_column("contract_changes", "decision_reason")
    op.drop_column("contract_changes", "requested_by")
    op.drop_column("contract_changes", "approval_status")
    op.drop_column("contract_changes", "variation_pct")
    op.drop_column("contract_changes", "proposed_revised_value")
