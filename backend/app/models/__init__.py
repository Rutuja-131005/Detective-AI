"""SQLAlchemy ORM models for AI Detective."""

from app.models.audit import InvestigationAuditHistory
from app.models.case import Case
from app.models.contradiction import Contradiction, ContradictionClaim
from app.models.entity import ClaimEntityMention, EntityRelationship, ExtractedEntity
from app.models.evaluation import EVALUATION_SCHEMA, EvalAnswerKey, EvalBenchmark, EvalRun
from app.models.event import Event, EventClaimSupport
from app.models.evidence import EvidenceChunk, EvidenceClaim, EvidenceDocument
from app.models.investigation import (
    InvestigationQA,
    InvestigationReasoningStep,
    InvestigationSession,
    QAEvidenceCitation,
)
from app.models.report import InvestigationReport, ReportEvidenceReference, ReportVersion
from app.models.suspect import Suspect, SuspectAssessment
from app.models.timeline import TimelineEvent
from app.models.user import RevokedToken, User

__all__ = [
    "EVALUATION_SCHEMA",
    "User",
    "RevokedToken",
    "Case",
    "Suspect",
    "SuspectAssessment",
    "EvidenceDocument",
    "EvidenceClaim",
    "EvidenceChunk",
    "ExtractedEntity",
    "ClaimEntityMention",
    "EntityRelationship",
    "Event",
    "TimelineEvent",
    "EventClaimSupport",
    "Contradiction",
    "ContradictionClaim",
    "InvestigationSession",
    "InvestigationQA",
    "QAEvidenceCitation",
    "InvestigationReasoningStep",
    "InvestigationReport",
    "ReportVersion",
    "ReportEvidenceReference",
    "InvestigationAuditHistory",
    "EvalBenchmark",
    "EvalAnswerKey",
    "EvalRun",
]
