"""add_investigation_workbench_and_evidence_files

Revision ID: d91f4e8c7a12
Revises: c2a7e91f4b03
Create Date: 2026-12-11 23:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d91f4e8c7a12"
down_revision: Union[str, Sequence[str], None] = "c2a7e91f4b03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Investigation Workbench & Evidence Management."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("ALTER TYPE investigation_status_enum ADD VALUE IF NOT EXISTS 'escalated'"))
        op.execute(
            sa.text(
                "ALTER TABLE investigation_cases DROP CONSTRAINT IF EXISTS ck_investigation_cases_ck_investigation_cases_source_module"
            )
        )
        op.execute(
            sa.text(
                "ALTER TABLE investigation_cases DROP CONSTRAINT IF EXISTS ck_investigation_cases_source_module"
            )
        )
        op.execute(
            sa.text(
                "ALTER TABLE investigation_cases ADD CONSTRAINT ck_investigation_cases_source_module CHECK (source_module IN ('bidder', 'contracts', 'tender'))"
            )
        )

    op.add_column(
        "investigation_cases",
        sa.Column("case_number", sa.String(length=64), server_default=sa.text("'CASE-LEGACY'"), nullable=False),
    )
    op.add_column("investigation_cases", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("investigation_cases", sa.Column("due_date", sa.DateTime(timezone=True), nullable=True))
    op.add_column("investigation_cases", sa.Column("disposition_reason", sa.Text(), nullable=True))
    op.create_index(op.f("ix_investigation_cases_case_number"), "investigation_cases", ["case_number"])

    op.add_column("evidence", sa.Column("linked_finding", sa.String(length=120), nullable=True))
    op.add_column("evidence", sa.Column("file_name", sa.String(length=255), nullable=True))
    op.add_column("evidence", sa.Column("file_path", sa.String(length=512), nullable=True))
    op.add_column("evidence", sa.Column("mime_type", sa.String(length=120), nullable=True))
    op.add_column("evidence", sa.Column("file_size_bytes", sa.Integer(), nullable=True))
    op.add_column("evidence", sa.Column("checksum_sha256", sa.String(length=64), nullable=True))
    op.add_column("evidence", sa.Column("uploaded_by", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_evidence_uploaded_by_users", "evidence", "users", ["uploaded_by"], ["id"])

    op.add_column("case_assignments", sa.Column("assigned_by", sa.Uuid(), nullable=True))
    op.add_column("case_assignments", sa.Column("reason", sa.Text(), nullable=True))
    op.add_column("case_assignments", sa.Column("due_date", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_case_assignments_assigned_by_users", "case_assignments", "users", ["assigned_by"], ["id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_case_assignments_assigned_by_users", "case_assignments", type_="foreignkey")
    op.drop_column("case_assignments", "due_date")
    op.drop_column("case_assignments", "reason")
    op.drop_column("case_assignments", "assigned_by")
    op.drop_constraint("fk_evidence_uploaded_by_users", "evidence", type_="foreignkey")
    op.drop_column("evidence", "uploaded_by")
    op.drop_column("evidence", "checksum_sha256")
    op.drop_column("evidence", "file_size_bytes")
    op.drop_column("evidence", "mime_type")
    op.drop_column("evidence", "file_path")
    op.drop_column("evidence", "file_name")
    op.drop_column("evidence", "linked_finding")
    op.drop_index(op.f("ix_investigation_cases_case_number"), table_name="investigation_cases")
    op.drop_column("investigation_cases", "disposition_reason")
    op.drop_column("investigation_cases", "due_date")
    op.drop_column("investigation_cases", "description")
    op.drop_column("investigation_cases", "case_number")
