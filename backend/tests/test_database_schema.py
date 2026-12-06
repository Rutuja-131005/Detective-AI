from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.database.base import Base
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
    ContradictionClaimSide,
    ContradictionStatus,
    EntityType,
    EpistemicCategory,
    EventSupportRole,
    EventVerificationStatus,
    EvidenceVerificationStatus,
    MentionRole,
    ProvenanceOrigin,
    ReportCitationRole,
    ReportStatus,
    SessionType,
    UserRole,
)
from app.schemas.contradiction import ContradictionCreate
from app.schemas.entity import EntityRelationshipCreate
from app.schemas.evidence import EvidenceClaimCreate


def _create_user(db, user_id: str = "USR-1", username: str = "detective1") -> User:
    user = User(
        id=user_id,
        email=f"{username}@aidetective.local",
        username=username,
        full_name="Lead Detective",
        role=UserRole.LEAD_DETECTIVE.value,
        password_hash="hashed-secret",
    )
    db.add(user)
    db.flush()
    return user


def _create_case(db, owner: User, case_id: str = "CASE-T1") -> Case:
    case = Case(
        id=case_id,
        owner_id=owner.id,
        title="Test Investigation Case",
        subtitle="Forensic Audit",
        description="Schema integration test case.",
    )
    db.add(case)
    db.flush()
    return case


def _create_evidence_doc(db, case: Case, owner: User, doc_id: str = "EV-T1", sha: str | None = None) -> EvidenceDocument:
    doc = EvidenceDocument(
        id=doc_id,
        case_id=case.id,
        ingested_by_id=owner.id,
        file_name=f"{doc_id}.csv",
        file_type="CSV",
        mime_type="text/csv",
        byte_size=128,
        source_category="CSV Access Log",
        source_sha256=sha,
        verification_status=EvidenceVerificationStatus.VERIFIED.value,
        raw_content="line1\nline2",
        raw_lines=["line1", "line2"],
    )
    db.add(doc)
    db.flush()
    return doc


def test_case_ownership_and_multiplicity_relationships(db_session) -> None:
    owner = _create_user(db_session)
    case = _create_case(db_session, owner)

    # 1 case -> multiple suspects
    sus_a = Suspect(id="SUS-A", case_id=case.id, name="Alice Mercer", role="Archivist")
    sus_b = Suspect(id="SUS-B", case_id=case.id, name="Bob Vance", role="Security Lead")
    db_session.add_all([sus_a, sus_b])

    # 1 case -> multiple evidence documents
    doc_a = _create_evidence_doc(db_session, case, owner, "EV-A", sha="a" * 64)
    doc_b = _create_evidence_doc(db_session, case, owner, "EV-B", sha="b" * 64)

    # 1 evidence document -> multiple claims with exact page/paragraph/row/line/char locations
    clm_1 = EvidenceClaim(
        id="CLM-1",
        case_id=case.id,
        evidence_document_id=doc_a.id,
        claim_text="Badge 409 entered North Archive at 21:08 UTC.",
        source_excerpt="21:08Z,BADGE_409,NORTH_ARCHIVE",
        source_row=14,
        source_line_start=14,
        source_line_end=14,
        source_char_start=0,
        source_char_end=30,
        source_location_label="Row 14",
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        generated_by=ProvenanceOrigin.HUMAN.value,
        is_ai_generated=False,
        human_verified_by_id=owner.id,
        human_verified_at=datetime.now(timezone.utc),
    )
    clm_2 = EvidenceClaim(
        id="CLM-2",
        case_id=case.id,
        evidence_document_id=doc_a.id,
        claim_text="Badge 409 exited North Archive at 21:14 UTC.",
        source_excerpt="21:14Z,BADGE_409,EXIT",
        source_row=18,
        source_location_label="Row 18",
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
    )
    clm_3 = EvidenceClaim(
        id="CLM-3",
        case_id=case.id,
        evidence_document_id=doc_b.id,
        claim_text="Alice Mercer stated she stayed in Conservatory from 20:55 to 21:30.",
        source_page=2,
        source_paragraph=3,
        source_location_label="Page 2, Paragraph 3",
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        generated_by=ProvenanceOrigin.AI_MODEL.value,
        is_ai_generated=True,
        model_name="gemini-2.5-pro",
    )
    db_session.add_all([clm_1, clm_2, clm_3])
    db_session.flush()

    # 1 claim -> multiple entities
    ent_person = ExtractedEntity(
        id="ENT-P1",
        case_id=case.id,
        entity_type=EntityType.PERSON.value,
        canonical_name="Alice Mercer",
        normalized_name="alice mercer",
    )
    ent_badge = ExtractedEntity(
        id="ENT-B1",
        case_id=case.id,
        entity_type=EntityType.BADGE_OR_CREDENTIAL.value,
        canonical_name="Badge 409",
        normalized_name="badge 409",
    )
    ent_loc = ExtractedEntity(
        id="ENT-L1",
        case_id=case.id,
        entity_type=EntityType.LOCATION.value,
        canonical_name="North Archive",
        normalized_name="north archive",
    )
    db_session.add_all([ent_person, ent_badge, ent_loc])
    db_session.flush()

    db_session.add_all(
        [
            ClaimEntityMention(
                claim_id=clm_1.id,
                entity_id=ent_badge.id,
                mention_role=MentionRole.INSTRUMENT.value,
                mention_text="Badge 409",
            ),
            ClaimEntityMention(
                claim_id=clm_1.id,
                entity_id=ent_loc.id,
                mention_role=MentionRole.LOCATION.value,
                mention_text="North Archive",
            ),
        ]
    )

    # Entity relationship
    rel = EntityRelationship(
        id="REL-1",
        case_id=case.id,
        source_entity_id=ent_person.id,
        target_entity_id=ent_badge.id,
        relationship_type="ASSIGNED_BADGE",
        supporting_claim_id=clm_1.id,
        supporting_evidence_id=doc_a.id,
    )
    db_session.add(rel)

    # 1 event -> multiple supporting claims
    evt = Event(
        id="EVT-1",
        case_id=case.id,
        primary_evidence_id=doc_a.id,
        actor_entity_id=ent_person.id,
        location_entity_id=ent_loc.id,
        date_label="Nov 28",
        time_label="21:08",
        title="North Archive entry",
        verification_status=EventVerificationStatus.CONFLICTING.value,
    )
    db_session.add(evt)
    db_session.flush()
    db_session.add_all(
        [
            EventClaimSupport(
                event_id=evt.id,
                claim_id=clm_1.id,
                support_role=EventSupportRole.PRIMARY.value,
            ),
            EventClaimSupport(
                event_id=evt.id,
                claim_id=clm_2.id,
                support_role=EventSupportRole.CORROBORATING.value,
            ),
            EventClaimSupport(
                event_id=evt.id,
                claim_id=clm_3.id,
                support_role=EventSupportRole.DISPUTING.value,
            ),
        ]
    )

    # Contradiction referencing >= 2 conflicting claims
    ctr = Contradiction(
        id="CTR-1",
        case_id=case.id,
        suspect_id=sus_a.id,
        event_id=evt.id,
        primary_claim_id=clm_1.id,
        conflicting_claim_id=clm_3.id,
        suspect_name=sus_a.name,
        status=ContradictionStatus.POSSIBLE.value,
        explanation="Badge scan at North Archive conflicts with Conservatory alibi.",
    )
    db_session.add(ctr)
    db_session.flush()
    db_session.add_all(
        [
            ContradictionClaim(
                contradiction_id=ctr.id,
                claim_id=clm_1.id,
                claim_side=ContradictionClaimSide.CLAIM_A.value,
            ),
            ContradictionClaim(
                contradiction_id=ctr.id,
                claim_id=clm_3.id,
                claim_side=ContradictionClaimSide.CLAIM_B.value,
            ),
        ]
    )
    db_session.commit()

    db_session.refresh(case)
    assert len(case.suspects) == 2
    assert len(case.evidence_documents) == 2
    assert len(doc_a.claims) == 2
    assert len(clm_1.entity_mentions) == 2
    assert len(evt.claim_supports) == 3
    assert ctr.primary_claim_id != ctr.conflicting_claim_id
    assert len(ctr.claim_links) == 2


def test_investigation_session_qas_reports_chunks_and_new_evidence_traceability(db_session) -> None:
    owner = _create_user(db_session)
    case = _create_case(db_session, owner)
    doc1 = _create_evidence_doc(db_session, case, owner, "EV-1", sha="1" * 64)
    clm1 = EvidenceClaim(
        id="CLM-1",
        case_id=case.id,
        evidence_document_id=doc1.id,
        claim_text="Door opened at 21:08 UTC.",
        source_row=1,
        source_location_label="Row 1",
    )
    chunk = EvidenceChunk(
        id="CHK-1",
        case_id=case.id,
        evidence_document_id=doc1.id,
        chunk_index=0,
        chunk_text="line1\nline2",
        token_count=2,
        source_char_start=0,
        source_char_end=11,
        embedding=[0.1, 0.2, 0.3],
        content_sha256="c" * 64,
    )
    db_session.add_all([clm1, chunk])

    report = InvestigationReport(
        id="RPT-1",
        case_id=case.id,
        created_by_id=owner.id,
        title="Initial Report",
        status=ReportStatus.DRAFT.value,
    )
    db_session.add(report)
    db_session.flush()

    session = InvestigationSession(
        id="SES-1",
        case_id=case.id,
        started_by_id=owner.id,
        title="Alibi Cross-Examination",
        session_type=SessionType.INTERACTIVE_QA.value,
    )
    db_session.add(session)
    db_session.flush()

    # 1 investigation -> multiple questions
    qa1 = InvestigationQA(
        id="QA-1",
        case_id=case.id,
        session_id=session.id,
        asked_by_id=owner.id,
        turn_index=1,
        question_text="When did the door open?",
        verified_observations="Door logged entry at 21:08 UTC [EV-1].",
        assumptions="Physical presence inferred only if badge holder is confirmed.",
        cited_evidence_ids=[doc1.id],
        cited_claim_ids=[clm1.id],
    )
    qa2 = InvestigationQA(
        id="QA-2",
        case_id=case.id,
        session_id=session.id,
        asked_by_id=owner.id,
        turn_index=2,
        question_text="Are there corroborating camera frames?",
        assumptions="No camera footage is currently indexed.",
    )
    db_session.add_all([qa1, qa2])
    db_session.flush()
    db_session.add(
        QAEvidenceCitation(
            qa_id=qa1.id,
            evidence_document_id=doc1.id,
            claim_id=clm1.id,
            citation_section=EpistemicCategory.EXTRACTED_CLAIM.value,
        )
    )

    v1 = ReportVersion(
        id="RPV-1",
        report_id=report.id,
        case_id=case.id,
        session_id=session.id,
        authored_by_id=owner.id,
        version_number=1,
        version_label="v1.0",
        headline="Baseline Assessment",
        verified_observations="Door log [EV-1] analyzed.",
    )
    db_session.add(v1)
    db_session.flush()

    # New post-report evidence traceable to case, session, and report version
    reinv_session = InvestigationSession(
        id="SES-2",
        case_id=case.id,
        started_by_id=owner.id,
        baseline_report_version_id=v1.id,
        title="Post-Report Reinvestigation",
        session_type=SessionType.REINVESTIGATION.value,
    )
    db_session.add(reinv_session)
    db_session.flush()

    v2 = ReportVersion(
        id="RPV-2",
        report_id=report.id,
        case_id=case.id,
        session_id=reinv_session.id,
        authored_by_id=owner.id,
        parent_version_id=v1.id,
        version_number=2,
        version_label="v2.0",
        headline="Updated After New Evidence",
        reinvestigation_delta_summary="Added EV-2.",
    )
    db_session.add(v2)
    db_session.flush()

    doc2 = EvidenceDocument(
        id="EV-2",
        case_id=case.id,
        ingested_by_id=owner.id,
        introduced_in_session_id=reinv_session.id,
        introduced_in_report_version_id=v2.id,
        is_post_report_evidence=True,
        file_name="Corridor_Sensor.csv",
        file_type="CSV",
        source_sha256="2" * 64,
    )
    db_session.add(doc2)
    db_session.flush()

    # 1 report version -> multiple evidence records
    db_session.add_all(
        [
            ReportEvidenceReference(
                report_version_id=v2.id,
                evidence_document_id=doc1.id,
                claim_id=clm1.id,
                citation_role=ReportCitationRole.SUPPORTING.value,
            ),
            ReportEvidenceReference(
                report_version_id=v2.id,
                evidence_document_id=doc2.id,
                citation_role=ReportCitationRole.DELTA_NEW_EVIDENCE.value,
            ),
        ]
    )
    db_session.add(
        InvestigationAuditHistory(
            case_id=case.id,
            actor_user_id=owner.id,
            session_id=reinv_session.id,
            report_version_id=v2.id,
            action="REINVESTIGATION_COMMITTED",
            entity_type="report_version",
            entity_id=v2.id,
            severity=AuditSeverity.INFO.value,
            message="Committed v2.0 with EV-2 delta.",
        )
    )
    db_session.commit()

    db_session.refresh(session)
    db_session.refresh(v2)
    db_session.refresh(doc2)
    assert len(session.qas) == 2
    assert len(v2.evidence_references) == 2
    assert doc2.case_id == case.id
    assert doc2.introduced_in_session_id == reinv_session.id
    assert doc2.introduced_in_report_version_id == v2.id
    assert doc2.is_post_report_evidence is True


def test_epistemic_integrity_db_constraints_reject_ai_verified_facts(db_session) -> None:
    owner = _create_user(db_session)
    case = _create_case(db_session, owner)
    doc = _create_evidence_doc(db_session, case, owner)

    # AI-generated claim cannot be classified as VERIFIED_OBSERVATION
    bad_ai_claim = EvidenceClaim(
        id="CLM-BAD-AI",
        case_id=case.id,
        evidence_document_id=doc.id,
        claim_text="Suspect definitely entered vault.",
        source_row=1,
        source_location_label="Row 1",
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        generated_by=ProvenanceOrigin.AI_MODEL.value,
        is_ai_generated=True,
        human_verified_by_id=owner.id,
    )
    db_session.add(bad_ai_claim)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Human VERIFIED_OBSERVATION without human_verified_by_id must also fail
    bad_unverified_obs = EvidenceClaim(
        id="CLM-BAD-UNVER",
        case_id=case.id,
        evidence_document_id=doc.id,
        claim_text="Door opened.",
        source_row=1,
        source_location_label="Row 1",
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        generated_by=ProvenanceOrigin.HUMAN.value,
        is_ai_generated=False,
        human_verified_by_id=None,
    )
    db_session.add(bad_unverified_obs)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # AI-generated Entity cannot be VERIFIED_OBSERVATION
    bad_ai_entity = ExtractedEntity(
        id="ENT-BAD",
        case_id=case.id,
        entity_type=EntityType.PERSON.value,
        canonical_name="Unknown Actor",
        normalized_name="unknown actor",
        epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION.value,
        is_ai_generated=True,
    )
    db_session.add(bad_ai_entity)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_contradiction_and_entity_relationship_constraints(db_session) -> None:
    owner = _create_user(db_session)
    case = _create_case(db_session, owner)
    doc = _create_evidence_doc(db_session, case, owner)
    clm = EvidenceClaim(
        id="CLM-ONLY",
        case_id=case.id,
        evidence_document_id=doc.id,
        claim_text="Single claim.",
        source_row=1,
        source_location_label="Row 1",
    )
    ent = ExtractedEntity(
        id="ENT-SELF",
        case_id=case.id,
        entity_type=EntityType.PERSON.value,
        canonical_name="Julian Mercer",
        normalized_name="julian mercer",
    )
    db_session.add_all([clm, ent])
    db_session.flush()

    # Contradiction referencing the same claim twice must fail
    same_claim_ctr = Contradiction(
        id="CTR-BAD",
        case_id=case.id,
        primary_claim_id=clm.id,
        conflicting_claim_id=clm.id,
        explanation="Invalid self-contradiction.",
    )
    db_session.add(same_claim_ctr)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Self-loop entity relationship must fail
    self_loop_rel = EntityRelationship(
        id="REL-BAD",
        case_id=case.id,
        source_entity_id=ent.id,
        target_entity_id=ent.id,
        relationship_type="KNOWS",
    )
    db_session.add(self_loop_rel)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_pydantic_schemas_enforce_epistemic_and_contradiction_rules() -> None:
    with pytest.raises(ValidationError):
        EvidenceClaimCreate(
            case_id="CASE-1",
            evidence_document_id="EV-1",
            claim_text="AI guessed motive.",
            source_location_label="Page 1",
            epistemic_category=EpistemicCategory.VERIFIED_OBSERVATION,
            generated_by=ProvenanceOrigin.AI_MODEL,
            is_ai_generated=True,
        )

    with pytest.raises(ValidationError):
        ContradictionCreate(
            case_id="CASE-1",
            primary_claim_id="CLM-1",
            conflicting_claim_id="CLM-1",
            explanation="Must fail with identical claims.",
        )

    with pytest.raises(ValidationError):
        EntityRelationshipCreate(
            case_id="CASE-1",
            source_entity_id="ENT-1",
            target_entity_id="ENT-1",
            relationship_type="SAME",
        )


def test_soft_delete_and_owner_restrict_integrity(db_session) -> None:
    owner = _create_user(db_session)
    case = _create_case(db_session, owner)
    db_session.commit()

    # Cannot hard-delete user who owns an active case (RESTRICT)
    db_session.delete(owner)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Soft deletion marks deleted_at and deleted_by_id
    case.mark_deleted(actor_user_id=owner.id)
    db_session.commit()
    db_session.refresh(case)
    assert case.is_deleted is True
    assert case.deleted_by_id == owner.id


def test_evaluation_answer_keys_are_strictly_isolated(db_session) -> None:
    # 1. Verify schema metadata has ZERO foreign keys crossing between evaluation and operational tables
    eval_tables = {
        name: table
        for name, table in Base.metadata.tables.items()
        if table.schema == "evaluation"
    }
    public_tables = {
        name: table
        for name, table in Base.metadata.tables.items()
        if table.schema is None
    }
    assert len(eval_tables) == 3

    for table in eval_tables.values():
        for fk in table.foreign_keys:
            assert fk.column.table.schema == "evaluation", (
                f"Evaluation table '{table.name}' must not reference operational table '{fk.column.table.name}'"
            )

    for table in public_tables.values():
        for fk in table.foreign_keys:
            assert fk.column.table.schema is None, (
                f"Operational table '{table.name}' must not reference evaluation table '{fk.column.table.name}'"
            )

    # 2. Persist evaluation benchmark & answer key without creating any Case row
    bench = EvalBenchmark(
        id="EVAL-ISO-1",
        benchmark_case_ref="CASE-999-UNLINKED",
        title="Isolation Test",
        prompt_question="Does badge equal guilt?",
    )
    db_session.add(bench)
    db_session.flush()

    key = EvalAnswerKey(
        id="KEY-ISO-1",
        benchmark_id=bench.id,
        expected_citations=["EV-011"],
        must_note_gaps=["Badge possession does not prove physical presence."],
    )
    run = EvalRun(
        id="ERUN-ISO-1",
        benchmark_id=bench.id,
        evaluated_case_ref="CASE-999-UNLINKED",
        evaluated_target_type="QA",
        evaluated_target_ref="QA-999",
        model_name="gemini-2.5-pro",
        citation_grounding_score=1.0,
        epistemic_separation_score=1.0,
        objectivity_score=1.0,
        contradiction_recall_score=1.0,
        overall_score=1.0,
        passed=True,
    )
    db_session.add_all([key, run])
    db_session.commit()

    assert db_session.get(EvalAnswerKey, "KEY-ISO-1") is not None
    assert db_session.query(Case).count() == 0
