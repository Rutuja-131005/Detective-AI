from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import AlibiStatus, EpistemicCategory, SuspectRiskLevel, sql_enum_values
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id


class Suspect(Base, TimestampMixin, SoftDeleteMixin):
    """Suspect or person-of-interest profile tied to an investigation case."""

    __tablename__ = "suspects"
    __table_args__ = (
        UniqueConstraint("case_id", "name", name="uq_suspects_case_name"),
        CheckConstraint(
            f"alibi_status IN ({sql_enum_values(AlibiStatus)})",
            name="valid_alibi_status",
        ),
        CheckConstraint(
            f"risk_label IN ({sql_enum_values(SuspectRiskLevel)})",
            name="valid_risk_label",
        ),
        Index("ix_suspects_case_alibi", "case_id", "alibi_status"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("SUS"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entity_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("extracted_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    role: Mapped[str] = mapped_column(String(140), nullable=False)
    relationship_to_case: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    risk_label: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SuspectRiskLevel.UNRESOLVED.value,
    )
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="")
    motive: Mapped[str] = mapped_column(Text, nullable=False, default="")
    opportunity: Mapped[str] = mapped_column(Text, nullable=False, default="")
    alibi_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    alibi_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=AlibiStatus.UNVERIFIED.value,
    )
    supporting_alibi: Mapped[str] = mapped_column(Text, nullable=False, default="")
    opposing_evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence_assessment: Mapped[str] = mapped_column(Text, nullable=False, default="")

    case: Mapped["Case"] = relationship(back_populates="suspects")  # noqa: F821
    canonical_entity: Mapped[Optional["ExtractedEntity"]] = relationship(  # noqa: F821
        back_populates="suspect_profiles",
        foreign_keys=[entity_id],
    )
    contradictions: Mapped[List["Contradiction"]] = relationship(  # noqa: F821
        back_populates="suspect_profile",
    )
    assessments: Mapped[List["SuspectAssessment"]] = relationship(
        back_populates="suspect",
        cascade="all, delete-orphan",
        order_by="SuspectAssessment.assessment_version.desc()",
    )


class SuspectAssessment(Base, TimestampMixin, SoftDeleteMixin):
    """Evidence-grounded, explainable multi-factor suspect evaluation snapshot tied to investigation version."""

    __tablename__ = "suspect_assessments"
    __table_args__ = (
        UniqueConstraint("suspect_id", "assessment_version", name="uq_suspect_assessment_version"),
        CheckConstraint("assessment_version >= 1", name="positive_assessment_version"),
        CheckConstraint("rubric_score >= 0.0 AND rubric_score <= 1.0", name="valid_rubric_score"),
        CheckConstraint(
            f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})",
            name="valid_epistemic_category",
        ),
        CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN "
            f"('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
        Index("ix_suspect_assessments_case_suspect", "case_id", "suspect_id"),
        Index("ix_suspect_assessments_session", "investigation_session_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("SAS"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    suspect_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("suspects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    investigation_session_id: Mapped[Optional[str]] = mapped_column(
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
    investigation_version_label: Mapped[str] = mapped_column(
        String(64), nullable=False, default="v1.0"
    )
    assessment_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    assessment_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Inconclusive"
    )
    confidence_tier: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Inconclusive"
    )
    rubric_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    alibi_consistency: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Unverified"
    )
    independent_source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_sources_collapsed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    analysis_payload: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    confidence_factors: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    evidence_references: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")

    epistemic_category: Mapped[str] = mapped_column(
        String(32), nullable=False, default=EpistemicCategory.HYPOTHESIS.value
    )
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    suspect: Mapped["Suspect"] = relationship(back_populates="assessments")
