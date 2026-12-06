"""Add expanded contradiction classification statuses and metadata column.

Revision ID: 20261204_0003
Revises: 20261204_0002
Create Date: 2026-12-04 16:20:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.models.enums import ContradictionStatus, sql_enum_values

revision: str = "20261204_0003"
down_revision: Union[str, None] = "20261204_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_PREV_STATUSES = "'Confirmed', 'Possible', 'Resolved', 'Dismissed'"


def _find_status_check_name() -> str | None:
    bind = op.get_bind()
    checks = sa.inspect(bind).get_check_constraints("contradictions")
    for chk in checks:
        sqltext = (chk.get("sqltext") or "").lower()
        name = chk.get("name")
        if name and "status" in sqltext and "contradiction" not in sqltext:
            return name
    return None


def upgrade() -> None:
    existing_ck = _find_status_check_name()
    with op.batch_alter_table("contradictions") as batch_op:
        if existing_ck:
            batch_op.drop_constraint(existing_ck.removeprefix("ck_contradictions_"), type_="check")
        batch_op.add_column(
            sa.Column(
                "contradiction_metadata",
                sa.JSON(),
                nullable=False,
                server_default="{}",
            )
        )
        batch_op.create_check_constraint(
            "valid_status",
            f"status IN ({sql_enum_values(ContradictionStatus)})",
        )


def downgrade() -> None:
    existing_ck = _find_status_check_name()
    with op.batch_alter_table("contradictions") as batch_op:
        if existing_ck:
            batch_op.drop_constraint(existing_ck.removeprefix("ck_contradictions_"), type_="check")
        batch_op.drop_column("contradiction_metadata")
        batch_op.create_check_constraint(
            "valid_status",
            f"status IN ({_PREV_STATUSES})",
        )
