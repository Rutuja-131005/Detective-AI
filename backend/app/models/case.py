from typing import List, Optional

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import CaseDifficulty, CaseStatus, sql_enum_values
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id


class Case(Base, TimestampMixin, SoftDeleteMixin):
    """Investigation dossier owned by an investigator and scoping all case evidence."""

    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint(
            f"difficulty IN ({sql_enum_values(CaseDifficulty)})",
            name="valid_difficulty",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(CaseStatus)})",
            name="valid_status",
        ),
        CheckConstraint(
            "extraction_progress >= 0 AND extraction_progress <= 100",
            name="extraction_progress_range",
        ),
        Index("ix_cases_owner_status", "owner_id", "status"),
        Index("ix_cases_updated_at", "updated_at"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("CASE"),
        index=True,
    )
    owner_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subtitle: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        default="Active Forensic Workspace",
    )
    scope: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    difficulty: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CaseDifficulty.MEDIUM.value,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CaseStatus.ACTIVE.value,
    )
    extraction_progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_report_version_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            "report_versions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_cases_current_report_version_id",
        ),
        nullable=True,
        default=None,
    )

    owner: Mapped["User"] = relationship(  # noqa: F821
        back_populates="owned_cases",
        foreign_keys=[owner_id],
    )
    suspects: Mapped[List["Suspect"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    evidence_documents: Mapped[List["EvidenceDocument"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    evidence_claims: Mapped[List["EvidenceClaim"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    extracted_entities: Mapped[List["ExtractedEntity"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    events: Mapped[List["Event"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    timeline_events: Mapped[List["Event"]] = relationship(  # noqa: F821
        back_populates="case",
        viewonly=True,
    )
    entity_relationships: Mapped[List["EntityRelationship"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    contradictions: Mapped[List["Contradiction"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    investigation_sessions: Mapped[List["InvestigationSession"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    investigation_reports: Mapped[List["InvestigationReport"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    audit_history: Mapped[List["InvestigationAuditHistory"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
