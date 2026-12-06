"""Structured 15-section Final Investigation Report synthesizer and real PDF exporter."""

from __future__ import annotations

import textwrap
from datetime import timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError
from app.models.audit import InvestigationAuditHistory
from app.models.case import Case
from app.models.contradiction import Contradiction
from app.models.entity import EntityRelationship, ExtractedEntity
from app.models.enums import (
    AuditSeverity,
    ClaimType,
    EpistemicCategory,
    ReportCitationRole,
    ReportStatus,
)
from app.models.event import Event
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.models.report import InvestigationReport, ReportEvidenceReference, ReportVersion
from app.models.suspect import Suspect, SuspectAssessment
from app.schemas.report import ReportExportPayload


def compile_structured_report_sections(
    db: Session,
    *,
    case: Case,
    version_label: str,
    investigation_session_id: Optional[str] = None,
    competing_explanations: Optional[List[Dict[str, Any]]] = None,
    unresolved_questions_list: Optional[List[str]] = None,
    investigation_summary_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Compile all 15 required forensic report sections preserving epistemic separation."""
    docs = list(
        db.scalars(
            select(EvidenceDocument)
            .where(EvidenceDocument.case_id == case.id, EvidenceDocument.deleted_at.is_(None))
            .order_by(EvidenceDocument.created_at.asc())
        ).all()
    )
    claims = list(
        db.scalars(
            select(EvidenceClaim)
            .options(selectinload(EvidenceClaim.evidence_document))
            .where(EvidenceClaim.case_id == case.id, EvidenceClaim.deleted_at.is_(None))
            .order_by(EvidenceClaim.created_at.asc())
        ).all()
    )
    entities = list(
        db.scalars(
            select(ExtractedEntity)
            .where(ExtractedEntity.case_id == case.id, ExtractedEntity.deleted_at.is_(None))
            .order_by(ExtractedEntity.canonical_name.asc())
        ).all()
    )
    relationships = list(
        db.scalars(
            select(EntityRelationship)
            .options(
                selectinload(EntityRelationship.source_entity),
                selectinload(EntityRelationship.target_entity),
            )
            .where(EntityRelationship.case_id == case.id, EntityRelationship.deleted_at.is_(None))
        ).all()
    )
    events = list(
        db.scalars(
            select(Event)
            .options(selectinload(Event.claim_supports))
            .where(Event.case_id == case.id, Event.deleted_at.is_(None))
            .order_by(Event.occurred_at.asc().nulls_last(), Event.date_label.asc(), Event.time_label.asc())
        ).all()
    )
    contradictions = list(
        db.scalars(
            select(Contradiction)
            .where(Contradiction.case_id == case.id, Contradiction.deleted_at.is_(None))
            .order_by(Contradiction.created_at.asc())
        ).all()
    )
    suspects = list(
        db.scalars(
            select(Suspect)
            .options(selectinload(Suspect.assessments))
            .where(Suspect.case_id == case.id, Suspect.deleted_at.is_(None))
            .order_by(Suspect.created_at.asc())
        ).all()
    )

    # Separate verified/direct observations vs unverified/witness claims vs assumptions/speculation
    direct_facts: List[str] = []
    witness_allegations: List[str] = []
    assumptions_gaps: List[str] = []
    speculation_items: List[str] = []
    supporting_refs: List[str] = []
    opposing_refs: List[str] = []
    citation_rows: List[Dict[str, Any]] = []

    for clm in claims:
        doc_name = clm.evidence_document.file_name if clm.evidence_document else ""
        tag = f"[{clm.evidence_document_id} ({doc_name}): {clm.source_location_label}]"
        citation_rows.append({
            "claim_id": clm.id,
            "evidence_id": clm.evidence_document_id,
            "source_document": doc_name,
            "source_location": clm.source_location_label,
            "epistemic_category": clm.epistemic_category,
            "claim_type": clm.claim_type,
            "excerpt": clm.claim_text[:220],
        })
        if clm.epistemic_category == EpistemicCategory.VERIFIED_OBSERVATION.value or (
            clm.human_verified_by_id is not None
        ):
            direct_facts.append(f"{clm.claim_text} {tag}")
            supporting_refs.append(f"{clm.claim_text} {tag}")
        elif clm.claim_type == ClaimType.UNCERTAINTY.value or clm.epistemic_category == EpistemicCategory.ASSUMPTION.value:
            assumptions_gaps.append(f"{clm.claim_text} {tag}")
        elif clm.epistemic_category == EpistemicCategory.SPECULATION.value:
            speculation_items.append(f"{clm.claim_text} {tag}")
        elif clm.claim_type == ClaimType.WITNESS_CLAIM.value:
            witness_allegations.append(f"[WITNESS CLAIM - Unverified] {clm.claim_text} {tag}")
        else:
            direct_facts.append(f"[RECORDED OBSERVATION] {clm.claim_text} {tag}")
            supporting_refs.append(f"{clm.claim_text} {tag}")

    suspect_analyses: List[Dict[str, Any]] = []
    counter_notes: List[str] = []
    rubric_scores: List[float] = []
    for sus in suspects:
        latest: Optional[SuspectAssessment] = sus.assessments[0] if sus.assessments else None
        if latest is not None:
            rubric_scores.append(latest.rubric_score)
            for opp in latest.analysis_payload.get("opposing_evidence", []):
                opposing_refs.append(
                    f"{sus.name}: {opp.get('excerpt', '')} [{opp.get('evidence_id', '')}: {opp.get('source_location', '')}]"
                )
        suspect_analyses.append({
            "suspect_id": sus.id,
            "name": sus.name,
            "role": sus.role,
            "risk_label": sus.risk_label,
            "alibi_status": sus.alibi_status,
            "motive": sus.motive,
            "opportunity": sus.opportunity,
            "supporting_alibi": sus.supporting_alibi,
            "opposing_evidence": sus.opposing_evidence,
            "confidence_tier": latest.confidence_tier if latest else "Inconclusive",
            "rubric_score": latest.rubric_score if latest else 0.0,
            "confidence_factors": latest.confidence_factors if latest else [],
            "explanation": latest.explanation if latest else sus.confidence_assessment,
        })
        if sus.supporting_alibi and sus.supporting_alibi != "None recorded.":
            counter_notes.append(f"{sus.name} alibi support: {sus.supporting_alibi}")

    for ctr in contradictions:
        opposing_refs.append(f"[{ctr.id} · {ctr.status}] {ctr.explanation}")

    if competing_explanations is None:
        competing_explanations = [
            {
                "label": "Primary Evidence-Grounded Working Hypothesis",
                "summary": (
                    f"Based on {len(docs)} evidence document(s), {len(events)} timeline event(s), "
                    f"and {len(contradictions)} flagged contradiction(s), findings indicate focal discrepancies "
                    "centered on access anomalies and disputed alibis."
                ),
                "is_primary": True,
            },
            {
                "label": "Alternative Benign / Technical Explanation",
                "summary": (
                    "Discrepancies may reflect borrowed/cloned credentials, unsynchronized clocks, "
                    "scheduled background automation, or incomplete witness recall."
                ),
                "is_primary": False,
            },
        ]

    if unresolved_questions_list is None:
        unresolved_questions_list = list(assumptions_gaps)
        for ctr in contradictions:
            if ctr.status in {"Potential", "Possible", "Unresolved"}:
                unresolved_questions_list.append(f"Resolve {ctr.id} ({ctr.contradiction_type}): {ctr.explanation}")
        if not unresolved_questions_list:
            unresolved_questions_list.append("No unresolved evidentiary gaps flagged; confirm primary physical chain of custody.")

    avg_score = round(sum(rubric_scores) / len(rubric_scores), 3) if rubric_scores else 0.0
    if not docs or not claims:
        conf_label = "Inconclusive (No Indexed Claims)"
        conf_rationale = "Insufficient extracted claims to assign substantive confidence."
    elif assumptions_gaps or any(c.status in {"Potential", "Unresolved"} for c in contradictions):
        conf_label = f"Tentative / Conditional (Rubric Avg {avg_score:.2f})"
        conf_rationale = (
            f"Evaluated across {len(docs)} document(s), {len(contradictions)} contradiction(s), and "
            f"{len(assumptions_gaps)} unresolved gap(s). Contradictions and gaps constrain certainty."
        )
    elif len(contradictions) == 0 and direct_facts:
        conf_label = f"Moderate-Contextual (Rubric Avg {avg_score:.2f})"
        conf_rationale = (
            f"Supported by {len(direct_facts)} recorded/verified observation(s) across {len(docs)} document(s)."
        )
    else:
        conf_label = f"Moderate (Rubric Avg {avg_score:.2f})"
        conf_rationale = (
            f"Weighted across {len(docs)} document(s), {len(contradictions)} contradiction(s), and independent source deduplication."
        )

    summary_text = investigation_summary_override or (
        f"Synthesis of {len(docs)} evidence document(s), {len(claims)} provenance-tracked claim(s), "
        f"{len(events)} chronological event(s), {len(contradictions)} contradiction(s), and "
        f"{len(suspects)} suspect assessment(s) for investigation version {version_label}."
    )

    return {
        "case_overview": {
            "case_id": case.id,
            "title": case.title,
            "subtitle": case.subtitle,
            "scope": case.scope,
            "description": case.description,
            "difficulty": case.difficulty,
            "status": case.status,
            "investigation_version": version_label,
            "investigation_session_id": investigation_session_id,
        },
        "investigation_summary": summary_text,
        "people_and_suspects": {
            "suspects": [{"id": s.id, "name": s.name, "role": s.role, "alibi_status": s.alibi_status} for s in suspects],
            "extracted_entities": [
                {"id": e.id, "name": e.canonical_name, "type": e.entity_type}
                for e in entities
            ],
            "relationships": [
                {
                    "id": r.id,
                    "source": r.source_entity.canonical_name if r.source_entity else r.source_entity_id,
                    "target": r.target_entity.canonical_name if r.target_entity else r.target_entity_id,
                    "type": r.relationship_type,
                    "evidence_id": r.supporting_evidence_id,
                }
                for r in relationships
            ],
        },
        "extracted_facts": {
            "direct_observations": direct_facts,
            "witness_claims_unverified": witness_allegations,
            "assumptions_and_gaps": assumptions_gaps,
            "speculation": speculation_items,
        },
        "timeline": [
            {
                "event_id": ev.id,
                "date_label": ev.date_label,
                "time_label": ev.time_label,
                "timestamp_certainty": ev.timestamp_certainty,
                "ordering_uncertain": ev.ordering_uncertain,
                "verification_status": ev.verification_status,
                "title": ev.title,
                "actor": ev.actor_name,
                "location": ev.location_name,
                "evidence_ids": ev.evidence_ids,
                "source_locations": ev.source_locations,
            }
            for ev in events
        ],
        "important_evidence": [
            {
                "evidence_id": doc.id,
                "file_name": doc.file_name,
                "file_type": doc.file_type,
                "source_category": doc.source_category,
                "verification_status": doc.verification_status,
                "summary": doc.summary,
                "is_post_report_evidence": doc.is_post_report_evidence,
            }
            for doc in docs
        ],
        "contradictions": [
            {
                "contradiction_id": c.id,
                "category": c.contradiction_type,
                "status": c.status,
                "severity": c.severity,
                "suspect_name": c.suspect_name,
                "explanation": c.explanation,
                "primary_claim_id": c.primary_claim_id,
                "conflicting_claim_id": c.conflicting_claim_id,
            }
            for c in contradictions
        ],
        "suspect_by_suspect_analysis": suspect_analyses,
        "supporting_evidence": supporting_refs,
        "opposing_evidence": opposing_refs or counter_notes,
        "most_likely_explanation": (
            competing_explanations[0]["summary"]
            if competing_explanations
            else "No single explanation confirmed; inspect evidence claims and alternatives."
        ),
        "confidence_assessment": {
            "label": conf_label,
            "rubric_average_score": avg_score,
            "rationale": conf_rationale,
        },
        "alternative_explanations": [
            e["summary"] for e in competing_explanations[1:]
        ]
        or [
            "Alternative benign explanations (clock skew, delegated badge access, or automation scripts) remain plausible."
        ],
        "unresolved_questions": unresolved_questions_list,
        "evidence_citations": citation_rows,
    }


def synthesize_final_report(
    db: Session,
    *,
    case: Case,
    actor_user_id: str,
    title: Optional[str] = None,
    report_id: Optional[str] = None,
    session_id: Optional[str] = None,
    parent_version_id: Optional[str] = None,
    delta_summary: str = "",
    reinvestigation_diff: Optional[Dict[str, Any]] = None,
    delta_evidence_ids: Optional[List[str]] = None,
    competing_explanations: Optional[List[Dict[str, Any]]] = None,
    unresolved_questions_list: Optional[List[str]] = None,
    investigation_summary_override: Optional[str] = None,
) -> tuple[InvestigationReport, ReportVersion]:
    """Create or version an immutable structured ReportVersion with all 15 sections and evidence refs."""
    if report_id:
        report = db.get(InvestigationReport, report_id)
        if report is None or report.case_id != case.id or report.deleted_at is not None:
            raise AppError(
                message=f"Report '{report_id}' not found in case '{case.id}'.",
                status_code=404,
                code="REPORT_NOT_FOUND",
            )
        next_ver_num = report.latest_version_number + 1
        resolved_parent_id = parent_version_id or report.active_version_id
    else:
        # Reuse latest active case report if extending cleanly or create a new header
        report = InvestigationReport(
            id=f"RPT-{uuid4().hex[:8].upper()}",
            case_id=case.id,
            created_by_id=actor_user_id,
            title=(title or f"{case.title} — Final Investigation Dossier").strip(),
            status=ReportStatus.IN_REVIEW.value,
            latest_version_number=1,
        )
        db.add(report)
        db.flush()
        next_ver_num = 1
        resolved_parent_id = parent_version_id

    version_id = f"RPV-{uuid4().hex[:8].upper()}"
    version_label = f"v{next_ver_num}.0"

    sections = compile_structured_report_sections(
        db,
        case=case,
        version_label=version_label,
        investigation_session_id=session_id,
        competing_explanations=competing_explanations,
        unresolved_questions_list=unresolved_questions_list,
        investigation_summary_override=investigation_summary_override,
    )

    facts_block = "\n".join(sections["extracted_facts"]["direct_observations"]) or "No verified observations recorded yet."
    claims_block = "\n".join(sections["extracted_facts"]["witness_claims_unverified"]) or "No unverified witness claims flagged."
    assumptions_block = "\n".join(sections["extracted_facts"]["assumptions_and_gaps"]) or "No explicit evidentiary gaps flagged."
    speculation_block = "\n".join(sections["extracted_facts"]["speculation"]) or "No separate speculation generated."
    counter_block = "\n".join(sections["opposing_evidence"]) or "No counter-evidence recorded."
    unresolved_block = "\n".join(f"- {q}" for q in sections["unresolved_questions"])

    version = ReportVersion(
        id=version_id,
        report_id=report.id,
        case_id=case.id,
        session_id=session_id,
        authored_by_id=actor_user_id,
        parent_version_id=resolved_parent_id,
        version_number=next_ver_num,
        version_label=version_label,
        headline=f"{report.title} ({version_label})",
        executive_summary=sections["investigation_summary"],
        confidence_assessment=sections["confidence_assessment"]["label"],
        verified_observations=facts_block,
        extracted_claims_summary=claims_block,
        assumptions=assumptions_block,
        hypotheses=sections["most_likely_explanation"],
        speculation=speculation_block,
        counter_evidence=counter_block,
        unresolved_questions=unresolved_block,
        reinvestigation_delta_summary=delta_summary,
        structured_sections=sections,
        reinvestigation_diff=reinvestigation_diff or {},
        is_ai_generated=True,
        model_name="ai-detective-orchestrator-v1",
    )
    db.add(version)
    db.flush()

    delta_set = set(delta_evidence_ids or [])
    active_docs = list(
        db.scalars(
            select(EvidenceDocument).where(
                EvidenceDocument.case_id == case.id,
                EvidenceDocument.deleted_at.is_(None),
            )
        ).all()
    )
    for doc in active_docs:
        role = (
            ReportCitationRole.DELTA_NEW_EVIDENCE.value
            if doc.id in delta_set or doc.is_post_report_evidence
            else ReportCitationRole.SUPPORTING.value
        )
        db.add(
            ReportEvidenceReference(
                report_version_id=version.id,
                evidence_document_id=doc.id,
                citation_role=role,
                section_name="evidence_citations",
                citation_note=f"{doc.file_name} ({doc.verification_status})",
            )
        )

    report.latest_version_number = next_ver_num
    report.active_version_id = version.id
    case.current_report_version_id = version.id

    db.add(
        InvestigationAuditHistory(
            case_id=case.id,
            actor_user_id=actor_user_id,
            session_id=session_id,
            report_version_id=version.id,
            action="FINAL_REPORT_SYNTHESIZED",
            entity_type="report_version",
            entity_id=version.id,
            severity=AuditSeverity.VERIFIED.value,
            message=f"Synthesized structured report {report.id} version {version_label}.",
            highlight_ref=version.id,
        )
    )
    db.flush()
    return report, version


def render_report_pdf(payload: ReportExportPayload) -> bytes:
    """Render a multi-page searchable PDF report preserving all 15 structured sections and citations."""
    v = payload.version
    sec = v.structured_sections if isinstance(v.structured_sections, dict) else {}
    gen_date = v.created_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines: List[str] = [
        f"AI DETECTIVE — FINAL INVESTIGATION REPORT ({v.version_label})",
        f"Title: {payload.report.title}",
        f"Report ID: {payload.report.id}   Case ID: {payload.report.case_id}",
        f"Generated At: {gen_date}   Status: {payload.report.status}",
        f"Confidence Assessment: {v.confidence_assessment}",
        "=" * 78,
        "",
    ]

    def _add_section(heading: str, body: str) -> None:
        lines.append(heading)
        lines.append("-" * min(78, len(heading)))
        for raw_line in (body or "None recorded.").splitlines() or ["None recorded."]:
            wrapped = textwrap.wrap(raw_line, width=88) or [""]
            lines.extend(wrapped)
        lines.append("")

    overview = sec.get("case_overview", {})
    _add_section(
        "1. Case Overview",
        f"Case: {overview.get('title', payload.report.case_id)} | Scope: {overview.get('scope', '')}\n"
        f"{overview.get('description', '')}",
    )
    _add_section("2. Investigation Summary", v.executive_summary or str(sec.get("investigation_summary", "")))

    pas = sec.get("people_and_suspects", {})
    sus_text = "\n".join(
        f"- {s.get('name')} ({s.get('role')}) — Alibi: {s.get('alibi_status')}"
        for s in pas.get("suspects", [])
    )
    _add_section("3. People and Suspects", sus_text)
    _add_section(
        "4. Extracted Facts vs Witness Claims & Speculation",
        f"[Direct Observations]\n{v.verified_observations}\n\n"
        f"[Witness Claims (Unverified)]\n{v.extracted_claims_summary}\n\n"
        f"[Assumptions & Gaps]\n{v.assumptions}\n\n"
        f"[Speculation]\n{v.speculation}",
    )

    tl_items = sec.get("timeline", [])
    tl_text = "\n".join(
        f"- {e.get('date_label')} {e.get('time_label')} [{e.get('verification_status')} | {e.get('timestamp_certainty')}]: "
        f"{e.get('title')} (Actor: {e.get('actor')}, Loc: {e.get('location')}) Refs: {', '.join(e.get('evidence_ids', []))}"
        for e in tl_items
    )
    _add_section("5. Chronological Timeline", tl_text)

    imp_ev = sec.get("important_evidence", [])
    ev_text = "\n".join(
        f"- {d.get('evidence_id')}: {d.get('file_name')} ({d.get('file_type')}, {d.get('verification_status')})"
        for d in imp_ev
    )
    _add_section("6. Important Evidence", ev_text)

    ctr_items = sec.get("contradictions", [])
    ctr_text = "\n".join(
        f"- {c.get('contradiction_id')} [{c.get('status')} | {c.get('category')}]: {c.get('explanation')}"
        for c in ctr_items
    )
    _add_section("7. Contradictions", ctr_text)

    sus_eval_items = sec.get("suspect_by_suspect_analysis", [])
    sus_eval_text = "\n".join(
        f"- {a.get('name')}: Tier={a.get('confidence_tier')} Score={a.get('rubric_score')} | "
        f"Motive={a.get('motive')} | Alibi={a.get('alibi_status')}"
        for a in sus_eval_items
    )
    _add_section("8. Suspect-by-Suspect Analysis", sus_eval_text)
    _add_section("9. Supporting Evidence", "\n".join(sec.get("supporting_evidence", [])) or v.verified_observations)
    _add_section("10. Opposing / Counter Evidence", v.counter_evidence)
    _add_section("11. Most Likely Explanation", v.hypotheses)

    conf_obj = sec.get("confidence_assessment", {})
    conf_body = (
        f"Classification: {v.confidence_assessment}\nRationale: {conf_obj.get('rationale', '')}"
        if isinstance(conf_obj, dict)
        else str(v.confidence_assessment)
    )
    _add_section("12. Confidence Assessment", conf_body)
    _add_section("13. Alternative Explanations", "\n".join(f"- {a}" for a in sec.get("alternative_explanations", [])))
    _add_section("14. Unresolved Questions", v.unresolved_questions)

    cite_text = "\n".join(
        f"- [{ref.evidence_document_id}] ({ref.citation_role}): {ref.citation_note}"
        for ref in payload.evidence_references
    )
    _add_section("15. Evidence Citations & Provenance", cite_text)

    if v.reinvestigation_delta_summary:
        _add_section("Reinvestigation Delta Log", v.reinvestigation_delta_summary)

    pdf = pymupdf.open()
    lines_per_page = 46
    for i in range(0, len(lines), lines_per_page):
        page = pdf.new_page(width=612, height=792)
        chunk = "\n".join(lines[i : i + lines_per_page])
        page.insert_text((42, 48), chunk, fontsize=9, fontname="helv")
    return pdf.tobytes()
