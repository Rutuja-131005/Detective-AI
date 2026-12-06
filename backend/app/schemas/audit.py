from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from app.models.enums import AuditSeverity
from app.schemas.common import OrmReadSchema


class AuditHistoryCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    case_id: str = Field(min_length=1, max_length=64)
    actor_user_id: Optional[str] = Field(default=None, max_length=64)
    session_id: Optional[str] = Field(default=None, max_length=64)
    report_version_id: Optional[str] = Field(default=None, max_length=64)
    action: str = Field(min_length=1, max_length=64)
    entity_type: str = Field(min_length=1, max_length=64)
    entity_id: str = Field(min_length=1, max_length=64)
    severity: AuditSeverity = AuditSeverity.INFO
    message: str = Field(min_length=1, max_length=4000)
    highlight_ref: Optional[str] = Field(default=None, max_length=64)
    before_state: Optional[Dict[str, Any]] = None
    after_state: Optional[Dict[str, Any]] = None
    event_metadata: Dict[str, Any] = Field(default_factory=dict)


class AuditHistoryRead(OrmReadSchema):
    id: str
    case_id: str
    actor_user_id: Optional[str] = None
    session_id: Optional[str] = None
    report_version_id: Optional[str] = None
    action: str
    entity_type: str
    entity_id: str
    severity: AuditSeverity
    message: str
    highlight_ref: Optional[str] = None
    before_state: Optional[Dict[str, Any]] = None
    after_state: Optional[Dict[str, Any]] = None
    event_metadata: Dict[str, Any]
    created_at: datetime
