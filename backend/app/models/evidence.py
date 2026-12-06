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

from app.core.config import get_settings
from app.database.base import Base
from app.database.pgvector_support import get_embedding_column_type
from app.models.enums import (
    ClaimType,
    EpistemicCategory,
    EvidenceProcessingStatus,
    EvidenceVerificationStatus,
    ProvenanceOrigin,
    sql_enum_values,
)
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id, utc_now

_settings = get_settings()


class EvidenceDocument(Base, TimestampMixin, SoftDeleteMixin):
    """Primary evidence artifact storing immutable original source content and provenance."""

    __tablename__ = "evidence_documents"
    __table_args__ = (
        UniqueConstraint("case_id", "source_sha256", name="uq_evidence_case_sha256"),
        CheckConstraint("byte_size >= 0", name="non_negative_byte_size"),
        CheckConstraint(
            f"verification_status IN ({sql_enum_values(EvidenceVerificationStatus)})",
            name="valid_verification_status",
        ),
        CheckConstraint(
            f"epistemic_category = '{EpistemicCategory.ORIGINAL_SOURCE.value}'",
            name="must_be_original_source",
        ),
        Index("ix_evidence_case_status", "case_id", "verification_status"),
        Index("ix_evidence_case_session", "case_id", "introduced_in_session_id"),
        Index("ix_evidence_case_report_version", "case_id", "introduced_in_report_version_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("EV"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ingested_by_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    introduced_in_session_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            "investigation_sessions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_evidence_introduced_in_session_id",
        ),
        nullable=True,
        index=True,
    )
    introduced_in_report_version_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            "report_versions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_evidence_introduced_in_report_version_id",
        ),
        nullable=True,
        index=True,
    )
    is_post_report_evidence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False, default="TXT")
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False, default="text/plain")
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_category: Mapped[str] = mapped_column(String(64), nullable=False, default="Document")
    source_uri: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    source_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    source_recorded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvidenceVerificationStatus.PENDING.value,
    )
    processing_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvidenceProcessingStatus.PENDING.value,
    )
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processing_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    epistemic_category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EpistemicCategory.ORIGINAL_SOURCE.value,
    )

    raw_content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_lines: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suspect: Mapped[str] = mapped_column(String(120), nullable=False, default="Unidentified")
    location: Mapped[str] = mapped_column(String(160), nullable=False, default="Unspecified")
    provenance_metadata: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    embedding: Mapped[Optional[Any]] = mapped_column(
        get_embedding_column_type(_settings.embedding_dimensions),
        nullable=True,
    )

    case: Mapped["Case"] = relationship(back_populates="evidence_documents")  # noqa: F821
    ingested_by: Mapped[Optional["User"]] = relationship(  # noqa: F821
        foreign_keys=[ingested_by_id],
    )
    introduced_in_session: Mapped[Optional["InvestigationSession"]] = relationship(  # noqa: F821
        foreign_keys=[introduced_in_session_id],
    )
    introduced_in_report_version: Mapped[Optional["ReportVersion"]] = relationship(  # noqa: F821
        foreign_keys=[introduced_in_report_version_id],
    )
    claims: Mapped[List["EvidenceClaim"]] = relationship(
        back_populates="evidence_document",
        cascade="all, delete-orphan",
    )
    chunks: Mapped[List["EvidenceChunk"]] = relationship(
        back_populates="evidence_document",
        cascade="all, delete-orphan",
        order_by="EvidenceChunk.chunk_index",
    )
    report_references: Mapped[List["ReportEvidenceReference"]] = relationship(  # noqa: F821
        back_populates="evidence_document",
    )
    qa_citations: Mapped[List["QAEvidenceCitation"]] = relationship(  # noqa: F821
        back_populates="evidence_document",
    )

    @property
    def extracted_claims(self) -> List[dict[str, str]]:
        """Backward-compatible projection of normalized claims for API serialization."""
        return [
            {"text": claim.claim_text, "citation": claim.source_location_label}
            for claim in self.claims
            if claim.deleted_at is None
        ]


class EvidenceChunk(Base):
    """Source-offset-tracked chunk and pgvector embedding for semantic retrieval."""

    __tablename__ = "evidence_chunks"
    __table_args__ = (
        UniqueConstraint("evidence_document_id", "chunk_index", name="uq_evidence_chunk_index"),
        CheckConstraint("chunk_index >= 0", name="non_negative_chunk_index"),
        CheckConstraint("token_count >= 0", name="non_negative_token_count"),
        CheckConstraint("source_char_start >= 0", name="non_negative_char_start"),
        CheckConstraint("source_char_end >= source_char_start", name="valid_char_range"),
        Index("ix_chunks_case_doc", "case_id", "evidence_document_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("CHK"),
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_line_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_line_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_char_start: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_char_end: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="text-embedding-004",
    )
    embedding: Mapped[Optional[Any]] = mapped_column(
        get_embedding_column_type(_settings.embedding_dimensions),
        nullable=True,
    )
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    evidence_document: Mapped["EvidenceDocument"] = relationship(back_populates="chunks")
    claims: Mapped[List["EvidenceClaim"]] = relationship(back_populates="chunk")


class EvidenceClaim(Base, TimestampMixin, SoftDeleteMixin):
    """Extracted proposition anchored to an exact source document location and epistemic tier."""

    __tablename__ = "evidence_claims"
    __table_args__ = (
        CheckConstraint(
            f"epistemic_category IN ({sql_enum_values(EpistemicCategory)})",
            name="valid_epistemic_category",
        ),
        CheckConstraint(
            f"generated_by IN ({sql_enum_values(ProvenanceOrigin)})",
            name="valid_generated_by",
        ),
        CheckConstraint(
            "extraction_confidence >= 0.0 AND extraction_confidence <= 1.0",
            name="valid_extraction_confidence",
        ),
        CheckConstraint("source_page IS NULL OR source_page >= 1", name="valid_source_page"),
        CheckConstraint(
            "source_paragraph IS NULL OR source_paragraph >= 1",
            name="valid_source_paragraph",
        ),
        CheckConstraint("source_row IS NULL OR source_row >= 1", name="valid_source_row"),
        CheckConstraint(
            "source_line_start IS NULL OR source_line_start >= 1",
            name="valid_source_line_start",
        ),
        CheckConstraint(
            "source_line_end IS NULL OR source_line_start IS NULL OR source_line_end >= source_line_start",
            name="valid_source_line_range",
        ),
        CheckConstraint(
            "source_char_start IS NULL OR source_char_start >= 0",
            name="valid_source_char_start",
        ),
        CheckConstraint(
            "source_char_end IS NULL OR source_char_start IS NULL OR source_char_end >= source_char_start",
            name="valid_source_char_range",
        ),
        CheckConstraint(
            "source_page IS NOT NULL OR source_paragraph IS NOT NULL OR source_row IS NOT NULL "
            "OR source_line_start IS NOT NULL OR source_char_start IS NOT NULL "
            "OR length(trim(source_location_label)) > 0",
            name="has_source_locator",
        ),
        CheckConstraint(
            f"NOT (is_ai_generated = true AND epistemic_category IN "
            f"('{EpistemicCategory.ORIGINAL_SOURCE.value}', '{EpistemicCategory.VERIFIED_OBSERVATION.value}'))",
            name="ai_never_verified_fact",
        ),
        CheckConstraint(
            f"epistemic_category <> '{EpistemicCategory.VERIFIED_OBSERVATION.value}' "
            f"OR human_verified_by_id IS NOT NULL",
            name="verified_observation_requires_human",
        ),
        Index("ix_claims_case_epistemic", "case_id", "epistemic_category"),
        Index(
            "ix_claims_doc_location",
            "evidence_document_id",
            "source_page",
            "source_row",
            "source_paragraph",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("CLM"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("evidence_chunks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")

    source_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_paragraph: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_row: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_line_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_line_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_char_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_char_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_location_label: Mapped[str] = mapped_column(String(200), nullable=False)

    epistemic_category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EpistemicCategory.EXTRACTED_CLAIM.value,
    )
    claim_type: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        default=ClaimType.REPORTED_OBSERVATION.value,
    )
    claim_metadata: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    generated_by: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ProvenanceOrigin.SYSTEM_PARSER.value,
    )
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    extraction_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    @property
    def source_document(self) -> str:
        if self.evidence_document is not None:
            return self.evidence_document.file_name
        if isinstance(self.claim_metadata, dict):
            return str(self.claim_metadata.get("source_document_name") or "")
        return ""

    @property
    def source_location(self) -> str:
        return self.source_location_label

    @property
    def extracted_text(self) -> str:
        return self.claim_text

    @property
    def extraction_timestamp(self) -> datetime:
        return self.created_at

    human_verified_by_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    human_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    verification_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    case: Mapped["Case"] = relationship(back_populates="evidence_claims")  # noqa: F821
    evidence_document: Mapped["EvidenceDocument"] = relationship(back_populates="claims")
    chunk: Mapped[Optional["EvidenceChunk"]] = relationship(back_populates="claims")
    human_verified_by: Mapped[Optional["User"]] = relationship(  # noqa: F821
        foreign_keys=[human_verified_by_id],
    )
    entity_mentions: Mapped[List["ClaimEntityMention"]] = relationship(  # noqa: F821
        back_populates="claim",
        cascade="all, delete-orphan",
    )
    event_supports: Mapped[List["EventClaimSupport"]] = relationship(  # noqa: F821
        back_populates="claim",
        cascade="all, delete-orphan",
    )
    contradiction_links: Mapped[List["ContradictionClaim"]] = relationship(  # noqa: F821
        back_populates="claim",
        cascade="all, delete-orphan",
    )
