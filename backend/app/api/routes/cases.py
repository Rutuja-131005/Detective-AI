from typing import List

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.case import CaseCreate, CaseRead, CaseUpdate
from app.services import case_service

router = APIRouter(prefix="/cases", tags=["Cases"])


@router.get("", response_model=List[CaseRead], summary="List Investigation Cases")
def list_cases(db: Session = Depends(get_db)) -> List[CaseRead]:
    return [CaseRead.model_validate(item) for item in case_service.list_cases(db)]


@router.post(
    "",
    response_model=CaseRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create Investigation Case",
)
def create_case(payload: CaseCreate, db: Session = Depends(get_db)) -> CaseRead:
    created = case_service.create_case(db, payload)
    return CaseRead.model_validate(created)


@router.get("/{case_id}", response_model=CaseRead, summary="Get Investigation Case")
def get_case(case_id: str, db: Session = Depends(get_db)) -> CaseRead:
    return CaseRead.model_validate(case_service.get_case_or_404(db, case_id))


@router.patch("/{case_id}", response_model=CaseRead, summary="Update Investigation Case")
def update_case(
    case_id: str,
    payload: CaseUpdate,
    db: Session = Depends(get_db),
) -> CaseRead:
    return CaseRead.model_validate(case_service.update_case(db, case_id, payload))


@router.delete(
    "/{case_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Investigation Case",
)
def delete_case(case_id: str, db: Session = Depends(get_db)) -> Response:
    case_service.delete_case(db, case_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
