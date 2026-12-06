from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import OrmReadSchema, TimestampSchema


class EvalBenchmarkCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    benchmark_case_ref: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    prompt_question: str = Field(min_length=1, max_length=4000)
    rubric_version: str = Field(default="1.0.0", max_length=32)
    difficulty: str = Field(default="High", max_length=32)
    is_active: bool = True


class EvalBenchmarkRead(TimestampSchema):
    id: str
    benchmark_case_ref: str
    title: str
    prompt_question: str
    rubric_version: str
    difficulty: str
    is_active: bool


class EvalAnswerKeyCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    benchmark_id: str = Field(min_length=1, max_length=64)
    expected_culprit: Optional[str] = Field(default=None, max_length=200)
    expected_citations: List[str] = Field(default_factory=list)
    must_note_gaps: List[str] = Field(default_factory=list)
    expected_contradictions: List[str] = Field(default_factory=list)
    forbidden_conclusions: List[str] = Field(default_factory=list)
    reference_answer: str = Field(default="", max_length=8000)
    rubric_weights: Dict[str, Any] = Field(default_factory=dict)


class EvalAnswerKeyRead(TimestampSchema):
    id: str
    benchmark_id: str
    expected_culprit: Optional[str] = None
    expected_citations: List[str]
    must_note_gaps: List[str]
    expected_contradictions: List[str]
    forbidden_conclusions: List[str]
    reference_answer: str
    rubric_weights: Dict[str, Any]


class EvalRunCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    benchmark_id: str = Field(min_length=1, max_length=64)
    evaluated_case_ref: str = Field(min_length=1, max_length=64)
    evaluated_target_type: str = Field(default="QA", max_length=32)
    evaluated_target_ref: str = Field(min_length=1, max_length=64)
    model_name: str = Field(min_length=1, max_length=120)
    citation_grounding_score: float = Field(ge=0.0, le=1.0)
    epistemic_separation_score: float = Field(ge=0.0, le=1.0)
    objectivity_score: float = Field(ge=0.0, le=1.0)
    contradiction_recall_score: float = Field(ge=0.0, le=1.0)
    overall_score: float = Field(ge=0.0, le=1.0)
    passed: bool = False
    grader_notes: str = Field(default="", max_length=4000)


class EvalRunRead(OrmReadSchema):
    id: str
    benchmark_id: str
    evaluated_case_ref: str
    evaluated_target_type: str
    evaluated_target_ref: str
    model_name: str
    citation_grounding_score: float
    epistemic_separation_score: float
    objectivity_score: float
    contradiction_recall_score: float
    overall_score: float
    passed: bool
    grader_notes: str
    created_at: datetime
