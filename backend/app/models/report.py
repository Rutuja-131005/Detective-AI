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
from app.models.enums import ReportCitationRole, ReportStatus, sql_enum_values
from app.models.mixins import SoftDeleteMixin, TimestampMixin, generate_prefixed_id, utc_now


class InvestigationReport(Base, TimestampMixin, SoftDeleteMixin):
    """Logical investigation report header for a case, tracking active and historical versions."""

    __tablename__ = "investigation_reports"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({sql_enum_values(ReportStatus)})",
            name="valid_status",
        ),
        CheckConstraint("latest_version_number >= 1", name="positive_latest_version"),
        Index("ix_reports_case_status", "case_id", "status"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("RPT"),
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ReportStatus.DRAFT.value,
    )
    latest_version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    active_version_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey(
            "report_versions.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_reports_active_version_id",
        ),
        nullable=True,
    )

    case: Mapped["Case"] = relationship(back_populates="investigation_reports")  # noqa: F821
    created_by: Mapped["User"] = relationship(foreign_keys=[created_by_id])  # noqa: F821
    versions: Mapped[List["ReportVersion"]] = relationship(
        back_populates="report",
        foreign_keys="ReportVersion.report_id",
        cascade="all, delete-orphan",
        order_by="ReportVersion.version_number",
    )
    active_version: Mapped[Optional["ReportVersion"]] = relationship(
        foreign_keys=[active_version_id],
        post_update=True,
    )


class ReportVersion(Base):
    """Immutable versioned investigation report snapshot with separated epistemic sections."""

    __tablename__ = "report_versions"
    __table_args__ = (
        UniqueConstraint("report_id", "version_number", name="uq_report_version_number"),
        UniqueConstraint("report_id", "version_label", name="uq_report_version_label"),
        CheckConstraint("version_number >= 1", name="positive_version_number"),
        CheckConstraint(
            "parent_version_id IS NULL OR parent_version_id <> id",
            name="parent_not_self",
        ),
        Index("ix_report_versions_case_created", "case_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("RPV"),
        index=True,
    )
    report_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("investigation_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("investigation_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    authored_by_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    parent_version_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("report_versions.id", ondelete="SET NULL"),
        nullable=True,
    )

    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    version_label: Mapped[str] = mapped_column(String(32), nullable=False)
    headline: Mapped[str] = mapped_column(String(300), nullable=False)
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence_assessment: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Tentative",
    )

    verified_observations: Mapped[str] = mapped_column(Text, nullable=False, default="")
    extracted_claims_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    assumptions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    hypotheses: Mapped[str] = mapped_column(Text, nullable=False, default="")
    speculation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    counter_evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    unresolved_questions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reinvestigation_delta_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    structured_sections: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    reinvestigation_diff: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)

    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    reviewed_by_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    report: Mapped["InvestigationReport"] = relationship(
        back_populates="versions",
        foreign_keys=[report_id],
    )
    authored_by: Mapped["User"] = relationship(  # noqa: F821
        back_populates="authored_report_versions",
        foreign_keys=[authored_by_id],
    )
    reviewed_by: Mapped[Optional["User"]] = relationship(  # noqa: F821
        foreign_keys=[reviewed_by_id],
    )
    parent_version: Mapped[Optional["ReportVersion"]] = relationship(
        remote_side=[id],
        foreign_keys=[parent_version_id],
    )
    evidence_references: Mapped[List["ReportEvidenceReference"]] = relationship(
        back_populates="report_version",
        cascade="all, delete-orphan",
    )


class ReportEvidenceReference(Base):
    """Many-to-many link allowing one report version to cite multiple evidence documents and claims."""

    __tablename__ = "report_evidence_references"
    __table_args__ = (
        UniqueConstraint(
            "report_version_id",
            "evidence_document_id",
            "claim_id",
            "citation_role",
            name="uq_report_ver_evidence_claim_role",
        ),
        CheckConstraint(
            f"citation_role IN ({sql_enum_values(ReportCitationRole)})",
            name="valid_citation_role",
        ),
        Index("ix_report_ev_ref_ver_id", "report_version_id"),
        Index("ix_report_ev_ref_doc_id", "evidence_document_id"),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("REF"),
    )
    report_version_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("report_versions.id", ondelete="CASCADE"),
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
    citation_role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ReportCitationRole.SUPPORTING.value,
    )
    section_name: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        default="verified_observations",
    )
    citation_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    report_version: Mapped["ReportVersion"] = relationship(back_populates="evidence_references")
    evidence_document: Mapped["EvidenceDocument"] = relationship(  # noqa: F821
        back_populates="report_references",
    )
    claim: Mapped[Optional["EvidenceClaim"]] = relationship()  # noqa: F821
