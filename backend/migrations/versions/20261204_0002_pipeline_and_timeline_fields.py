"""Add evidence processing status, claim type provenance, and timeline certainty fields.

Revision ID: 20261204_0002
Revises: 20261204_0001
Create Date: 2026-12-04 16:05:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.models.enums import TimestampCertainty, sql_enum_values

revision: str = "20261204_0002"
down_revision: Union[str, None] = "20261204_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("evidence_documents") as batch_op:
        batch_op.add_column(
            sa.Column("processing_status", sa.String(length=32), nullable=False, server_default="PENDING")
        )
        batch_op.add_column(sa.Column("processing_error", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("processing_attempts", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("evidence_claims") as batch_op:
        batch_op.add_column(
            sa.Column(
                "claim_type",
                sa.String(length=48),
                nullable=False,
                server_default="REPORTED_OBSERVATION",
            )
        )
        batch_op.add_column(
            sa.Column("claim_metadata", sa.JSON(), nullable=False, server_default="{}")
        )

    with op.batch_alter_table("events") as batch_op:
        batch_op.add_column(sa.Column("occurred_end_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column(
                "original_timestamp_text",
                sa.String(length=160),
                nullable=False,
                server_default="",
            )
        )
        batch_op.add_column(sa.Column("timezone_name", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column(
                "timestamp_certainty",
                sa.String(length=32),
                nullable=False,
                server_default=TimestampCertainty.EXACT.value,
            )
        )
        batch_op.add_column(
            sa.Column("people_involved", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.add_column(
            sa.Column(
                "ordering_uncertain",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column("ordering_note", sa.Text(), nullable=False, server_default="")
        )
        batch_op.create_check_constraint(
            "ck_events_valid_timestamp_certainty",
            f"timestamp_certainty IN ({sql_enum_values(TimestampCertainty)})",
        )


def downgrade() -> None:
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint("ck_events_valid_timestamp_certainty", type_="check")
        batch_op.drop_column("ordering_note")
        batch_op.drop_column("ordering_uncertain")
        batch_op.drop_column("people_involved")
        batch_op.drop_column("timestamp_certainty")
        batch_op.drop_column("timezone_name")
        batch_op.drop_column("original_timestamp_text")
        batch_op.drop_column("occurred_end_at")

    with op.batch_alter_table("evidence_claims") as batch_op:
        batch_op.drop_column("claim_metadata")
        batch_op.drop_column("claim_type")

    with op.batch_alter_table("evidence_documents") as batch_op:
        batch_op.drop_column("processed_at")
        batch_op.drop_column("processing_attempts")
        batch_op.drop_column("processing_error")
        batch_op.drop_column("processing_status")
