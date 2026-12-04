from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ExtractedClaimSchema(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    citation: str = Field(min_length=1, max_length=200)


class EvidenceCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    file_name: str = Field(min_length=1, max_length=255)
    file_type: str = Field(default="TXT", max_length=32)
    source_category: str = Field(default="Document", max_length=64)
    verification_status: str = Field(default="Verified", max_length=32)
    summary: str = Field(default="", max_length=4000)
    suspect: str = Field(default="Unidentified", max_length=120)
    location: str = Field(default="Unspecified", max_length=160)
    extracted_claims: List[ExtractedClaimSchema] = Field(default_factory=list)


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    file_name: str
    file_type: str
    source_category: str
    verification_status: str
    summary: str
    suspect: str
    location: str
    extracted_claims: List[ExtractedClaimSchema]
    created_at: datetime
