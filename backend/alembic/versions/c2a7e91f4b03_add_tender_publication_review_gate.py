"""add_tender_publication_review_gate

Revision ID: c2a7e91f4b03
Revises: bedee2f2d11e
Create Date: 2026-12-11 23:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2a7e91f4b03"
down_revision: Union[str, Sequence[str], None] = "bedee2f2d11e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Tender Publication Review & Approval Gate."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for val in (
            "ANALYSIS_PENDING",
            "REVISION_REQUESTED",
            "RESUBMITTED",
            "ESCALATED",
            "APPROVED_FOR_PUBLICATION",
            "REJECTED",
        ):
            op.execute(sa.text(f"ALTER TYPE tender_publication_status ADD VALUE IF NOT EXISTS '{val}'"))

    op.add_column(
        "tender_documents",
        sa.Column("version_number", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )

    op.create_table(
        "tender_finding_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("finding_key", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("recommendation", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("officer_comment", sa.Text(), nullable=True),
        sa.Column("assigned_to", sa.Uuid(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["tender_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"]),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tender_finding_reviews_tender_id"), "tender_finding_reviews", ["tender_id"])
    op.create_index(op.f("ix_tender_finding_reviews_analysis_id"), "tender_finding_reviews", ["analysis_id"])
    op.create_index(op.f("ix_tender_finding_reviews_finding_key"), "tender_finding_reviews", ["finding_key"])

    op.create_table(
        "tender_approval_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("from_status", sa.String(length=64), nullable=False),
        sa.Column("to_status", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tender_approval_history_tender_id"), "tender_approval_history", ["tender_id"])

    op.create_table(
        "tender_revision_comparisons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("previous_document_id", sa.Uuid(), nullable=False),
        sa.Column("new_document_id", sa.Uuid(), nullable=False),
        sa.Column("added_lines", sa.JSON(), nullable=False),
        sa.Column("removed_lines", sa.JSON(), nullable=False),
        sa.Column("modified_clauses", sa.JSON(), nullable=False),
        sa.Column("remaining_flags", sa.JSON(), nullable=False),
        sa.Column("resolved_flags", sa.JSON(), nullable=False),
        sa.Column("new_flags", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["new_document_id"], ["tender_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["previous_document_id"], ["tender_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_tender_revision_comparisons_tender_id"),
        "tender_revision_comparisons",
        ["tender_id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_tender_revision_comparisons_tender_id"), table_name="tender_revision_comparisons")
    op.drop_table("tender_revision_comparisons")
    op.drop_index(op.f("ix_tender_approval_history_tender_id"), table_name="tender_approval_history")
    op.drop_table("tender_approval_history")
    op.drop_index(op.f("ix_tender_finding_reviews_finding_key"), table_name="tender_finding_reviews")
    op.drop_index(op.f("ix_tender_finding_reviews_analysis_id"), table_name="tender_finding_reviews")
    op.drop_index(op.f("ix_tender_finding_reviews_tender_id"), table_name="tender_finding_reviews")
    op.drop_table("tender_finding_reviews")
    op.drop_column("tender_documents", "version_number")
