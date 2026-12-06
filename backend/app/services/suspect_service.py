"""Suspect management service enforcing case permissions and audit logging."""

from typing import List, Optional, Tuple
from uuid import uuid4

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_case_access
from app.core.exceptions import AppError
from app.models.audit import InvestigationAuditHistory
from app.models.enums import AlibiStatus, AuditSeverity, SuspectRiskLevel
from app.models.suspect import Suspect, SuspectAssessment
from app.models.user import User
from app.schemas.suspect import (
    SuspectAssessmentRead,
    SuspectCreate,
    SuspectEvaluationBatchResponse,
    SuspectEvaluationRequest,
    SuspectUpdate,
)
from app.services.pagination import paginate_scalars
from app.services.suspect_evaluation_engine import evaluate_case_suspects


def add_suspect(
    db: Session,
    case_id: str,
    payload: SuspectCreate,
    current_user: User,
) -> Suspect:
    require_case_access(db, case_id, current_user, write=True)
    suspect_id = payload.id or f"SUS-{uuid4().hex[:6].upper()}"
    if db.get(Suspect, suspect_id) is not None:
        raise AppError(
            message=f"Suspect '{suspect_id}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
            code="SUSPECT_ALREADY_EXISTS",
        )

    existing_name = db.scalar(
        select(Suspect).where(
            Suspect.case_id == case_id,
            Suspect.name == payload.name.strip(),
        )
    )
    if existing_name is not None:
        raise AppError(
            message=f"Suspect '{payload.name.strip()}' already exists in case '{case_id}'.",
            status_code=status.HTTP_409_CONFLICT,
            code="SUSPECT_DUPLICATE_NAME",
        )

    suspect = Suspect(
        id=suspect_id,
        case_id=case_id,
        entity_id=payload.entity_id,
        name=payload.name.strip(),
        role=payload.role.strip(),
        relationship_to_case=payload.relationship_to_case.strip(),
        risk_label=payload.risk_label.value,
        bio=payload.bio.strip(),
        motive=payload.motive.strip(),
        opportunity=payload.opportunity.strip(),
        alibi_summary=payload.alibi_summary.strip(),
        alibi_status=payload.alibi_status.value,
        supporting_alibi=payload.supporting_alibi.strip(),
        opposing_evidence=payload.opposing_evidence.strip(),
        confidence_assessment=payload.confidence_assessment.strip(),
    )
    db.add(suspect)
    db.flush()

    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            action="SUSPECT_ADDED",
            entity_type="suspect",
            entity_id=suspect.id,
            severity=AuditSeverity.INFO.value,
            message=f"Added suspect profile '{suspect.name}'.",
            highlight_ref=suspect.id,
        )
    )
    db.commit()
    db.refresh(suspect)
    return suspect


def list_suspects(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    alibi_status: Optional[AlibiStatus] = None,
    risk_label: Optional[SuspectRiskLevel] = None,
    search: Optional[str] = None,
) -> Tuple[list[Suspect], int, int]:
    require_case_access(db, case_id, current_user, write=False)
    stmt = select(Suspect).where(
        Suspect.case_id == case_id,
        Suspect.deleted_at.is_(None),
    )
    if alibi_status is not None:
        stmt = stmt.where(Suspect.alibi_status == alibi_status.value)
    if risk_label is not None:
        stmt = stmt.where(Suspect.risk_label == risk_label.value)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Suspect.name.ilike(pattern),
                Suspect.role.ilike(pattern),
                Suspect.alibi_summary.ilike(pattern),
            )
        )
    stmt = stmt.order_by(Suspect.created_at.desc())
    return paginate_scalars(db, stmt, page, page_size)


def get_suspect_or_404(
    db: Session,
    case_id: str,
    suspect_id: str,
    current_user: User,
) -> Suspect:
    require_case_access(db, case_id, current_user, write=False)
    suspect = db.get(Suspect, suspect_id)
    if suspect is None or suspect.case_id != case_id or suspect.deleted_at is not None:
        raise AppError(
            message=f"Suspect '{suspect_id}' was not found in case '{case_id}'.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="SUSPECT_NOT_FOUND",
        )
    return suspect


def update_suspect(
    db: Session,
    case_id: str,
    suspect_id: str,
    payload: SuspectUpdate,
    current_user: User,
) -> Suspect:
    require_case_access(db, case_id, current_user, write=True)
    suspect = get_suspect_or_404(db, case_id, suspect_id, current_user)
    updates = payload.model_dump(exclude_unset=True)
    before_state = {field: getattr(suspect, field) for field in updates}

    for field, value in updates.items():
        if hasattr(value, "value"):
            value = value.value
        setattr(suspect, field, value)

    after_state = {field: getattr(suspect, field) for field in updates}
    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            action="SUSPECT_UPDATED",
            entity_type="suspect",
            entity_id=suspect.id,
            severity=AuditSeverity.INFO.value,
            message=f"Updated suspect profile '{suspect.name}'.",
            highlight_ref=suspect.id,
            before_state=before_state,
            after_state=after_state,
        )
    )
    db.commit()
    db.refresh(suspect)
    return suspect


def delete_suspect(
    db: Session,
    case_id: str,
    suspect_id: str,
    current_user: User,
) -> None:
    require_case_access(db, case_id, current_user, write=True)
    suspect = get_suspect_or_404(db, case_id, suspect_id, current_user)
    suspect.mark_deleted(actor_user_id=current_user.id)
    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            action="SUSPECT_SOFT_DELETED",
            entity_type="suspect",
            entity_id=suspect.id,
            severity=AuditSeverity.WARNING.value,
            message=f"Soft-deleted suspect profile '{suspect.name}'.",
            highlight_ref=suspect.id,
        )
    )
    db.commit()


def evaluate_suspects_for_case(
    db: Session,
    case_id: str,
    payload: SuspectEvaluationRequest,
    current_user: User,
) -> SuspectEvaluationBatchResponse:
    require_case_access(db, case_id, current_user, write=True)
    result = evaluate_case_suspects(
        db,
        case_id=case_id,
        actor_user_id=current_user.id,
        suspect_ids=payload.suspect_ids,
        investigation_session_id=payload.investigation_session_id,
        report_version_id=payload.report_version_id,
        investigation_version_label=payload.investigation_version_label,
    )
    return SuspectEvaluationBatchResponse(
        case_id=result["case_id"],
        investigation_session_id=result["investigation_session_id"],
        report_version_id=result["report_version_id"],
        investigation_version_label=result["investigation_version_label"],
        evaluated_count=result["evaluated_count"],
        inconclusive_count=result["inconclusive_count"],
        assessments=[SuspectAssessmentRead.model_validate(a) for a in result["assessments"]],
        message=result["message"],
    )


def list_suspect_assessments(
    db: Session,
    case_id: str,
    suspect_id: str,
    current_user: User,
) -> List[SuspectAssessment]:
    require_case_access(db, case_id, current_user, write=False)
    get_suspect_or_404(db, case_id, suspect_id, current_user)
    return list(
        db.scalars(
            select(SuspectAssessment)
            .where(
                SuspectAssessment.case_id == case_id,
                SuspectAssessment.suspect_id == suspect_id,
                SuspectAssessment.deleted_at.is_(None),
            )
            .order_by(SuspectAssessment.assessment_version.desc())
        ).all()
    )
