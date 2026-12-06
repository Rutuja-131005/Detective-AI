from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    EpistemicCategory,
    EventSupportRole,
    EventVerificationStatus,
    TimestampCertainty,
)
from app.schemas.common import (
    OrmReadSchema,
    SoftDeleteSchema,
    TimestampSchema,
    validate_epistemic_integrity,
)
from app.schemas.evidence import EvidenceClaimRead, EvidenceRead


class EventCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    primary_evidence_id: Optional[str] = Field(default=None, max_length=64)
    actor_entity_id: Optional[str] = Field(default=None, max_length=64)
    location_entity_id: Optional[str] = Field(default=None, max_length=64)
    occurred_at: Optional[datetime] = None
    occurred_end_at: Optional[datetime] = None
    original_timestamp_text: str = Field(default="", max_length=160)
    timezone_name: Optional[str] = Field(default=None, max_length=64)
    timestamp_certainty: TimestampCertainty = TimestampCertainty.EXACT
    date_label: str = Field(min_length=1, max_length=64)
    time_label: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=4000)
    actor_name: str = Field(default="Unidentified", max_length=140)
    people_involved: List[str] = Field(default_factory=list)
    location_name: str = Field(default="Unspecified", max_length=160)
    ordering_uncertain: bool = False
    ordering_note: str = Field(default="", max_length=2000)
    verification_status: EventVerificationStatus = EventVerificationStatus.UNKNOWN
    epistemic_category: EpistemicCategory = EpistemicCategory.EXTRACTED_CLAIM
    is_ai_generated: bool = False
    human_verified_by_id: Optional[str] = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def check_epistemic(self) -> "EventCreate":
        validate_epistemic_integrity(
            is_ai_generated=self.is_ai_generated,
            epistemic_category=self.epistemic_category,
            human_verified_by_id=self.human_verified_by_id,
        )
        return self


class EventRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    primary_evidence_id: Optional[str] = None
    actor_entity_id: Optional[str] = None
    location_entity_id: Optional[str] = None
    occurred_at: Optional[datetime] = None
    occurred_end_at: Optional[datetime] = None
    original_timestamp_text: str = ""
    timezone_name: Optional[str] = None
    timestamp_certainty: TimestampCertainty = TimestampCertainty.EXACT
    date_label: str
    time_label: str
    title: str
    description: str
    actor_name: str
    people_involved: List[str] = Field(default_factory=list)
    location_name: str
    ordering_uncertain: bool = False
    ordering_note: str = ""
    ambiguous_with_event_ids: List[str] = Field(default_factory=list)
    evidence_ids: List[str] = Field(default_factory=list)
    source_locations: List[str] = Field(default_factory=list)
    verification_status: EventVerificationStatus
    epistemic_category: EpistemicCategory
    is_ai_generated: bool
    human_verified_by_id: Optional[str] = None
    human_verified_at: Optional[datetime] = None


class EventClaimSupportCreate(BaseModel):
    event_id: str = Field(min_length=1, max_length=64)
    claim_id: str = Field(min_length=1, max_length=64)
    support_role: EventSupportRole = EventSupportRole.CORROBORATING
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    notes: str = Field(default="", max_length=2000)


class EventClaimSupportRead(OrmReadSchema):
    id: str
    event_id: str
    claim_id: str
    support_role: EventSupportRole
    confidence: float
    notes: str
    created_at: datetime


class EventClaimSupportDetail(BaseModel):
    support: EventClaimSupportRead
    claim: EvidenceClaimRead


class EventDetailRead(EventRead):
    supporting_claims: List[EventClaimSupportDetail]


class EventSourceEvidenceItem(BaseModel):
    support_role: EventSupportRole
    claim: EvidenceClaimRead
    evidence_document: EvidenceRead


class EventSourceEvidenceResponse(BaseModel):
    event_id: str
    case_id: str
    primary_evidence: Optional[EvidenceRead] = None
    supporting_evidence: List[EventSourceEvidenceItem]


class TimelineUnorderablePair(BaseModel):
    event_a_id: str
    event_b_id: str
    reason: str


class TimelineSummary(BaseModel):
    total_events: int
    exact_count: int
    approximate_count: int
    missing_count: int
    conflicting_count: int
    uncertain_ordering_count: int


class TimelineDateGroup(BaseModel):
    date_key: str
    date_label: str
    is_undated: bool = False
    has_conflicts: bool = False
    has_uncertainty: bool = False
    events: List[EventRead]
    unorderable_pairs: List[TimelineUnorderablePair] = Field(default_factory=list)


class TimelineGroupedResponse(BaseModel):
    case_id: str
    summary: TimelineSummary
    groups: List[TimelineDateGroup]
