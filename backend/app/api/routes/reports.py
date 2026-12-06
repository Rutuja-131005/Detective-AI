from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user, require_case_access
from app.database.session import get_db
from app.models.enums import ReportStatus
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.report import (
    InvestigationReportRead,
    ReportDetailRead,
    ReportExportPayload,
    ReportGenerateRequest,
    ReportGenerateResponse,
    ReportVersionRead,
)
from app.services import report_generator_service, report_service
from app.services.ai_engine import InvestigationEngineInterface, get_investigation_engine

router = APIRouter(prefix="/cases/{case_id}/reports", tags=["Reports"])


@router.post(
    "/synthesize",
    response_model=ReportGenerateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Synthesize Structured Final Investigation Report",
    description="Compile all 15 forensic report sections from live DB state (case, suspects, facts vs speculation, timeline, contradictions, confidence rubric, citations) into an immutable version.",
)
def synthesize_structured_report(
    case_id: str,
    payload: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportGenerateResponse:
    case = require_case_access(db, case_id, current_user, write=True)
    report, version = report_generator_service.synthesize_final_report(
        db,
        case=case,
        actor_user_id=current_user.id,
        title=payload.title,
        report_id=payload.report_id,
        session_id=payload.session_id,
        parent_version_id=payload.parent_version_id,
    )
    db.commit()
    db.refresh(report)
    db.refresh(version)
    return ReportGenerateResponse(
        report=InvestigationReportRead.model_validate(report),
        version=ReportVersionRead.model_validate(version),
        generation_status="COMPLETED",
        message=f"Synthesized structured report {report.id} ({version.version_label}) with all 15 sections.",
    )


@router.post(
    "/generate",
    response_model=ReportGenerateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate Investigation Report",
    description="Create or increment a versioned investigation report and dispatch to the AI synthesis interface.",
)
def generate_report(
    case_id: str,
    payload: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    engine: InvestigationEngineInterface = Depends(get_investigation_engine),
) -> ReportGenerateResponse:
    return report_service.generate_report(db, case_id, payload, current_user, engine)


@router.get(
    "",
    response_model=PaginatedResponse[InvestigationReportRead],
    summary="List Investigation Reports",
    description="List investigation reports for a case with pagination and status filtering.",
)
def list_reports(
    case_id: str,
    pagination: PaginationParams = Depends(),
    status_filter: Optional[ReportStatus] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InvestigationReportRead]:
    items, total, total_pages = report_service.list_reports(
        db,
        case_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        status_filter=status_filter,
    )
    return PaginatedResponse[InvestigationReportRead](
        items=[InvestigationReportRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{report_id}",
    response_model=ReportDetailRead,
    summary="Get Report Details",
    description="Retrieve an investigation report header and its active version.",
)
def get_report_details(
    case_id: str,
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportDetailRead:
    return report_service.get_report_details(db, case_id, report_id, current_user)


@router.get(
    "/{report_id}/versions",
    response_model=PaginatedResponse[ReportVersionRead],
    summary="Retrieve Report Versions",
    description="List immutable historical versions for an investigation report.",
)
def list_report_versions(
    case_id: str,
    report_id: str,
    pagination: PaginationParams = Depends(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ReportVersionRead]:
    items, total, total_pages = report_service.list_report_versions(
        db,
        case_id,
        report_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return PaginatedResponse[ReportVersionRead](
        items=[ReportVersionRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{report_id}/export",
    response_model=ReportExportPayload,
    summary="Export Report",
    description="Export a report version as structured JSON, Markdown, TXT, or PDF.",
)
def export_report(
    case_id: str,
    report_id: str,
    format: Literal["json", "markdown", "txt", "pdf"] = Query(default="json"),
    version_number: Optional[int] = Query(default=None, ge=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    export_payload = report_service.export_report(
        db, case_id, report_id, current_user, version_number=version_number
    )
    if format == "pdf":
        pdf_bytes = report_generator_service.render_report_pdf(export_payload)
        filename = f"{report_id}_{export_payload.version.version_label}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    if format in ("markdown", "txt"):
        md_content = report_service.render_report_markdown(export_payload)
        ext = "md" if format == "markdown" else "txt"
        media_type = "text/markdown" if format == "markdown" else "text/plain"
        filename = f"{report_id}_{export_payload.version.version_label}.{ext}"
        return Response(
            content=md_content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    return export_payload
