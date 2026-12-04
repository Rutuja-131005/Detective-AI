from typing import List
from uuid import uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.evidence import EvidenceDocument
from app.schemas.evidence import EvidenceCreate
from app.services.case_service import get_case_or_404


def list_case_evidence(db: Session, case_id: str) -> List[EvidenceDocument]:
    get_case_or_404(db, case_id)
    stmt = (
        select(EvidenceDocument)
        .where(EvidenceDocument.case_id == case_id)
        .order_by(EvidenceDocument.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def create_evidence(db: Session, case_id: str, payload: EvidenceCreate) -> EvidenceDocument:
    get_case_or_404(db, case_id)
    evidence_id = payload.id or f"EV-{uuid4().hex[:6].upper()}"
    if db.get(EvidenceDocument, evidence_id) is not None:
        raise AppError(
            message=f"Evidence '{evidence_id}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
            code="EVIDENCE_ALREADY_EXISTS",
        )

    doc = EvidenceDocument(
        id=evidence_id,
        case_id=case_id,
        file_name=payload.file_name.strip(),
        file_type=payload.file_type.strip().upper(),
        source_category=payload.source_category.strip(),
        verification_status=payload.verification_status.strip(),
        summary=payload.summary.strip(),
        suspect=payload.suspect.strip(),
        location=payload.location.strip(),
        extracted_claims=[claim.model_dump() for claim in payload.extracted_claims],
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc
