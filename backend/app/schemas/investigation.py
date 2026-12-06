from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.enums import EpistemicCategory, SessionStatus, SessionType
from app.schemas.audit import AuditHistoryRead
from app.schemas.common import OrmReadSchema, PaginatedResponse, SoftDeleteSchema, TimestampSchema


class InvestigationSessionCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    started_by_id: str = Field(min_length=1, max_length=64)
    baseline_report_version_id: Optional[str] = Field(default=None, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    session_type: SessionType = SessionType.INTERACTIVE_QA
    status: SessionStatus = SessionStatus.ACTIVE
    model_name: Optional[str] = Field(default=None, max_length=120)
    context_summary: str = Field(default="", max_length=4000)


class InvestigationSessionRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    started_by_id: str
    baseline_report_version_id: Optional[str] = None
    title: str
    session_type: SessionType
    status: SessionStatus
    model_name: Optional[str] = None
    context_summary: str
    started_at: datetime
    ended_at: Optional[datetime] = None


class QAEvidenceCitationCreate(BaseModel):
    qa_id: str = Field(min_length=1, max_length=64)
    evidence_document_id: str = Field(min_length=1, max_length=64)
    claim_id: Optional[str] = Field(default=None, max_length=64)
    citation_section: EpistemicCategory = EpistemicCategory.EXTRACTED_CLAIM


class QAEvidenceCitationRead(OrmReadSchema):
    id: str
    qa_id: str
    evidence_document_id: str
    claim_id: Optional[str] = None
    citation_section: EpistemicCategory
    created_at: datetime


class InvestigationQACreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    asked_by_id: str = Field(min_length=1, max_length=64)
    turn_index: int = Field(ge=1)
    question_text: str = Field(min_length=1, max_length=8000)
    verified_observations: str = Field(default="", max_length=12000)
    extracted_claims_summary: str = Field(default="", max_length=12000)
    assumptions: str = Field(default="", max_length=8000)
    hypotheses: str = Field(default="", max_length=8000)
    speculation: str = Field(default="", max_length=8000)
    cited_evidence_ids: List[str] = Field(default_factory=list)
    cited_claim_ids: List[str] = Field(default_factory=list)
    is_ai_generated: bool = True
    model_name: Optional[str] = Field(default=None, max_length=120)
    prompt_tokens: Optional[int] = Field(default=None, ge=0)
    completion_tokens: Optional[int] = Field(default=None, ge=0)


class InvestigationQARead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    session_id: str
    asked_by_id: str
    turn_index: int
    question_text: str
    verified_observations: str
    extracted_claims_summary: str
    assumptions: str
    hypotheses: str
    speculation: str
    cited_evidence_ids: List[str]
    cited_claim_ids: List[str]
    is_ai_generated: bool
    model_name: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    human_reviewed_by_id: Optional[str] = None
    human_reviewed_at: Optional[datetime] = None


class InvestigationStartRequest(BaseModel):
    title: str = Field(default="Interactive Investigation Session", min_length=1, max_length=200)
    session_type: SessionType = SessionType.INTERACTIVE_QA
    baseline_report_version_id: Optional[str] = Field(default=None, max_length=64)
    context_summary: str = Field(default="", max_length=4000)


class InvestigationStatusResponse(BaseModel):
    session_id: str
    case_id: str
    title: str
    session_type: SessionType
    status: SessionStatus
    ai_engine_status: str
    qa_count: int
    pending_qa_count: int
    evidence_count: int
    baseline_report_version_id: Optional[str] = None
    started_at: datetime
    ended_at: Optional[datetime] = None


class InvestigationQuestionRequest(BaseModel):
    question_text: str = Field(min_length=1, max_length=8000)


class InvestigationAnswerRead(InvestigationQARead):
    answer_status: str


class InvestigationQuestionResponse(BaseModel):
    qa: InvestigationAnswerRead
    answer_status: str
    ai_engine_status: str
    message: str


class InvestigationHistoryResponse(BaseModel):
    session: InvestigationSessionRead
    qas: PaginatedResponse[InvestigationAnswerRead]
    audit_events: List[AuditHistoryRead]


class InvestigationReasoningStepRead(OrmReadSchema):
    id: str
    case_id: str
    investigation_id: str
    step_order: int
    step_name: str
    input_references: List[str] = Field(default_factory=list)
    retrieved_evidence_ids: List[str] = Field(default_factory=list)
    processing_result: str
    explanation: str
    status: str
    created_at: datetime


class FullInvestigationRunRequest(BaseModel):
    title: str = Field(default="Coordinated Investigation Run", min_length=1, max_length=200)
    report_title: Optional[str] = Field(default=None, max_length=255)
    use_semantic_contradictions: bool = True
    generate_report: bool = True


class FullInvestigationRunResponse(BaseModel):
    case_id: str
    session: InvestigationSessionRead
    investigation_version_label: str
    processed_documents_count: int
    timeline_events_count: int
    contradictions_flagged: int
    connected_links_count: int
    suspects_evaluated: int
    competing_explanations: List[Dict[str, Any]] = Field(default_factory=list)
    unresolved_questions: List[str] = Field(default_factory=list)
    investigation_summary: str
    report_id: Optional[str] = None
    report_version_id: Optional[str] = None
    reasoning_steps: List[InvestigationReasoningStepRead] = Field(default_factory=list)
    message: str


class ReinvestigationRequest(BaseModel):
    new_evidence_ids: List[str] = Field(default_factory=list)
    report_id: Optional[str] = Field(default=None, max_length=64)
    title: str = Field(default="Post-Evidence Reinvestigation", min_length=1, max_length=200)
    use_semantic_contradictions: bool = True


class ReinvestigationResponse(BaseModel):
    case_id: str
    session: InvestigationSessionRead
    previous_version_id: Optional[str] = None
    previous_version_label: str
    new_version_id: str
    new_version_label: str
    report_id: str
    new_evidence_ids: List[str] = Field(default_factory=list)
    related_existing_evidence_ids: List[str] = Field(default_factory=list)
    delta_summary: str
    diff_details: Dict[str, Any] = Field(default_factory=dict)
    reasoning_steps: List[InvestigationReasoningStepRead] = Field(default_factory=list)
    message: str
