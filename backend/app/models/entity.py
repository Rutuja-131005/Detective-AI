from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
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
from app.models.enums import (
    EntityType,
    EpistemicCategory,
    MentionRole,
    RelationshipVerificationStatus,
    sql_enum_values,
)
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id, utc_now


class ExtractedEntity(Base, TimestampMixin, SoftDeleteMixin):
    """Canonical entity (person, location, device, badge, org) extracted inside a case."""

    __tablename__ = "extracted_entities"
    __table_args__ = (
        UniqueConstraint(
            "case_id",
            "entity_type",
            "normalized_name",
            name="uq_entities_case_type_norm",
        ),
        CheckConstraint(
            f"entity_type IN ({sql_enum_values(EntityType)})",
            name="valid_entity_type",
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
        Index("ix_entities_case_type", "case_id", "entity_type"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("ENT"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    aliases: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    attributes: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)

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

    case: Mapped["Case"] = relationship(back_populates="extracted_entities")  # noqa: F821
    suspect_profiles: Mapped[List["Suspect"]] = relationship(  # noqa: F821
        back_populates="canonical_entity",
    )
    claim_mentions: Mapped[List["ClaimEntityMention"]] = relationship(
        back_populates="entity",
        cascade="all, delete-orphan",
    )
    outgoing_relationships: Mapped[List["EntityRelationship"]] = relationship(
        back_populates="source_entity",
        foreign_keys="EntityRelationship.source_entity_id",
        cascade="all, delete-orphan",
    )
    incoming_relationships: Mapped[List["EntityRelationship"]] = relationship(
        back_populates="target_entity",
        foreign_keys="EntityRelationship.target_entity_id",
        cascade="all, delete-orphan",
    )


class ClaimEntityMention(Base):
    """Many-to-many association linking evidence claims to referenced entities."""

    __tablename__ = "claim_entity_mentions"
    __table_args__ = (
        UniqueConstraint("claim_id", "entity_id", "mention_role", name="uq_claim_entity_role"),
        CheckConstraint(
            f"mention_role IN ({sql_enum_values(MentionRole)})",
            name="valid_mention_role",
        ),
        Index("ix_claim_entity_claim_id", "claim_id"),
        Index("ix_claim_entity_entity_id", "entity_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("CEM"),
    )
    claim_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    entity_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("extracted_entities.id", ondelete="CASCADE"),
        nullable=False,
    )
    mention_role: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        default=MentionRole.SUBJECT.value,
    )
    mention_text: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    char_offset_in_claim: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    claim: Mapped["EvidenceClaim"] = relationship(back_populates="entity_mentions")  # noqa: F821
    entity: Mapped["ExtractedEntity"] = relationship(back_populates="claim_mentions")


class EntityRelationship(Base, TimestampMixin, SoftDeleteMixin):
    """Directed relationship edge between two extracted entities grounded in evidence."""

    __tablename__ = "entity_relationships"
    __table_args__ = (
        CheckConstraint("source_entity_id <> target_entity_id", name="no_self_loop"),
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(RelationshipVerificationStatus)})",
            name="valid_verification_status",
        ),
        CheckConstraint(
            f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})",
            name="valid_epistemic_category",
        ),
        CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="valid_confidence",
        ),
        CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN "
            f"('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
        UniqueConstraint(
            "case_id",
            "source_entity_id",
            "target_entity_id",
            "relationship_type",
            "supporting_claim_id",
            name="uq_entity_rel_edge",
        ),
        Index("ix_entity_rel_case_type", "case_id", "relationship_type"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("REL"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_entity_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("extracted_entities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_entity_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("extracted_entities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")

    supporting_claim_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("evidence_claims.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    supporting_evidence_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("evidence_documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=RelationshipVerificationStatus.EXTRACTED.value,
    )
    epistemic_category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EpistemicCategory.EXTRACTED_CLAIM.value,
    )
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    human_verified_by_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    valid_from: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped["Case"] = relationship(back_populates="entity_relationships")  # noqa: F821
    source_entity: Mapped["ExtractedEntity"] = relationship(
        back_populates="outgoing_relationships",
        foreign_keys=[source_entity_id],
    )
    target_entity: Mapped["ExtractedEntity"] = relationship(
        back_populates="incoming_relationships",
        foreign_keys=[target_entity_id],
    )
    supporting_claim: Mapped[Optional["EvidenceClaim"]] = relationship(  # noqa: F821
        foreign_keys=[supporting_claim_id],
    )
    supporting_evidence: Mapped[Optional["EvidenceDocument"]] = relationship(  # noqa: F821
        foreign_keys=[supporting_evidence_id],
    )
