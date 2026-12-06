"""Timeline event query, date filtering, and source-evidence resolution service."""

from datetime import datetime
from typing import List, Optional, Tuple

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_case_access
from app.core.exceptions import AppError
from app.models.enums import EventSupportRole, EventVerificationStatus
from app.models.event import Event, EventClaimSupport
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.models.user import User
from app.schemas.event import (
    EventClaimSupportDetail,
    EventClaimSupportRead,
    EventDetailRead,
    EventSourceEvidenceItem,
    EventSourceEvidenceResponse,
    TimelineGroupedResponse,
)
from app.schemas.evidence import EvidenceClaimRead, EvidenceRead
from app.services.pagination import paginate_scalars
from app.services.timeline_engine import (
    analyze_and_rebuild_case_timeline,
    build_grouped_timeline_response,
)


def _apply_timeline_filters(
    stmt,
    *,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    date_label: Optional[str] = None,
    verification_status: Optional[EventVerificationStatus] = None,
    actor: Optional[str] = None,
    location: Optional[str] = None,
):
    if start_date is not None:
        stmt = stmt.where(Event.occurred_at >= start_date)
    if end_date is not None:
        stmt = stmt.where(Event.occurred_at <= end_date)
    if date_label and date_label.strip():
        stmt = stmt.where(Event.date_label == date_label.strip())
    if verification_status is not None:
        stmt = stmt.where(Event.verification_status == verification_status.value)
    if actor and actor.strip():
        stmt = stmt.where(Event.actor_name.ilike(f"%{actor.strip()}%"))
    if location and location.strip():
        stmt = stmt.where(Event.location_name.ilike(f"%{location.strip()}%"))
    return stmt


def get_case_timeline(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    date_label: Optional[str] = None,
    verification_status: Optional[EventVerificationStatus] = None,
    actor: Optional[str] = None,
    location: Optional[str] = None,
) -> Tuple[List[Event], int, int]:
    require_case_access(db, case_id, current_user, write=False)
    stmt = (
        select(Event)
        .options(
            selectinload(Event.claim_supports).selectinload(EventClaimSupport.claim),
            selectinload(Event.primary_evidence),
        )
        .where(
            Event.case_id == case_id,
            Event.deleted_at.is_(None),
        )
    )
    stmt = _apply_timeline_filters(
        stmt,
        start_date=start_date,
        end_date=end_date,
        date_label=date_label,
        verification_status=verification_status,
        actor=actor,
        location=location,
    )
    stmt = stmt.order_by(Event.occurred_at.asc().nulls_last(), Event.date_label.asc(), Event.time_label.asc())
    return paginate_scalars(db, stmt, page, page_size)


def get_grouped_case_timeline(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    date_label: Optional[str] = None,
    verification_status: Optional[EventVerificationStatus] = None,
    actor: Optional[str] = None,
    location: Optional[str] = None,
) -> TimelineGroupedResponse:
    require_case_access(db, case_id, current_user, write=False)
    stmt = (
        select(Event)
        .options(
            selectinload(Event.claim_supports).selectinload(EventClaimSupport.claim),
            selectinload(Event.primary_evidence),
        )
        .where(
            Event.case_id == case_id,
            Event.deleted_at.is_(None),
        )
    )
    stmt = _apply_timeline_filters(
        stmt,
        start_date=start_date,
        end_date=end_date,
        date_label=date_label,
        verification_status=verification_status,
        actor=actor,
        location=location,
    )
    events = list(db.scalars(stmt).all())
    return build_grouped_timeline_response(case_id, events)


def rebuild_case_timeline(
    db: Session,
    case_id: str,
    current_user: User,
) -> TimelineGroupedResponse:
    require_case_access(db, case_id, current_user, write=True)
    return analyze_and_rebuild_case_timeline(db, case_id)


def _get_event_or_404(
    db: Session,
    case_id: str,
    event_id: str,
    current_user: User,
) -> Event:
    require_case_access(db, case_id, current_user, write=False)
    event_obj = db.scalar(
        select(Event)
        .options(
            selectinload(Event.claim_supports)
            .selectinload(EventClaimSupport.claim)
            .selectinload(EvidenceClaim.evidence_document)
            .selectinload(EvidenceDocument.claims),
            selectinload(Event.primary_evidence).selectinload(EvidenceDocument.claims),
        )
        .where(
            Event.id == event_id,
            Event.case_id == case_id,
            Event.deleted_at.is_(None),
        )
    )
    if event_obj is None:
        raise AppError(
            message=f"Timeline event '{event_id}' was not found in case '{case_id}'.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="EVENT_NOT_FOUND",
        )
    return event_obj


def get_event_details(
    db: Session,
    case_id: str,
    event_id: str,
    current_user: User,
) -> EventDetailRead:
    event_obj = _get_event_or_404(db, case_id, event_id, current_user)
    supports = [
        EventClaimSupportDetail(
            support=EventClaimSupportRead.model_validate(link),
            claim=EvidenceClaimRead.model_validate(link.claim),
        )
        for link in event_obj.claim_supports
        if link.claim is not None and link.claim.deleted_at is None
    ]
    return EventDetailRead.model_validate(
        {
            **{
                field: getattr(event_obj, field)
                for field in (
                    "id",
                    "case_id",
                    "primary_evidence_id",
                    "actor_entity_id",
                    "location_entity_id",
                    "occurred_at",
                    "occurred_end_at",
                    "original_timestamp_text",
                    "timezone_name",
                    "timestamp_certainty",
                    "date_label",
                    "time_label",
                    "title",
                    "description",
                    "actor_name",
                    "people_involved",
                    "location_name",
                    "ordering_uncertain",
                    "ordering_note",
                    "evidence_ids",
                    "source_locations",
                    "verification_status",
                    "epistemic_category",
                    "is_ai_generated",
                    "human_verified_by_id",
                    "human_verified_at",
                    "created_at",
                    "updated_at",
                    "deleted_at",
                    "deleted_by_id",
                )
            },
            "supporting_claims": supports,
        }
    )


def get_event_source_evidence(
    db: Session,
    case_id: str,
    event_id: str,
    current_user: User,
) -> EventSourceEvidenceResponse:
    event_obj = _get_event_or_404(db, case_id, event_id, current_user)
    primary = (
        EvidenceRead.model_validate(event_obj.primary_evidence)
        if event_obj.primary_evidence is not None and event_obj.primary_evidence.deleted_at is None
        else None
    )
    items: List[EventSourceEvidenceItem] = []
    for link in event_obj.claim_supports:
        if (
            link.claim is not None
            and link.claim.deleted_at is None
            and link.claim.evidence_document is not None
            and link.claim.evidence_document.deleted_at is None
        ):
            items.append(
                EventSourceEvidenceItem(
                    support_role=EventSupportRole(link.support_role),
                    claim=EvidenceClaimRead.model_validate(link.claim),
                    evidence_document=EvidenceRead.model_validate(link.claim.evidence_document),
                )
            )
    return EventSourceEvidenceResponse(
        event_id=event_obj.id,
        case_id=event_obj.case_id,
        primary_evidence=primary,
        supporting_evidence=items,
    )
