from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.evidence import EvidenceCreate, EvidenceRead
from app.services import evidence_service

router = APIRouter(prefix="/cases/{case_id}/evidence", tags=["Evidence"])


@router.get("", response_model=List[EvidenceRead], summary="List Evidence Documents for Case")
def list_evidence(case_id: str, db: Session = Depends(get_db)) -> List[EvidenceRead]:
    docs = evidence_service.list_case_evidence(db, case_id)
    return [EvidenceRead.model_validate(doc) for doc in docs]


@router.post(
    "",
    response_model=EvidenceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register Indexed Evidence Document",
)
def create_evidence(
    case_id: str,
    payload: EvidenceCreate,
    db: Session = Depends(get_db),
) -> EvidenceRead:
    doc = evidence_service.create_evidence(db, case_id, payload)
    return EvidenceRead.model_validate(doc)
