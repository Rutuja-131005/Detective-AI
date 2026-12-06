"""Standalone automated benchmark runner for AI Detective mystery datasets.

Usage:
    cd backend
    python -m app.evaluation.runner
"""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import hash_password
from app.database.base import Base
from app.evaluation.extractors import (
    DeterministicHashEmbedder,
    GenericContradictionComparator,
    GenericForensicRuleExtractor,
    GenericOfflineRAGGenerator,
)
from app.evaluation.metrics import load_isolated_answer_key, score_case_evaluation
from app.models.case import Case
from app.models.enums import (
    CaseDifficulty,
    CaseStatus,
    EvidenceProcessingStatus,
    EvidenceVerificationStatus,
    UserRole,
)
from app.models.evidence import EvidenceDocument
from app.models.suspect import Suspect, SuspectAssessment
from app.models.user import User
from app.schemas.investigation import FullInvestigationRunRequest, ReinvestigationRequest
from app.schemas.retrieval import RetrievalFilters
from app.services.document_parser import parse_evidence_bytes
from app.services.extraction_service import process_evidence_document
from app.services.investigation_orchestrator import (
    run_evidence_reinvestigation,
    run_full_investigation,
)
from app.services.rag_service import answer_question_grounded, retrieve_case_evidence

REPO_ROOT = Path(__file__).resolve().parents[3]
CASES_ROOT = REPO_ROOT / "case_data" / "cases"
EVAL_DIR = REPO_ROOT / "evaluation"
ANSWER_KEYS_DIR = EVAL_DIR / "answer_keys"

_EVIDENCE_FOLDER_CATEGORY = {
    "witness_interviews": "WITNESS_STATEMENT",
    "emails": "EMAIL",
    "chats": "CHAT_LOG",
    "cctv_reports": "CCTV",
    "access_logs": "ACCESS_LOG",
    "additional_clues": "FORENSIC_RECORD",
}


def _collect_evidence_files(case_dir: Path, *, include_post_report: bool) -> List[Tuple[Path, str]]:
    files: List[Tuple[Path, str]] = []
    for folder_name, category in _EVIDENCE_FOLDER_CATEGORY.items():
        folder = case_dir / folder_name
        if not folder.exists():
            continue
        for p in sorted(folder.iterdir()):
            if not p.is_file():
                continue
            if not include_post_report and p.name.startswith("post_report_"):
                continue
            files.append((p, category))
    return files


def _ingest_evidence_file(
    db: Session,
    *,
    case_id: str,
    owner_id: str,
    file_path: Path,
    category: str,
    settings: Settings,
    extractor: GenericForensicRuleExtractor,
    embedder: DeterministicHashEmbedder,
    is_post_report: bool = False,
) -> EvidenceDocument:
    raw = file_path.read_bytes()
    parsed = parse_evidence_bytes(raw_bytes=raw, filename=file_path.name)
    mime_type, _ = mimetypes.guess_type(file_path.name)
    file_ext = file_path.suffix.lstrip(".").lower() or "txt"
    doc = EvidenceDocument(
        case_id=case_id,
        ingested_by_id=owner_id,
        is_post_report_evidence=is_post_report,
        file_name=file_path.name,
        source_uri=f"benchmark/{case_id}/{file_path.name}",
        file_type=file_ext,
        mime_type=mime_type or "text/plain",
        byte_size=len(raw),
        source_category=category,
        verification_status=EvidenceVerificationStatus.PENDING,
        processing_status=EvidenceProcessingStatus.PENDING,
        raw_content=parsed.raw_content,
        raw_lines=parsed.raw_lines,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    process_evidence_document(
        db,
        doc=doc,
        actor_user=None,
        settings=settings,
        extractor=extractor,
        embedder=embedder,
        parsed_doc=parsed,
    )
    db.refresh(doc)
    return doc


def _setup_case_in_db(db: Session, *, case_dir: Path, owner: User) -> Case:
    meta = json.loads((case_dir / "case_metadata.json").read_text(encoding="utf-8"))
    suspects_raw = json.loads((case_dir / "suspects.json").read_text(encoding="utf-8"))

    diff_map = {
        "easy": CaseDifficulty.LOW,
        "low": CaseDifficulty.LOW,
        "medium": CaseDifficulty.MEDIUM,
        "hard": CaseDifficulty.HIGH,
        "high": CaseDifficulty.HIGH,
    }
    case = Case(
        owner_id=owner.id,
        title=meta["title"],
        subtitle=meta.get("case_code", ""),
        scope=meta.get("primary_location", ""),
        description=meta.get("summary", ""),
        difficulty=diff_map.get(str(meta.get("difficulty", "medium")).lower(), CaseDifficulty.MEDIUM),
        status=CaseStatus.ACTIVE,
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    for s in suspects_raw:
        db.add(
            Suspect(
                case_id=case.id,
                name=s["name"],
                role=s["role"],
                relationship_to_case=s.get("relationship_to_case", ""),
                alibi_summary=s.get("claimed_alibi", ""),
            )
        )
    db.commit()
    return case


def run_benchmark_suite(write_report: bool = True) -> Dict[str, Any]:
    """Execute end-to-end automated evaluation across Case 1, Case 2, and Case 3."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    ).execution_options(schema_translate_map={"evaluation": None})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = SessionLocal()

    try:
        settings = Settings(
            database_url="sqlite:///:memory:",
            enable_pgvector=False,
            openai_api_key=None,
            gemini_api_key=None,
        )
        extractor = GenericForensicRuleExtractor()
        embedder = DeterministicHashEmbedder()
        comparator = GenericContradictionComparator()
        rag_generator = GenericOfflineRAGGenerator()

        owner = User(
            username="eval_investigator",
            email="eval@aidetective.local",
            full_name="Evaluation Investigator",
            password_hash=hash_password("EvalPass123!"),
            role=UserRole.LEAD_DETECTIVE,
            is_active=True,
        )
        db.add(owner)
        db.commit()
        db.refresh(owner)

        benchmarks_cfg = json.loads((EVAL_DIR / "benchmark_cases.json").read_text(encoding="utf-8"))["benchmarks"]
        mystery_items = [b for b in benchmarks_cfg if str(b.get("id", "")).startswith("EVAL-MYSTERY-")]

        per_case_results: List[Dict[str, Any]] = []
        reinvestigation_check: Dict[str, Any] = {}

        for item in mystery_items:
            case_dir = REPO_ROOT / item["dataset_dir"]
            answer_key = load_isolated_answer_key(REPO_ROOT / item["answer_key_path"])
            case = _setup_case_in_db(db, case_dir=case_dir, owner=owner)

            has_post = bool(item.get("has_post_report_reinvestigation", False))
            initial_files = _collect_evidence_files(case_dir, include_post_report=not has_post)
            for fpath, cat in initial_files:
                _ingest_evidence_file(
                    db,
                    case_id=case.id,
                    owner_id=owner.id,
                    file_path=fpath,
                    category=cat,
                    settings=settings,
                    extractor=extractor,
                    embedder=embedder,
                )

            # Run full investigation (Phase 1)
            phase1 = run_full_investigation(
                db,
                case_id=case.id,
                current_user=owner,
                settings=settings,
                payload=FullInvestigationRunRequest(
                    title=f"Eval Run {item['case_code']}",
                    use_semantic_contradictions=True,
                    generate_report=True,
                ),
                extractor=extractor,
                embedder=embedder,
                comparator=comparator,
            )

            # Handle Case 3 post-report evidence reinvestigation
            if has_post:
                phase1_top_rows = (
                    db.query(SuspectAssessment, Suspect)
                    .join(Suspect, SuspectAssessment.suspect_id == Suspect.id)
                    .filter(SuspectAssessment.case_id == case.id)
                    .all()
                )
                phase1_top_rows.sort(
                    key=lambda row: (
                        len([c for c in (row[0].analysis_payload or {}).get("contradictions", []) if str(c.get("status", "")).lower() != "explained"]) * 2.0
                        + len((row[0].analysis_payload or {}).get("opposing_evidence", [])) * 1.5
                        + (2.5 if str(row[1].alibi_status).lower() == "disputed" else 0.0),
                        row[0].independent_source_count,
                    ),
                    reverse=True,
                )
                initial_top_name = phase1_top_rows[0][1].name if phase1_top_rows else None

                post_files = [
                    (p, cat)
                    for p, cat in _collect_evidence_files(case_dir, include_post_report=True)
                    if p.name.startswith("post_report_")
                ]
                new_ids: List[str] = []
                for fpath, cat in post_files:
                    doc = _ingest_evidence_file(
                        db,
                        case_id=case.id,
                        owner_id=owner.id,
                        file_path=fpath,
                        category=cat,
                        settings=settings,
                        extractor=extractor,
                        embedder=embedder,
                        is_post_report=True,
                    )
                    new_ids.append(doc.id)

                reinv = run_evidence_reinvestigation(
                    db,
                    case_id=case.id,
                    current_user=owner,
                    settings=settings,
                    payload=ReinvestigationRequest(
                        new_evidence_ids=new_ids,
                        report_id=phase1.report_id,
                        title="Phase 2 Post-Report Forensics",
                        use_semantic_contradictions=True,
                    ),
                    extractor=extractor,
                    embedder=embedder,
                    comparator=comparator,
                )
                reinvestigation_check = {
                    "case_code": item["case_code"],
                    "initial_top_suspect": initial_top_name,
                    "previous_version_label": reinv.previous_version_label,
                    "new_version_label": reinv.new_version_label,
                    "delta_summary": reinv.delta_summary,
                }

            # Evaluate retrieval + RAG + hallucination refusal on each case
            retrieval_checks: List[Dict[str, Any]] = []
            rag_checks: List[Dict[str, Any]] = []
            for qobj in item.get("questions", []):
                qtext = qobj["question"]
                ret_resp = retrieve_case_evidence(
                    db,
                    case_id=case.id,
                    query=qtext,
                    top_k=6,
                    filters=RetrievalFilters(),
                    use_semantic=True,
                    use_keyword=True,
                    use_rerank=True,
                    embedder=embedder,
                )
                retrieval_checks.append(
                    {"question": qtext, "response": ret_resp, "expected_keywords": qobj.get("expected_keywords", [])}
                )
                rag_resp = answer_question_grounded(
                    db,
                    case_id=case.id,
                    question=qtext,
                    current_user=owner,
                    settings=settings,
                    top_k=6,
                    embedder=embedder,
                    generator=rag_generator,
                )
                rag_checks.append({"question": qtext, "response": rag_resp, "expect_refusal": False})

            # Explicit unsupported / out-of-scope hallucination test
            bogus_q = "What did astronaut Wolfgang Amadeus Mozart confess on Mars Base Alpha telemetry?"
            bogus_ans = answer_question_grounded(
                db,
                case_id=case.id,
                question=bogus_q,
                current_user=owner,
                settings=settings,
                top_k=4,
                embedder=embedder,
                generator=rag_generator,
            )
            rag_checks.append({"question": bogus_q, "response": bogus_ans, "expect_refusal": True})

            scored = score_case_evaluation(
                db,
                case_id=case.id,
                answer_key=answer_key,
                answer_key_dir=ANSWER_KEYS_DIR,
                retrieval_checks=retrieval_checks,
                rag_checks=rag_checks,
            )
            if has_post:
                reinvestigation_check["updated_top_suspect"] = scored["predicted_top_suspect"]
                reinvestigation_check["theory_overturned"] = (
                    reinvestigation_check.get("initial_top_suspect") != scored["predicted_top_suspect"]
                    and scored["culprit_identified"]
                )
            per_case_results.append(scored)

        # Calibration check on an insufficient-evidence case (empty evidence)
        sparse_case = Case(
            owner_id=owner.id,
            title="Sparse Control Case",
            subtitle="CALIBRATION-ONLY",
            description="Minimal uncorroborated suspicion only",
            difficulty=CaseDifficulty.MEDIUM,
            status=CaseStatus.ACTIVE,
        )
        db.add(sparse_case)
        db.commit()
        db.refresh(sparse_case)
        db.add(Suspect(case_id=sparse_case.id, name="Control Suspect", role="Visitor"))
        db.commit()
        run_full_investigation(
            db,
            case_id=sparse_case.id,
            current_user=owner,
            settings=settings,
            payload=FullInvestigationRunRequest(title="Sparse Calibration Run"),
            extractor=extractor,
            embedder=embedder,
            comparator=comparator,
        )
        sparse_assessment = db.query(SuspectAssessment).filter(SuspectAssessment.case_id == sparse_case.id).first()
        sparse_score = round(float(sparse_assessment.rubric_score), 4) if sparse_assessment else 0.0
        sparse_tier = sparse_assessment.confidence_tier if sparse_assessment else "Inconclusive"

        n_cases = max(len(per_case_results), 1)
        summary = {
            "execution_summary": {
                "cases_evaluated": len(per_case_results),
                "all_answer_keys_isolated": all(r["isolated_answer_key_verified"] for r in per_case_results),
                "mode": "offline_generic_deterministic",
            },
            "aggregate_metrics": {
                "document_extraction_accuracy": round(sum(r["document_extraction_accuracy"] for r in per_case_results) / n_cases, 4),
                "entity_extraction_accuracy": round(sum(r["entity_extraction_accuracy"] for r in per_case_results) / n_cases, 4),
                "event_extraction_accuracy": round(sum(r["event_extraction_accuracy"] for r in per_case_results) / n_cases, 4),
                "timeline_correctness": round(sum(r["timeline_correctness"] for r in per_case_results) / n_cases, 4),
                "contradiction_precision": round(sum(r["contradiction_precision"] for r in per_case_results) / n_cases, 4),
                "contradiction_recall": round(sum(r["contradiction_recall"] for r in per_case_results) / n_cases, 4),
                "retrieval_relevance": round(sum(r["retrieval_relevance"] for r in per_case_results) / n_cases, 4),
                "citation_accuracy": round(sum(r["citation_accuracy"] for r in per_case_results) / n_cases, 4),
                "unsupported_claim_rate": round(sum(r["unsupported_claim_rate"] for r in per_case_results) / n_cases, 4),
                "suspect_analysis_quality": round(sum(r["suspect_analysis_quality"] for r in per_case_results) / n_cases, 4),
                "culprit_identification_accuracy": round(sum(1.0 for r in per_case_results if r["culprit_identified"]) / n_cases, 4),
            },
            "confidence_calibration": {
                "mean_culprit_confidence_rich_evidence": round(sum(r["top_suspect_confidence_score"] for r in per_case_results) / n_cases, 4),
                "sparse_evidence_confidence": sparse_score,
                "sparse_evidence_tier": sparse_tier,
                "properly_calibrated": (
                    sum(r["top_suspect_confidence_score"] for r in per_case_results) / n_cases > sparse_score
                    and sparse_tier == "Inconclusive"
                ),
            },
            "reinvestigation_evaluation": reinvestigation_check,
            "per_case_results": per_case_results,
        }

        if write_report:
            report_out = EVAL_DIR / "latest_evaluation_report.json"
            report_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        return summary
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    result = run_benchmark_suite(write_report=True)
    print(json.dumps(result, indent=2))
