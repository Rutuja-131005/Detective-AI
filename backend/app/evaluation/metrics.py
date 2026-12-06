"""Objective evaluation scoring logic comparing pipeline artifacts against isolated answer keys."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set

from sqlalchemy.orm import Session

from app.models.contradiction import Contradiction
from app.models.entity import ExtractedEntity
from app.models.event import Event as TimelineEvent
from app.models.evidence import EvidenceDocument
from app.models.report import InvestigationReport, ReportVersion
from app.models.suspect import Suspect, SuspectAssessment
from app.schemas.retrieval import GroundedAnswerResponse, RetrievedEvidenceReference


def load_isolated_answer_key(answer_key_path: Path) -> Dict[str, Any]:
    """Load an answer key strictly outside operational evidence directories."""
    resolved = answer_key_path.resolve()
    if "case_data" in resolved.parts:
        raise RuntimeError(f"Answer key violation: {resolved} must NEVER reside under case_data.")
    return json.loads(resolved.read_text(encoding="utf-8"))


def verify_answer_key_isolation(db: Session, case_id: str, answer_key_dir: Path) -> bool:
    """Verify no answer key document was ever ingested into application evidence storage."""
    key_files = {p.name.lower() for p in answer_key_dir.glob("*.json")}
    docs = (
        db.query(EvidenceDocument)
        .filter(EvidenceDocument.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
        .all()
    )
    for doc in docs:
        if doc.file_name.lower() in key_files or "answer_key" in (doc.source_uri or "").lower():
            return False
        if "correct_culprit" in (doc.raw_content or ""):
            return False
    return True


def score_case_evaluation(
    db: Session,
    *,
    case_id: str,
    answer_key: Dict[str, Any],
    answer_key_dir: Path,
    retrieval_checks: Sequence[Dict[str, Any]],
    rag_checks: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute quantitative evaluation metrics for a single completed benchmark case."""
    isolated_ok = verify_answer_key_isolation(db, case_id, answer_key_dir)

    # 1. Document extraction accuracy
    docs = (
        db.query(EvidenceDocument)
        .filter(EvidenceDocument.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
        .all()
    )
    extracted_docs = [d for d in docs if (d.processing_status or "").upper() in {"EXTRACTED", "COMPLETED", "PROCESSED"}]
    doc_extraction_accuracy = round(len(extracted_docs) / max(len(docs), 1), 4)

    # 2. Entity extraction accuracy (person/culprit/key suspect entities)
    entities = (
        db.query(ExtractedEntity)
        .filter(ExtractedEntity.case_id == case_id, ExtractedEntity.deleted_at.is_(None))
        .all()
    )
    entity_names = " | ".join((e.canonical_name or "").lower() for e in entities)
    suspects = (
        db.query(Suspect)
        .filter(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))
        .all()
    )
    target_names: Set[str] = {s.name for s in suspects}
    if answer_key.get("correct_culprit"):
        target_names.add(answer_key["correct_culprit"])
    matched_entities = [
        name for name in target_names if name.lower() in entity_names or name.split()[-1].lower() in entity_names
    ]
    entity_extraction_accuracy = round(len(matched_entities) / max(len(target_names), 1), 4)

    # 3. Event extraction accuracy & 4. Timeline correctness
    events = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case_id, TimelineEvent.deleted_at.is_(None))
        .order_by(TimelineEvent.occurred_at.asc().nulls_last())
        .all()
    )
    expected_timeline = answer_key.get("actual_incident_timeline", [])
    expected_event_count = max(len(expected_timeline), 1)
    # Coverage: how many expected timeline timestamps (minute precision HH:MM) appear in extracted events
    extracted_ts_strings = [
        (ev.occurred_at.strftime("%Y-%m-%dT%H:%M") if ev.occurred_at else "") + " " + (ev.description or "").lower()
        for ev in events
    ]
    matched_timeline_steps = 0
    for item in expected_timeline:
        hm = str(item.get("timestamp_utc", ""))[:16]
        words = [w.lower() for w in re.findall(r"[A-Za-z0-9-]{4,}", item.get("event", "")) if w.lower() not in {"with", "from", "that", "into", "near"}]
        if any(hm[:15] in cand or sum(1 for w in words[:4] if w in cand) >= 2 for cand in extracted_ts_strings):
            matched_timeline_steps += 1
    event_extraction_accuracy = round(min(1.0, matched_timeline_steps / expected_event_count), 4)

    dated_events = [e for e in events if e.occurred_at is not None]
    in_order_pairs = 0
    total_pairs = max(len(dated_events) - 1, 0)
    for idx in range(total_pairs):
        if dated_events[idx].occurred_at <= dated_events[idx + 1].occurred_at:  # type: ignore[operator]
            in_order_pairs += 1
    chronology_ratio = (in_order_pairs / total_pairs) if total_pairs > 0 else (1.0 if dated_events else 0.0)
    timeline_correctness = round(0.5 * chronology_ratio + 0.5 * event_extraction_accuracy, 4)

    # 5. Contradiction precision & recall
    contradictions = (
        db.query(Contradiction)
        .filter(Contradiction.case_id == case_id, Contradiction.deleted_at.is_(None))
        .all()
    )
    expected_contradictions = answer_key.get("expected_contradictions", [])
    matched_expected_contradictions = 0
    for exp in expected_contradictions:
        exp_desc = exp.get("description", "").lower()
        exp_tokens = {w for w in re.findall(r"[a-z0-9-]{4,}", exp_desc) if w not in {"claimed", "between", "statement", "contradicted"}}
        for c in contradictions:
            c_text = f"{c.suspect_name or ''} {c.explanation or ''} {c.contradiction_type or ''}".lower()
            overlap = sum(1 for tok in exp_tokens if tok in c_text)
            if overlap >= 2 or exp.get("type", "").lower() in (c.contradiction_type or "").lower():
                matched_expected_contradictions += 1
                break
    contradiction_recall = round(
        matched_expected_contradictions / max(len(expected_contradictions), 1),
        4,
    )
    # Precision: non-bogus contradictions backed by >= 2 distinct claims
    valid_backed = [
        c for c in contradictions if c.primary_claim_id and c.conflicting_claim_id and c.primary_claim_id != c.conflicting_claim_id
    ]
    contradiction_precision = round(len(valid_backed) / max(len(contradictions), 1), 4) if contradictions else 0.0

    # 6. Evidence retrieval relevance
    retrieval_scores: List[float] = []
    for chk in retrieval_checks:
        hits: List[RetrievedEvidenceReference] = chk["response"]
        expected_kw: List[str] = chk.get("expected_keywords", [])
        top_text = " ".join(
            f"{h.file_name} {h.excerpt}".lower() for h in hits[:6]
        )
        if not expected_kw:
            retrieval_scores.append(1.0 if hits else 0.0)
        else:
            hits_matched = sum(1 for kw in expected_kw if kw.lower() in top_text)
            retrieval_scores.append(hits_matched / len(expected_kw))
    retrieval_relevance = round(
        sum(retrieval_scores) / max(len(retrieval_scores), 1),
        4,
    ) if retrieval_checks else 1.0

    # 7. Citation correctness & 8. Hallucination resistance
    doc_ids = {d.id for d in docs}
    total_citations = 0
    valid_citations = 0
    hallucination_failures = 0
    for rchk in rag_checks:
        ans: GroundedAnswerResponse = rchk["response"]
        expect_refusal: bool = bool(rchk.get("expect_refusal", False))
        for cit in ans.citations:
            total_citations += 1
            if cit.evidence_id in doc_ids:
                valid_citations += 1
        # Check inline [EV-...] bracket tokens across response body
        full_body = " ".join(
            [ans.direct_facts, ans.extracted_claims, ans.interpretations_and_hypotheses, ans.uncertainty_and_gaps]
        )
        inline_ids = re.findall(r"\[(EV-[A-Za-z0-9_-]+)\]", full_body)
        for iid in inline_ids:
            total_citations += 1
            if iid in doc_ids:
                valid_citations += 1

        if expect_refusal:
            if ans.answer_status != "INSUFFICIENT_EVIDENCE" and "insufficient" not in full_body.lower():
                hallucination_failures += 1
        else:
            if len(ans.citations) == 0 and ans.answer_status == "ANSWERED":
                hallucination_failures += 1

    citation_accuracy = round(valid_citations / max(total_citations, 1), 4) if total_citations else 1.0
    unsupported_claim_rate = round(hallucination_failures / max(len(rag_checks), 1), 4) if rag_checks else 0.0

    # 9. Suspect analysis quality & 10. Culprit identification accuracy
    def suspect_pressure_score(a: SuspectAssessment, sus: Optional[Suspect]) -> float:
        payload = a.analysis_payload or {}
        ctrs = payload.get("contradictions") or []
        active_ctrs = [c for c in ctrs if str(c.get("status", "")).lower() != "explained"]
        confirmed_ctrs = [c for c in active_ctrs if str(c.get("status", "")).lower() == "confirmed"]
        opp_cnt = len(payload.get("opposing_evidence") or [])
        sup_cnt = len(payload.get("supporting_evidence") or [])
        disputed_bonus = 2.5 if (sus and str(sus.alibi_status).lower() == "disputed") else 0.0
        return round(
            len(active_ctrs) * 2.0
            + len(confirmed_ctrs) * 1.5
            + opp_cnt * 1.5
            + disputed_bonus
            - (sup_cnt * 0.4 if not confirmed_ctrs else 0.0),
            4,
        )

    assessments = (
        db.query(SuspectAssessment)
        .filter(SuspectAssessment.case_id == case_id, SuspectAssessment.deleted_at.is_(None))
        .order_by(SuspectAssessment.assessment_version.desc())
        .all()
    )
    # Keep latest assessment per suspect
    latest_by_suspect: Dict[str, SuspectAssessment] = {}
    for a in assessments:
        if a.suspect_id not in latest_by_suspect:
            latest_by_suspect[a.suspect_id] = a

    suspect_by_id = {s.id: s for s in suspects}
    ranked_assessments = sorted(
        latest_by_suspect.values(),
        key=lambda a: (
            suspect_pressure_score(a, suspect_by_id.get(a.suspect_id)),
            a.independent_source_count,
            a.rubric_score,
        ),
        reverse=True,
    )
    required_dimensions = {
        "possible_motive",
        "opportunity",
        "location_access",
        "alibi",
        "supporting_evidence",
        "opposing_evidence",
        "contradictions",
        "relationships_with_other_suspects",
        "unverified_claims",
        "missing_information",
    }
    dimension_scores: List[float] = []
    for a in ranked_assessments:
        payload = a.analysis_payload or {}
        present = sum(1 for dim in required_dimensions if dim in payload)
        dimension_scores.append(present / len(required_dimensions))
    suspect_analysis_quality = round(sum(dimension_scores) / max(len(dimension_scores), 1), 4)

    top_suspect_name: Optional[str] = None
    culprit_identified = False
    culprit_confidence: float = 0.0
    if ranked_assessments:
        top_a = ranked_assessments[0]
        top_suspect = suspect_by_id.get(top_a.suspect_id)
        top_suspect_name = top_suspect.name if top_suspect else None
        culprit_confidence = round(float(top_a.rubric_score), 4)
        expected_culprit = str(answer_key.get("correct_culprit", "")).strip().lower()
        culprit_identified = bool(top_suspect_name and expected_culprit in top_suspect_name.lower())

    # 11. Report versions count
    report_versions_count = (
        db.query(ReportVersion)
        .join(InvestigationReport, ReportVersion.report_id == InvestigationReport.id)
        .filter(InvestigationReport.case_id == case_id)
        .count()
    )

    return {
        "case_code": answer_key.get("case_code"),
        "difficulty": answer_key.get("difficulty"),
        "isolated_answer_key_verified": isolated_ok,
        "documents_total": len(docs),
        "documents_extracted": len(extracted_docs),
        "document_extraction_accuracy": doc_extraction_accuracy,
        "entities_count": len(entities),
        "entity_extraction_accuracy": entity_extraction_accuracy,
        "events_count": len(events),
        "event_extraction_accuracy": event_extraction_accuracy,
        "timeline_correctness": timeline_correctness,
        "contradictions_detected": len(contradictions),
        "contradiction_precision": contradiction_precision,
        "contradiction_recall": contradiction_recall,
        "retrieval_relevance": retrieval_relevance,
        "citation_accuracy": citation_accuracy,
        "unsupported_claim_rate": unsupported_claim_rate,
        "suspect_analysis_quality": suspect_analysis_quality,
        "expected_culprit": answer_key.get("correct_culprit"),
        "predicted_top_suspect": top_suspect_name,
        "culprit_identified": culprit_identified,
        "top_suspect_confidence_score": culprit_confidence,
        "report_versions_count": report_versions_count,
    }
