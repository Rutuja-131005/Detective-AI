from typing import Optional, Tuple
from uuid import uuid4

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_case_access
from app.core.exceptions import AppError
from app.models.audit import InvestigationAuditHistory
from app.models.case import Case
from app.models.enums import AuditSeverity, CaseDifficulty, CaseStatus, UserRole
from app.models.user import User
from app.schemas.case import CaseCreate, CaseUpdate
from app.services.pagination import paginate_scalars


def list_cases(
    db: Session,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    status_filter: Optional[CaseStatus] = None,
    difficulty_filter: Optional[CaseDifficulty] = None,
    search: Optional[str] = None,
) -> Tuple[list[Case], int, int]:
    """List non-deleted cases accessible to the current user with pagination and filtering."""
    stmt = select(Case).where(Case.deleted_at.is_(None))

    if current_user.role not in (UserRole.ADMIN.value, UserRole.REVIEWER.value):
        stmt = stmt.where(Case.owner_id == current_user.id)

    if status_filter is not None:
        stmt = stmt.where(Case.status == status_filter.value)
    if difficulty_filter is not None:
        stmt = stmt.where(Case.difficulty == difficulty_filter.value)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Case.title.ilike(pattern),
                Case.subtitle.ilike(pattern),
                Case.description.ilike(pattern),
            )
        )

    stmt = stmt.order_by(Case.updated_at.desc())
    return paginate_scalars(db, stmt, page, page_size)


def get_case_or_404(db: Session, case_id: str, current_user: User) -> Case:
    return require_case_access(db, case_id, current_user, write=False)


def create_case(db: Session, payload: CaseCreate, current_user: User) -> Case:
    case_id = payload.id or f"CASE-{uuid4().hex[:6].upper()}"
    if db.get(Case, case_id) is not None:
        raise AppError(
            message=f"Case '{case_id}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
            code="CASE_ALREADY_EXISTS",
        )

    owner_id = current_user.id
    if payload.owner_id and payload.owner_id != current_user.id:
        if current_user.role != UserRole.ADMIN.value:
            raise AppError(
                message="Only administrators can assign a case to another owner.",
                status_code=status.HTTP_403_FORBIDDEN,
                code="CASE_OWNER_FORBIDDEN",
            )
        target_owner = db.get(User, payload.owner_id)
        if target_owner is None or target_owner.deleted_at is not None:
            raise AppError(
                message=f"Owner user '{payload.owner_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="USER_NOT_FOUND",
            )
        owner_id = target_owner.id

    case = Case(
        id=case_id,
        owner_id=owner_id,
        title=payload.title.strip(),
        subtitle=payload.subtitle.strip(),
        scope=payload.scope.strip(),
        description=payload.description.strip(),
        difficulty=payload.difficulty.value,
        status=payload.status.value,
    )
    db.add(case)
    db.flush()

    db.add(
        InvestigationAuditHistory(
            case_id=case.id,
            actor_user_id=current_user.id,
            action="CASE_CREATED",
            entity_type="case",
            entity_id=case.id,
            severity=AuditSeverity.INFO.value,
            message=f"Created case dossier '{case.title}'.",
            highlight_ref=case.id,
            after_state={"title": case.title, "status": case.status, "owner_id": owner_id},
        )
    )
    db.commit()
    db.refresh(case)
    return case


def update_case(
    db: Session,
    case_id: str,
    payload: CaseUpdate,
    current_user: User,
) -> Case:
    case = require_case_access(db, case_id, current_user, write=True)
    updates = payload.model_dump(exclude_unset=True)
    before_state = {field: getattr(case, field) for field in updates}

    for field, value in updates.items():
        if hasattr(value, "value"):
            value = value.value
        setattr(case, field, value)

    after_state = {field: getattr(case, field) for field in updates}
    db.add(
        InvestigationAuditHistory(
            case_id=case.id,
            actor_user_id=current_user.id,
            action="CASE_UPDATED",
            entity_type="case",
            entity_id=case.id,
            severity=AuditSeverity.INFO.value,
            message=f"Updated case dossier '{case.id}'.",
            highlight_ref=case.id,
            before_state=before_state,
            after_state=after_state,
        )
    )
    db.commit()
    db.refresh(case)
    return case


def delete_case(db: Session, case_id: str, current_user: User) -> None:
    case = require_case_access(db, case_id, current_user, write=True)
    case.mark_deleted(actor_user_id=current_user.id)
    db.add(
        InvestigationAuditHistory(
            case_id=case.id,
            actor_user_id=current_user.id,
            action="CASE_SOFT_DELETED",
            entity_type="case",
            entity_id=case.id,
            severity=AuditSeverity.WARNING.value,
            message=f"Soft-deleted case dossier '{case.id}'.",
            highlight_ref=case.id,
        )
    )
    db.commit()
