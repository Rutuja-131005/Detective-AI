"""Add investigation_reasoning_steps table and structured JSON report/reinvestigation columns.

Revision ID: 20261204_0005
Revises: 20261204_0004
Create Date: 2026-12-04 16:52:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261204_0005"
down_revision: Union[str, None] = "20261204_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investigation_reasoning_steps",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("case_id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("step_name", sa.String(length=120), nullable=False),
        sa.Column("input_references", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("retrieved_evidence_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("processing_result", sa.Text(), nullable=False, server_default=""),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="COMPLETED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_investigation_reasoning_steps"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE", name="fk_reasoning_steps_case_id"),
        sa.ForeignKeyConstraint(["session_id"], ["investigation_sessions.id"], ondelete="CASCADE", name="fk_reasoning_steps_session_id"),
        sa.CheckConstraint("step_order >= 1", name="positive_step_order"),
    )
    op.create_index("ix_investigation_reasoning_steps_id", "investigation_reasoning_steps", ["id"])
    op.create_index("ix_investigation_reasoning_steps_case_id", "investigation_reasoning_steps", ["case_id"])
    op.create_index("ix_investigation_reasoning_steps_session_id", "investigation_reasoning_steps", ["session_id"])
    op.create_index("ix_reasoning_steps_session_order", "investigation_reasoning_steps", ["session_id", "step_order"])
    op.create_index("ix_reasoning_steps_case", "investigation_reasoning_steps", ["case_id", "created_at"])

    with op.batch_alter_table("report_versions") as batch_op:
        batch_op.add_column(sa.Column("structured_sections", sa.JSON(), nullable=False, server_default="{}"))
        batch_op.add_column(sa.Column("reinvestigation_diff", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    with op.batch_alter_table("report_versions") as batch_op:
        batch_op.drop_column("reinvestigation_diff")
        batch_op.drop_column("structured_sections")

    op.drop_index("ix_reasoning_steps_case", table_name="investigation_reasoning_steps")
    op.drop_index("ix_reasoning_steps_session_order", table_name="investigation_reasoning_steps")
    op.drop_index("ix_investigation_reasoning_steps_session_id", table_name="investigation_reasoning_steps")
    op.drop_index("ix_investigation_reasoning_steps_case_id", table_name="investigation_reasoning_steps")
    op.drop_index("ix_investigation_reasoning_steps_id", table_name="investigation_reasoning_steps")
    op.drop_table("investigation_reasoning_steps")
