"""Add versioned suspect_assessments table linked to investigation sessions and report versions.

Revision ID: 20261204_0004
Revises: 20261204_0003
Create Date: 2026-12-04 16:45:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.models.enums import EpistemicCategory, sql_enum_values

revision: str = "20261204_0004"
down_revision: Union[str, None] = "20261204_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "suspect_assessments",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("case_id", sa.String(length=64), nullable=False),
        sa.Column("suspect_id", sa.String(length=64), nullable=False),
        sa.Column("investigation_session_id", sa.String(length=64), nullable=True),
        sa.Column("report_version_id", sa.String(length=64), nullable=True),
        sa.Column("investigation_version_label", sa.String(length=64), nullable=False, server_default="v1.0"),
        sa.Column("assessment_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("assessment_status", sa.String(length=32), nullable=False, server_default="Inconclusive"),
        sa.Column("confidence_tier", sa.String(length=32), nullable=False, server_default="Inconclusive"),
        sa.Column("rubric_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("alibi_consistency", sa.String(length=32), nullable=False, server_default="Unverified"),
        sa.Column("independent_source_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_sources_collapsed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("analysis_payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("confidence_factors", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("evidence_references", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("epistemic_category", sa.String(length=32), nullable=False, server_default="HYPOTHESIS"),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_suspect_assessments"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_suspect_assessments_case_id_cases"),
        sa.ForeignKeyConstraint(["suspect_id"], ["suspects.id"], ondelete="CASCADE", name="fk_suspect_assessments_suspect_id_suspects"),
        sa.ForeignKeyConstraint(["investigation_session_id"], ["investigation_sessions.id"], ondelete="SET NULL", name="fk_suspect_assessments_session_id"),
        sa.ForeignKeyConstraint(["report_version_id"], ["report_versions.id"], ondelete="SET NULL", name="fk_suspect_assessments_report_version_id"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="SET NULL", name="fk_suspect_assessments_deleted_by_id_users"),
        sa.UniqueConstraint("suspect_id", "assessment_version", name="uq_suspect_assessment_version"),
        sa.CheckConstraint("assessment_version >= 1", name="positive_assessment_version"),
        sa.CheckConstraint("rubric_score >= 0.0 AND rubric_score <= 1.0", name="valid_rubric_score"),
        sa.CheckConstraint(
            f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})",
            name="valid_epistemic_category",
        ),
        sa.CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN ('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
    )
    op.create_index("ix_suspect_assessments_id", "suspect_assessments", ["id"])
    op.create_index("ix_suspect_assessments_case_id", "suspect_assessments", ["case_id"])
    op.create_index("ix_suspect_assessments_suspect_id", "suspect_assessments", ["suspect_id"])
    op.create_index("ix_suspect_assessments_case_suspect", "suspect_assessments", ["case_id", "suspect_id"])
    op.create_index("ix_suspect_assessments_session", "suspect_assessments", ["investigation_session_id"])
    op.create_index("ix_suspect_assessments_deleted_at", "suspect_assessments", ["deleted_at"])


def downgrade() -> None:
    op.drop_index("ix_suspect_assessments_deleted_at", table_name="suspect_assessments")
    op.drop_index("ix_suspect_assessments_session", table_name="suspect_assessments")
    op.drop_index("ix_suspect_assessments_case_suspect", table_name="suspect_assessments")
    op.drop_index("ix_suspect_assessments_suspect_id", table_name="suspect_assessments")
    op.drop_index("ix_suspect_assessments_case_id", table_name="suspect_assessments")
    op.drop_index("ix_suspect_assessments_id", table_name="suspect_assessments")
    op.drop_table("suspect_assessments")
