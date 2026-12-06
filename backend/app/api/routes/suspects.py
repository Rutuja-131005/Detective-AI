from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user
from app.database.session import get_db
from app.models.enums import AlibiStatus, SuspectRiskLevel
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.suspect import (
    SuspectAssessmentRead,
    SuspectCreate,
    SuspectEvaluationBatchResponse,
    SuspectEvaluationRequest,
    SuspectRead,
    SuspectUpdate,
)
from app.services import suspect_service

router = APIRouter(prefix="/cases/{case_id}/suspects", tags=["Suspects"])


@router.post(
    "/evaluate",
    response_model=SuspectEvaluationBatchResponse,
    summary="Evaluate Suspects Against Evidence",
    description="Run evidence-driven multi-factor suspect analysis (motive, opportunity, alibi, contradictions, duplicate deduplication, and explainable confidence rubric).",
)
def evaluate_suspects(
    case_id: str,
    payload: SuspectEvaluationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SuspectEvaluationBatchResponse:
    return suspect_service.evaluate_suspects_for_case(db, case_id, payload, current_user)


@router.post(
    "",
    response_model=SuspectRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add Suspect",
    description="Add a suspect or person-of-interest profile to a case.",
)
def add_suspect(
    case_id: str,
    payload: SuspectCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SuspectRead:
    created = suspect_service.add_suspect(db, case_id, payload, current_user)
    return SuspectRead.model_validate(created)


@router.get(
    "",
    response_model=PaginatedResponse[SuspectRead],
    summary="List Suspects",
    description="List suspects in a case with pagination and filtering by alibi status, risk level, or search.",
)
def list_suspects(
    case_id: str,
    pagination: PaginationParams = Depends(),
    alibi_status: Optional[AlibiStatus] = Query(default=None),
    risk_label: Optional[SuspectRiskLevel] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SuspectRead]:
    items, total, total_pages = suspect_service.list_suspects(
        db,
        case_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        alibi_status=alibi_status,
        risk_label=risk_label,
        search=search,
    )
    return PaginatedResponse[SuspectRead](
        items=[SuspectRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{suspect_id}",
    response_model=SuspectRead,
    summary="Get Suspect Details",
    description="Retrieve a single suspect profile within a case.",
)
def get_suspect(
    case_id: str,
    suspect_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SuspectRead:
    suspect = suspect_service.get_suspect_or_404(db, case_id, suspect_id, current_user)
    return SuspectRead.model_validate(suspect)


@router.patch(
    "/{suspect_id}",
    response_model=SuspectRead,
    summary="Update Suspect",
    description="Update suspect alibi, risk assessment, or investigative notes.",
)
def update_suspect(
    case_id: str,
    suspect_id: str,
    payload: SuspectUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SuspectRead:
    suspect = suspect_service.update_suspect(db, case_id, suspect_id, payload, current_user)
    return SuspectRead.model_validate(suspect)


@router.get(
    "/{suspect_id}/assessments",
    response_model=List[SuspectAssessmentRead],
    summary="Get Suspect Evaluation History",
    description="Retrieve versioned explainable suspect assessments linked to evidence references and investigation versions.",
)
def get_suspect_assessments(
    case_id: str,
    suspect_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[SuspectAssessmentRead]:
    rows = suspect_service.list_suspect_assessments(db, case_id, suspect_id, current_user)
    return [SuspectAssessmentRead.model_validate(item) for item in rows]


@router.delete(
    "/{suspect_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Suspect",
    description="Soft-delete a suspect profile from a case.",
)
def delete_suspect(
    case_id: str,
    suspect_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    suspect_service.delete_suspect(db, case_id, suspect_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
