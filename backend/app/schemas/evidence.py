from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    ClaimType,
    EpistemicCategory,
    EvidenceProcessingStatus,
    EvidenceVerificationStatus,
    ProvenanceOrigin,
)
from app.schemas.common import (
    OrmReadSchema,
    SoftDeleteSchema,
    TimestampSchema,
    validate_epistemic_integrity,
)


class ExtractedClaimSchema(BaseModel):
    """Lightweight claim projection preserved for API compatibility."""

    text: str = Field(min_length=1, max_length=2000)
    citation: str = Field(min_length=1, max_length=200)


class EvidenceClaimCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    evidence_document_id: str = Field(min_length=1, max_length=64)
    chunk_id: Optional[str] = Field(default=None, max_length=64)
    claim_text: str = Field(min_length=1, max_length=4000)
    source_excerpt: str = Field(default="", max_length=4000)

    source_page: Optional[int] = Field(default=None, ge=1)
    source_paragraph: Optional[int] = Field(default=None, ge=1)
    source_row: Optional[int] = Field(default=None, ge=1)
    source_line_start: Optional[int] = Field(default=None, ge=1)
    source_line_end: Optional[int] = Field(default=None, ge=1)
    source_char_start: Optional[int] = Field(default=None, ge=0)
    source_char_end: Optional[int] = Field(default=None, ge=0)
    source_location_label: str = Field(min_length=1, max_length=200)

    epistemic_category: EpistemicCategory = EpistemicCategory.EXTRACTED_CLAIM
    claim_type: ClaimType = ClaimType.REPORTED_OBSERVATION
    claim_metadata: Dict[str, Any] = Field(default_factory=dict)
    generated_by: ProvenanceOrigin = ProvenanceOrigin.SYSTEM_PARSER
    is_ai_generated: bool = False
    extraction_confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    model_name: Optional[str] = Field(default=None, max_length=120)
    human_verified_by_id: Optional[str] = Field(default=None, max_length=64)
    verification_notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def check_provenance_and_epistemic_rules(self) -> "EvidenceClaimCreate":
        validate_epistemic_integrity(
            is_ai_generated=self.is_ai_generated,
            epistemic_category=self.epistemic_category,
            human_verified_by_id=self.human_verified_by_id,
        )
        if (
            self.source_line_start is not None
            and self.source_line_end is not None
            and self.source_line_end < self.source_line_start
        ):
            raise ValueError("source_line_end must be >= source_line_start.")
        if (
            self.source_char_start is not None
            and self.source_char_end is not None
            and self.source_char_end < self.source_char_start
        ):
            raise ValueError("source_char_end must be >= source_char_start.")
        return self


class EvidenceClaimRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    evidence_document_id: str
    chunk_id: Optional[str] = None
    claim_text: str
    source_excerpt: str
    source_page: Optional[int] = None
    source_paragraph: Optional[int] = None
    source_row: Optional[int] = None
    source_line_start: Optional[int] = None
    source_line_end: Optional[int] = None
    source_char_start: Optional[int] = None
    source_char_end: Optional[int] = None
    source_location_label: str
    epistemic_category: EpistemicCategory
    claim_type: ClaimType = ClaimType.REPORTED_OBSERVATION
    claim_metadata: Dict[str, Any] = Field(default_factory=dict)
    source_document: str = ""
    source_location: str = ""
    extracted_text: str = ""
    extraction_timestamp: Optional[datetime] = None
    generated_by: ProvenanceOrigin
    is_ai_generated: bool
    extraction_confidence: float
    model_name: Optional[str] = None
    human_verified_by_id: Optional[str] = None
    human_verified_at: Optional[datetime] = None
    verification_notes: str


class EvidenceChunkCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    evidence_document_id: str = Field(min_length=1, max_length=64)
    chunk_index: int = Field(ge=0)
    chunk_text: str = Field(min_length=1)
    token_count: int = Field(default=0, ge=0)
    source_page: Optional[int] = Field(default=None, ge=1)
    source_line_start: Optional[int] = Field(default=None, ge=1)
    source_line_end: Optional[int] = Field(default=None, ge=1)
    source_char_start: int = Field(default=0, ge=0)
    source_char_end: int = Field(default=0, ge=0)
    embedding_model: str = Field(default="text-embedding-004", max_length=120)
    embedding: Optional[List[float]] = None
    content_sha256: str = Field(min_length=16, max_length=64)

    @model_validator(mode="after")
    def check_offsets(self) -> "EvidenceChunkCreate":
        if self.source_char_end < self.source_char_start:
            raise ValueError("source_char_end must be >= source_char_start.")
        return self


class EvidenceChunkRead(OrmReadSchema):
    id: str
    case_id: str
    evidence_document_id: str
    chunk_index: int
    chunk_text: str
    token_count: int
    source_page: Optional[int] = None
    source_line_start: Optional[int] = None
    source_line_end: Optional[int] = None
    source_char_start: int
    source_char_end: int
    embedding_model: str
    content_sha256: str
    created_at: datetime


class EvidenceCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    file_name: str = Field(min_length=1, max_length=255)
    file_type: str = Field(default="TXT", max_length=32)
    mime_type: str = Field(default="text/plain", max_length=120)
    byte_size: int = Field(default=0, ge=0)
    source_category: str = Field(default="Document", max_length=64)
    source_uri: str = Field(default="", max_length=512)
    source_sha256: Optional[str] = Field(default=None, max_length=64)
    source_recorded_at: Optional[datetime] = None
    verification_status: EvidenceVerificationStatus = EvidenceVerificationStatus.VERIFIED
    raw_content: str = Field(default="")
    raw_lines: List[str] = Field(default_factory=list)
    summary: str = Field(default="", max_length=4000)
    suspect: str = Field(default="Unidentified", max_length=120)
    location: str = Field(default="Unspecified", max_length=160)
    provenance_metadata: Dict[str, Any] = Field(default_factory=dict)
    ingested_by_id: Optional[str] = Field(default=None, max_length=64)
    introduced_in_session_id: Optional[str] = Field(default=None, max_length=64)
    introduced_in_report_version_id: Optional[str] = Field(default=None, max_length=64)
    is_post_report_evidence: bool = False
    extracted_claims: List[ExtractedClaimSchema] = Field(default_factory=list)


class EvidenceRead(TimestampSchema, SoftDeleteSchema):
    id: str
    case_id: str
    ingested_by_id: Optional[str] = None
    introduced_in_session_id: Optional[str] = None
    introduced_in_report_version_id: Optional[str] = None
    is_post_report_evidence: bool
    file_name: str
    file_type: str
    mime_type: str
    byte_size: int
    source_category: str
    source_uri: str
    source_sha256: Optional[str] = None
    source_recorded_at: Optional[datetime] = None
    verification_status: str
    processing_status: EvidenceProcessingStatus = EvidenceProcessingStatus.PENDING
    processing_error: Optional[str] = None
    processing_attempts: int = 0
    processed_at: Optional[datetime] = None
    epistemic_category: EpistemicCategory
    raw_content: str
    raw_lines: List[str]
    summary: str
    suspect: str
    location: str
    provenance_metadata: Dict[str, Any]
    extracted_claims: List[ExtractedClaimSchema]


class EvidenceContentRead(BaseModel):
    """Original source content paired with extracted claims and AI extraction status."""

    id: str
    case_id: str
    file_name: str
    file_type: str
    source_sha256: Optional[str] = None
    verification_status: str
    processing_status: EvidenceProcessingStatus = EvidenceProcessingStatus.PENDING
    processing_error: Optional[str] = None
    epistemic_category: EpistemicCategory
    ai_extraction_status: str
    raw_content: str
    raw_lines: List[str]
    claims: List[EvidenceClaimRead]


class EvidenceUploadBatchResponse(BaseModel):
    """Result of uploading one or more evidence files."""

    uploaded: List[EvidenceRead]
    ai_extraction_status: str
    message: str


class EvidenceProcessingResult(BaseModel):
    """Result envelope returned when processing or retrying an evidence document."""

    evidence_id: str
    case_id: str
    processing_status: EvidenceProcessingStatus
    processing_error: Optional[str] = None
    chunks_stored: int = 0
    embeddings_stored: int = 0
    claims_extracted: int = 0
    entities_extracted: int = 0
    events_extracted: int = 0
    relationships_extracted: int = 0
    uncertainties_recorded: int = 0
    already_processed: bool = False
    message: str


class EvidenceSearchHit(BaseModel):
    chunk_id: str
    evidence_document_id: str
    chunk_text: str
    similarity_score: float


class EvidenceSearchResponse(BaseModel):
    case_id: str
    query: str
    hits: List[EvidenceSearchHit]
