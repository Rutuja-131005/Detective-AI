from datetime import datetime
from typing import Any, Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import AuditSeverity, sql_enum_values
from app.models.mixins import generate_prefixed_id, utc_now


class InvestigationAuditHistory(Base):
    """Append-only forensic audit trail for every mutation and analytical milestone."""

    __tablename__ = "investigation_audit_history"
    __table_args__ = (
        CheckConstraint(
            f"severity IN ({sql_enum_values(AuditSeverity)})",
            name="valid_severity",
        ),
        Index("ix_audit_case_created", "case_id", "created_at"),
        Index("ix_audit_entity", "entity_type", "entity_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("AUD"),
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    session_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("investigation_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    report_version_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("report_versions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=AuditSeverity.INFO.value,
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    highlight_ref: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    before_state: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    after_state: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    event_metadata: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        index=True,
    )

    case: Mapped["Case"] = relationship(back_populates="audit_history")  # noqa: F821
    actor: Mapped[Optional["User"]] = relationship(foreign_keys=[actor_user_id])  # noqa: F821
