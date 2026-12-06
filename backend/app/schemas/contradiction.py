from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    ContradictionCategory,
    ContradictionClaimSide,
    ContradictionSeverity,
    ContradictionStatus,
    EpistemicCategory,
)
from app.schemas.common import (
    OrmReadSchema,
    SoftDeleteSchema,
    TimestampSchema,
    validate_epistemic_integrity,
)
from app.schemas.evidence import EvidenceClaimRead


class ContradictionClaimCreate(BaseModel):
    claim_id: str = Field(min_length=1, max_length=64)
    claim_side: ContradictionClaimSide = ContradictionClaimSide.ADDITIONAL


class ContradictionClaimRead(OrmReadSchema):
    id: str
    contradiction_id: str
    claim_id: str
    claim_side: ContradictionClaimSide
    created_at: datetime


class ContradictionCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    suspect_id: Optional[str] = Field(default=None, max_length=64)
    event_id: Optional[str] = Field(default=None, max_length=64)
    primary_claim_id: str = Field(min_length=1, max_length=64)
    conflicting_claim_id: str = Field(min_length=1, max_length=64)
    additional_claim_ids: List[str] = Field(default_factory=list)
    suspect_name: str = Field(default="Unidentified", max_length=140)
    status: ContradictionStatus = ContradictionStatus.POSSIBLE
    severity: ContradictionSeverity = ContradictionSeverity.MEDIUM
    contradiction_type: str = Field(default="TEMPORAL", max_length=48)
    explanation: str = Field(min_length=1, max_length=4000)
    resolution_note: str = Field(default="", max_length=4000)
    epistemic_category: EpistemicCategory = EpistemicCategory.HYPOTHESIS
    is_ai_generated: bool = True
    reviewed_by_id: Optional[str] = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def validate_claims_and_epistemic(self) -> "ContradictionCreate":
        if self.primary_claim_id == self.conflicting_claim_id:
            raise ValueError(
                "A contradiction must reference at least two distinct conflicting claims."
            )
        validate_epistemic_integrity(
            is_ai_generated=self.is_ai_generated,
            epistemic_category=self.epistemic_category,
            human_verified_by_id=self.reviewed_by_id,
        )
        return self


class ContradictionUpdate(BaseModel):
    status: Optional[ContradictionStatus] = None
    severity: Optional[ContradictionSeverity] = None
    explanation: Optional[str] = Field(default=None, min_length=1, max_length=4000)
    resolution_note: Optional[str] = Field(default=None, max_length=4000)
    reviewed_by_id: Optional[str] = Field(default=None, max_length=64)


class ContradictionRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    suspect_id: Optional[str] = None
    event_id: Optional[str] = None
    primary_claim_id: str
    conflicting_claim_id: str
    suspect_name: str
    status: ContradictionStatus
    severity: ContradictionSeverity
    contradiction_type: str
    explanation: str
    resolution_note: str
    contradiction_metadata: Dict[str, Any] = Field(default_factory=dict)
    epistemic_category: EpistemicCategory
    is_ai_generated: bool
    reviewed_by_id: Optional[str] = None
    reviewed_at: Optional[datetime] = None


class ContradictionDetailRead(ContradictionRead):
    primary_claim: EvidenceClaimRead
    conflicting_claim: EvidenceClaimRead
    additional_claims: List[EvidenceClaimRead] = Field(default_factory=list)


class ContradictionDetectionResponse(BaseModel):
    case_id: str
    scanned_claims: int
    newly_flagged: int
    already_recorded: int
    explained_count: int
    suppressed_false_positives: int
    contradictions: List[ContradictionRead]
    message: str


class ContradictionVerificationUpdate(BaseModel):
    status: ContradictionStatus
    mark_human_verified: bool = False


class ContradictionNoteCreate(BaseModel):
    note: str = Field(min_length=1, max_length=4000)
    append: bool = True
