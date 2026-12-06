"""Master Investigation Orchestrator coordinating all AI Detective services with traceable reasoning records and delta reinvestigation."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence, Set
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_case_access
from app.core.config import Settings
from app.models.audit import InvestigationAuditHistory
from app.models.contradiction import Contradiction
from app.models.entity import ClaimEntityMention, EntityRelationship, ExtractedEntity
from app.models.enums import (
    AuditSeverity,
    ClaimType,
    EpistemicCategory,
    SessionStatus,
    SessionType,
)
from app.models.event import Event
from app.models.evidence import EvidenceChunk, EvidenceClaim, EvidenceDocument
from app.models.investigation import (
    InvestigationQA,
    InvestigationReasoningStep,
    InvestigationSession,
)
from app.models.report import InvestigationReport, ReportVersion
from app.models.suspect import Suspect
from app.models.user import User
from app.schemas.investigation import (
    FullInvestigationRunRequest,
    FullInvestigationRunResponse,
    InvestigationReasoningStepRead,
    InvestigationSessionRead,
    ReinvestigationRequest,
    ReinvestigationResponse,
)
from app.services.contradiction_engine import (
    ContradictionSemanticComparatorInterface,
    detect_case_contradictions,
)
from app.services.embedding_service import EmbeddingProviderInterface, get_embedding_provider, search_similar_chunks
from app.services.extraction_service import (
    StructuredExtractorInterface,
    process_evidence_document,
)
from app.services.rag_service import (
    RAGAnswerGeneratorInterface,
    answer_question_grounded,
    persist_grounded_qa_turn,
)
from app.services.report_generator_service import synthesize_final_report
from app.services.suspect_evaluation_engine import evaluate_case_suspects
from app.services.timeline_engine import analyze_and_rebuild_case_timeline

logger = logging.getLogger("ai_detective.orchestrator")


def _record_step(
    db: Session,
    *,
    case_id: str,
    session_id: str,
    step_order: int,
    step_name: str,
    input_references: Sequence[str],
    retrieved_evidence_ids: Sequence[str],
    processing_result: str,
    explanation: str,
    status: str = "COMPLETED",
) -> InvestigationReasoningStep:
    step = InvestigationReasoningStep(
        id=f"RST-{uuid4().hex[:6].upper()}",
        case_id=case_id,
        investigation_id=session_id,
        step_order=step_order,
        step_name=step_name,
        input_references=list(input_references),
        retrieved_evidence_ids=list(dict.fromkeys(retrieved_evidence_ids)),
        processing_result=processing_result[:4000],
        explanation=explanation[:4000],
        status=status,
    )
    db.add(step)
    db.flush()
    return step


def _retrieve_connected_evidence(db: Session, case_id: str) -> Dict[str, Any]:
    """Traverse EntityRelationship & ClaimEntityMention to link cross-document evidence."""
    rels = list(
        db.scalars(
            select(EntityRelationship)
            .where(EntityRelationship.case_id == case_id, EntityRelationship.deleted_at.is_(None))
        ).all()
    )
    mentions = list(
        db.scalars(
            select(ClaimEntityMention)
            .options(selectinload(ClaimEntityMention.claim), selectinload(ClaimEntityMention.entity))
            .join(EvidenceClaim, ClaimEntityMention.claim_id == EvidenceClaim.id)
            .where(EvidenceClaim.case_id == case_id, EvidenceClaim.deleted_at.is_(None))
        ).all()
    )
    entity_to_docs: Dict[str, Set[str]] = {}
    for m in mentions:
        if m.claim is not None:
            entity_to_docs.setdefault(m.entity_id, set()).add(m.claim.evidence_document_id)

    cross_doc_links: List[str] = []
    for r in rels:
        if r.supporting_evidence_id:
            cross_doc_links.append(r.supporting_evidence_id)
    for eid, doc_ids in entity_to_docs.items():
        if len(doc_ids) >= 2:
            cross_doc_links.extend(sorted(doc_ids))

    return {
        "relationship_count": len(rels),
        "shared_entity_bridges": sum(1 for dset in entity_to_docs.values() if len(dset) >= 2),
        "connected_evidence_ids": sorted(set(cross_doc_links)),
    }


def _evaluate_competing_explanations(
    *,
    docs_count: int,
    contradictions: Sequence[Contradiction],
    assessments: Sequence[Any],
    unresolved_count: int,
) -> List[Dict[str, Any]]:
    disputed_alibis = [a for a in assessments if a.alibi_consistency == "Disputed"]
    inconclusive_list = [a for a in assessments if a.assessment_status == "Inconclusive"]

    explanations = [
        {
            "label": "Primary Evidence-Supported Hypothesis",
            "summary": (
                f"Across {docs_count} indexed evidence file(s), {len(disputed_alibis)} suspect alibi dispute(s) "
                f"and {len(contradictions)} contradiction(s) align with potential unauthorized access or timeline discrepancy."
                if contradictions or disputed_alibis
                else f"Available {docs_count} evidence record(s) show no unresolved contradictions; evidence remains neutral or consistent."
            ),
            "confidence_caveat": (
                f"{len(inconclusive_list)} suspect(s) remain Inconclusive and {unresolved_count} unresolved question(s) persist."
            ),
        },
        {
            "label": "Alternative Non-Culpable / Technical Explanation",
            "summary": (
                "Apparent conflicts may be explained by delegated/shared credentials, minor unsynchronized device clocks, "
                "automated scheduled tasks, or inaccurate secondhand recollection."
            ),
            "confidence_caveat": "Must rule out before elevating confidence above tentative/contextual tiers.",
        },
    ]
    return explanations


def _collect_unresolved_questions(
    db: Session,
    *,
    case_id: str,
    contradictions: Sequence[Contradiction],
    assessments: Sequence[Any],
) -> List[str]:
    questions: List[str] = []
    uncertainty_claims = list(
        db.scalars(
            select(EvidenceClaim).where(
                EvidenceClaim.case_id == case_id,
                EvidenceClaim.deleted_at.is_(None),
                (EvidenceClaim.claim_type == ClaimType.UNCERTAINTY.value)
                | (EvidenceClaim.epistemic_category == EpistemicCategory.ASSUMPTION.value),
            )
        ).all()
    )
    for uc in uncertainty_claims:
        questions.append(f"{uc.claim_text} [{uc.evidence_document_id}: {uc.source_location_label}]")

    for ctr in contradictions:
        if ctr.status in {"Potential", "Possible", "Unresolved"}:
            questions.append(f"Resolve {ctr.id} ({ctr.contradiction_type}): {ctr.explanation}")

    for asm in assessments:
        if asm.assessment_status == "Inconclusive":
            questions.append(
                f"Gather independent corroboration for suspect {asm.suspect_id} (currently Inconclusive; "
                f"{asm.independent_source_count} independent source(s))."
            )

    if not questions:
        questions.append("Verify integrity checksums and chain-of-custody logs across remaining case files.")
    return questions[:12]


def run_full_investigation(
    db: Session,
    *,
    case_id: str,
    current_user: User,
    settings: Settings,
    payload: FullInvestigationRunRequest,
    extractor: Optional[StructuredExtractorInterface] = None,
    embedder: Optional[EmbeddingProviderInterface] = None,
    comparator: Optional[ContradictionSemanticComparatorInterface] = None,
) -> FullInvestigationRunResponse:
    """Execute the complete 14-step coordinated AI Detective investigation workflow."""
    # Step 1-2: Receive case ID & retrieve case metadata
    case = require_case_access(db, case_id, current_user, write=True)

    # Determine investigation version counter
    existing_sessions_count = (
        db.query(InvestigationSession)
        .filter(InvestigationSession.case_id == case_id, InvestigationSession.deleted_at.is_(None))
        .count()
    )
    inv_version_label = f"v{existing_sessions_count + 1}.0"

    session = InvestigationSession(
        id=f"SES-{uuid4().hex[:8].upper()}",
        case_id=case_id,
        started_by_id=current_user.id,
        title=payload.title.strip(),
        session_type=SessionType.INITIAL.value,
        status=SessionStatus.ACTIVE.value,
        context_summary=f"Orchestrated full investigation ({inv_version_label}).",
    )
    db.add(session)
    db.commit()

    steps: List[InvestigationReasoningStep] = []
    step_num = 1

    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="RETRIEVE_CASE_METADATA",
            input_references=[case.id],
            retrieved_evidence_ids=[],
            processing_result=f"Loaded case '{case.title}' (difficulty={case.difficulty}, status={case.status}).",
            explanation="Initialized bounded orchestrated session after verifying investigator case access.",
        )
    )
    step_num += 1

    # Step 3: Retrieve suspects
    suspects = list(
        db.scalars(select(Suspect).where(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))).all()
    )
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="RETRIEVE_SUSPECTS",
            input_references=[s.id for s in suspects],
            retrieved_evidence_ids=[],
            processing_result=f"Retrieved {len(suspects)} suspect profile(s).",
            explanation="Loaded registered suspects and entity links for downstream evaluation.",
        )
    )
    step_num += 1

    # Step 4-6: Retrieve evidence, check completeness, and extract missing information
    docs = list(
        db.scalars(
            select(EvidenceDocument).where(EvidenceDocument.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
        ).all()
    )
    incomplete_docs = [d for d in docs if d.processing_status in {"PENDING", "FAILED"}]
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="CHECK_EXTRACTION_COMPLETENESS",
            input_references=[d.id for d in docs],
            retrieved_evidence_ids=[d.id for d in docs],
            processing_result=f"{len(docs)} total docs; {len(incomplete_docs)} pending/failed extraction.",
            explanation="Audited evidence processing statuses prior to timeline and contradiction reasoning.",
        )
    )
    step_num += 1

    processed_now = 0
    for inc_doc in incomplete_docs:
        res = process_evidence_document(
            db,
            doc=inc_doc,
            actor_user=current_user,
            settings=settings,
            extractor=extractor,
            embedder=embedder,
            force=False,
        )
        if res.processing_status == "COMPLETED":
            processed_now += 1
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="EXTRACT_MISSING_STRUCTURED_INFO",
            input_references=[d.id for d in incomplete_docs],
            retrieved_evidence_ids=[d.id for d in incomplete_docs],
            processing_result=f"Processed {processed_now} incomplete document(s).",
            explanation="Invoked structured parser/chunker/extractor for pending evidence without inventing data.",
            status="COMPLETED" if processed_now > 0 or not incomplete_docs else "SKIPPED",
        )
    )
    step_num += 1

    # Step 7: Build or update timeline
    tl_grouped = analyze_and_rebuild_case_timeline(db, case_id)
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="BUILD_CHRONOLOGICAL_TIMELINE",
            input_references=[case_id],
            retrieved_evidence_ids=[d.id for d in docs],
            processing_result=(
                f"Timeline built: {tl_grouped.summary.total_events} events "
                f"({tl_grouped.summary.conflicting_count} conflicting, {tl_grouped.summary.uncertain_ordering_count} uncertain)."
            ),
            explanation="Normalized timestamps to UTC preserving timezones, ranges, missingness, and unorderable ambiguity.",
        )
    )
    step_num += 1

    # Step 8: Detect contradictions
    ctr_res = detect_case_contradictions(
        db,
        case_id=case_id,
        settings=settings,
        actor_user_id=current_user.id,
        use_semantic=payload.use_semantic_contradictions,
        comparator=comparator,
    )
    all_ctrs: List[Contradiction] = ctr_res["contradictions"]
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="DETECT_CONTRADICTIONS",
            input_references=[c.id for c in all_ctrs],
            retrieved_evidence_ids=[d.id for d in docs],
            processing_result=(
                f"{len(all_ctrs)} active contradiction(s) ({ctr_res['newly_flagged']} newly flagged; "
                f"{ctr_res['suppressed_false_positives']} false positives suppressed)."
            ),
            explanation="Applied temporal/spatial/alibi rules with clock-drift and hearsay safeguards.",
        )
    )
    step_num += 1

    # Step 9: Retrieve connected evidence
    conn_summary = _retrieve_connected_evidence(db, case_id)
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="RETRIEVE_CONNECTED_EVIDENCE",
            input_references=[case_id],
            retrieved_evidence_ids=conn_summary["connected_evidence_ids"],
            processing_result=(
                f"{conn_summary['relationship_count']} relationship edge(s), "
                f"{conn_summary['shared_entity_bridges']} cross-document entity bridge(s)."
            ),
            explanation="Linked evidence documents sharing extracted entities, credentials, or relationship edges.",
        )
    )
    step_num += 1

    # Step 10: Analyze each suspect
    sus_eval = evaluate_case_suspects(
        db,
        case_id=case_id,
        actor_user_id=current_user.id,
        investigation_session_id=session.id,
        investigation_version_label=inv_version_label,
    )
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="ANALYZE_SUSPECTS",
            input_references=[s.id for s in suspects],
            retrieved_evidence_ids=[d.id for d in docs],
            processing_result=(
                f"Evaluated {sus_eval['evaluated_count']} suspect(s) ({sus_eval['inconclusive_count']} Inconclusive)."
            ),
            explanation="Scored each suspect across 10 dimensions with duplicate-source collapsing and rubric transparency.",
        )
    )
    step_num += 1

    # Step 11-12: Competing explanations & unresolved questions
    unresolved_questions = _collect_unresolved_questions(
        db,
        case_id=case_id,
        contradictions=all_ctrs,
        assessments=sus_eval["assessments"],
    )
    competing_explanations = _evaluate_competing_explanations(
        docs_count=len(docs),
        contradictions=all_ctrs,
        assessments=sus_eval["assessments"],
        unresolved_count=len(unresolved_questions),
    )
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="EVALUATE_COMPETING_EXPLANATIONS",
            input_references=[c.id for c in all_ctrs],
            retrieved_evidence_ids=[d.id for d in docs],
            processing_result=f"Compiled {len(competing_explanations)} competing explanation(s) and {len(unresolved_questions)} unresolved question(s).",
            explanation="Balanced primary evidence pattern against plausible benign/technical alternatives.",
        )
    )
    step_num += 1

    # Step 13-14: Generate investigation summary, optional report, & save versioned session
    inv_summary = (
        f"Investigation {inv_version_label} reviewed {len(docs)} evidence document(s), "
        f"{tl_grouped.summary.total_events} timeline event(s), {len(all_ctrs)} contradiction(s), "
        f"and {sus_eval['evaluated_count']} suspect profile(s)."
    )
    report_id: Optional[str] = None
    report_version_id: Optional[str] = None
    if payload.generate_report:
        existing_rpt = db.scalar(
            select(InvestigationReport).where(
                InvestigationReport.case_id == case_id,
                InvestigationReport.deleted_at.is_(None),
            )
        )
        rpt, rv = synthesize_final_report(
            db,
            case=case,
            actor_user_id=current_user.id,
            title=payload.report_title or f"{case.title} — Investigation Report",
            report_id=existing_rpt.id if existing_rpt else None,
            session_id=session.id,
            competing_explanations=competing_explanations,
            unresolved_questions_list=unresolved_questions,
            investigation_summary_override=inv_summary,
        )
        report_id = rpt.id
        report_version_id = rv.id
        session.baseline_report_version_id = rv.id

    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_num,
            step_name="SAVE_INVESTIGATION_VERSION",
            input_references=[session.id, report_version_id or ""],
            retrieved_evidence_ids=[d.id for d in docs],
            processing_result=f"Saved session {session.id} ({inv_version_label}), report_version={report_version_id}.",
            explanation="Persisted immutable investigation trace, epistemic sections, and evidence citations.",
        )
    )

    session.status = SessionStatus.COMPLETED.value
    session.extraction_progress = 100 if hasattr(session, "extraction_progress") else None  # safe noop guard
    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            session_id=session.id,
            report_version_id=report_version_id,
            action="FULL_INVESTIGATION_COMPLETED",
            entity_type="investigation_session",
            entity_id=session.id,
            severity=AuditSeverity.VERIFIED.value,
            message=inv_summary,
            highlight_ref=session.id,
        )
    )
    db.commit()
    db.refresh(session)

    return FullInvestigationRunResponse(
        case_id=case_id,
        session=InvestigationSessionRead.model_validate(session),
        investigation_version_label=inv_version_label,
        processed_documents_count=len(docs),
        timeline_events_count=tl_grouped.summary.total_events,
        contradictions_flagged=len(all_ctrs),
        connected_links_count=conn_summary["relationship_count"] + conn_summary["shared_entity_bridges"],
        suspects_evaluated=sus_eval["evaluated_count"],
        competing_explanations=competing_explanations,
        unresolved_questions=unresolved_questions,
        investigation_summary=inv_summary,
        report_id=report_id,
        report_version_id=report_version_id,
        reasoning_steps=[InvestigationReasoningStepRead.model_validate(st) for st in steps],
        message=f"Completed coordinated 14-step investigation {inv_version_label}.",
    )


def run_evidence_reinvestigation(
    db: Session,
    *,
    case_id: str,
    current_user: User,
    settings: Settings,
    payload: ReinvestigationRequest,
    extractor: Optional[StructuredExtractorInterface] = None,
    embedder: Optional[EmbeddingProviderInterface] = None,
    comparator: Optional[ContradictionSemanticComparatorInterface] = None,
) -> ReinvestigationResponse:
    """Execute 10-step post-report reinvestigation preserving earlier conclusions and computing explicit deltas."""
    case = require_case_access(db, case_id, current_user, write=True)

    # Identify baseline report & previous version (NEVER overwrite it!)
    report = (
        db.get(InvestigationReport, payload.report_id)
        if payload.report_id
        else db.scalar(
            select(InvestigationReport)
            .where(InvestigationReport.case_id == case_id, InvestigationReport.deleted_at.is_(None))
            .order_by(InvestigationReport.updated_at.desc())
        )
    )
    if report is None:
        report, prev_version = synthesize_final_report(
            db,
            case=case,
            actor_user_id=current_user.id,
            title=f"{case.title} — Initial Baseline Report",
        )
    else:
        prev_version = (
            db.get(ReportVersion, report.active_version_id)
            if report.active_version_id
            else db.scalar(
                select(ReportVersion)
                .where(ReportVersion.report_id == report.id)
                .order_by(ReportVersion.version_number.desc())
            )
        )

    prev_ver_id = prev_version.id if prev_version else None
    prev_ver_label = prev_version.version_label if prev_version else "v0.0"

    # Snapshot BEFORE state
    before_events_count = db.query(Event).filter(Event.case_id == case_id, Event.deleted_at.is_(None)).count()
    before_ctr_ids = {
        c.id
        for c in db.scalars(select(Contradiction).where(Contradiction.case_id == case_id, Contradiction.deleted_at.is_(None))).all()
    }
    before_suspects = {
        s.id: {"name": s.name, "alibi_status": s.alibi_status, "risk_label": s.risk_label, "tier": s.assessments[0].confidence_tier if s.assessments else "Unassessed"}
        for s in db.scalars(select(Suspect).options(selectinload(Suspect.assessments)).where(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))).all()
    }

    # Resolve new evidence docs
    all_docs = list(
        db.scalars(
            select(EvidenceDocument)
            .where(EvidenceDocument.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
            .order_by(EvidenceDocument.created_at.asc())
        ).all()
    )
    if payload.new_evidence_ids:
        new_docs = [d for d in all_docs if d.id in set(payload.new_evidence_ids)]
    else:
        new_docs = [
            d for d in all_docs
            if d.is_post_report_evidence or (prev_version is not None and d.created_at > prev_version.created_at)
        ]
        if not new_docs and all_docs:
            new_docs = [all_docs[-1]]

    new_doc_ids = [d.id for d in new_docs]
    existing_doc_ids = {d.id for d in all_docs if d.id not in set(new_doc_ids)}

    session = InvestigationSession(
        id=f"SES-{uuid4().hex[:8].upper()}",
        case_id=case_id,
        started_by_id=current_user.id,
        baseline_report_version_id=prev_ver_id,
        title=payload.title.strip(),
        session_type=SessionType.REINVESTIGATION.value,
        status=SessionStatus.ACTIVE.value,
        context_summary=f"Post-report reinvestigation triggered by evidence: {', '.join(new_doc_ids)}.",
    )
    db.add(session)
    db.commit()

    steps: List[InvestigationReasoningStep] = []
    step_order = 1

    # Steps 1-3: Process new document(s), extract claims/events, generate embeddings
    active_embedder = embedder if embedder is not None else get_embedding_provider(settings)
    processed_names: List[str] = []
    for ndoc in new_docs:
        ndoc.is_post_report_evidence = True
        ndoc.introduced_in_session_id = session.id
        ndoc.introduced_in_report_version_id = prev_ver_id
        res = process_evidence_document(
            db,
            doc=ndoc,
            actor_user=current_user,
            settings=settings,
            extractor=extractor,
            embedder=active_embedder,
            force=False,
        )
        processed_names.append(f"{ndoc.id} ({ndoc.file_name}: {res.processing_status})")

    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_order,
            step_name="PROCESS_NEW_EVIDENCE",
            input_references=new_doc_ids,
            retrieved_evidence_ids=new_doc_ids,
            processing_result=f"Processed {len(new_docs)} new evidence doc(s): {'; '.join(processed_names)}.",
            explanation="Parsed, chunked, extracted structured claims/events, and generated embeddings for newly uploaded evidence.",
        )
    )
    step_order += 1

    # Step 4: Identify related existing evidence (vector similarity + shared actors/locations)
    related_existing: Set[str] = set()
    for ndoc in new_docs:
        if ndoc.embedding and active_embedder:
            sim_hits = search_similar_chunks(db, case_id=case_id, query_embedding=ndoc.embedding, top_k=6)
            for chk, score in sim_hits:
                if chk.evidence_document_id in existing_doc_ids and score >= 0.15:
                    related_existing.add(chk.evidence_document_id)
        for edoc in all_docs:
            if edoc.id not in existing_doc_ids:
                continue
            if (ndoc.suspect != "Unidentified" and ndoc.suspect.lower() == edoc.suspect.lower()) or (
                ndoc.location != "Unspecified" and ndoc.location.lower() == edoc.location.lower()
            ):
                related_existing.add(edoc.id)

    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_order,
            step_name="IDENTIFY_RELATED_EXISTING_EVIDENCE",
            input_references=new_doc_ids,
            retrieved_evidence_ids=sorted(related_existing),
            processing_result=f"Linked {len(related_existing)} existing evidence doc(s) related to new evidence.",
            explanation="Matched overlapping suspects, locations, and semantic chunk vectors against prior baseline docs.",
        )
    )
    step_order += 1

    # Step 5: Rebuild affected timeline sections
    tl_grouped = analyze_and_rebuild_case_timeline(db, case_id)
    new_events_added = max(0, tl_grouped.summary.total_events - before_events_count)
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_order,
            step_name="REBUILD_TIMELINE_SECTIONS",
            input_references=new_doc_ids,
            retrieved_evidence_ids=sorted(set(new_doc_ids) | related_existing),
            processing_result=f"Timeline updated: {tl_grouped.summary.total_events} total (+{new_events_added} event(s)).",
            explanation="Re-normalized chronological sequence and timestamp conflict detection with new evidence.",
        )
    )
    step_order += 1

    # Step 6: Detect new contradictions
    ctr_res = detect_case_contradictions(
        db,
        case_id=case_id,
        settings=settings,
        actor_user_id=current_user.id,
        use_semantic=payload.use_semantic_contradictions,
        comparator=comparator,
    )
    after_ctrs: List[Contradiction] = ctr_res["contradictions"]
    new_ctr_objs = [c for c in after_ctrs if c.id not in before_ctr_ids]
    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_order,
            step_name="DETECT_NEW_CONTRADICTIONS",
            input_references=new_doc_ids,
            retrieved_evidence_ids=[c.id for c in new_ctr_objs],
            processing_result=f"Flagged {len(new_ctr_objs)} new contradiction(s) across {len(after_ctrs)} total.",
            explanation="Cross-checked new claims against baseline alibis and existing logs.",
        )
    )
    step_order += 1

    # Step 7: Reassess affected suspects
    next_ver_label = f"v{report.latest_version_number + 1}.0"
    sus_eval = evaluate_case_suspects(
        db,
        case_id=case_id,
        actor_user_id=current_user.id,
        investigation_session_id=session.id,
        investigation_version_label=next_ver_label,
    )
    changed_assessments: List[Dict[str, Any]] = []
    for asm in sus_eval["assessments"]:
        prev = before_suspects.get(asm.suspect_id, {})
        sus_obj = db.get(Suspect, asm.suspect_id)
        if not sus_obj:
            continue
        if (
            prev.get("alibi_status") != sus_obj.alibi_status
            or prev.get("risk_label") != sus_obj.risk_label
            or prev.get("tier") != asm.confidence_tier
        ):
            changed_assessments.append({
                "suspect_id": sus_obj.id,
                "name": sus_obj.name,
                "previous_alibi": prev.get("alibi_status"),
                "new_alibi": sus_obj.alibi_status,
                "previous_tier": prev.get("tier"),
                "new_tier": asm.confidence_tier,
                "caused_by_evidence_ids": new_doc_ids,
            })

    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_order,
            step_name="REASSESS_SUSPECTS",
            input_references=new_doc_ids,
            retrieved_evidence_ids=sorted(set(new_doc_ids) | related_existing),
            processing_result=f"Reassessed {sus_eval['evaluated_count']} suspect(s); {len(changed_assessments)} assessment change(s).",
            explanation="Re-ran multi-factor suspect confidence rubric against updated evidence & contradictions.",
        )
    )
    step_order += 1

    # Step 8-10: Reconsider explanations, build delta diff, generate NEW ReportVersion keeping prior intact
    diff_details = {
        "previous_version_label": prev_ver_label,
        "new_version_label": next_ver_label,
        "caused_by_evidence_ids": new_doc_ids,
        "related_existing_evidence_ids": sorted(related_existing),
        "new_timeline_events_added": new_events_added,
        "new_contradictions": [
            {"id": c.id, "type": c.contradiction_type, "explanation": c.explanation}
            for c in new_ctr_objs
        ],
        "changed_suspect_assessments": changed_assessments,
        "prior_conclusions_preserved": True,
    }
    delta_summary = (
        f"Reinvestigation triggered by new evidence [{', '.join(new_doc_ids)}] against baseline {prev_ver_label}: "
        f"+{new_events_added} timeline event(s), +{len(new_ctr_objs)} new contradiction(s), "
        f"{len(changed_assessments)} suspect assessment shift(s). Prior report version {prev_ver_label} preserved untouched."
    )

    unresolved_q = _collect_unresolved_questions(
        db, case_id=case_id, contradictions=after_ctrs, assessments=sus_eval["assessments"]
    )
    competing = _evaluate_competing_explanations(
        docs_count=len(all_docs),
        contradictions=after_ctrs,
        assessments=sus_eval["assessments"],
        unresolved_count=len(unresolved_q),
    )

    _, new_version = synthesize_final_report(
        db,
        case=case,
        actor_user_id=current_user.id,
        report_id=report.id,
        session_id=session.id,
        parent_version_id=prev_ver_id,
        delta_summary=delta_summary,
        reinvestigation_diff=diff_details,
        delta_evidence_ids=new_doc_ids,
        competing_explanations=competing,
        unresolved_questions_list=unresolved_q,
    )

    steps.append(
        _record_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=step_order,
            step_name="GENERATE_NEW_REPORT_VERSION",
            input_references=[prev_ver_id or "", new_version.id],
            retrieved_evidence_ids=new_doc_ids,
            processing_result=f"Generated {new_version.version_label} (parent={prev_ver_label} preserved).",
            explanation=delta_summary,
        )
    )

    session.status = SessionStatus.COMPLETED.value
    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            session_id=session.id,
            report_version_id=new_version.id,
            action="REINVESTIGATION_COMPLETED",
            entity_type="report_version",
            entity_id=new_version.id,
            severity=AuditSeverity.VERIFIED.value,
            message=delta_summary,
            before_state={"report_version": prev_ver_label},
            after_state={"report_version": new_version.version_label, "diff": diff_details},
            highlight_ref=new_version.id,
        )
    )
    db.commit()
    db.refresh(session)

    return ReinvestigationResponse(
        case_id=case_id,
        session=InvestigationSessionRead.model_validate(session),
        previous_version_id=prev_ver_id,
        previous_version_label=prev_ver_label,
        new_version_id=new_version.id,
        new_version_label=new_version.version_label,
        report_id=report.id,
        new_evidence_ids=new_doc_ids,
        related_existing_evidence_ids=sorted(related_existing),
        delta_summary=delta_summary,
        diff_details=diff_details,
        reasoning_steps=[InvestigationReasoningStepRead.model_validate(st) for st in steps],
        message=delta_summary,
    )
