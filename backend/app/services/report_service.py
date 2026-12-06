"""Investigation report generation, versioning, and export service."""

from typing import List, Optional, Tuple
from uuid import uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_case_access
from app.core.exceptions import AppError
from app.models.audit import InvestigationAuditHistory
from app.models.enums import AuditSeverity, ReportCitationRole, ReportStatus
from app.models.evidence import EvidenceDocument
from app.models.investigation import InvestigationSession
from app.models.report import InvestigationReport, ReportEvidenceReference, ReportVersion
from app.models.user import User
from app.schemas.report import (
    InvestigationReportRead,
    ReportDetailRead,
    ReportEvidenceReferenceRead,
    ReportExportPayload,
    ReportGenerateRequest,
    ReportGenerateResponse,
    ReportVersionRead,
)
from app.services.ai_engine import InvestigationEngineInterface
from app.services.pagination import paginate_scalars


def _get_report_or_404(
    db: Session,
    case_id: str,
    report_id: str,
    current_user: User,
    *,
    write: bool = False,
) -> InvestigationReport:
    require_case_access(db, case_id, current_user, write=write)
    report = db.scalar(
        select(InvestigationReport)
        .options(
            selectinload(InvestigationReport.active_version),
            selectinload(InvestigationReport.versions),
        )
        .where(
            InvestigationReport.id == report_id,
            InvestigationReport.case_id == case_id,
            InvestigationReport.deleted_at.is_(None),
        )
    )
    if report is None:
        raise AppError(
            message=f"Report '{report_id}' was not found in case '{case_id}'.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPORT_NOT_FOUND",
        )
    return report


def generate_report(
    db: Session,
    case_id: str,
    payload: ReportGenerateRequest,
    current_user: User,
    engine: InvestigationEngineInterface,
) -> ReportGenerateResponse:
    """Create or version a draft report invoking the non-fabricating AI engine interface."""
    case = require_case_access(db, case_id, current_user, write=True)

    if payload.session_id:
        ses = db.get(InvestigationSession, payload.session_id)
        if ses is None or ses.case_id != case_id or ses.deleted_at is not None:
            raise AppError(
                message=f"Investigation session '{payload.session_id}' was not found in case '{case_id}'.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="INVESTIGATION_SESSION_NOT_FOUND",
            )

    if payload.report_id:
        report = _get_report_or_404(db, case_id, payload.report_id, current_user, write=True)
        next_version_num = report.latest_version_number + 1
        parent_version_id = payload.parent_version_id or report.active_version_id
    else:
        report = InvestigationReport(
            id=f"RPT-{uuid4().hex[:8].upper()}",
            case_id=case_id,
            created_by_id=current_user.id,
            title=payload.title.strip(),
            status=ReportStatus.DRAFT.value,
            latest_version_number=1,
        )
        db.add(report)
        db.flush()
        next_version_num = 1
        parent_version_id = payload.parent_version_id

    version_id = f"RPV-{uuid4().hex[:8].upper()}"
    version_label = f"v{next_version_num}.0"
    dispatch = engine.synthesize_report(
        case_id=case_id,
        report_id=report.id,
        report_version_id=version_id,
        version_label=version_label,
    )

    # No fake AI conclusions: leave epistemic narrative sections empty/pending until real engine runs.
    version = ReportVersion(
        id=version_id,
        report_id=report.id,
        case_id=case_id,
        session_id=payload.session_id,
        authored_by_id=current_user.id,
        parent_version_id=parent_version_id,
        version_number=next_version_num,
        version_label=version_label,
        headline=f"{report.title} ({version_label}) — {dispatch.engine_status}",
        executive_summary="",
        confidence_assessment=dispatch.engine_status,
        verified_observations="",
        extracted_claims_summary="",
        assumptions="",
        hypotheses="",
        speculation="",
        counter_evidence="",
        unresolved_questions="",
        is_ai_generated=True,
        model_name=dispatch.model_name,
    )
    db.add(version)
    db.flush()

    active_docs = list(
        db.scalars(
            select(EvidenceDocument).where(
                EvidenceDocument.case_id == case_id,
                EvidenceDocument.deleted_at.is_(None),
            )
        ).all()
    )
    for doc in active_docs:
        db.add(
            ReportEvidenceReference(
                report_version_id=version.id,
                evidence_document_id=doc.id,
                citation_role=ReportCitationRole.CONTEXTUAL.value,
                section_name="original_sources",
                citation_note="Indexed case evidence snapshot at draft creation.",
            )
        )

    report.latest_version_number = next_version_num
    report.active_version_id = version.id
    case.current_report_version_id = version.id

    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            session_id=payload.session_id,
            report_version_id=version.id,
            action="REPORT_VERSION_QUEUED",
            entity_type="report_version",
            entity_id=version.id,
            severity=AuditSeverity.INFO.value,
            message=f"Created report version '{version_label}' ({dispatch.engine_status}).",
            highlight_ref=report.id,
        )
    )
    db.commit()
    db.refresh(report)
    db.refresh(version)

    return ReportGenerateResponse(
        report=InvestigationReportRead.model_validate(report),
        version=ReportVersionRead.model_validate(version),
        generation_status=dispatch.engine_status,
        message=dispatch.message,
    )


def list_reports(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    status_filter: Optional[ReportStatus] = None,
) -> Tuple[List[InvestigationReport], int, int]:
    require_case_access(db, case_id, current_user, write=False)
    stmt = select(InvestigationReport).where(
        InvestigationReport.case_id == case_id,
        InvestigationReport.deleted_at.is_(None),
    )
    if status_filter is not None:
        stmt = stmt.where(InvestigationReport.status == status_filter.value)
    stmt = stmt.order_by(InvestigationReport.updated_at.desc())
    return paginate_scalars(db, stmt, page, page_size)


def get_report_details(
    db: Session,
    case_id: str,
    report_id: str,
    current_user: User,
) -> ReportDetailRead:
    report = _get_report_or_404(db, case_id, report_id, current_user, write=False)
    return ReportDetailRead(
        **InvestigationReportRead.model_validate(report).model_dump(),
        active_version=ReportVersionRead.model_validate(report.active_version)
        if report.active_version is not None
        else None,
        versions_count=len(report.versions),
    )


def list_report_versions(
    db: Session,
    case_id: str,
    report_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
) -> Tuple[List[ReportVersion], int, int]:
    _get_report_or_404(db, case_id, report_id, current_user, write=False)
    stmt = (
        select(ReportVersion)
        .where(
            ReportVersion.report_id == report_id,
            ReportVersion.case_id == case_id,
        )
        .order_by(ReportVersion.version_number.desc())
    )
    return paginate_scalars(db, stmt, page, page_size)


def export_report(
    db: Session,
    case_id: str,
    report_id: str,
    current_user: User,
    *,
    version_number: Optional[int] = None,
) -> ReportExportPayload:
    report = _get_report_or_404(db, case_id, report_id, current_user, write=False)
    if version_number is not None:
        version = db.scalar(
            select(ReportVersion)
            .options(selectinload(ReportVersion.evidence_references))
            .where(
                ReportVersion.report_id == report_id,
                ReportVersion.version_number == version_number,
            )
        )
    elif report.active_version_id:
        version = db.scalar(
            select(ReportVersion)
            .options(selectinload(ReportVersion.evidence_references))
            .where(ReportVersion.id == report.active_version_id)
        )
    else:
        version = None

    if version is None:
        raise AppError(
            message=f"No report version found for report '{report_id}'.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPORT_VERSION_NOT_FOUND",
        )

    synthesis_status = (
        "PENDING_AI_ENGINE"
        if version.confidence_assessment == "PENDING_AI_ENGINE"
        else "COMPLETED"
    )
    return ReportExportPayload(
        report=InvestigationReportRead.model_validate(report),
        version=ReportVersionRead.model_validate(version),
        evidence_references=[
            ReportEvidenceReferenceRead.model_validate(ref)
            for ref in version.evidence_references
        ],
        ai_synthesis_status=synthesis_status,
    )


def render_report_markdown(payload: ReportExportPayload) -> str:
    """Format an epistemically separated Markdown report export."""
    v = payload.version
    refs = "\n".join(
        f"- `{ref.evidence_document_id}` ({ref.citation_role}): {ref.citation_note}"
        for ref in payload.evidence_references
    ) or "- None"
    return (
        f"# {payload.report.title} ({v.version_label})\n\n"
        f"- **Report ID**: `{payload.report.id}`\n"
        f"- **Case ID**: `{payload.report.case_id}`\n"
        f"- **Status**: `{payload.report.status}`\n"
        f"- **AI Synthesis Status**: `{payload.ai_synthesis_status}`\n"
        f"- **Confidence Assessment**: {v.confidence_assessment}\n\n"
        f"## Verified Observations\n{v.verified_observations or '_Pending_'}\n\n"
        f"## Extracted Claims\n{v.extracted_claims_summary or '_Pending_'}\n\n"
        f"## Assumptions & Evidentiary Gaps\n{v.assumptions or '_Pending_'}\n\n"
        f"## Hypotheses\n{v.hypotheses or '_Pending_'}\n\n"
        f"## Speculation\n{v.speculation or '_Pending_'}\n\n"
        f"## Counter-Evidence\n{v.counter_evidence or '_None recorded_'}\n\n"
        f"## Unresolved Questions\n{v.unresolved_questions or '_None recorded_'}\n\n"
        f"## Referenced Evidence\n{refs}\n"
    )
