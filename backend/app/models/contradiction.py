from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import (
    ContradictionClaimSide,
    ContradictionSeverity,
    ContradictionStatus,
    EpistemicCategory,
    sql_enum_values,
)
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id, utc_now


class Contradiction(Base, TimestampMixin, SoftDeleteMixin):
    """Objective discrepancy referencing at least two distinct conflicting evidence claims."""

    __tablename__ = "contradictions"
    __table_args__ = (
        CheckConstraint("primary_claim_id <> conflicting_claim_id", name="distinct_claims"),
        CheckConstraint(
            f"status IN ({sql_enum_values(ContradictionStatus)})",
            name="valid_status",
        ),
        CheckConstraint(
            f"severity IN ({sql_enum_values(ContradictionSeverity)})",
            name="valid_severity",
        ),
        CheckConstraint(
            f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})",
            name="valid_epistemic_category",
        ),
        CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN "
            f"('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
        Index("ix_contradictions_case_status", "case_id", "status"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("CTR"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    suspect_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("suspects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    primary_claim_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_claims.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    conflicting_claim_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_claims.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    suspect_name: Mapped[str] = mapped_column(String(140), nullable=False, default="Unidentified")
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ContradictionStatus.POSSIBLE.value,
    )
    severity: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ContradictionSeverity.MEDIUM.value,
    )
    contradiction_type: Mapped[str] = mapped_column(String(48), nullable=False, default="TIME_CONTRADICTION")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    contradiction_metadata: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)

    epistemic_category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EpistemicCategory.HYPOTHESIS.value,
    )
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reviewed_by_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped["Case"] = relationship(back_populates="contradictions")  # noqa: F821
    suspect_profile: Mapped[Optional["Suspect"]] = relationship(  # noqa: F821
        back_populates="contradictions",
        foreign_keys=[suspect_id],
    )
    event: Mapped[Optional["Event"]] = relationship(foreign_keys=[event_id])  # noqa: F821
    primary_claim: Mapped["EvidenceClaim"] = relationship(  # noqa: F821
        foreign_keys=[primary_claim_id],
    )
    conflicting_claim: Mapped["EvidenceClaim"] = relationship(  # noqa: F821
        foreign_keys=[conflicting_claim_id],
    )
    claim_links: Mapped[List["ContradictionClaim"]] = relationship(
        back_populates="contradiction",
        cascade="all, delete-orphan",
    )


class ContradictionClaim(Base):
    """Association table supporting 2+ conflicting claims linked to a contradiction."""

    __tablename__ = "contradiction_claims"
    __table_args__ = (
        UniqueConstraint("contradiction_id", "claim_id", name="uq_contradiction_claim"),
        CheckConstraint(
            f"claim_side IN ({sql_enum_values(ContradictionClaimSide)})",
            name="valid_claim_side",
        ),
        Index("ix_contradiction_claims_ctr_id", "contradiction_id"),
        Index("ix_contradiction_claims_clm_id", "claim_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("CCL"),
    )
    contradiction_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("contradictions.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_side: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=ContradictionClaimSide.ADDITIONAL.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    contradiction: Mapped["Contradiction"] = relationship(back_populates="claim_links")
    claim: Mapped["EvidenceClaim"] = relationship(back_populates="contradiction_links")  # noqa: F821
