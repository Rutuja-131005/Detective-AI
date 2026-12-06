"""Pydantic schemas for hybrid semantic/keyword retrieval and grounded RAG answers."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.enums import EpistemicCategory


class RetrievalFilters(BaseModel):
    file_types: List[str] = Field(default_factory=list)
    source_categories: List[str] = Field(default_factory=list)
    verification_statuses: List[str] = Field(default_factory=list)
    suspect: Optional[str] = Field(default=None, max_length=140)
    location: Optional[str] = Field(default=None, max_length=160)
    evidence_ids: List[str] = Field(default_factory=list)
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None


class RetrievalSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=8, ge=1, le=30)
    use_semantic: bool = True
    use_keyword: bool = True
    use_rerank: bool = True
    filters: RetrievalFilters = Field(default_factory=RetrievalFilters)


class RetrievedEvidenceReference(BaseModel):
    evidence_id: str
    file_name: str
    file_type: str
    source_category: str
    verification_status: str
    epistemic_category: str
    chunk_id: Optional[str] = None
    claim_id: Optional[str] = None
    contradiction_id: Optional[str] = None
    source_location: str
    excerpt: str
    semantic_score: float = 0.0
    keyword_score: float = 0.0
    rerank_score: float = 0.0
    match_reasons: List[str] = Field(default_factory=list)


class RetrievalSearchResponse(BaseModel):
    case_id: str
    query: str
    total_hits: int
    reranked: bool
    hits: List[RetrievedEvidenceReference]


class GroundedQuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=8, ge=1, le=30)
    filters: RetrievalFilters = Field(default_factory=RetrievalFilters)
    use_rerank: bool = True


class CitationReference(BaseModel):
    evidence_id: str
    claim_id: Optional[str] = None
    file_name: str = ""
    source_location: str
    quoted_excerpt: str = ""
    citation_section: EpistemicCategory = EpistemicCategory.EXTRACTED_CLAIM


class GroundedAnswerResponse(BaseModel):
    case_id: str
    question: str
    answer_status: str
    direct_facts: str
    extracted_claims: str
    interpretations_and_hypotheses: str
    uncertainty_and_gaps: str
    speculation: str
    insufficient_evidence: bool
    citations: List[CitationReference] = Field(default_factory=list)
    rejected_citations: List[str] = Field(default_factory=list)
    retrieved_references: List[RetrievedEvidenceReference] = Field(default_factory=list)
    model_name: Optional[str] = None
