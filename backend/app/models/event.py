from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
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
    EpistemicCategory,
    EventSupportRole,
    EventVerificationStatus,
    TimestampCertainty,
    sql_enum_values,
)
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id, utc_now


class Event(Base, TimestampMixin, SoftDeleteMixin):
    """Chronological investigative event supported by one or more evidence claims."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(EventVerificationStatus)})",
            name="valid_verification_status",
        ),
        CheckConstraint(
            f"timestamp_certainty IN ({sql_enum_values(TimestampCertainty)})",
            name="valid_timestamp_certainty",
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
        Index("ix_events_case_occurred", "case_id", "occurred_at"),
        Index("ix_events_case_verification", "case_id", "verification_status"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("EVT"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    primary_evidence_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("evidence_documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_entity_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("extracted_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    location_entity_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("extracted_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    occurred_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    occurred_end_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    original_timestamp_text: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    timezone_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    timestamp_certainty: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=TimestampCertainty.EXACT.value,
    )
    date_label: Mapped[str] = mapped_column(String(64), nullable=False)
    time_label: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actor_name: Mapped[str] = mapped_column(String(140), nullable=False, default="Unidentified")
    people_involved: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    location_name: Mapped[str] = mapped_column(String(160), nullable=False, default="Unspecified")
    ordering_uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ordering_note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EventVerificationStatus.UNKNOWN.value,
    )
    epistemic_category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EpistemicCategory.EXTRACTED_CLAIM.value,
    )
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    human_verified_by_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    human_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    case: Mapped["Case"] = relationship(back_populates="events")  # noqa: F821
    primary_evidence: Mapped[Optional["EvidenceDocument"]] = relationship(  # noqa: F821
        foreign_keys=[primary_evidence_id],
    )
    actor_entity: Mapped[Optional["ExtractedEntity"]] = relationship(  # noqa: F821
        foreign_keys=[actor_entity_id],
    )
    location_entity: Mapped[Optional["ExtractedEntity"]] = relationship(  # noqa: F821
        foreign_keys=[location_entity_id],
    )
    claim_supports: Mapped[List["EventClaimSupport"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )

    @property
    def evidence_ids(self) -> List[str]:
        seen: list[str] = []
        if self.primary_evidence_id:
            seen.append(self.primary_evidence_id)
        for link in self.claim_supports:
            if (
                link.claim is not None
                and link.claim.deleted_at is None
                and link.claim.evidence_document_id not in seen
            ):
                seen.append(link.claim.evidence_document_id)
        return seen

    @property
    def source_locations(self) -> List[str]:
        locations: list[str] = []
        for link in self.claim_supports:
            if link.claim is not None and link.claim.deleted_at is None:
                label = link.claim.source_location_label
                if label and label not in locations:
                    locations.append(label)
        return locations


class EventClaimSupport(Base):
    """Many-to-many link allowing one event to be supported by multiple evidence claims."""

    __tablename__ = "event_claim_supports"
    __table_args__ = (
        UniqueConstraint("event_id", "claim_id", name="uq_event_claim_support"),
        CheckConstraint(
            f"support_role IN ({sql_enum_values(EventSupportRole)})",
            name="valid_support_role",
        ),
        CheckConstraint("confidence >= 0.0 AND confidence <= 1.0", name="valid_confidence"),
        Index("ix_event_claim_event_id", "event_id"),
        Index("ix_event_claim_claim_id", "claim_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("ECS"),
    )
    event_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    support_role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EventSupportRole.CORROBORATING.value,
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    event: Mapped["Event"] = relationship(back_populates="claim_supports")
    claim: Mapped["EvidenceClaim"] = relationship(back_populates="event_supports")  # noqa: F821
