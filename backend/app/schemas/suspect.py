from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.enums import AlibiStatus, EpistemicCategory, SuspectRiskLevel
from app.schemas.common import SoftDeleteSchema, TimestampSchema


class SuspectCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    entity_id: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=140)
    role: str = Field(min_length=1, max_length=140)
    relationship_to_case: str = Field(default="", max_length=160)
    risk_label: SuspectRiskLevel = SuspectRiskLevel.UNRESOLVED
    bio: str = Field(default="", max_length=4000)
    motive: str = Field(default="", max_length=4000)
    opportunity: str = Field(default="", max_length=4000)
    alibi_summary: str = Field(default="", max_length=4000)
    alibi_status: AlibiStatus = AlibiStatus.UNVERIFIED
    supporting_alibi: str = Field(default="", max_length=4000)
    opposing_evidence: str = Field(default="", max_length=4000)
    confidence_assessment: str = Field(default="", max_length=4000)


class SuspectUpdate(BaseModel):
    role: Optional[str] = Field(default=None, min_length=1, max_length=140)
    relationship_to_case: Optional[str] = Field(default=None, max_length=160)
    risk_label: Optional[SuspectRiskLevel] = None
    alibi_summary: Optional[str] = Field(default=None, max_length=4000)
    alibi_status: Optional[AlibiStatus] = None
    supporting_alibi: Optional[str] = Field(default=None, max_length=4000)
    opposing_evidence: Optional[str] = Field(default=None, max_length=4000)
    confidence_assessment: Optional[str] = Field(default=None, max_length=4000)


class SuspectRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    entity_id: Optional[str] = None
    name: str
    role: str
    relationship_to_case: str
    risk_label: SuspectRiskLevel
    bio: str
    motive: str
    opportunity: str
    alibi_summary: str
    alibi_status: AlibiStatus
    supporting_alibi: str
    opposing_evidence: str
    confidence_assessment: str


class ConfidenceFactorRead(BaseModel):
    factor: str
    impact: str
    weight_contribution: float
    explanation: str
    citations: List[str] = Field(default_factory=list)


class SuspectAssessmentRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    suspect_id: str
    investigation_session_id: Optional[str] = None
    report_version_id: Optional[str] = None
    investigation_version_label: str
    assessment_version: int
    assessment_status: str
    confidence_tier: str
    rubric_score: float
    alibi_consistency: str
    independent_source_count: int
    duplicate_sources_collapsed: int
    analysis_payload: Dict[str, Any] = Field(default_factory=dict)
    confidence_factors: List[Dict[str, Any]] = Field(default_factory=list)
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)
    explanation: str
    epistemic_category: EpistemicCategory
    is_ai_generated: bool


class SuspectEvaluationRequest(BaseModel):
    suspect_ids: Optional[List[str]] = None
    investigation_session_id: Optional[str] = Field(default=None, max_length=64)
    report_version_id: Optional[str] = Field(default=None, max_length=64)
    investigation_version_label: Optional[str] = Field(default=None, max_length=64)


class SuspectEvaluationBatchResponse(BaseModel):
    case_id: str
    investigation_session_id: Optional[str] = None
    report_version_id: Optional[str] = None
    investigation_version_label: str
    evaluated_count: int
    inconclusive_count: int
    assessments: List[SuspectAssessmentRead]
    message: str
