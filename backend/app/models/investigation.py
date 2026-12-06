from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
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
from app.models.enums import EpistemicCategory, SessionStatus, SessionType, sql_enum_values
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id, utc_now


class InvestigationSession(Base, TimestampMixin, SoftDeleteMixin):
    """Bounded investigation or interactive Q&A session anchored to a case."""

    __tablename__ = "investigation_sessions"
    __table_args__ = (
        CheckConstraint(
            f"session_type IN ({sql_enum_values(SessionType)})",
            name="valid_session_type",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(SessionStatus)})",
            name="valid_status",
        ),
        Index("ix_sessions_case_status", "case_id", "status"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("SES"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    started_by_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    baseline_report_version_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            "report_versions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_sessions_baseline_report_version_id",
        ),
        nullable=True,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    session_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SessionType.INTERACTIVE_QA.value,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SessionStatus.ACTIVE.value,
    )
    model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    context_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped["Case"] = relationship(back_populates="investigation_sessions")  # noqa: F821
    started_by: Mapped["User"] = relationship(  # noqa: F821
        back_populates="started_sessions",
        foreign_keys=[started_by_id],
    )
    baseline_report_version: Mapped[Optional["ReportVersion"]] = relationship(  # noqa: F821
        foreign_keys=[baseline_report_version_id],
    )
    qas: Mapped[List["InvestigationQA"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="InvestigationQA.turn_index",
    )
    reasoning_steps: Mapped[List["InvestigationReasoningStep"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="InvestigationReasoningStep.step_order",
    )


class InvestigationQA(Base, TimestampMixin, SoftDeleteMixin):
    """Q&A turn enforcing strict separation of verified facts, claims, assumptions, hypotheses, and speculation."""

    __tablename__ = "investigation_qas"
    __table_args__ = (
        UniqueConstraint("session_id", "turn_index", name="uq_qa_session_turn"),
        CheckConstraint("turn_index >= 1", name="positive_turn_index"),
        Index("ix_qa_case_session", "case_id", "session_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("QA"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("investigation_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    asked_by_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)

    verified_observations: Mapped[str] = mapped_column(Text, nullable=False, default="")
    extracted_claims_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    assumptions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    hypotheses: Mapped[str] = mapped_column(Text, nullable=False, default="")
    speculation: Mapped[str] = mapped_column(Text, nullable=False, default="")

    cited_evidence_ids: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    cited_claim_ids: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)

    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    human_reviewed_by_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    human_reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    session: Mapped["InvestigationSession"] = relationship(back_populates="qas")
    asked_by: Mapped["User"] = relationship(  # noqa: F821
        back_populates="asked_questions",
        foreign_keys=[asked_by_id],
    )
    evidence_citations: Mapped[List["QAEvidenceCitation"]] = relationship(
        back_populates="qa",
        cascade="all, delete-orphan",
    )


class QAEvidenceCitation(Base):
    """Normalized traceability link from an investigation Q&A turn to cited documents/claims."""

    __tablename__ = "qa_evidence_citations"
    __table_args__ = (
        UniqueConstraint(
            "qa_id",
            "evidence_document_id",
            "claim_id",
            "citation_section",
            name="uq_qa_citation",
        ),
        CheckConstraint(
            f"citation_section IN ({sql_enum_values(EpistemicCategory)})",
            name="valid_citation_section",
        ),
        Index("ix_qa_citations_qa_id", "qa_id"),
        Index("ix_qa_citations_doc_id", "evidence_document_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("QAC"),
    )
    qa_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("investigation_qas.id", ondelete="CASCADE"),
        nullable=False,
    )
    evidence_document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("evidence_claims.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    citation_section: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EpistemicCategory.EXTRACTED_CLAIM.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    qa: Mapped["InvestigationQA"] = relationship(back_populates="evidence_citations")
    evidence_document: Mapped["EvidenceDocument"] = relationship(  # noqa: F821
        back_populates="qa_citations",
    )
    claim: Mapped[Optional["EvidenceClaim"]] = relationship()  # noqa: F821


class InvestigationReasoningStep(Base):
    """Structured, verifiable per-step reasoning trace (no hidden internal chain-of-thought)."""

    __tablename__ = "investigation_reasoning_steps"
    __table_args__ = (
        CheckConstraint("step_order >= 1", name="positive_step_order"),
        Index("ix_reasoning_steps_session_order", "session_id", "step_order"),
        Index("ix_reasoning_steps_case", "case_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("RST"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    investigation_id: Mapped[str] = mapped_column(
        "session_id",
        String(64),
        ForeignKey("investigation_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    step_name: Mapped[str] = mapped_column(String(120), nullable=False)
    input_references: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    retrieved_evidence_ids: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    processing_result: Mapped[str] = mapped_column(Text, nullable=False, default="")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="COMPLETED")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    session: Mapped["InvestigationSession"] = relationship(back_populates="reasoning_steps")
