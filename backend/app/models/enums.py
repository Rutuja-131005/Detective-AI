"""Domain enumerations and SQL check constraint helpers for AI Detective."""

from enum import Enum


class StrEnum(str, Enum):
    """String-backed enum compatible with SQLAlchemy and Pydantic v2."""

    def __str__(self) -> str:
        return self.value


class UserRole(StrEnum):
    ADMIN = "ADMIN"
    LEAD_DETECTIVE = "LEAD_DETECTIVE"
    ANALYST = "ANALYST"
    REVIEWER = "REVIEWER"
    VIEWER = "VIEWER"


class CaseDifficulty(StrEnum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class CaseStatus(StrEnum):
    ACTIVE = "Active"
    REVIEW = "Review"
    ARCHIVED = "Archived"
    CLOSED = "Closed"


class AlibiStatus(StrEnum):
    VERIFIED = "Verified"
    DISPUTED = "Disputed"
    UNVERIFIED = "Unverified"


class SuspectRiskLevel(StrEnum):
    UNRESOLVED = "Unresolved"
    LOW = "Low"
    LOW_MODERATE = "Low-Moderate"
    ELEVATED = "Elevated"
    HIGH = "High"


class EvidenceVerificationStatus(StrEnum):
    VERIFIED = "Verified"
    WITNESS_CLAIM = "Witness Claim"
    FORENSIC_ASSAY = "Forensic Assay"
    PENDING = "Pending"
    DISPUTED = "Disputed"


class EvidenceProcessingStatus(StrEnum):
    PENDING = "PENDING"
    EXTRACTING_TEXT = "EXTRACTING_TEXT"
    CHUNKING = "CHUNKING"
    EXTRACTING_ENTITIES = "EXTRACTING_ENTITIES"
    EMBEDDING = "EMBEDDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ClaimType(StrEnum):
    REPORTED_OBSERVATION = "REPORTED_OBSERVATION"
    WITNESS_CLAIM = "WITNESS_CLAIM"
    EVENT_CLAIM = "EVENT_CLAIM"
    RELATIONSHIP_CLAIM = "RELATIONSHIP_CLAIM"
    UNCERTAINTY = "UNCERTAINTY"
    AI_INTERPRETATION = "AI_INTERPRETATION"


class TimestampCertainty(StrEnum):
    EXACT = "exact"
    APPROXIMATE = "approximate"
    MISSING = "missing"
    CONFLICTING = "conflicting"


class EpistemicCategory(StrEnum):
    """Strict separation between source facts, claims, and AI/analyst inferences."""

    ORIGINAL_SOURCE = "ORIGINAL_SOURCE"
    EXTRACTED_CLAIM = "EXTRACTED_CLAIM"
    VERIFIED_OBSERVATION = "VERIFIED_OBSERVATION"
    ASSUMPTION = "ASSUMPTION"
    HYPOTHESIS = "HYPOTHESIS"
    SPECULATION = "SPECULATION"


class ProvenanceOrigin(StrEnum):
    HUMAN = "HUMAN"
    SYSTEM_PARSER = "SYSTEM_PARSER"
    AI_MODEL = "AI_MODEL"


class EntityType(StrEnum):
    PERSON = "PERSON"
    ORGANIZATION = "ORGANIZATION"
    LOCATION = "LOCATION"
    DEVICE = "DEVICE"
    BADGE_OR_CREDENTIAL = "BADGE_OR_CREDENTIAL"
    DOCUMENT_ARTIFACT = "DOCUMENT_ARTIFACT"
    FINANCIAL_ACCOUNT = "FINANCIAL_ACCOUNT"
    VEHICLE = "VEHICLE"
    OTHER = "OTHER"


class MentionRole(StrEnum):
    SUBJECT = "SUBJECT"
    ACTOR = "ACTOR"
    LOCATION = "LOCATION"
    INSTRUMENT = "INSTRUMENT"
    TARGET = "TARGET"
    WITNESS = "WITNESS"
    REFERENCED = "REFERENCED"


class EventVerificationStatus(StrEnum):
    VERIFIED = "verified"
    WITNESS = "witness"
    CONFLICTING = "conflicting"
    APPROXIMATE = "approximate"
    UNKNOWN = "unknown"


class EventSupportRole(StrEnum):
    PRIMARY = "PRIMARY"
    CORROBORATING = "CORROBORATING"
    CONTEXTUAL = "CONTEXTUAL"
    DISPUTING = "DISPUTING"


class RelationshipVerificationStatus(StrEnum):
    VERIFIED = "Verified"
    EXTRACTED = "Extracted"
    DISPUTED = "Disputed"
    HYPOTHESIS = "Hypothesis"


class ContradictionStatus(StrEnum):
    POTENTIAL = "Potential"
    CONFIRMED = "Confirmed"
    UNRESOLVED = "Unresolved"
    EXPLAINED = "Explained"
    POSSIBLE = "Possible"
    RESOLVED = "Resolved"
    DISMISSED = "Dismissed"


class ContradictionCategory(StrEnum):
    TIME_CONTRADICTION = "TIME_CONTRADICTION"
    LOCATION_CONTRADICTION = "LOCATION_CONTRADICTION"
    PRESENCE_CONTRADICTION = "PRESENCE_CONTRADICTION"
    ACTION_CONTRADICTION = "ACTION_CONTRADICTION"
    IDENTITY_CONTRADICTION = "IDENTITY_CONTRADICTION"
    ALIBI_CONTRADICTION = "ALIBI_CONTRADICTION"
    STATEMENT_VS_RECORDED_EVIDENCE = "STATEMENT_VS_RECORDED_EVIDENCE"
    CONFLICTING_WITNESS_ACCOUNTS = "CONFLICTING_WITNESS_ACCOUNTS"


class ContradictionSeverity(StrEnum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class ContradictionClaimSide(StrEnum):
    CLAIM_A = "CLAIM_A"
    CLAIM_B = "CLAIM_B"
    ADDITIONAL = "ADDITIONAL"


class SessionType(StrEnum):
    INITIAL = "Initial"
    INTERACTIVE_QA = "Interactive_QA"
    CONTRADICTION_REVIEW = "Contradiction_Review"
    REINVESTIGATION = "Reinvestigation"


class SessionStatus(StrEnum):
    ACTIVE = "Active"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    ARCHIVED = "Archived"


class ReportStatus(StrEnum):
    DRAFT = "Draft"
    IN_REVIEW = "In_Review"
    APPROVED = "Approved"
    SUPERSEDED = "Superseded"


class ReportCitationRole(StrEnum):
    SUPPORTING = "SUPPORTING"
    COUNTER_EVIDENCE = "COUNTER_EVIDENCE"
    CONTEXTUAL = "CONTEXTUAL"
    DELTA_NEW_EVIDENCE = "DELTA_NEW_EVIDENCE"


class AuditSeverity(StrEnum):
    INFO = "info"
    VERIFIED = "verified"
    WARNING = "warning"
    CONTRADICTION = "contradiction"
    SECURITY = "security"


def sql_enum_values(enum_cls: type[StrEnum]) -> str:
    """Format enum values as a SQL IN (...) literal for CheckConstraint definitions."""
    return ", ".join(f"'{member.value}'" for member in enum_cls)
