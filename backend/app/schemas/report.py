from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.enums import ReportCitationRole, ReportStatus
from app.schemas.common import OrmReadSchema, SoftDeleteSchema, TimestampSchema


class InvestigationReportCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    created_by_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=255)
    status: ReportStatus = ReportStatus.DRAFT


class InvestigationReportRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    created_by_id: str
    title: str
    status: ReportStatus
    latest_version_number: int
    active_version_id: Optional[str] = None


class ReportVersionCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    report_id: str = Field(min_length=1, max_length=64)
    case_id: str = Field(min_length=1, max_length=64)
    session_id: Optional[str] = Field(default=None, max_length=64)
    authored_by_id: str = Field(min_length=1, max_length=64)
    parent_version_id: Optional[str] = Field(default=None, max_length=64)
    version_number: int = Field(ge=1)
    version_label: str = Field(min_length=1, max_length=32)
    headline: str = Field(min_length=1, max_length=300)
    executive_summary: str = Field(default="", max_length=16000)
    confidence_assessment: str = Field(default="Tentative", max_length=64)
    verified_observations: str = Field(default="", max_length=16000)
    extracted_claims_summary: str = Field(default="", max_length=16000)
    assumptions: str = Field(default="", max_length=16000)
    hypotheses: str = Field(default="", max_length=16000)
    speculation: str = Field(default="", max_length=16000)
    counter_evidence: str = Field(default="", max_length=16000)
    unresolved_questions: str = Field(default="", max_length=16000)
    reinvestigation_delta_summary: str = Field(default="", max_length=16000)
    is_ai_generated: bool = True
    model_name: Optional[str] = Field(default=None, max_length=120)


class ReportVersionRead(OrmReadSchema):
    id: str
    report_id: str
    case_id: str
    session_id: Optional[str] = None
    authored_by_id: str
    parent_version_id: Optional[str] = None
    version_number: int
    version_label: str
    headline: str
    executive_summary: str
    confidence_assessment: str
    verified_observations: str
    extracted_claims_summary: str
    assumptions: str
    hypotheses: str
    speculation: str
    counter_evidence: str
    unresolved_questions: str
    reinvestigation_delta_summary: str
    structured_sections: Dict[str, Any] = Field(default_factory=dict)
    reinvestigation_diff: Dict[str, Any] = Field(default_factory=dict)
    is_ai_generated: bool
    model_name: Optional[str] = None
    reviewed_by_id: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: datetime


class ReportEvidenceReferenceCreate(BaseModel):
    report_version_id: str = Field(min_length=1, max_length=64)
    evidence_document_id: str = Field(min_length=1, max_length=64)
    claim_id: Optional[str] = Field(default=None, max_length=64)
    citation_role: ReportCitationRole = ReportCitationRole.SUPPORTING
    section_name: str = Field(default="verified_observations", max_length=48)
    citation_note: str = Field(default="", max_length=2000)


class ReportEvidenceReferenceRead(OrmReadSchema):
    id: str
    report_version_id: str
    evidence_document_id: str
    claim_id: Optional[str] = None
    citation_role: ReportCitationRole
    section_name: str
    citation_note: str
    created_at: datetime


class ReportGenerateRequest(BaseModel):
    report_id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(default="Investigation Report", min_length=1, max_length=255)
    session_id: Optional[str] = Field(default=None, max_length=64)
    parent_version_id: Optional[str] = Field(default=None, max_length=64)


class ReportGenerateResponse(BaseModel):
    report: InvestigationReportRead
    version: ReportVersionRead
    generation_status: str
    message: str


class ReportDetailRead(InvestigationReportRead):
    active_version: Optional[ReportVersionRead] = None
    versions_count: int


class ReportExportPayload(BaseModel):
    report: InvestigationReportRead
    version: ReportVersionRead
    evidence_references: List[ReportEvidenceReferenceRead]
    ai_synthesis_status: str
