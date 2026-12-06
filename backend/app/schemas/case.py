from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.models.enums import CaseDifficulty, CaseStatus
from app.schemas.common import SoftDeleteSchema, TimestampSchema


class CaseCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    owner_id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=2, max_length=200)
    subtitle: str = Field(default="Active Forensic Workspace", max_length=200)
    scope: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=4000)
    difficulty: CaseDifficulty = CaseDifficulty.MEDIUM
    status: CaseStatus = CaseStatus.ACTIVE


class CaseUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    subtitle: Optional[str] = Field(default=None, max_length=200)
    scope: Optional[str] = Field(default=None, max_length=300)
    description: Optional[str] = Field(default=None, max_length=4000)
    difficulty: Optional[CaseDifficulty] = None
    status: Optional[CaseStatus] = None
    extraction_progress: Optional[int] = Field(default=None, ge=0, le=100)
    current_report_version_id: Optional[str] = Field(default=None, max_length=64)


class CaseRead(TimestampSchema, SoftDeleteSchema):
    id: str
    owner_id: str
    title: str
    subtitle: str
    scope: str
    description: str
    difficulty: CaseDifficulty
    status: CaseStatus
    extraction_progress: int
    current_report_version_id: Optional[str] = None


class ConnectionNodeRead(BaseModel):
    """Structured node/edge record for the Evidence Connections graph view."""

    id: str
    tier: Literal["actor", "event", "document"]
    category_label: str
    title: str
    accent: Literal["cyan", "verified", "contradiction", "primary"] = "primary"
    rel_title: str
    rel_description: str
    supporting_sources: List[str] = Field(default_factory=list)
    linked_to_ids: List[str] = Field(default_factory=list)


class CaseFindingRead(BaseModel):
    """Structured case finding surfaced in Case Details Important Findings."""

    type: Literal["Verified Fact", "Conflict Detected", "Open Question"]
    refs: str
    description: str
