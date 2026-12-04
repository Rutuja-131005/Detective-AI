from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


CaseDifficulty = Literal["Low", "Medium", "High", "Critical"]
CaseStatus = Literal["Active", "Review", "Archived"]


class CaseCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=2, max_length=200)
    subtitle: str = Field(default="Active Forensic Workspace", max_length=200)
    description: str = Field(default="", max_length=4000)
    difficulty: CaseDifficulty = "Medium"
    status: CaseStatus = "Active"


class CaseUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    subtitle: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=4000)
    difficulty: Optional[CaseDifficulty] = None
    status: Optional[CaseStatus] = None
    extraction_progress: Optional[int] = Field(default=None, ge=0, le=100)


class CaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    subtitle: str
    description: str
    difficulty: str
    status: str
    extraction_progress: int
    created_at: datetime
    updated_at: datetime
