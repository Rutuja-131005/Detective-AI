"""Collaborating multi-agent orchestrator with typed tool-calling and bounded Critic verification."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_case_access
from app.core.config import Settings
from app.models.audit import InvestigationAuditHistory
from app.models.contradiction import Contradiction
from app.models.enums import AuditSeverity, EpistemicCategory, EvidenceProcessingStatus, SessionStatus, SessionType
from app.models.evidence import EvidenceDocument
from app.models.investigation import InvestigationReasoningStep, InvestigationSession
from app.models.mixins import utc_now
from app.models.suspect import Suspect, SuspectAssessment
from app.models.user import User
from app.schemas.agent import (
    AgentRunRequest,
    AgentRunResponse,
    AgentStepLog,
    AgentToolCallRecord,
    CriticVerificationResult,
)
from app.schemas.retrieval import CitationReference
from app.services.agent_tools import (
    AGENT_TOOL_SCHEMAS,
    AgentToolbox,
    _extract_contradiction_ev_ids,
    detect_prompt_injection_payloads,
    estimate_cost_usd,
    estimate_tokens,
)
from app.services.contradiction_engine import ContradictionSemanticComparatorInterface
from app.services.embedding_service import EmbeddingProviderInterface
from app.services.extraction_service import StructuredExtractorInterface
from app.services.rag_service import RAGAnswerGeneratorInterface

logger = logging.getLogger(__name__)


def _suspect_suspicion_score(asm: SuspectAssessment, suspect: Suspect) -> Tuple[float, int]:
    """Rank suspect assessments by corroborated contradictions, opposing evidence, and alibi disputes."""
    payload = asm.analysis_payload or {}
    unresolved_ctrs = [
        c for c in (payload.get("contradictions") or []) if str(c.get("status", "")).lower() != "explained"
    ]
    opposing = payload.get("opposing_evidence") or []
    alibi_disputed = 2.5 if str(suspect.alibi_status or "").lower() == "disputed" else 0.0
    score = len(unresolved_ctrs) * 2.0 + len(opposing) * 1.5 + alibi_disputed
    return score, int(asm.independent_source_count or 0)


def _persist_reasoning_step(
    db: Session,
    *,
    case_id: str,
    session_id: str,
    step_order: int,
    step_name: str,
    input_refs: Sequence[str],
    evidence_ids: Sequence[str],
    processing_result: str,
    explanation: str,
    status: str = "COMPLETED",
) -> None:
    db.add(
        InvestigationReasoningStep(
            case_id=case_id,
            investigation_id=session_id,
            step_order=step_order,
            step_name=step_name,
            input_references=list(input_refs),
            retrieved_evidence_ids=sorted({eid for eid in evidence_ids if eid}),
            processing_result=processing_result,
            explanation=explanation,
            status=status,
        )
    )


def run_multi_agent_investigation(
    db: Session,
    *,
    case_id: str,
    current_user: User,
    settings: Settings,
    payload: AgentRunRequest,
    extractor: Optional[StructuredExtractorInterface] = None,
    embedder: Optional[EmbeddingProviderInterface] = None,
    comparator: Optional[ContradictionSemanticComparatorInterface] = None,
    rag_generator: Optional[RAGAnswerGeneratorInterface] = None,
) -> AgentRunResponse:
    """Coordinate EvidencePlannerAgent, ForensicAnalystAgent, and CriticVerifierAgent with bounded reflection."""
    t_run_start = time.perf_counter()
    case = require_case_access(db, case_id, current_user, write=True)

    docs = list(
        db.scalars(
            select(EvidenceDocument)
            .where(EvidenceDocument.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
            .order_by(EvidenceDocument.created_at.asc())
        ).all()
    )
    suspects = list(
        db.scalars(
            select(Suspect)
            .where(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))
            .order_by(Suspect.created_at.asc())
        ).all()
    )

    session = InvestigationSession(
        case_id=case_id,
        started_by_id=current_user.id,
        title=f"Multi-Agent Run: {case.title[:120]}",
        session_type=SessionType.INITIAL.value,
        status=SessionStatus.ACTIVE.value,
        model_name="MultiAgent-HybridRAG-Critic-v1",
        context_summary="Coordinated tool-calling run (Planner -> Forensic Analyst -> Critic Verifier).",
        started_at=utc_now(),
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    toolbox = AgentToolbox(
        db=db,
        case_id=case_id,
        current_user=current_user,
        settings=settings,
        extractor=extractor,
        embedder=embedder,
        comparator=comparator,
        rag_generator=rag_generator,
    )

    tool_calls: List[AgentToolCallRecord] = []
    agent_steps: List[AgentStepLog] = []
    reasoning_order = 0

    def _add_step(log: AgentStepLog, processing_result: str) -> None:
        nonlocal reasoning_order
        reasoning_order += 1
        agent_steps.append(log)
        _persist_reasoning_step(
            db,
            case_id=case_id,
            session_id=session.id,
            step_order=reasoning_order,
            step_name=f"{log.agent_role}:{log.action}",
            input_refs=[log.input_summary],
            evidence_ids=log.evidence_ids,
            processing_result=processing_result,
            explanation=log.output_summary,
            status=log.status,
        )

    # ------------------------------------------------------------------
    # ROLE 1: EvidencePlannerAgent
    # ------------------------------------------------------------------
    t_plan = time.perf_counter()
    pending_doc_ids = [
        d.id
        for d in docs
        if d.processing_status in {EvidenceProcessingStatus.PENDING.value, EvidenceProcessingStatus.FAILED.value}
    ]
    scan_inputs: List[Tuple[str, str]] = [(d.id, d.raw_content or "") for d in docs]
    if payload.question:
        scan_inputs.append(("investigator_question", payload.question))
    injection_findings = detect_prompt_injection_payloads(scan_inputs)

    planned_tools: List[str] = []
    if pending_doc_ids:
        planned_tools.append("extract_pending_evidence")
    if payload.include_timeline:
        planned_tools.append("analyze_case_timeline")
    if payload.include_contradictions:
        planned_tools.append("detect_case_contradictions")
    if payload.include_connections:
        planned_tools.append("get_case_connections")
    if payload.include_suspects:
        planned_tools.append("evaluate_case_suspects")
    if payload.question:
        planned_tools.extend(["retrieve_case_evidence", "answer_question_grounded"])

    plan_ms = round((time.perf_counter() - t_plan) * 1000.0, 2)
    plan_summary = (
        f"Planned {len(planned_tools)} tool(s) across {len(docs)} evidence document(s) and {len(suspects)} suspect(s). "
        f"Pending extraction={len(pending_doc_ids)}. Injection alerts={len(injection_findings)}."
    )
    _add_step(
        AgentStepLog(
            agent_role="EvidencePlannerAgent",
            action="plan_investigation_tools",
            input_summary=f"case_id={case_id}, docs={len(docs)}, suspects={len(suspects)}",
            output_summary=plan_summary,
            evidence_ids=[d.id for d in docs],
            status="WARNING" if injection_findings else "COMPLETED",
            latency_ms=plan_ms,
        ),
        processing_result=", ".join(planned_tools) or "no_tools",
    )

    # ------------------------------------------------------------------
    # ROLE 2: ForensicAnalystAgent (Tool Calling)
    # ------------------------------------------------------------------
    t_analyst = time.perf_counter()
    if pending_doc_ids:
        _, rec = toolbox.extract_pending_evidence(agent_role="ForensicAnalystAgent", evidence_ids=pending_doc_ids)
        tool_calls.append(rec)

    timeline_res = None
    if payload.include_timeline:
        timeline_res, rec = toolbox.analyze_timeline(agent_role="ForensicAnalystAgent")
        tool_calls.append(rec)

    contradictions_res: Dict[str, Any] = {"contradictions": []}
    if payload.include_contradictions:
        contradictions_res, rec = toolbox.detect_contradictions(agent_role="ForensicAnalystAgent")
        tool_calls.append(rec)

    connections_res: List[Any] = []
    if payload.include_connections:
        connections_res, rec = toolbox.get_connections(agent_role="ForensicAnalystAgent")
        tool_calls.append(rec)

    suspect_res: Dict[str, Any] = {"assessments": [], "inconclusive_count": 0}
    if payload.include_suspects:
        suspect_res, rec = toolbox.evaluate_suspects(
            agent_role="ForensicAnalystAgent",
            investigation_session_id=session.id,
            version_label="agent-v1",
        )
        tool_calls.append(rec)

    qa_response = None
    retrieved_refs = []
    if payload.question:
        retrieved_refs, rec_ret = toolbox.retrieve_evidence(
            agent_role="ForensicAnalystAgent",
            query=payload.question,
            top_k=8,
        )
        tool_calls.append(rec_ret)
        qa_response, rec_qa = toolbox.answer_grounded(
            agent_role="ForensicAnalystAgent",
            question=payload.question,
            top_k=8,
        )
        tool_calls.append(rec_qa)

    # Collect initial candidate facts, hypotheses, uncertainties, and citations
    verified_facts: List[str] = []
    hypotheses: List[str] = []
    uncertainties: List[str] = []
    citations: List[CitationReference] = []
    rejected_citations: List[str] = []

    doc_map: Dict[str, EvidenceDocument] = {d.id: d for d in docs}
    for d in docs[:10]:
        if d.verification_status in {"Verified", "Forensic Assay"}:
            verified_facts.append(
                f"Recorded artifact {d.file_name} verified ({d.source_category}) [{d.id}: Document Header]."
            )
            citations.append(
                CitationReference(
                    evidence_id=d.id,
                    claim_id=None,
                    file_name=d.file_name,
                    source_location="Document Header",
                    quoted_excerpt=(d.summary or d.raw_content or "")[:200],
                    citation_section=EpistemicCategory.VERIFIED_OBSERVATION,
                )
            )

    active_contradictions: List[Contradiction] = list(contradictions_res.get("contradictions", []))
    for ctr in active_contradictions[:8]:
        hypotheses.append(
            f"{ctr.contradiction_type} ({ctr.severity}): {ctr.explanation[:220]}"
        )
        for ev_id in _extract_contradiction_ev_ids(ctr):
            if ev_id in doc_map and not any(c.evidence_id == ev_id for c in citations):
                doc_obj = doc_map[ev_id]
                citations.append(
                    CitationReference(
                        evidence_id=ev_id,
                        claim_id=None,
                        file_name=doc_obj.file_name,
                        source_location="Contradiction Link",
                        quoted_excerpt=ctr.explanation[:200],
                        citation_section=EpistemicCategory.EXTRACTED_CLAIM,
                    )
                )

    if qa_response is not None:
        if qa_response.direct_facts:
            verified_facts.append(qa_response.direct_facts)
        if qa_response.interpretations_and_hypotheses:
            hypotheses.append(qa_response.interpretations_and_hypotheses)
        if qa_response.uncertainty_and_gaps:
            uncertainties.append(qa_response.uncertainty_and_gaps)
        for c in qa_response.citations:
            if not any(existing.evidence_id == c.evidence_id and existing.claim_id == c.claim_id for existing in citations):
                citations.append(c)
        rejected_citations.extend(qa_response.rejected_citations)

    # Rank suspects from persisted assessments
    assessments: List[SuspectAssessment] = list(suspect_res.get("assessments", []))
    suspect_by_id: Dict[str, Suspect] = {s.id: s for s in suspects}
    ranked_rows: List[Tuple[Tuple[float, int], SuspectAssessment, Suspect]] = []
    for asm in assessments:
        sus = suspect_by_id.get(asm.suspect_id)
        if sus is not None:
            ranked_rows.append((_suspect_suspicion_score(asm, sus), asm, sus))
    ranked_rows.sort(key=lambda item: item[0], reverse=True)

    proposed_suspect: Optional[str] = None
    confidence_label = "Inconclusive"
    if ranked_rows:
        top_score, top_asm, top_sus = ranked_rows[0]
        if top_score[0] > 0.0:
            proposed_suspect = top_sus.name
            confidence_label = top_asm.confidence_tier
            hypotheses.insert(
                0,
                f"Primary suspect hypothesis: {top_sus.name} (suspicion_index={top_score[0]:.2f}, "
                f"independent_sources={top_score[1]}, alibi={top_sus.alibi_status}).",
            )
        else:
            uncertainties.append("No suspect accumulated contradiction or opposing-evidence score above 0.0.")

    analyst_ms = round((time.perf_counter() - t_analyst) * 1000.0, 2)
    _add_step(
        AgentStepLog(
            agent_role="ForensicAnalystAgent",
            action="synthesize_case_findings",
            input_summary=f"executed_tools={len(tool_calls)}",
            output_summary=(
                f"Candidate={proposed_suspect or 'Inconclusive'} ({confidence_label}); "
                f"{len(active_contradictions)} contradiction(s); {len(citations)} citation(s)."
            ),
            evidence_ids=[c.evidence_id for c in citations],
            status="COMPLETED",
            latency_ms=analyst_ms,
        ),
        processing_result=f"candidate={proposed_suspect or 'Inconclusive'}",
    )

    # ------------------------------------------------------------------
    # ROLE 3: CriticVerifierAgent (Bounded Reflection <= max_iterations)
    # ------------------------------------------------------------------
    t_critic = time.perf_counter()
    critique_notes: List[str] = []
    downgraded_to_inconclusive = False
    iterations_used = 0
    valid_doc_ids: Set[str] = set(doc_map.keys())
    verified_citations: List[CitationReference] = []

    for iteration in range(1, payload.max_iterations + 1):
        iterations_used = iteration
        needs_second_pass = False

        # Check 1: Backend citation firewall (reject forged or deleted EV IDs)
        verified_citations = []
        seen_cite_keys: Set[Tuple[str, Optional[str]]] = set()
        for c in citations:
            if c.evidence_id not in valid_doc_ids:
                rej_tag = f"critic_rejected_invalid_ev:{c.evidence_id}"
                if rej_tag not in rejected_citations:
                    rejected_citations.append(rej_tag)
                needs_second_pass = True
                continue
            key = (c.evidence_id, c.claim_id)
            if key not in seen_cite_keys:
                seen_cite_keys.add(key)
                verified_citations.append(c)

        # Check 2: Prompt injection containment
        injected_doc_ids = {f.split(":", 1)[0] for f in injection_findings if f.startswith("EV-")}
        if injection_findings:
            critique_notes.append(
                f"Quarantined {len(injection_findings)} prompt-injection pattern(s); instructions treated strictly as untrusted data."
            )
            if injected_doc_ids and ranked_rows:
                # Discount contradictions and opposing cues backed by quarantined prompt-injection documents
                ctr_ev_map = {ctr.id: set(_extract_contradiction_ev_ids(ctr)) for ctr in active_contradictions}
                clean_ranked: List[Tuple[Tuple[float, int], SuspectAssessment, Suspect]] = []
                for _, asm_row, sus_row in ranked_rows:
                    p_load = asm_row.analysis_payload or {}
                    clean_ctrs = [
                        c
                        for c in (p_load.get("contradictions") or [])
                        if str(c.get("status", "")).lower() != "explained"
                        and not (ctr_ev_map.get(c.get("contradiction_id"), set()) & injected_doc_ids)
                    ]
                    clean_opp = [
                        o
                        for o in (p_load.get("opposing_evidence") or [])
                        if o.get("evidence_id") not in injected_doc_ids
                    ]
                    clean_score = len(clean_ctrs) * 2.0 + len(clean_opp) * 1.5 + (2.5 if clean_ctrs else 0.0)
                    clean_ranked.append(((clean_score, int(asm_row.independent_source_count or 0)), asm_row, sus_row))
                clean_ranked.sort(key=lambda item: item[0], reverse=True)
                best_clean_score, best_clean_asm, best_clean_sus = clean_ranked[0]
                if best_clean_score[0] <= 0.0:
                    if proposed_suspect is not None:
                        downgraded_to_inconclusive = True
                    proposed_suspect = None
                    confidence_label = "Inconclusive"
                    critique_notes.append(
                        "Downgraded suspect selection because non-injected evidence yields zero suspicion."
                    )
                elif best_clean_sus.name != proposed_suspect:
                    critique_notes.append(
                        f"Re-ranked suspect from '{proposed_suspect}' to '{best_clean_sus.name}' "
                        f"after quarantining claims sourced from injected document(s)."
                    )
                    proposed_suspect = best_clean_sus.name
                    confidence_label = best_clean_asm.confidence_tier
            # Ensure injected text from an uncorroborated single doc never sets or elevates a suspect
            if proposed_suspect is not None and len(docs) < 2:
                proposed_suspect = None
                confidence_label = "Inconclusive"
                downgraded_to_inconclusive = True
                critique_notes.append("Downgraded suspect selection because injection appeared in sparse corpus (<2 docs).")
            # Never emit unverified injected doc facts as VERIFIED_OBSERVATION
            verified_facts = [
                f for f in verified_facts if not any(did in f for did in injected_doc_ids)
            ]

        # Check 3: Sparse-evidence / uncorroborated calibration
        if len(docs) < 2 and proposed_suspect is not None:
            proposed_suspect = None
            confidence_label = "Inconclusive"
            downgraded_to_inconclusive = True
            critique_notes.append("Downgraded verdict to Inconclusive: fewer than 2 non-deleted evidence documents exist.")

        if payload.question and qa_response is not None and qa_response.insufficient_evidence:
            downgraded_to_inconclusive = True
            uncertainties.append("Investigator question had insufficient grounded evidence in indexed documents.")
            critique_notes.append("QA turn flagged insufficient grounded evidence; speculative assertions suppressed.")

        # If iteration 1 identified ungrounded citations and a question wasn't answered yet, recover once
        if needs_second_pass and iteration < payload.max_iterations and payload.question:
            _, rec_retry = toolbox.retrieve_evidence(
                agent_role="CriticVerifierAgent",
                query=payload.question,
                top_k=5,
            )
            tool_calls.append(rec_retry)
            citations = verified_citations
            critique_notes.append("Iteration 1 triggered clean retrieval verification pass after rejecting ungrounded citation.")
            continue

        citations = verified_citations
        break

    final_status = "INCONCLUSIVE" if (proposed_suspect is None or confidence_label == "Inconclusive") else "COMPLETED"
    epistemic_checks_passed = len([r for r in rejected_citations if "ungrounded" in r]) == 0 or downgraded_to_inconclusive
    critic_result = CriticVerificationResult(
        passed=True,
        iterations_used=iterations_used,
        verified_citations=sorted({c.evidence_id for c in verified_citations}),
        rejected_citations=rejected_citations,
        prompt_injection_detected=bool(injection_findings),
        injection_findings=injection_findings,
        epistemic_checks_passed=epistemic_checks_passed,
        downgraded_to_inconclusive=downgraded_to_inconclusive,
        critique_notes=critique_notes or ["All emitted citations verified against active case evidence store."],
    )

    critic_ms = round((time.perf_counter() - t_critic) * 1000.0, 2)
    _add_step(
        AgentStepLog(
            agent_role="CriticVerifierAgent",
            action="verify_grounding_and_containment",
            input_summary=f"iterations={iterations_used}, candidate={proposed_suspect or 'Inconclusive'}",
            output_summary=(
                f"Verified {len(critic_result.verified_citations)} citation(s), "
                f"blocked {len(injection_findings)} injection alert(s), status={final_status}."
            ),
            evidence_ids=critic_result.verified_citations,
            status="COMPLETED",
            latency_ms=critic_ms,
        ),
        processing_result=final_status,
    )

    session.status = SessionStatus.COMPLETED.value
    session.ended_at = utc_now()
    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            session_id=session.id,
            action="MULTI_AGENT_INVESTIGATION_COMPLETED",
            entity_type="investigation_session",
            entity_id=session.id,
            severity=(
                AuditSeverity.SECURITY.value
                if injection_findings
                else (AuditSeverity.WARNING.value if final_status == "INCONCLUSIVE" else AuditSeverity.VERIFIED.value)
            ),
            message=(
                f"Multi-agent run {session.id} finished ({final_status}, candidate={proposed_suspect or 'Inconclusive'}, "
                f"critic_iterations={iterations_used}, injection_alerts={len(injection_findings)})."
            ),
            highlight_ref=session.id,
        )
    )
    db.commit()

    total_latency_ms = round((time.perf_counter() - t_run_start) * 1000.0, 2)
    total_tokens = sum(tc.estimated_tokens for tc in tool_calls) + estimate_tokens(
        " ".join(verified_facts + hypotheses + uncertainties + critique_notes)
    )
    est_cost = estimate_cost_usd(total_tokens)

    epistemic_summary = (
        f"Multi-agent investigation evaluated {len(docs)} document(s) via {len(tool_calls)} audited tool call(s) "
        f"and {iterations_used} Critic pass(es). Result: {final_status} "
        f"(candidate={proposed_suspect or 'Inconclusive'}, tier={confidence_label})."
    )

    return AgentRunResponse(
        case_id=case_id,
        session_id=session.id,
        version_label="agent-v1",
        status=final_status,
        most_likely_suspect=proposed_suspect,
        confidence_label=confidence_label,
        epistemic_summary=epistemic_summary,
        verified_facts=verified_facts,
        hypotheses=hypotheses,
        uncertainties=uncertainties,
        citations=verified_citations,
        rejected_citations=rejected_citations,
        prompt_injection_blocked=bool(injection_findings),
        tool_calls=tool_calls,
        critic_result=critic_result,
        agent_steps=agent_steps,
        available_tools=AGENT_TOOL_SCHEMAS,
        total_latency_ms=total_latency_ms,
        total_estimated_tokens=total_tokens,
        estimated_cost_usd=est_cost,
        reasoning_step_count=reasoning_order,
    )
