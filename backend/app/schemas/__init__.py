"""Pydantic v2 request and response schemas."""

from app.schemas.audit import AuditHistoryCreate, AuditHistoryRead
from app.schemas.case import CaseCreate, CaseRead, CaseUpdate
from app.schemas.contradiction import (
    ContradictionClaimCreate,
    ContradictionClaimRead,
    ContradictionCreate,
    ContradictionRead,
    ContradictionUpdate,
)
from app.schemas.entity import (
    ClaimEntityMentionCreate,
    ClaimEntityMentionRead,
    EntityRelationshipCreate,
    EntityRelationshipRead,
    ExtractedEntityCreate,
    ExtractedEntityRead,
)
from app.schemas.evaluation import (
    EvalAnswerKeyCreate,
    EvalAnswerKeyRead,
    EvalBenchmarkCreate,
    EvalBenchmarkRead,
    EvalRunCreate,
    EvalRunRead,
)
from app.schemas.event import (
    EventClaimSupportCreate,
    EventClaimSupportRead,
    EventCreate,
    EventRead,
)
from app.schemas.evidence import (
    EvidenceChunkCreate,
    EvidenceChunkRead,
    EvidenceClaimCreate,
    EvidenceClaimRead,
    EvidenceCreate,
    EvidenceRead,
    ExtractedClaimSchema,
)
from app.schemas.health import HealthResponse
from app.schemas.investigation import (
    InvestigationQACreate,
    InvestigationQARead,
    InvestigationSessionCreate,
    InvestigationSessionRead,
    QAEvidenceCitationCreate,
    QAEvidenceCitationRead,
)
from app.schemas.report import (
    InvestigationReportCreate,
    InvestigationReportRead,
    ReportEvidenceReferenceCreate,
    ReportEvidenceReferenceRead,
    ReportVersionCreate,
    ReportVersionRead,
)
from app.schemas.suspect import SuspectCreate, SuspectRead, SuspectUpdate
from app.schemas.user import UserCreate, UserRead, UserUpdate

__all__ = [
    "AuditHistoryCreate",
    "AuditHistoryRead",
    "CaseCreate",
    "CaseRead",
    "CaseUpdate",
    "ClaimEntityMentionCreate",
    "ClaimEntityMentionRead",
    "ContradictionClaimCreate",
    "ContradictionClaimRead",
    "ContradictionCreate",
    "ContradictionRead",
    "ContradictionUpdate",
    "EntityRelationshipCreate",
    "EntityRelationshipRead",
    "EvalAnswerKeyCreate",
    "EvalAnswerKeyRead",
    "EvalBenchmarkCreate",
    "EvalBenchmarkRead",
    "EvalRunCreate",
    "EvalRunRead",
    "EventClaimSupportCreate",
    "EventClaimSupportRead",
    "EventCreate",
    "EventRead",
    "EvidenceChunkCreate",
    "EvidenceChunkRead",
    "EvidenceClaimCreate",
    "EvidenceClaimRead",
    "EvidenceCreate",
    "EvidenceRead",
    "ExtractedClaimSchema",
    "ExtractedEntityCreate",
    "ExtractedEntityRead",
    "HealthResponse",
    "InvestigationQACreate",
    "InvestigationQARead",
    "InvestigationReportCreate",
    "InvestigationReportRead",
    "InvestigationSessionCreate",
    "InvestigationSessionRead",
    "QAEvidenceCitationCreate",
    "QAEvidenceCitationRead",
    "ReportEvidenceReferenceCreate",
    "ReportEvidenceReferenceRead",
    "ReportVersionCreate",
    "ReportVersionRead",
    "SuspectCreate",
    "SuspectRead",
    "SuspectUpdate",
    "UserCreate",
    "UserRead",
    "UserUpdate",
]
