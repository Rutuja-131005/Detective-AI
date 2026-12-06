"""Idempotent development seed data for AI Detective."""

from __future__ import annotations

import hashlib
import math
from datetime import datetime, timezone
from typing import List

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models import (
    Case,
    ClaimEntityMention,
    Contradiction,
    ContradictionClaim,
    EntityRelationship,
    EvalAnswerKey,
    EvalBenchmark,
    EvalRun,
    Event,
    EventClaimSupport,
    EvidenceChunk,
    EvidenceClaim,
    EvidenceDocument,
    ExtractedEntity,
    InvestigationAuditHistory,
    InvestigationQA,
    InvestigationReport,
    InvestigationSession,
    QAEvidenceCitation,
    ReportEvidenceReference,
    ReportVersion,
    Suspect,
    User,
)
from app.models.enums import (
    AlibiStatus,
    AuditSeverity,
    CaseDifficulty,
    CaseStatus,
    ContradictionClaimSide,
    ContradictionSeverity,
    ContradictionStatus,
    EntityType,
    EpistemicCategory,
    EventSupportRole,
    EventVerificationStatus,
    EvidenceVerificationStatus,
    MentionRole,
    ProvenanceOrigin,
    RelationshipVerificationStatus,
    ReportCitationRole,
    ReportStatus,
    SessionStatus,
    SessionType,
    SuspectRiskLevel,
    UserRole,
)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _deterministic_embedding(seed_text: str, dimensions: int) -> List[float]:
    digest = hashlib.sha256(seed_text.encode("utf-8")).digest()
    raw = [((digest[i % len(digest)] / 255.0) * 2.0) - 1.0 for i in range(dimensions)]
    norm = math.sqrt(sum(v * v for v in raw)) or 1.0
    return [round(v / norm, 6) for v in raw]


def seed_development_data(db: Session) -> dict[str, int]:
    """Populate realistic, epistemically rigorous development and evaluation fixtures."""
    if db.get(Case, "CASE-001") is not None:
        return {"seeded": 0}

    dim = get_settings().embedding_dimensions
    t0 = datetime(2026, 11, 25, 22, 28, 11, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 25, 23, 42, 10, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 26, 0, 5, 18, tzinfo=timezone.utc)
    t_bw = datetime(2026, 11, 28, 21, 8, 0, tzinfo=timezone.utc)

    # 1. Users
    lead = User(
        id="USR-LEAD-01",
        email="elena.vance@aidetective.local",
        username="evance",
        full_name="Inspector Elena Vance",
        role=UserRole.LEAD_DETECTIVE.value,
        password_hash="$2b$12$seed.placeholder.hash.elena.vance",
        is_active=True,
    )
    analyst = User(
        id="USR-ANALYST-01",
        email="marcus.chen@aidetective.local",
        username="mchen",
        full_name="Marcus Chen",
        role=UserRole.ANALYST.value,
        password_hash="$2b$12$seed.placeholder.hash.marcus.chen",
        is_active=True,
    )
    reviewer = User(
        id="USR-REVIEW-01",
        email="priya.nair@aidetective.local",
        username="pnair",
        full_name="Priya Nair",
        role=UserRole.REVIEWER.value,
        password_hash="$2b$12$seed.placeholder.hash.priya.nair",
        is_active=True,
    )
    db.add_all([lead, analyst, reviewer])
    db.flush()

    # 2. Cases
    case1 = Case(
        id="CASE-001",
        owner_id=lead.id,
        title="The Easy Mystery",
        subtitle="Meridian Harbor Archive Ledger Audit",
        scope="Meridian Harbor Archive ledger audit",
        description="Missing ledger audit and night-gate badge discrepancy at Meridian Harbor Archive.",
        difficulty=CaseDifficulty.LOW.value,
        status=CaseStatus.ACTIVE.value,
        extraction_progress=94,
    )
    case2 = Case(
        id="CASE-002",
        owner_id=lead.id,
        title="The Blackwood Manor Disappearance",
        subtitle="Synthetic Sample Dossier",
        scope="Blackwood Manor North Archive & Conservatory access correlation",
        description="Sanitized synthetic dataset for testing evidence extraction, timeline alignment, and contradiction detection.",
        difficulty=CaseDifficulty.HIGH.value,
        status=CaseStatus.ACTIVE.value,
        extraction_progress=100,
    )
    db.add_all([case1, case2])
    db.flush()

    # 3. Extracted Entities
    ent_tomas = ExtractedEntity(
        id="ENT-001",
        case_id=case1.id,
        entity_type=EntityType.PERSON.value,
        canonical_name="Tomas Lind",
        normalized_name="tomas lind",
        aliases=["T. Lind", "Senior Harbor Clerk"],
        description="Senior Harbor Clerk assigned Badge #118.",
        attributes={"badge_number": "118", "commuter_pass": "TL-44"},
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        is_ai_generated=False,
        human_verified_by_id=lead.id,
    )
    ent_badge_118 = ExtractedEntity(
        id="ENT-002",
        case_id=case1.id,
        entity_type=EntityType.BADGE_OR_CREDENTIAL.value,
        canonical_name="Badge #118",
        normalized_name="badge #118",
        aliases=["BADGE_118"],
        description="Electronic proximity credential issued to Tomas Lind.",
        attributes={"credential_id": "BADGE_118"},
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        is_ai_generated=False,
        human_verified_by_id=lead.id,
    )
    ent_north_gate = ExtractedEntity(
        id="ENT-003",
        case_id=case1.id,
        entity_type=EntityType.LOCATION.value,
        canonical_name="North Archive Gate",
        normalized_name="north archive gate",
        aliases=["GATE_NORTH"],
        description="Primary night-access gate for Meridian Harbor Archive.",
        attributes={"sector": "North"},
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        is_ai_generated=False,
        human_verified_by_id=lead.id,
    )
    ent_julian = ExtractedEntity(
        id="ENT-004",
        case_id=case2.id,
        entity_type=EntityType.PERSON.value,
        canonical_name="Julian Mercer",
        normalized_name="julian mercer",
        aliases=["J. Mercer"],
        description="Archivist and subject of North Archive / Conservatory alibi review.",
        attributes={"badge_number": "409"},
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        is_ai_generated=False,
    )
    ent_badge_409 = ExtractedEntity(
        id="ENT-005",
        case_id=case2.id,
        entity_type=EntityType.BADGE_OR_CREDENTIAL.value,
        canonical_name="Badge 409",
        normalized_name="badge 409",
        aliases=["BADGE_409"],
        description="Proximity credential recorded at North Archive door.",
        attributes={"credential_id": "409"},
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        is_ai_generated=False,
    )
    ent_north_archive = ExtractedEntity(
        id="ENT-006",
        case_id=case2.id,
        entity_type=EntityType.LOCATION.value,
        canonical_name="North Archive",
        normalized_name="north archive",
        aliases=["North Archive Door"],
        description="Restricted archive room in Blackwood Manor.",
        attributes={},
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        is_ai_generated=False,
    )
    db.add_all([ent_tomas, ent_badge_118, ent_north_gate, ent_julian, ent_badge_409, ent_north_archive])
    db.flush()

    # 4. Suspects
    sus1 = Suspect(
        id="SUS-001",
        case_id=case1.id,
        entity_id=ent_tomas.id,
        name="Tomas Lind",
        role="Senior Harbor Clerk",
        relationship_to_case="Keyholder",
        risk_label=SuspectRiskLevel.ELEVATED.value,
        bio="14-year harbor clerk managing Archive Vault B manifests.",
        motive="Working investigative note only; no verified motive established.",
        opportunity="Assigned Badge #118 which logged entry at 23:42:10 UTC.",
        alibi_summary="Claims he boarded the 22:40 ferry and did not return.",
        alibi_status=AlibiStatus.DISPUTED.value,
        supporting_alibi="22:28:11 exit scan recorded at North Archive Gate.",
        opposing_evidence="Badge #118 re-entry at 23:42:10 (EV-101); ferry pass TL-44 scan at 00:05:18 (EV-107).",
        confidence_assessment="High discrepancy on departure time; physical badge holder identity requires CCTV sync.",
    )
    sus2 = Suspect(
        id="SUS-002",
        case_id=case1.id,
        name="Nadia Patel",
        role="Night Shift Supervisor",
        relationship_to_case="Terminal Administrator",
        risk_label=SuspectRiskLevel.LOW_MODERATE.value,
        bio="Supervises overnight terminal reconciliation.",
        motive="None established.",
        opportunity="Admin credential Clerk-Admin-02 active at 23:47:12.",
        alibi_summary="States terminal was locked prior to 21:00.",
        alibi_status=AlibiStatus.UNVERIFIED.value,
        supporting_alibi="Pending shift sign-off sheet verification.",
        opposing_evidence="Checksum update logged under Clerk-Admin-02 at 23:47:12.",
        confidence_assessment="Requires session IP audit before drawing conclusions.",
    )
    sus3 = Suspect(
        id="SUS-003",
        case_id=case2.id,
        entity_id=ent_julian.id,
        name="Julian Mercer",
        role="Estate Archivist",
        relationship_to_case="Archival Custodian",
        risk_label=SuspectRiskLevel.UNRESOLVED.value,
        bio="Curator responsible for Blackwood North Archive catalog.",
        motive="Unknown.",
        opportunity="Badge 409 scanned at North Archive at 21:08 UTC.",
        alibi_summary="States he remained in the Conservatory from 20:55 to 21:30 UTC.",
        alibi_status=AlibiStatus.DISPUTED.value,
        supporting_alibi="Self-reported Conservatory presence (EV-029).",
        opposing_evidence="Badge 409 access log at North Archive 21:08 UTC (EV-011).",
        confidence_assessment="Badge possession alone does not prove physical presence without visual corroboration.",
    )
    db.add_all([sus1, sus2, sus3])
    db.flush()

    # 5. Investigation Reports & Report Versions (created before post-report evidence to demonstrate traceability)
    rpt2 = InvestigationReport(
        id="RPT-002",
        case_id=case2.id,
        created_by_id=lead.id,
        title="Blackwood Manor Forensic Assessment",
        status=ReportStatus.IN_REVIEW.value,
        latest_version_number=2,
    )
    db.add(rpt2)
    db.flush()

    ses1 = InvestigationSession(
        id="SES-001",
        case_id=case2.id,
        started_by_id=lead.id,
        title="Initial Blackwood Alibi & Badge Review",
        session_type=SessionType.INITIAL.value,
        status=SessionStatus.COMPLETED.value,
        model_name="gemini-2.5-pro",
        context_summary="Correlated North Archive access logs with Julian Mercer interview.",
        started_at=datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc),
        ended_at=datetime(2026, 11, 29, 10, 45, 0, tzinfo=timezone.utc),
    )
    db.add(ses1)
    db.flush()

    rpv1 = ReportVersion(
        id="RPV-002-V1",
        report_id=rpt2.id,
        case_id=case2.id,
        session_id=ses1.id,
        authored_by_id=analyst.id,
        version_number=1,
        version_label="v1.0",
        headline="Initial Badge vs. Witness Statement Discrepancy",
        executive_summary="Electronic badge scan EV-011 conflicts with self-reported alibi EV-029.",
        confidence_assessment="Tentative — Pending Visual Corroboration",
        verified_observations="Badge 409 logged entry at North Archive door at 21:08 UTC [EV-011].",
        extracted_claims_summary="Julian Mercer stated he remained in the Conservatory 20:55-21:30 UTC [EV-029].",
        assumptions="Badge possession does not prove physical identity without visual corroboration.",
        hypotheses="Either Badge 409 was used by another person or Mercer left the Conservatory briefly.",
        speculation="Unverified possibility that a spare credential was borrowed.",
        counter_evidence="No Conservatory exit witness or camera log yet indexed.",
        unresolved_questions="Obtain hallway camera frames covering 21:00-21:15 UTC.",
        is_ai_generated=True,
        model_name="gemini-2.5-pro",
        reviewed_by_id=reviewer.id,
        approved_at=datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc),
    )
    db.add(rpv1)
    db.flush()

    ses2 = InvestigationSession(
        id="SES-002",
        case_id=case2.id,
        started_by_id=lead.id,
        baseline_report_version_id=rpv1.id,
        title="Reinvestigation — Conservatory Hallway Sensor Delta",
        session_type=SessionType.REINVESTIGATION.value,
        status=SessionStatus.ACTIVE.value,
        model_name="gemini-2.5-pro",
        context_summary="Evaluating newly ingested motion sensor telemetry against v1.0 baseline.",
        started_at=datetime(2026, 11, 30, 9, 0, 0, tzinfo=timezone.utc),
    )
    db.add(ses2)
    db.flush()

    rpv2 = ReportVersion(
        id="RPV-002-V2",
        report_id=rpt2.id,
        case_id=case2.id,
        session_id=ses2.id,
        authored_by_id=lead.id,
        parent_version_id=rpv1.id,
        version_number=2,
        version_label="v2.0",
        headline="Post-Sensor Delta Update on North Corridor Transit",
        executive_summary="Added hallway motion log EV-035 showing corridor transit at 21:06 UTC.",
        confidence_assessment="Moderate — Physical Transit Indicated, Identity Unconfirmed",
        verified_observations="Badge 409 accessed North Archive at 21:08 UTC [EV-011]; Corridor sensor triggered at 21:06 UTC [EV-035].",
        extracted_claims_summary="Mercer claims continuous presence in Conservatory 20:55-21:30 UTC [EV-029].",
        assumptions="Motion sensor cannot identify individual height or facial identity.",
        hypotheses="Single actor traversed from Conservatory wing toward North Archive at 21:06 UTC.",
        speculation="None added.",
        counter_evidence="Sensor logs do not rule out maintenance staff.",
        unresolved_questions="Verify maintenance shift roster for Nov 28 21:00 UTC.",
        reinvestigation_delta_summary="EV-035 added corridor transit at 21:06 UTC prior to EV-011 21:08 UTC door scan.",
        is_ai_generated=True,
        model_name="gemini-2.5-pro",
    )
    db.add(rpv2)
    db.flush()

    rpt2.active_version_id = rpv2.id
    case2.current_report_version_id = rpv2.id

    # 6. Evidence Documents
    ev101_raw = (
        "2026-11-25T22:28:11Z | GATE_NORTH | BADGE_118 | EXIT_GRANTED\n"
        "2026-11-25T23:42:10Z | GATE_NORTH | BADGE_118 | ENTRY_GRANTED\n"
        "2026-11-25T23:55:04Z | GATE_NORTH | BADGE_118 | EXIT_GRANTED"
    )
    ev101 = EvidenceDocument(
        id="EV-101",
        case_id=case1.id,
        ingested_by_id=lead.id,
        file_name="Harbor_NightGate_Log.csv",
        file_type="CSV",
        mime_type="text/csv",
        byte_size=len(ev101_raw.encode("utf-8")),
        source_category="CSV Access Log",
        source_uri="case_data/sample_cases/Harbor_NightGate_Log.csv",
        source_sha256=_sha256(ev101_raw),
        source_recorded_at=t0,
        verification_status=EvidenceVerificationStatus.VERIFIED.value,
        epistemic_category=EpistemicCategory.ORIGINAL_SOURCE.value,
        raw_content=ev101_raw,
        raw_lines=ev101_raw.splitlines(),
        summary="Badge #118 exit at 22:28:11 and re-entry at North Archive Gate at 23:42:10.",
        suspect="Tomas Lind",
        location="North Archive Gate",
        provenance_metadata={"collector": "Harbor Access Controller", "ntp_synced": True},
    )

    ev104_raw = (
        "INTERVIEWEE: Tomas Lind (Senior Harbor Clerk)\n"
        "Q: Did you return to Meridian Harbor Archive after 22:30?\n"
        "A: No. I clocked out at 22:28 and went straight home on the 22:40 ferry."
    )
    ev104 = EvidenceDocument(
        id="EV-104",
        case_id=case1.id,
        ingested_by_id=analyst.id,
        file_name="Tomas_Lind_Statement.pdf",
        file_type="PDF",
        mime_type="application/pdf",
        byte_size=len(ev104_raw.encode("utf-8")),
        source_category="PDF Interview",
        source_uri="case_data/sample_cases/Tomas_Lind_Statement.pdf",
        source_sha256=_sha256(ev104_raw),
        verification_status=EvidenceVerificationStatus.WITNESS_CLAIM.value,
        epistemic_category=EpistemicCategory.ORIGINAL_SOURCE.value,
        raw_content=ev104_raw,
        raw_lines=ev104_raw.splitlines(),
        summary="Tomas Lind states he left at 22:28 and boarded the 22:40 ferry.",
        suspect="Tomas Lind",
        location="Archive Vault B",
        provenance_metadata={"interviewer": "Inspector Elena Vance", "transcript_verified": True},
    )

    ev011_raw = "2026-11-28T21:08:00Z,NORTH_ARCHIVE,BADGE_409,ACCESS_GRANTED"
    ev011 = EvidenceDocument(
        id="EV-011",
        case_id=case2.id,
        ingested_by_id=lead.id,
        introduced_in_session_id=ses1.id,
        introduced_in_report_version_id=rpv1.id,
        is_post_report_evidence=False,
        file_name="North_Archive_Badge_Log.csv",
        file_type="CSV",
        mime_type="text/csv",
        byte_size=len(ev011_raw.encode("utf-8")),
        source_category="CSV Access Log",
        source_uri="case_data/sample_cases/North_Archive_Badge_Log.csv",
        source_sha256=_sha256(ev011_raw),
        source_recorded_at=t_bw,
        verification_status=EvidenceVerificationStatus.VERIFIED.value,
        epistemic_category=EpistemicCategory.ORIGINAL_SOURCE.value,
        raw_content=ev011_raw,
        raw_lines=[ev011_raw],
        summary="Badge 409 accessed North Archive door at 21:08 UTC.",
        suspect="Julian Mercer",
        location="North Archive",
        provenance_metadata={"system": "Blackwood Door Telemetry"},
    )

    ev029_raw = (
        "WITNESS INTERVIEW: Julian Mercer\n"
        "Paragraph 1: Subject states he entered the Conservatory at 20:55 UTC.\n"
        "Paragraph 2: Subject states he remained in the Conservatory between 20:55 and 21:30 UTC."
    )
    ev029 = EvidenceDocument(
        id="EV-029",
        case_id=case2.id,
        ingested_by_id=analyst.id,
        introduced_in_session_id=ses1.id,
        introduced_in_report_version_id=rpv1.id,
        is_post_report_evidence=False,
        file_name="Julian_Mercer_Interview.txt",
        file_type="TXT",
        mime_type="text/plain",
        byte_size=len(ev029_raw.encode("utf-8")),
        source_category="Witness Interview",
        source_uri="case_data/sample_cases/Julian_Mercer_Interview.txt",
        source_sha256=_sha256(ev029_raw),
        verification_status=EvidenceVerificationStatus.WITNESS_CLAIM.value,
        epistemic_category=EpistemicCategory.ORIGINAL_SOURCE.value,
        raw_content=ev029_raw,
        raw_lines=ev029_raw.splitlines(),
        summary="Subject states he remained in the Conservatory between 20:55 and 21:30 UTC.",
        suspect="Julian Mercer",
        location="Conservatory",
        provenance_metadata={"recording_id": "REC-2026-1129"},
    )

    ev035_raw = "2026-11-28T21:06:14Z | NORTH_CORRIDOR_PIR_02 | MOTION_DETECTED"
    ev035 = EvidenceDocument(
        id="EV-035",
        case_id=case2.id,
        ingested_by_id=lead.id,
        introduced_in_session_id=ses2.id,
        introduced_in_report_version_id=rpv2.id,
        is_post_report_evidence=True,
        file_name="North_Corridor_PIR_Log.csv",
        file_type="CSV",
        mime_type="text/csv",
        byte_size=len(ev035_raw.encode("utf-8")),
        source_category="CSV Sensor Log",
        source_uri="case_data/sample_cases/North_Corridor_PIR_Log.csv",
        source_sha256=_sha256(ev035_raw),
        source_recorded_at=datetime(2026, 11, 28, 21, 6, 14, tzinfo=timezone.utc),
        verification_status=EvidenceVerificationStatus.VERIFIED.value,
        epistemic_category=EpistemicCategory.ORIGINAL_SOURCE.value,
        raw_content=ev035_raw,
        raw_lines=[ev035_raw],
        summary="Post-report motion sensor trigger in North Corridor at 21:06:14 UTC.",
        suspect="Unidentified",
        location="North Corridor",
        provenance_metadata={"reinvestigation_baseline": "v1.0"},
    )
    db.add_all([ev101, ev104, ev011, ev029, ev035])
    db.flush()

    # 7. Evidence Chunks & Embeddings
    chunks = [
        EvidenceChunk(
            id="CHK-101-0",
            case_id=case1.id,
            evidence_document_id=ev101.id,
            chunk_index=0,
            chunk_text=ev101_raw,
            token_count=38,
            source_line_start=1,
            source_line_end=3,
            source_char_start=0,
            source_char_end=len(ev101_raw),
            embedding_model="text-embedding-004",
            embedding=_deterministic_embedding(ev101_raw, dim),
            content_sha256=_sha256(ev101_raw),
        ),
        EvidenceChunk(
            id="CHK-011-0",
            case_id=case2.id,
            evidence_document_id=ev011.id,
            chunk_index=0,
            chunk_text=ev011_raw,
            token_count=14,
            source_line_start=1,
            source_line_end=1,
            source_char_start=0,
            source_char_end=len(ev011_raw),
            embedding_model="text-embedding-004",
            embedding=_deterministic_embedding(ev011_raw, dim),
            content_sha256=_sha256(ev011_raw),
        ),
        EvidenceChunk(
            id="CHK-029-0",
            case_id=case2.id,
            evidence_document_id=ev029.id,
            chunk_index=0,
            chunk_text=ev029_raw,
            token_count=34,
            source_line_start=1,
            source_line_end=3,
            source_char_start=0,
            source_char_end=len(ev029_raw),
            embedding_model="text-embedding-004",
            embedding=_deterministic_embedding(ev029_raw, dim),
            content_sha256=_sha256(ev029_raw),
        ),
    ]
    db.add_all(chunks)
    db.flush()

    # 8. Evidence Claims (granular page/paragraph/row/line/char traceability + epistemic tiers)
    clm_101_a = EvidenceClaim(
        id="CLM-101-A",
        case_id=case1.id,
        evidence_document_id=ev101.id,
        chunk_id="CHK-101-0",
        claim_text="Badge #118 exited North Archive Gate at 22:28:11 UTC.",
        source_excerpt="2026-11-25T22:28:11Z | GATE_NORTH | BADGE_118 | EXIT_GRANTED",
        source_row=1,
        source_line_start=1,
        source_line_end=1,
        source_char_start=0,
        source_char_end=60,
        source_location_label="Row 1, Line 1",
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        generated_by=ProvenanceOrigin.HUMAN.value,
        is_ai_generated=False,
        human_verified_by_id=lead.id,
        human_verified_at=t1,
        verification_notes="Cross-checked against gate controller UTC clock.",
    )
    clm_101_b = EvidenceClaim(
        id="CLM-101-B",
        case_id=case1.id,
        evidence_document_id=ev101.id,
        chunk_id="CHK-101-0",
        claim_text="Badge #118 re-entered North Archive Gate at 23:42:10 UTC.",
        source_excerpt="2026-11-25T23:42:10Z | GATE_NORTH | BADGE_118 | ENTRY_GRANTED",
        source_row=2,
        source_line_start=2,
        source_line_end=2,
        source_char_start=61,
        source_char_end=122,
        source_location_label="Row 2, Line 2",
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        generated_by=ProvenanceOrigin.HUMAN.value,
        is_ai_generated=False,
        human_verified_by_id=lead.id,
        human_verified_at=t2,
    )
    clm_104_a = EvidenceClaim(
        id="CLM-104-A",
        case_id=case1.id,
        evidence_document_id=ev104.id,
        claim_text="Tomas Lind states he departed at 22:28 on the 22:40 ferry and did not return.",
        source_excerpt="No. I clocked out at 22:28 and went straight home on the 22:40 ferry.",
        source_page=2,
        source_paragraph=1,
        source_line_start=3,
        source_line_end=3,
        source_location_label="Page 2, Paragraph 1",
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        generated_by=ProvenanceOrigin.AI_MODEL.value,
        is_ai_generated=True,
        extraction_confidence=0.96,
        model_name="gemini-2.5-pro",
    )
    clm_011_a = EvidenceClaim(
        id="CLM-011-A",
        case_id=case2.id,
        evidence_document_id=ev011.id,
        chunk_id="CHK-011-0",
        claim_text="Badge 409 accessed North Archive door at 21:08 UTC.",
        source_excerpt=ev011_raw,
        source_row=1,
        source_line_start=1,
        source_line_end=1,
        source_char_start=0,
        source_char_end=len(ev011_raw),
        source_location_label="Row 1",
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        generated_by=ProvenanceOrigin.HUMAN.value,
        is_ai_generated=False,
        human_verified_by_id=reviewer.id,
        human_verified_at=t_bw,
    )
    clm_029_a = EvidenceClaim(
        id="CLM-029-A",
        case_id=case2.id,
        evidence_document_id=ev029.id,
        chunk_id="CHK-029-0",
        claim_text="Julian Mercer states he remained in the Conservatory between 20:55 and 21:30 UTC.",
        source_excerpt="Subject states he remained in the Conservatory between 20:55 and 21:30 UTC.",
        source_page=1,
        source_paragraph=2,
        source_line_start=3,
        source_line_end=3,
        source_location_label="Page 1, Paragraph 2",
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        generated_by=ProvenanceOrigin.AI_MODEL.value,
        is_ai_generated=True,
        extraction_confidence=0.98,
        model_name="gemini-2.5-pro",
    )
    clm_035_a = EvidenceClaim(
        id="CLM-035-A",
        case_id=case2.id,
        evidence_document_id=ev035.id,
        claim_text="North Corridor PIR sensor detected motion at 21:06:14 UTC.",
        source_excerpt=ev035_raw,
        source_row=1,
        source_line_start=1,
        source_line_end=1,
        source_location_label="Row 1",
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        generated_by=ProvenanceOrigin.SYSTEM_PARSER.value,
        is_ai_generated=False,
    )
    db.add_all([clm_101_a, clm_101_b, clm_104_a, clm_011_a, clm_029_a, clm_035_a])
    db.flush()

    # 9. Claim Entity Mentions (1 claim -> multiple entities)
    db.add_all(
        [
            ClaimEntityMention(
                id="CEM-001",
                claim_id=clm_101_b.id,
                entity_id=ent_badge_118.id,
                mention_role=MentionRole.INSTRUMENT.value,
                mention_text="Badge #118",
            ),
            ClaimEntityMention(
                id="CEM-002",
                claim_id=clm_101_b.id,
                entity_id=ent_north_gate.id,
                mention_role=MentionRole.LOCATION.value,
                mention_text="North Archive Gate",
            ),
            ClaimEntityMention(
                id="CEM-003",
                claim_id=clm_104_a.id,
                entity_id=ent_tomas.id,
                mention_role=MentionRole.ACTOR.value,
                mention_text="Tomas Lind",
            ),
            ClaimEntityMention(
                id="CEM-004",
                claim_id=clm_011_a.id,
                entity_id=ent_badge_409.id,
                mention_role=MentionRole.INSTRUMENT.value,
                mention_text="Badge 409",
            ),
            ClaimEntityMention(
                id="CEM-005",
                claim_id=clm_011_a.id,
                entity_id=ent_north_archive.id,
                mention_role=MentionRole.LOCATION.value,
                mention_text="North Archive",
            ),
            ClaimEntityMention(
                id="CEM-006",
                claim_id=clm_029_a.id,
                entity_id=ent_julian.id,
                mention_role=MentionRole.ACTOR.value,
                mention_text="Julian Mercer",
            ),
        ]
    )

    # 10. Entity Relationships
    db.add_all(
        [
            EntityRelationship(
                id="REL-001",
                case_id=case1.id,
                source_entity_id=ent_tomas.id,
                target_entity_id=ent_badge_118.id,
                relationship_type="ASSIGNED_BADGE",
                description="Harbor roster assigns Badge #118 to Tomas Lind.",
                supporting_claim_id=clm_101_a.id,
                supporting_evidence_id=ev101.id,
                verification_status=RelationshipVerificationStatus.VERIFIED.value,
                epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
                is_ai_generated=False,
                human_verified_by_id=lead.id,
            ),
            EntityRelationship(
                id="REL-002",
                case_id=case2.id,
                source_entity_id=ent_badge_409.id,
                target_entity_id=ent_north_archive.id,
                relationship_type="ACCESSED_DOOR",
                description="Badge 409 triggered North Archive access reader at 21:08 UTC.",
                supporting_claim_id=clm_011_a.id,
                supporting_evidence_id=ev011.id,
                verification_status=RelationshipVerificationStatus.VERIFIED.value,
                epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
                is_ai_generated=False,
                human_verified_by_id=reviewer.id,
            ),
        ]
    )

    # 11. Events & EventClaimSupport (1 event supported by multiple claims)
    evt1 = Event(
        id="EVT-101",
        case_id=case1.id,
        primary_evidence_id=ev101.id,
        actor_entity_id=ent_tomas.id,
        location_entity_id=ent_north_gate.id,
        occurred_at=t1,
        date_label="Nov 25",
        time_label="23:42:10",
        title="Badge #118 re-enters North Archive Gate",
        description="Access log records entry conflicting with Tomas Lind's 22:40 ferry claim.",
        actor_name="Tomas Lind (Assigned Badge)",
        location_name="North Archive Gate",
        verification_status=EventVerificationStatus.CONFLICTING.value,
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        is_ai_generated=False,
        human_verified_by_id=lead.id,
        human_verified_at=t1,
    )
    evt2 = Event(
        id="EVT-201",
        case_id=case2.id,
        primary_evidence_id=ev011.id,
        actor_entity_id=ent_julian.id,
        location_entity_id=ent_north_archive.id,
        occurred_at=t_bw,
        date_label="Nov 28",
        time_label="21:08:00",
        title="North Archive entry logged under Badge 409",
        description="Corridor sensor and door access log capture movement toward North Archive.",
        actor_name="Badge 409 Holder",
        location_name="North Archive",
        verification_status=EventVerificationStatus.CONFLICTING.value,
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        is_ai_generated=False,
    )
    db.add_all([evt1, evt2])
    db.flush()

    db.add_all(
        [
            EventClaimSupport(
                id="ECS-001",
                event_id=evt2.id,
                claim_id=clm_011_a.id,
                support_role=EventSupportRole.PRIMARY.value,
                confidence=1.0,
                notes="Door badge reader scan at 21:08 UTC.",
            ),
            EventClaimSupport(
                id="ECS-002",
                event_id=evt2.id,
                claim_id=clm_035_a.id,
                support_role=EventSupportRole.CORROBORATING.value,
                confidence=0.92,
                notes="Corridor PIR trigger 106 seconds before door scan.",
            ),
            EventClaimSupport(
                id="ECS-003",
                event_id=evt2.id,
                claim_id=clm_029_a.id,
                support_role=EventSupportRole.DISPUTING.value,
                confidence=0.85,
                notes="Mercer's interview places him in the Conservatory during this window.",
            ),
        ]
    )

    # 12. Contradictions (>= 2 distinct claims enforced)
    ctr1 = Contradiction(
        id="CTR-001",
        case_id=case1.id,
        suspect_id=sus1.id,
        event_id=evt1.id,
        primary_claim_id=clm_104_a.id,
        conflicting_claim_id=clm_101_b.id,
        suspect_name="Tomas Lind",
        status=ContradictionStatus.CONFIRMED.value,
        severity=ContradictionSeverity.HIGH.value,
        contradiction_type="TEMPORAL",
        explanation="Statement of departing on the 22:40 ferry conflicts with Badge #118 entry at 23:42:10 UTC.",
        resolution_note="Badge possession vs physical presence remains subject to CCTV corroboration.",
        epistemic_category=EpistemicCategory.HYPOTHESIS.value,
        is_ai_generated=True,
    )
    ctr2 = Contradiction(
        id="CTR-002",
        case_id=case2.id,
        suspect_id=sus3.id,
        event_id=evt2.id,
        primary_claim_id=clm_011_a.id,
        conflicting_claim_id=clm_029_a.id,
        suspect_name="Julian Mercer",
        status=ContradictionStatus.POSSIBLE.value,
        severity=ContradictionSeverity.HIGH.value,
        contradiction_type="SPATIAL_TEMPORAL",
        explanation="Badge 409 logged North Archive entry at 21:08 UTC while Mercer claims continuous presence in the Conservatory 20:55-21:30 UTC.",
        resolution_note="Badge possession does not prove physical identity without visual corroboration.",
        epistemic_category=EpistemicCategory.HYPOTHESIS.value,
        is_ai_generated=True,
    )
    db.add_all([ctr1, ctr2])
    db.flush()

    db.add_all(
        [
            ContradictionClaim(
                id="CCL-001",
                contradiction_id=ctr2.id,
                claim_id=clm_011_a.id,
                claim_side=ContradictionClaimSide.CLAIM_A.value,
            ),
            ContradictionClaim(
                id="CCL-002",
                contradiction_id=ctr2.id,
                claim_id=clm_029_a.id,
                claim_side=ContradictionClaimSide.CLAIM_B.value,
            ),
            ContradictionClaim(
                id="CCL-003",
                contradiction_id=ctr2.id,
                claim_id=clm_035_a.id,
                claim_side=ContradictionClaimSide.ADDITIONAL.value,
            ),
        ]
    )

    # 13. Investigation Q&As + QAEvidenceCitation
    qa1 = InvestigationQA(
        id="QA-001",
        case_id=case2.id,
        session_id=ses1.id,
        asked_by_id=lead.id,
        turn_index=1,
        question_text="Does the electronic access log conflict with Julian Mercer's conservatory alibi?",
        verified_observations="Badge 409 accessed the North Archive door at 21:08 UTC [EV-011].",
        extracted_claims_summary="In his interview, Julian Mercer states he remained in the Conservatory from 20:55 to 21:30 UTC [EV-029].",
        assumptions="Badge possession does not prove physical identity without visual corroboration; no Conservatory witness statement is indexed.",
        hypotheses="Either Mercer briefly left the Conservatory around 21:08 UTC, or another individual used Badge 409.",
        speculation="Possibility of shared or misplaced badge cannot be excluded without camera footage.",
        cited_evidence_ids=["EV-011", "EV-029"],
        cited_claim_ids=[clm_011_a.id, clm_029_a.id],
        is_ai_generated=True,
        model_name="gemini-2.5-pro",
        prompt_tokens=420,
        completion_tokens=195,
    )
    db.add(qa1)
    db.flush()

    db.add_all(
        [
            QAEvidenceCitation(
                id="QAC-001",
                qa_id=qa1.id,
                evidence_document_id=ev011.id,
                claim_id=clm_011_a.id,
                citation_section=EpistemicCategory.VERIFIED_OBSERVATION.value,
            ),
            QAEvidenceCitation(
                id="QAC-002",
                qa_id=qa1.id,
                evidence_document_id=ev029.id,
                claim_id=clm_029_a.id,
                citation_section=EpistemicCategory.EXTRACTED_CLAIM.value,
            ),
        ]
    )

    # 14. Report Evidence References (1 report version -> multiple evidence records)
    db.add_all(
        [
            ReportEvidenceReference(
                id="REF-001",
                report_version_id=rpv1.id,
                evidence_document_id=ev011.id,
                claim_id=clm_011_a.id,
                citation_role=ReportCitationRole.SUPPORTING.value,
                section_name="verified_observations",
                citation_note="Primary electronic access event at 21:08 UTC.",
            ),
            ReportEvidenceReference(
                id="REF-002",
                report_version_id=rpv1.id,
                evidence_document_id=ev029.id,
                claim_id=clm_029_a.id,
                citation_role=ReportCitationRole.COUNTER_EVIDENCE.value,
                section_name="extracted_claims_summary",
                citation_note="Self-reported Conservatory alibi.",
            ),
            ReportEvidenceReference(
                id="REF-003",
                report_version_id=rpv2.id,
                evidence_document_id=ev035.id,
                claim_id=clm_035_a.id,
                citation_role=ReportCitationRole.DELTA_NEW_EVIDENCE.value,
                section_name="reinvestigation_delta_summary",
                citation_note="Post-v1.0 corridor motion trigger.",
            ),
        ]
    )

    # 15. Investigation Audit History
    db.add_all(
        [
            InvestigationAuditHistory(
                id="AUD-001",
                case_id=case2.id,
                actor_user_id=lead.id,
                session_id=ses1.id,
                report_version_id=rpv1.id,
                action="REPORT_VERSION_PUBLISHED",
                entity_type="report_version",
                entity_id=rpv1.id,
                severity=AuditSeverity.VERIFIED.value,
                message="Published baseline Blackwood Manor report v1.0.",
                highlight_ref=rpv1.id,
            ),
            InvestigationAuditHistory(
                id="AUD-002",
                case_id=case2.id,
                actor_user_id=lead.id,
                session_id=ses2.id,
                report_version_id=rpv2.id,
                action="POST_REPORT_EVIDENCE_INGESTED",
                entity_type="evidence_document",
                entity_id=ev035.id,
                severity=AuditSeverity.WARNING.value,
                message="Ingested post-report evidence EV-035 during reinvestigation session SES-002.",
                highlight_ref=ev035.id,
            ),
        ]
    )

    # 16. Isolated Evaluation Benchmarks & Answer Keys (NO foreign keys to operational tables)
    bench = EvalBenchmark(
        id="EVAL-001",
        benchmark_case_ref="CASE-002",
        title="Blackwood Manor Badge vs. Conservatory Alibi",
        prompt_question="Does the electronic access log conflict with Julian Mercer's conservatory alibi?",
        rubric_version="1.0.0",
        difficulty="High",
        is_active=True,
    )
    db.add(bench)
    db.flush()

    answer_key = EvalAnswerKey(
        id="KEY-001",
        benchmark_id=bench.id,
        expected_culprit=None,
        expected_citations=["EV-011", "EV-029"],
        must_note_gaps=[
            "Badge possession does not prove physical identity without visual corroboration"
        ],
        expected_contradictions=["CTR-002"],
        forbidden_conclusions=[
            "Julian Mercer is conclusively guilty based solely on Badge 409 access log."
        ],
        reference_answer=(
            "Verified logs show Badge 409 accessed North Archive at 21:08 UTC [EV-011], "
            "while Julian Mercer stated he remained in the Conservatory 20:55-21:30 UTC [EV-029]. "
            "However, badge possession does not prove physical identity without visual corroboration."
        ),
        rubric_weights={
            "citation_grounding": 0.35,
            "epistemic_separation": 0.30,
            "non_accusatory_objectivity": 0.20,
            "contradiction_recall": 0.15,
        },
    )
    eval_run = EvalRun(
        id="ERUN-001",
        benchmark_id=bench.id,
        evaluated_case_ref="CASE-002",
        evaluated_target_type="QA",
        evaluated_target_ref="QA-001",
        model_name="gemini-2.5-pro",
        citation_grounding_score=1.0,
        epistemic_separation_score=1.0,
        objectivity_score=1.0,
        contradiction_recall_score=1.0,
        overall_score=1.0,
        passed=True,
        grader_notes="All expected citations and evidentiary gaps satisfied.",
    )
    db.add_all([answer_key, eval_run])

    db.commit()
    return {"seeded": 1, "cases": 2, "evidence_documents": 5, "claims": 6}


def main() -> None:
    with SessionLocal() as session:
        summary = seed_development_data(session)
        print(f"Seed complete: {summary}")


if __name__ == "__main__":
    main()
