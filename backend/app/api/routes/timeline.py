from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user
from app.database.session import get_db
from app.models.enums import EventVerificationStatus
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.event import (
    EventDetailRead,
    EventRead,
    EventSourceEvidenceResponse,
    TimelineGroupedResponse,
)
from app.services import timeline_service

router = APIRouter(prefix="/cases/{case_id}/timeline", tags=["Timeline"])


@router.get(
    "",
    response_model=PaginatedResponse[EventRead],
    summary="Get Case Timeline",
    description="List chronological events for a case with optional date, actor, location, and verification filtering.",
)
def get_timeline(
    case_id: str,
    pagination: PaginationParams = Depends(),
    start_date: Optional[datetime] = Query(default=None, description="Inclusive UTC start timestamp"),
    end_date: Optional[datetime] = Query(default=None, description="Inclusive UTC end timestamp"),
    date_label: Optional[str] = Query(default=None, max_length=64),
    verification_status: Optional[EventVerificationStatus] = Query(default=None),
    actor: Optional[str] = Query(default=None, max_length=120),
    location: Optional[str] = Query(default=None, max_length=160),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EventRead]:
    items, total, total_pages = timeline_service.get_case_timeline(
        db,
        case_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        start_date=start_date,
        end_date=end_date,
        date_label=date_label,
        verification_status=verification_status,
        actor=actor,
        location=location,
    )
    return PaginatedResponse[EventRead](
        items=[EventRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.get(
    "/events",
    response_model=PaginatedResponse[EventRead],
    summary="Filter Timeline Events by Date",
    description="Filter chronological events in a case by UTC date range or display date label.",
)
def filter_events_by_date(
    case_id: str,
    pagination: PaginationParams = Depends(),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    date_label: Optional[str] = Query(default=None, max_length=64),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EventRead]:
    items, total, total_pages = timeline_service.get_case_timeline(
        db,
        case_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        start_date=start_date,
        end_date=end_date,
        date_label=date_label,
    )
    return PaginatedResponse[EventRead](
        items=[EventRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.get(
    "/grouped",
    response_model=TimelineGroupedResponse,
    summary="Get Grouped Case Timeline",
    description="Return events grouped by date, chronologically ordered where reliable, preserving timestamp uncertainty.",
)
def get_grouped_timeline(
    case_id: str,
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    date_label: Optional[str] = Query(default=None, max_length=64),
    verification_status: Optional[EventVerificationStatus] = Query(default=None),
    actor: Optional[str] = Query(default=None, max_length=120),
    location: Optional[str] = Query(default=None, max_length=160),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimelineGroupedResponse:
    return timeline_service.get_grouped_case_timeline(
        db,
        case_id,
        current_user,
        start_date=start_date,
        end_date=end_date,
        date_label=date_label,
        verification_status=verification_status,
        actor=actor,
        location=location,
    )


@router.post(
    "/rebuild",
    response_model=TimelineGroupedResponse,
    summary="Build or Rebuild Case Timeline",
    description="Normalize extracted events/claims, detect conflicting/approximate/missing timestamps, and preserve unorderable pairs.",
)
def rebuild_timeline(
    case_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimelineGroupedResponse:
    return timeline_service.rebuild_case_timeline(db, case_id, current_user)


@router.get(
    "/events/{event_id}",
    response_model=EventDetailRead,
    summary="Get Event Details",
    description="Retrieve a single timeline event along with its supporting evidence claims.",
)
def get_event_details(
    case_id: str,
    event_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventDetailRead:
    return timeline_service.get_event_details(db, case_id, event_id, current_user)


@router.get(
    "/events/{event_id}/evidence",
    response_model=EventSourceEvidenceResponse,
    summary="View Event Source Evidence",
    description="Return the primary evidence document and all supporting/disputing claim source documents for an event.",
)
def view_event_source_evidence(
    case_id: str,
    event_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventSourceEvidenceResponse:
    return timeline_service.get_event_source_evidence(db, case_id, event_id, current_user)
