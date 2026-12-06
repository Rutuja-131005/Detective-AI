"""Contradiction listing, verification status updates, and investigator notes service."""

from datetime import datetime, timezone
from typing import List, Optional, Tuple

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_case_access
from app.core.config import Settings
from app.core.exceptions import AppError
from app.models.audit import InvestigationAuditHistory
from app.models.contradiction import Contradiction, ContradictionClaim
from app.models.enums import (
    AuditSeverity,
    ContradictionSeverity,
    ContradictionStatus,
    EpistemicCategory,
)
from app.models.user import User
from app.schemas.contradiction import (
    ContradictionDetailRead,
    ContradictionDetectionResponse,
    ContradictionNoteCreate,
    ContradictionRead,
    ContradictionVerificationUpdate,
)
from app.schemas.evidence import EvidenceClaimRead
from app.services.contradiction_engine import (
    ContradictionSemanticComparatorInterface,
    detect_case_contradictions,
)
from app.services.pagination import paginate_scalars


def list_contradictions(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    status_filter: Optional[ContradictionStatus] = None,
    severity_filter: Optional[ContradictionSeverity] = None,
    contradiction_type: Optional[str] = None,
    suspect_name: Optional[str] = None,
) -> Tuple[List[Contradiction], int, int]:
    require_case_access(db, case_id, current_user, write=False)
    stmt = select(Contradiction).where(
        Contradiction.case_id == case_id,
        Contradiction.deleted_at.is_(None),
    )
    if status_filter is not None:
        stmt = stmt.where(Contradiction.status == status_filter.value)
    if severity_filter is not None:
        stmt = stmt.where(Contradiction.severity == severity_filter.value)
    if contradiction_type and contradiction_type.strip():
        stmt = stmt.where(Contradiction.contradiction_type == contradiction_type.strip())
    if suspect_name and suspect_name.strip():
        stmt = stmt.where(Contradiction.suspect_name.ilike(f"%{suspect_name.strip()}%"))

    stmt = stmt.order_by(Contradiction.created_at.desc())
    return paginate_scalars(db, stmt, page, page_size)


def _get_contradiction_or_404(
    db: Session,
    case_id: str,
    contradiction_id: str,
    current_user: User,
    *,
    write: bool = False,
) -> Contradiction:
    require_case_access(db, case_id, current_user, write=write)
    ctr = db.scalar(
        select(Contradiction)
        .options(
            selectinload(Contradiction.primary_claim),
            selectinload(Contradiction.conflicting_claim),
            selectinload(Contradiction.claim_links).selectinload(ContradictionClaim.claim),
        )
        .where(
            Contradiction.id == contradiction_id,
            Contradiction.case_id == case_id,
            Contradiction.deleted_at.is_(None),
        )
    )
    if ctr is None:
        raise AppError(
            message=f"Contradiction '{contradiction_id}' was not found in case '{case_id}'.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="CONTRADICTION_NOT_FOUND",
        )
    return ctr


def get_contradiction_details(
    db: Session,
    case_id: str,
    contradiction_id: str,
    current_user: User,
) -> ContradictionDetailRead:
    ctr = _get_contradiction_or_404(db, case_id, contradiction_id, current_user, write=False)
    additional = [
        EvidenceClaimRead.model_validate(link.claim)
        for link in ctr.claim_links
        if link.claim is not None
        and link.claim.id not in (ctr.primary_claim_id, ctr.conflicting_claim_id)
    ]
    return ContradictionDetailRead.model_validate(
        {
            **{
                field: getattr(ctr, field)
                for field in (
                    "id",
                    "case_id",
                    "suspect_id",
                    "event_id",
                    "primary_claim_id",
                    "conflicting_claim_id",
                    "suspect_name",
                    "status",
                    "severity",
                    "contradiction_type",
                    "explanation",
                    "resolution_note",
                    "epistemic_category",
                    "is_ai_generated",
                    "reviewed_by_id",
                    "reviewed_at",
                    "created_at",
                    "updated_at",
                    "deleted_at",
                    "deleted_by_id",
                )
            },
            "primary_claim": EvidenceClaimRead.model_validate(ctr.primary_claim),
            "conflicting_claim": EvidenceClaimRead.model_validate(ctr.conflicting_claim),
            "additional_claims": additional,
        }
    )


def update_verification_status(
    db: Session,
    case_id: str,
    contradiction_id: str,
    payload: ContradictionVerificationUpdate,
    current_user: User,
) -> Contradiction:
    ctr = _get_contradiction_or_404(db, case_id, contradiction_id, current_user, write=True)
    previous_status = ctr.status
    ctr.status = payload.status.value
    ctr.reviewed_by_id = current_user.id
    ctr.reviewed_at = datetime.now(timezone.utc)

    # Human confirmation can promote an AI-flagged hypothesis only when explicitly human-verified.
    if payload.mark_human_verified:
        ctr.is_ai_generated = False
        ctr.epistemic_category = EpistemicCategory.VERIFIED_OBSERVATION.value

    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            action="CONTRADICTION_VERIFICATION_UPDATED",
            entity_type="contradiction",
            entity_id=ctr.id,
            severity=AuditSeverity.VERIFIED.value
            if payload.status == ContradictionStatus.CONFIRMED
            else AuditSeverity.INFO.value,
            message=f"Updated contradiction '{ctr.id}' status from {previous_status} to {ctr.status}.",
            highlight_ref=ctr.id,
            before_state={"status": previous_status},
            after_state={"status": ctr.status, "reviewed_by_id": current_user.id},
        )
    )
    db.commit()
    db.refresh(ctr)
    return ctr


def add_investigator_note(
    db: Session,
    case_id: str,
    contradiction_id: str,
    payload: ContradictionNoteCreate,
    current_user: User,
) -> Contradiction:
    ctr = _get_contradiction_or_404(db, case_id, contradiction_id, current_user, write=True)
    new_note = payload.note.strip()
    if payload.append and ctr.resolution_note.strip():
        ctr.resolution_note = f"{ctr.resolution_note.strip()}\n[{current_user.username}] {new_note}"
    else:
        ctr.resolution_note = f"[{current_user.username}] {new_note}"

    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            action="CONTRADICTION_NOTE_ADDED",
            entity_type="contradiction",
            entity_id=ctr.id,
            severity=AuditSeverity.INFO.value,
            message=f"Added investigator note on contradiction '{ctr.id}'.",
            highlight_ref=ctr.id,
        )
    )
    db.commit()
    db.refresh(ctr)
    return ctr


def run_contradiction_detection(
    db: Session,
    case_id: str,
    current_user: User,
    settings: Settings,
    *,
    use_semantic: bool = True,
    clock_drift_minutes: float = 3.0,
    comparator: Optional[ContradictionSemanticComparatorInterface] = None,
) -> ContradictionDetectionResponse:
    require_case_access(db, case_id, current_user, write=True)
    result = detect_case_contradictions(
        db,
        case_id=case_id,
        settings=settings,
        actor_user_id=current_user.id,
        use_semantic=use_semantic,
        comparator=comparator,
        clock_drift_minutes=clock_drift_minutes,
    )
    return ContradictionDetectionResponse(
        case_id=result["case_id"],
        scanned_claims=result["scanned_claims"],
        newly_flagged=result["newly_flagged"],
        already_recorded=result["already_recorded"],
        explained_count=result["explained_count"],
        suppressed_false_positives=result["suppressed_false_positives"],
        contradictions=[ContradictionRead.model_validate(c) for c in result["contradictions"]],
        message=result["message"],
    )
