from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user
from app.database.session import get_db
from app.models.enums import CaseDifficulty, CaseStatus
from app.models.user import User
from app.schemas.case import (
    CaseCreate,
    CaseFindingRead,
    CaseRead,
    CaseUpdate,
    ConnectionNodeRead,
)
from app.schemas.common import PaginatedResponse
from app.services import case_service, graph_service

router = APIRouter(prefix="/cases", tags=["Cases"])


@router.get(
    "",
    response_model=PaginatedResponse[CaseRead],
    summary="List Investigation Cases",
    description="List active investigation cases accessible to the current user with pagination and filtering.",
)
def list_cases(
    pagination: PaginationParams = Depends(),
    status_filter: Optional[CaseStatus] = Query(default=None, alias="status"),
    difficulty_filter: Optional[CaseDifficulty] = Query(default=None, alias="difficulty"),
    search: Optional[str] = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CaseRead]:
    items, total, total_pages = case_service.list_cases(
        db,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        status_filter=status_filter,
        difficulty_filter=difficulty_filter,
        search=search,
    )
    return PaginatedResponse[CaseRead](
        items=[CaseRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.post(
    "",
    response_model=CaseRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create Investigation Case",
    description="Create a new investigation case owned by the authenticated user.",
)
def create_case(
    payload: CaseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseRead:
    created = case_service.create_case(db, payload, current_user)
    return CaseRead.model_validate(created)


@router.get(
    "/{case_id}",
    response_model=CaseRead,
    summary="Get Case Details",
    description="Retrieve a single case dossier after verifying case-level read permissions.",
)
def get_case(
    case_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseRead:
    return CaseRead.model_validate(case_service.get_case_or_404(db, case_id, current_user))


@router.patch(
    "/{case_id}",
    response_model=CaseRead,
    summary="Update Investigation Case",
    description="Update case metadata or extraction progress after verifying write permissions.",
)
def update_case(
    case_id: str,
    payload: CaseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseRead:
    return CaseRead.model_validate(
        case_service.update_case(db, case_id, payload, current_user)
    )


@router.delete(
    "/{case_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Investigation Case",
    description="Soft-delete an investigation case after verifying write permissions.",
)
def delete_case(
    case_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    case_service.delete_case(db, case_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{case_id}/connections",
    response_model=List[ConnectionNodeRead],
    summary="Get Case Entity & Evidence Connections",
    description="Return 3-tier actor, event/location, and source document connection nodes for the case graph.",
)
def get_case_connections(
    case_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ConnectionNodeRead]:
    return graph_service.get_case_connections(db, case_id=case_id, current_user=current_user)


@router.get(
    "/{case_id}/findings",
    response_model=List[CaseFindingRead],
    summary="Get Case Findings Summary",
    description="Return prioritized facts, conflicts, and open hypotheses derived from case evidence.",
)
def get_case_findings(
    case_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[CaseFindingRead]:
    return graph_service.get_case_findings(db, case_id=case_id, current_user=current_user)
