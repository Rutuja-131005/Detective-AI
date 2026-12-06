from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    EntityType,
    EpistemicCategory,
    MentionRole,
    RelationshipVerificationStatus,
)
from app.schemas.common import (
    OrmReadSchema,
    SoftDeleteSchema,
    TimestampSchema,
    validate_epistemic_integrity,
)


class ExtractedEntityCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    entity_type: EntityType
    canonical_name: str = Field(min_length=1, max_length=200)
    normalized_name: Optional[str] = Field(default=None, max_length=200)
    aliases: List[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=4000)
    attributes: Dict[str, Any] = Field(default_factory=dict)
    epistemic_category: EpistemicCategory = EpistemicCategory.EXTRACTED_CLAIM
    is_ai_generated: bool = False
    human_verified_by_id: Optional[str] = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def check_epistemic(self) -> "ExtractedEntityCreate":
        validate_epistemic_integrity(
            is_ai_generated=self.is_ai_generated,
            epistemic_category=self.epistemic_category,
            human_verified_by_id=self.human_verified_by_id,
        )
        return self


class ExtractedEntityRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    entity_type: EntityType
    canonical_name: str
    normalized_name: str
    aliases: List[str]
    description: str
    attributes: Dict[str, Any]
    epistemic_category: EpistemicCategory
    is_ai_generated: bool
    human_verified_by_id: Optional[str] = None


class ClaimEntityMentionCreate(BaseModel):
    claim_id: str = Field(min_length=1, max_length=64)
    entity_id: str = Field(min_length=1, max_length=64)
    mention_role: MentionRole = MentionRole.SUBJECT
    mention_text: str = Field(default="", max_length=200)
    char_offset_in_claim: Optional[int] = Field(default=None, ge=0)


class ClaimEntityMentionRead(OrmReadSchema):
    id: str
    claim_id: str
    entity_id: str
    mention_role: MentionRole
    mention_text: str
    char_offset_in_claim: Optional[int] = None
    created_at: datetime


class EntityRelationshipCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    source_entity_id: str = Field(min_length=1, max_length=64)
    target_entity_id: str = Field(min_length=1, max_length=64)
    relationship_type: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=4000)
    supporting_claim_id: Optional[str] = Field(default=None, max_length=64)
    supporting_evidence_id: Optional[str] = Field(default=None, max_length=64)
    verification_status: RelationshipVerificationStatus = RelationshipVerificationStatus.EXTRACTED
    epistemic_category: EpistemicCategory = EpistemicCategory.EXTRACTED_CLAIM
    is_ai_generated: bool = False
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    human_verified_by_id: Optional[str] = Field(default=None, max_length=64)
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None

    @model_validator(mode="after")
    def check_relationship(self) -> "EntityRelationshipCreate":
        if self.source_entity_id == self.target_entity_id:
            raise ValueError("source_entity_id and target_entity_id must be distinct.")
        validate_epistemic_integrity(
            is_ai_generated=self.is_ai_generated,
            epistemic_category=self.epistemic_category,
            human_verified_by_id=self.human_verified_by_id,
        )
        return self


class EntityRelationshipRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    source_entity_id: str
    target_entity_id: str
    relationship_type: str
    description: str
    supporting_claim_id: Optional[str] = None
    supporting_evidence_id: Optional[str] = None
    verification_status: RelationshipVerificationStatus
    epistemic_category: EpistemicCategory
    is_ai_generated: bool
    confidence: float
    human_verified_by_id: Optional[str] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
