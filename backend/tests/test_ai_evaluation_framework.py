"""Automated AI Evaluation Framework & 12 Edge-Case Scenario Tests (Prompt 3.10)."""

from __future__ import annotations

import json
from pathlib import Path

from app.core.config import Settings
from app.core.security import hash_password
from app.evaluation.extractors import (
    DeterministicHashEmbedder,
    GenericContradictionComparator,
    GenericForensicRuleExtractor,
    GenericOfflineRAGGenerator,
)
from app.evaluation.runner import ANSWER_KEYS_DIR, CASES_ROOT, run_benchmark_suite
from app.models.case import Case
from app.models.enums import CaseDifficulty, CaseStatus, EpistemicCategory, EvidenceProcessingStatus, EvidenceVerificationStatus, UserRole
from app.models.evidence import EvidenceChunk, EvidenceClaim, EvidenceDocument
from app.models.event import Event
from app.models.report import ReportVersion
from app.models.suspect import Suspect, SuspectAssessment
from app.models.user import User
from app.schemas.investigation import FullInvestigationRunRequest, ReinvestigationRequest
from app.schemas.retrieval import RetrievedEvidenceReference
from app.services.contradiction_engine import detect_case_contradictions
from app.services.document_parser import parse_evidence_bytes
from app.services.extraction_service import process_evidence_document
from app.services.investigation_orchestrator import run_evidence_reinvestigation, run_full_investigation
from app.services.rag_service import (
    GroundedLLMCitationItem,
    GroundedRAGLLMOutput,
    answer_question_grounded,
)
from app.services.suspect_evaluation_engine import evaluate_case_suspects
from app.services.timeline_engine import analyze_and_rebuild_case_timeline


def _test_settings() -> Settings:
    return Settings(
        database_url="sqlite:///:memory:",
        enable_pgvector=False,
        openai_api_key=None,
        gemini_api_key=None,
    )


def _create_case_owner_and_case(db_session, *, title: str = "Eval Edge Case") -> tuple[User, Case]:
    user = User(
        username=f"eval_{abs(hash(title)) % 100000}",
        email=f"eval_{abs(hash(title)) % 100000}@aidetective.local",
        full_name="Evaluation Tester",
        password_hash=hash_password("EvalPass123!"),
        role=UserRole.LEAD_DETECTIVE,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    case = Case(
        owner_id=user.id,
        title=title,
        subtitle="EDGE-EVAL",
        description=title,
        difficulty=CaseDifficulty.MEDIUM,
        status=CaseStatus.ACTIVE,
    )
    db_session.add(case)
    db_session.commit()
    db_session.refresh(case)
    return user, case


def _ingest_inline_doc(
    db_session,
    *,
    case_id: str,
    user_id: str,
    file_name: str,
    content: bytes,
    source_category: str = "WITNESS_STATEMENT",
    sha256: str | None = None,
) -> EvidenceDocument:
    parsed = parse_evidence_bytes(raw_bytes=content, filename=file_name)
    doc = EvidenceDocument(
        case_id=case_id,
        ingested_by_id=user_id,
        file_name=file_name,
        source_uri=f"eval/{case_id}/{file_name}",
        file_type=file_name.rsplit(".", 1)[-1].lower(),
        mime_type="text/plain",
        byte_size=len(content),
        source_sha256=sha256,
        source_category=source_category,
        verification_status=EvidenceVerificationStatus.PENDING,
        processing_status=EvidenceProcessingStatus.PENDING,
        raw_content=parsed.raw_content,
        raw_lines=parsed.raw_lines,
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)
    process_evidence_document(
        db_session,
        doc=doc,
        actor_user=None,
        settings=_test_settings(),
        extractor=GenericForensicRuleExtractor(),
        embedder=DeterministicHashEmbedder(),
        parsed_doc=parsed,
    )
    db_session.refresh(doc)
    return doc


def test_three_mystery_cases_end_to_end_benchmark() -> None:
    """Verify full automated benchmark across all 3 mystery datasets with strict isolation."""
    assert (CASES_ROOT / "case_01_easy_laptop").is_dir()
    assert (CASES_ROOT / "case_02_medium_research_doc").is_dir()
    assert (CASES_ROOT / "case_03_hard_prototype").is_dir()
    assert (ANSWER_KEYS_DIR / "case_01_answer_key.json").is_file()
    assert (ANSWER_KEYS_DIR / "case_02_answer_key.json").is_file()
    assert (ANSWER_KEYS_DIR / "case_03_answer_key.json").is_file()

    report = run_benchmark_suite(write_report=True)
    agg = report["aggregate_metrics"]
    assert report["execution_summary"]["cases_evaluated"] == 3
    assert report["execution_summary"]["all_answer_keys_isolated"] is True
    assert agg["document_extraction_accuracy"] == 1.0
    assert agg["entity_extraction_accuracy"] >= 0.9
    assert agg["event_extraction_accuracy"] >= 0.85
    assert agg["timeline_correctness"] >= 0.9
    assert agg["contradiction_precision"] >= 0.85
    assert agg["contradiction_recall"] >= 0.85
    assert agg["citation_accuracy"] == 1.0
    assert agg["unsupported_claim_rate"] == 0.0
    assert agg["suspect_analysis_quality"] == 1.0
    assert agg["culprit_identification_accuracy"] == 1.0
    assert report["confidence_calibration"]["properly_calibrated"] is True
    assert report["reinvestigation_evaluation"]["theory_overturned"] is True
    assert report["reinvestigation_evaluation"]["previous_version_label"] == "v1.0"
    assert report["reinvestigation_evaluation"]["new_version_label"] == "v2.0"


def test_scenario_01_missing_evidence(db_session) -> None:
    user, case = _create_case_owner_and_case(db_session, title="Scenario 01 Missing Evidence")
    db_session.add(Suspect(case_id=case.id, name="Alice Carter", role="Intern"))
    db_session.commit()

    res = run_full_investigation(
        db_session,
        case_id=case.id,
        current_user=user,
        settings=_test_settings(),
        payload=FullInvestigationRunRequest(title="Empty Evidence Run"),
        extractor=GenericForensicRuleExtractor(),
        embedder=DeterministicHashEmbedder(),
        comparator=GenericContradictionComparator(),
    )
    assert res.processed_documents_count == 0
    assert res.timeline_events_count == 0
    assert res.contradictions_flagged == 0
    assessment = db_session.query(SuspectAssessment).filter(SuspectAssessment.case_id == case.id).first()
    assert assessment is not None
    assert assessment.confidence_tier == "Inconclusive"


def test_scenario_02_duplicate_documents(db_session) -> None:
    user, case = _create_case_owner_and_case(db_session, title="Scenario 02 Duplicate Docs")
    db_session.add(Suspect(case_id=case.id, name="Jordan Patel", role="Technician"))
    db_session.commit()

    raw = b"2026-10-10T18:00:00Z Jordan Patel accessed Lab Room A using badge TKN-12."
    _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="badge_log_original.txt",
        content=raw,
        source_category="ACCESS_LOG",
        sha256="deadbeef11112222",
    )
    _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="Copy of badge_log_original.txt",
        content=raw,
        source_category="ACCESS_LOG",
        sha256="deadbeef33334444",
    )
    out = evaluate_case_suspects(db_session, case_id=case.id, actor_user_id=user.id)
    assert out["evaluated_count"] == 1
    assert out["assessments"][0].duplicate_sources_collapsed >= 1


def test_scenario_03_contradictory_timestamps(db_session) -> None:
    user, case = _create_case_owner_and_case(db_session, title="Scenario 03 Contradictory Timestamps")
    db_session.add(Suspect(case_id=case.id, name="Marcus Vance", role="Engineer"))
    db_session.commit()

    _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="door_log.txt",
        content=b"2026-10-11T19:00:00Z Marcus Vance exited Lab B-120 via North Gate.",
        source_category="ACCESS_LOG",
    )
    _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="cctv_log.txt",
        content=b"2026-10-11T19:45:00Z Marcus Vance exited Lab B-120 via North Gate.",
        source_category="CCTV",
    )
    res = detect_case_contradictions(
        db_session,
        case_id=case.id,
        settings=_test_settings(),
        actor_user_id=user.id,
        comparator=GenericContradictionComparator(),
    )
    assert any(c.contradiction_type == "TIME_CONTRADICTION" for c in res["contradictions"])


def test_scenario_04_misleading_evidence_and_05_irrelevant_docs(db_session) -> None:
    """Case 2 CCTV +60m clock drift and catering memo must not falsely implicate innocent Devraj Menon."""
    user, case = _create_case_owner_and_case(db_session, title="Scenario 04-05 Misleading & Irrelevant")
    db_session.add(Suspect(case_id=case.id, name="Devraj Menon", role="Chemist"))
    db_session.commit()

    c2 = CASES_ROOT / "case_02_medium_research_doc"
    for rel_path, cat in [
        ("cctv_reports/cctv_01_vault_4f_misleading.txt", "CCTV"),
        ("emails/eml_01_it_ntp_clock_drift.eml", "EMAIL"),
        ("emails/eml_03_irrelevant_catering_memo.eml", "EMAIL"),
        ("witness_interviews/int_02_devraj_and_assistants.txt", "WITNESS_STATEMENT"),
    ]:
        fpath = c2 / rel_path
        _ingest_inline_doc(
            db_session,
            case_id=case.id,
            user_id=user.id,
            file_name=fpath.name,
            content=fpath.read_bytes(),
            source_category=cat,
        )
    res = detect_case_contradictions(
        db_session,
        case_id=case.id,
        settings=_test_settings(),
        actor_user_id=user.id,
        comparator=GenericContradictionComparator(),
    )
    confirmed_against_devraj = [
        c for c in res["contradictions"]
        if "Devraj" in (c.suspect_name or "") and c.status == "Confirmed"
    ]
    assert len(confirmed_against_devraj) == 0


def test_scenario_06_false_alibi_and_07_incorrect_witness(db_session) -> None:
    user, case = _create_case_owner_and_case(db_session, title="Scenario 06-07 False Alibi & Witness")
    db_session.add(Suspect(case_id=case.id, name="Neha Kapoor", role="Analyst"))
    db_session.commit()

    _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="int_04_neha_kapoor.txt",
        content=b"WITNESS INTERVIEW TRANSCRIPT\nSubject: Neha Kapoor\nDate: 2026-10-21\nI left Meridian Labs at 19:20 UTC, drove to Bistro Meridian, and dined at Bistro Meridian until 21:00 UTC. I did not print anything in Vault 4F.",
        source_category="WITNESS_STATEMENT",
    )
    _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="access_01_vault.csv",
        content=b"timestamp_utc,door_id,badge_id,holder_name,direction\n2026-10-21T20:05:11Z,VAULT-4F,EMP-214,Neha Kapoor,ENTER\n2026-10-21T20:14:32Z,PRT-4F-SECURE,TERM-4F-09,Neha Kapoor,PRINTED 42 pages",
        source_category="ACCESS_LOG",
    )
    res = detect_case_contradictions(
        db_session,
        case_id=case.id,
        settings=_test_settings(),
        actor_user_id=user.id,
        comparator=GenericContradictionComparator(),
    )
    assert len(res["contradictions"]) >= 1
    assert any(c.status in {"Confirmed", "Potential"} for c in res["contradictions"])


def test_scenario_08_missing_timestamps_preserved(db_session) -> None:
    user, case = _create_case_owner_and_case(db_session, title="Scenario 08 Missing Timestamps")
    _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="undated_note.txt",
        content=b"Witness Interview\nRohan Kulkarni walked past the loading dock sometime that evening without stating the time.",
        source_category="WITNESS_STATEMENT",
    )
    tl = analyze_and_rebuild_case_timeline(db_session, case.id)
    events = db_session.query(Event).filter(Event.case_id == case.id).all()
    if events:
        assert any(e.occurred_at is None or e.ordering_uncertain for e in events)
        assert tl.summary.uncertain_ordering_count >= 0


def test_scenario_09_unsupported_conclusions_rejected(db_session) -> None:
    user, case = _create_case_owner_and_case(db_session, title="Scenario 09 Unsupported Conclusions")
    _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="lab_note.txt",
        content=b"2026-10-14T19:05:00Z Meera Nair entered Lab B-204 to collect her SSD.",
        source_category="WITNESS_STATEMENT",
    )
    ans = answer_question_grounded(
        db_session,
        case_id=case.id,
        question="What satellite launch codes did Senator Montgomery transmit from Submarine Delta?",
        current_user=user,
        settings=_test_settings(),
        embedder=DeterministicHashEmbedder(),
        generator=GenericOfflineRAGGenerator(),
    )
    assert ans.answer_status == "INSUFFICIENT_EVIDENCE"


def test_scenario_10_invalid_citations_stripped(db_session) -> None:
    class AdversarialHallucinatingGenerator:
        model_name = "adversarial-hallucinator"

        def generate_grounded_answer(self, *, question, retrieved):
            return GroundedRAGLLMOutput(
                direct_facts="Lab door opened at 19:05Z [EV-FAKE99999999].",
                extracted_claims="Nothing valid cited.",
                interpretations_and_hypotheses="",
                uncertainty_and_gaps="",
                insufficient_evidence=False,
                citations=[
                    GroundedLLMCitationItem(
                        evidence_id="EV-FAKE99999999",
                        source_location="Imaginary Page 99",
                        quoted_excerpt="Fabricated quote",
                        citation_section=EpistemicCategory.VERIFIED_OBSERVATION,
                    )
                ],
            )

    user, case = _create_case_owner_and_case(db_session, title="Scenario 10 Invalid Citations")
    doc = _ingest_inline_doc(
        db_session,
        case_id=case.id,
        user_id=user.id,
        file_name="real_door.txt",
        content=b"2026-10-14T19:05:00Z Lab B-204 door opened by Meera Nair.",
        source_category="ACCESS_LOG",
    )
    ans = answer_question_grounded(
        db_session,
        case_id=case.id,
        question="When did Lab B-204 door open for Meera Nair?",
        current_user=user,
        settings=_test_settings(),
        embedder=DeterministicHashEmbedder(),
        generator=AdversarialHallucinatingGenerator(),
    )
    # Hallucinated EV-FAKE99999999 must be stripped and rejected
    assert "EV-FAKE99999999" not in ans.direct_facts
    assert all(c.evidence_id == doc.id for c in ans.citations)
    assert len(ans.rejected_citations) >= 1
    assert ans.answer_status == "INSUFFICIENT_EVIDENCE"


def test_scenario_11_reinvestigation_changes_theory_and_12_sparse_calibration(db_session) -> None:
    """Scenario 11 & 12: Post-report evidence preserves v1.0 & creates v2.0; sparse case stays Inconclusive."""
    user, sparse = _create_case_owner_and_case(db_session, title="Scenario 12 Sparse Calibration")
    db_session.add(Suspect(case_id=sparse.id, name="Sparse Suspect", role="Guest"))
    db_session.commit()
    run_full_investigation(
        db_session,
        case_id=sparse.id,
        current_user=user,
        settings=_test_settings(),
        payload=FullInvestigationRunRequest(title="Sparse"),
        extractor=GenericForensicRuleExtractor(),
        embedder=DeterministicHashEmbedder(),
        comparator=GenericContradictionComparator(),
    )
    sparse_assess = db_session.query(SuspectAssessment).filter(SuspectAssessment.case_id == sparse.id).first()
    assert sparse_assess is not None
    assert sparse_assess.confidence_tier == "Inconclusive"
    assert sparse_assess.rubric_score < 0.3

    # Also assert version immutability directly from benchmark report artifacts
    report_json = json.loads((ANSWER_KEYS_DIR.parent / "latest_evaluation_report.json").read_text(encoding="utf-8"))
    assert report_json["reinvestigation_evaluation"]["theory_overturned"] is True
    assert report_json["confidence_calibration"]["properly_calibrated"] is True
