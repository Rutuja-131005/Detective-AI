from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.enums import ContradictionSeverity, ContradictionStatus
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.contradiction import (
    ContradictionDetailRead,
    ContradictionDetectionResponse,
    ContradictionNoteCreate,
    ContradictionRead,
    ContradictionVerificationUpdate,
)
from app.services import contradiction_service
from app.services.contradiction_engine import (
    ContradictionSemanticComparatorInterface,
    get_contradiction_comparator,
)

router = APIRouter(prefix="/cases/{case_id}/contradictions", tags=["Contradictions"])


def resolve_contradiction_comparator(
    settings: Settings = Depends(get_settings),
) -> Optional[ContradictionSemanticComparatorInterface]:
    return get_contradiction_comparator(settings)


@router.post(
    "/detect",
    response_model=ContradictionDetectionResponse,
    summary="Detect Cross-Evidence Contradictions",
    description="Run deterministic rules and optional semantic comparison across extracted case claims with clock-drift and hearsay safeguards.",
)
def detect_contradictions(
    case_id: str,
    use_semantic: bool = Query(default=True),
    clock_drift_minutes: float = Query(default=3.0, ge=0.0, le=30.0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    comparator: Optional[ContradictionSemanticComparatorInterface] = Depends(
        resolve_contradiction_comparator
    ),
) -> ContradictionDetectionResponse:
    return contradiction_service.run_contradiction_detection(
        db,
        case_id,
        current_user,
        settings,
        use_semantic=use_semantic,
        clock_drift_minutes=clock_drift_minutes,
        comparator=comparator,
    )


@router.get(
    "",
    response_model=PaginatedResponse[ContradictionRead],
    summary="List Contradictions",
    description="List cross-claim contradictions detected in a case with pagination and filtering.",
)
def list_contradictions(
    case_id: str,
    pagination: PaginationParams = Depends(),
    status_filter: Optional[ContradictionStatus] = Query(default=None, alias="status"),
    severity: Optional[ContradictionSeverity] = Query(default=None),
    contradiction_type: Optional[str] = Query(default=None, max_length=48),
    suspect_name: Optional[str] = Query(default=None, max_length=140),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ContradictionRead]:
    items, total, total_pages = contradiction_service.list_contradictions(
        db,
        case_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        status_filter=status_filter,
        severity_filter=severity,
        contradiction_type=contradiction_type,
        suspect_name=suspect_name,
    )
    return PaginatedResponse[ContradictionRead](
        items=[ContradictionRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{contradiction_id}",
    response_model=ContradictionDetailRead,
    summary="Get Contradiction Details",
    description="Retrieve contradiction details including the primary, conflicting, and additional claims.",
)
def get_contradiction_details(
    case_id: str,
    contradiction_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContradictionDetailRead:
    return contradiction_service.get_contradiction_details(
        db, case_id, contradiction_id, current_user
    )


@router.patch(
    "/{contradiction_id}/verification",
    response_model=ContradictionRead,
    summary="Update Contradiction Verification Status",
    description="Update investigator verification status for a contradiction and record reviewer sign-off.",
)
def update_verification_status(
    case_id: str,
    contradiction_id: str,
    payload: ContradictionVerificationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContradictionRead:
    ctr = contradiction_service.update_verification_status(
        db, case_id, contradiction_id, payload, current_user
    )
    return ContradictionRead.model_validate(ctr)


@router.post(
    "/{contradiction_id}/notes",
    response_model=ContradictionRead,
    summary="Add Investigator Notes",
    description="Append or replace investigator review notes on a contradiction.",
)
def add_investigator_note(
    case_id: str,
    contradiction_id: str,
    payload: ContradictionNoteCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContradictionRead:
    ctr = contradiction_service.add_investigator_note(
        db, case_id, contradiction_id, payload, current_user
    )
    return ContradictionRead.model_validate(ctr)
