from typing import List
from uuid import uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.case import Case
from app.schemas.case import CaseCreate, CaseUpdate


def list_cases(db: Session) -> List[Case]:
    stmt = select(Case).order_by(Case.updated_at.desc())
    return list(db.scalars(stmt).all())


def get_case_or_404(db: Session, case_id: str) -> Case:
    case = db.get(Case, case_id)
    if case is None:
        raise AppError(
            message=f"Case '{case_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="CASE_NOT_FOUND",
        )
    return case


def create_case(db: Session, payload: CaseCreate) -> Case:
    case_id = payload.id or f"CASE-{uuid4().hex[:6].upper()}"
    if db.get(Case, case_id) is not None:
        raise AppError(
            message=f"Case '{case_id}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
            code="CASE_ALREADY_EXISTS",
        )

    case = Case(
        id=case_id,
        title=payload.title.strip(),
        subtitle=payload.subtitle.strip(),
        description=payload.description.strip(),
        difficulty=payload.difficulty,
        status=payload.status,
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


def update_case(db: Session, case_id: str, payload: CaseUpdate) -> Case:
    case = get_case_or_404(db, case_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(case, field, value)
    db.commit()
    db.refresh(case)
    return case


def delete_case(db: Session, case_id: str) -> None:
    case = get_case_or_404(db, case_id)
    db.delete(case)
    db.commit()
