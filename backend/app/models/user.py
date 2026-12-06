from datetime import datetime
from typing import List

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import UserRole, sql_enum_values
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id, utc_now


class User(Base, TimestampMixin, SoftDeleteMixin):
    """Authenticated investigator, analyst, reviewer, or administrator account."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ({sql_enum_values(UserRole)})", name="valid_role"),
        Index("ix_users_role_active", "role", "is_active"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("USR"),
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    username: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default=UserRole.ANALYST.value)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    owned_cases: Mapped[List["Case"]] = relationship(  # noqa: F821
        back_populates="owner",
        foreign_keys="Case.owner_id",
    )
    started_sessions: Mapped[List["InvestigationSession"]] = relationship(  # noqa: F821
        back_populates="started_by",
        foreign_keys="InvestigationSession.started_by_id",
    )
    asked_questions: Mapped[List["InvestigationQA"]] = relationship(  # noqa: F821
        back_populates="asked_by",
        foreign_keys="InvestigationQA.asked_by_id",
    )
    authored_report_versions: Mapped[List["ReportVersion"]] = relationship(  # noqa: F821
        back_populates="authored_by",
        foreign_keys="ReportVersion.authored_by_id",
    )


class RevokedToken(Base):
    """Persistent store of revoked JWT token identifiers (JTI) surviving restarts."""

    __tablename__ = "revoked_tokens"
    __table_args__ = (Index("ix_revoked_tokens_expires_at", "expires_at"),)

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    revoked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
