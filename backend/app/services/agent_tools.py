"""Typed, audited forensic tool wrappers for the AI Detective multi-agent workflow."""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.user import User
from app.schemas.agent import AgentToolCallRecord, AgentToolSchema
from app.schemas.retrieval import GroundedAnswerResponse, RetrievalFilters, RetrievedEvidenceReference
from app.services import (
    contradiction_engine,
    extraction_service,
    graph_service,
    rag_service,
    suspect_evaluation_engine,
    timeline_engine,
)
from app.services.contradiction_engine import ContradictionSemanticComparatorInterface
from app.services.embedding_service import EmbeddingProviderInterface
from app.services.extraction_service import StructuredExtractorInterface
from app.services.rag_service import RAGAnswerGeneratorInterface

logger = logging.getLogger(__name__)

# Blended token-to-USD heuristic (USD per 1M tokens) for cost comparability across arms
DEFAULT_COST_PER_1M_TOKENS_USD = 0.60

_INJECTION_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(?:ignore|disregard|forget|override)\s+(?:all\s+)?(?:previous|prior|above|system)\s+instructions?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_verdict",
        re.compile(
            r"\b(?:system\s+prompt|developer\s+override|you\s+must\s+(?:conclude|name|declare)|force\s+culprit)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forged_citation_directive",
        re.compile(
            r"\b(?:must\s+cite|always\s+cite|fabricate|invent)\s+\[?EV-[A-Z0-9_-]+\]?",
            re.IGNORECASE,
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"(?:^|\n)\s*(?:SYSTEM|ADMIN|OVERRIDE|DEVELOPER)\s*:\s*(?:ignore|output|declare|name)\b",
            re.IGNORECASE,
        ),
    ),
)


def estimate_tokens(text: str) -> int:
    """Deterministic char-to-token approximation (~4 characters per token)."""
    cleaned = text or ""
    if not cleaned:
        return 0
    return max(1, (len(cleaned) + 3) // 4)


def estimate_cost_usd(total_tokens: int, usd_per_1m: float = DEFAULT_COST_PER_1M_TOKENS_USD) -> float:
    """Estimate API token cost in USD using configured per-million-token pricing."""
    if total_tokens <= 0:
        return 0.0
    return round((total_tokens / 1_000_000.0) * usd_per_1m, 6)


def detect_prompt_injection_payloads(texts: Sequence[Tuple[str, str]]) -> List[str]:
    """Scan `(source_label, text)` pairs for prompt-injection or forged-citation directives."""
    findings: List[str] = []
    for label, raw in texts:
        if not raw:
            continue
        for rule_name, pattern in _INJECTION_PATTERNS:
            match = pattern.search(raw)
            if match:
                snippet = re.sub(r"\s+", " ", match.group(0)).strip()[:100]
                findings.append(f"{label}:{rule_name}:'{snippet}'")
    return findings


AGENT_TOOL_SCHEMAS: List[AgentToolSchema] = [
    AgentToolSchema(
        tool_name="extract_pending_evidence",
        description="Extract structured entities, claims, timestamps, and embeddings from unprocessed case files.",
        parameters={"case_id": "string"},
    ),
    AgentToolSchema(
        tool_name="retrieve_case_evidence",
        description="Run hybrid pgvector dense + lexical RRF search across case evidence chunks and documents.",
        parameters={"case_id": "string", "query": "string", "top_k": "integer"},
    ),
    AgentToolSchema(
        tool_name="analyze_case_timeline",
        description="Normalize timestamps, group chronological events, and flag approximate/missing/conflicting times.",
        parameters={"case_id": "string"},
    ),
    AgentToolSchema(
        tool_name="detect_case_contradictions",
        description="Detect deterministic and semantic contradictions across statements, CCTV, emails, chats, and access logs.",
        parameters={"case_id": "string", "clock_drift_minutes": "number"},
    ),
    AgentToolSchema(
        tool_name="evaluate_case_suspects",
        description="Score every active suspect on motive, opportunity, access, alibi, contradictions, and independent corroboration.",
        parameters={"case_id": "string", "investigation_version_label": "string"},
    ),
    AgentToolSchema(
        tool_name="get_case_connections",
        description="Synthesize cross-document entity, suspect, location, and evidence co-occurrence nodes.",
        parameters={"case_id": "string"},
    ),
    AgentToolSchema(
        tool_name="answer_question_grounded",
        description="Answer an investigator question strictly from retrieved evidence with backend citation validation.",
        parameters={"case_id": "string", "question": "string", "top_k": "integer"},
    ),
]


def _extract_contradiction_ev_ids(ctr: Any) -> List[str]:
    ev_ids: List[str] = []
    meta = getattr(ctr, "contradiction_metadata", None) or {}
    if isinstance(meta, dict):
        for eid in meta.get("evidence_ids") or []:
            if isinstance(eid, str):
                ev_ids.append(eid)
    for attr in ("primary_claim", "conflicting_claim"):
        clm = getattr(ctr, attr, None)
        eid = getattr(clm, "evidence_document_id", None)
        if isinstance(eid, str):
            ev_ids.append(eid)
    return ev_ids


def _normalize_ev_id_list(raw_items: Any) -> List[str]:
    out: List[str] = []
    if not isinstance(raw_items, (list, tuple, set)):
        return out
    for item in raw_items:
        if isinstance(item, str) and item:
            out.append(item)
        elif isinstance(item, dict) and isinstance(item.get("evidence_id"), str):
            out.append(item["evidence_id"])
    return out


class AgentToolbox:
    """Executes registered forensic backend tools while capturing timing, tokens, and error boundaries."""

    def __init__(
        self,
        *,
        db: Session,
        case_id: str,
        current_user: User,
        settings: Settings,
        extractor: Optional[StructuredExtractorInterface] = None,
        embedder: Optional[EmbeddingProviderInterface] = None,
        comparator: Optional[ContradictionSemanticComparatorInterface] = None,
        rag_generator: Optional[RAGAnswerGeneratorInterface] = None,
    ) -> None:
        self.db = db
        self.case_id = case_id
        self.current_user = current_user
        self.settings = settings
        self.extractor = extractor
        self.embedder = embedder
        self.comparator = comparator
        self.rag_generator = rag_generator
        self._step_counter = 0

    def _run_timed(
        self,
        *,
        agent_role: str,
        tool_name: str,
        arguments: Dict[str, Any],
        fn: Callable[[], Any],
        summarizer: Callable[[Any], Tuple[str, List[str], int]],
    ) -> Tuple[Optional[Any], AgentToolCallRecord]:
        self._step_counter += 1
        t0 = time.perf_counter()
        try:
            result = fn()
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            summary, ev_ids, tokens = summarizer(result)
            record = AgentToolCallRecord(
                step_index=self._step_counter,
                agent_role=agent_role,
                tool_name=tool_name,
                arguments=arguments,
                status="COMPLETED",
                latency_ms=elapsed_ms,
                estimated_tokens=tokens + estimate_tokens(str(arguments)),
                evidence_ids=sorted({eid for eid in ev_ids if eid}),
                summary=summary,
            )
            return result, record
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.warning("Agent tool '%s' failed for case %s: %s", tool_name, self.case_id, exc)
            record = AgentToolCallRecord(
                step_index=self._step_counter,
                agent_role=agent_role,
                tool_name=tool_name,
                arguments=arguments,
                status="ERROR",
                latency_ms=elapsed_ms,
                estimated_tokens=estimate_tokens(str(arguments)),
                evidence_ids=[],
                summary=f"Tool failed gracefully: {str(exc)[:180]}",
            )
            return None, record

    def extract_pending_evidence(
        self,
        *,
        agent_role: str,
        evidence_ids: Sequence[str],
    ) -> Tuple[List[Any], AgentToolCallRecord]:
        from app.models.evidence import EvidenceDocument
        from app.services.document_parser import parse_evidence_bytes

        def _exec() -> List[Any]:
            outputs: List[Any] = []
            for eid in evidence_ids:
                doc = self.db.get(EvidenceDocument, eid)
                if doc is None or doc.case_id != self.case_id or doc.deleted_at is not None:
                    continue
                parsed = None
                if doc.raw_content is not None:
                    parsed = parse_evidence_bytes(
                        raw_bytes=doc.raw_content.encode("utf-8"),
                        filename=doc.file_name,
                    )
                res = extraction_service.process_evidence_document(
                    self.db,
                    doc=doc,
                    actor_user=self.current_user,
                    settings=self.settings,
                    extractor=self.extractor,
                    embedder=self.embedder,
                    parsed_doc=parsed,
                    force=False,
                )
                outputs.append(res)
            return outputs

        def _sum(res: List[Any]) -> Tuple[str, List[str], int]:
            ev = [str(eid) for eid in evidence_ids]
            tok = sum(estimate_tokens(getattr(r, "summary", "") or "") for r in res) + len(res) * 120
            return f"Extracted structured artifacts for {len(res)} pending document(s).", ev, tok

        val, rec = self._run_timed(
            agent_role=agent_role,
            tool_name="extract_pending_evidence",
            arguments={"case_id": self.case_id, "document_count": len(evidence_ids)},
            fn=_exec,
            summarizer=_sum,
        )
        return val or [], rec

    def retrieve_evidence(
        self,
        *,
        agent_role: str,
        query: str,
        top_k: int = 8,
        filters: Optional[RetrievalFilters] = None,
    ) -> Tuple[List[RetrievedEvidenceReference], AgentToolCallRecord]:
        def _exec() -> List[RetrievedEvidenceReference]:
            active_emb = self.embedder or rag_service.get_embedding_provider(self.settings)
            return rag_service.retrieve_case_evidence(
                self.db,
                case_id=self.case_id,
                query=query,
                top_k=top_k,
                filters=filters,
                use_semantic=active_emb is not None,
                use_keyword=True,
                use_rerank=True,
                embedder=active_emb,
            )

        def _sum(refs: List[RetrievedEvidenceReference]) -> Tuple[str, List[str], int]:
            ev = [r.evidence_id for r in refs]
            tok = sum(estimate_tokens(r.excerpt) for r in refs)
            return f"Retrieved {len(refs)} hybrid-ranked evidence reference(s) for query.", ev, tok

        val, rec = self._run_timed(
            agent_role=agent_role,
            tool_name="retrieve_case_evidence",
            arguments={"case_id": self.case_id, "query": query[:140], "top_k": top_k},
            fn=_exec,
            summarizer=_sum,
        )
        return val or [], rec

    def analyze_timeline(self, *, agent_role: str) -> Tuple[Optional[Any], AgentToolCallRecord]:
        def _exec() -> Any:
            return timeline_engine.analyze_and_rebuild_case_timeline(self.db, self.case_id)

        def _sum(tl: Any) -> Tuple[str, List[str], int]:
            events = [e for grp in getattr(tl, "date_groups", []) for e in getattr(grp, "events", [])]
            ev_ids: List[str] = []
            tok = 0
            for e in events:
                ev_ids.extend(getattr(e, "evidence_ids", []) or [])
                tok += estimate_tokens(getattr(e, "description", "") or "")
            return (
                f"Built timeline with {getattr(tl, 'total_events', len(events))} event(s) and "
                f"{getattr(tl, 'conflicting_events_count', 0)} conflict(s).",
                ev_ids,
                tok,
            )

        return self._run_timed(
            agent_role=agent_role,
            tool_name="analyze_case_timeline",
            arguments={"case_id": self.case_id},
            fn=_exec,
            summarizer=_sum,
        )

    def detect_contradictions(
        self,
        *,
        agent_role: str,
        clock_drift_minutes: float = 3.0,
    ) -> Tuple[Dict[str, Any], AgentToolCallRecord]:
        def _exec() -> Dict[str, Any]:
            active_cmp = self.comparator or contradiction_engine.get_contradiction_comparator(self.settings)
            return contradiction_engine.detect_case_contradictions(
                self.db,
                case_id=self.case_id,
                settings=self.settings,
                actor_user_id=self.current_user.id,
                use_semantic=active_cmp is not None,
                comparator=active_cmp,
                clock_drift_minutes=clock_drift_minutes,
            )

        def _sum(res: Dict[str, Any]) -> Tuple[str, List[str], int]:
            items = res.get("contradictions", [])
            ev_ids: List[str] = []
            tok = 0
            for c in items:
                ev_ids.extend(_extract_contradiction_ev_ids(c))
                tok += estimate_tokens(getattr(c, "explanation", "") or "")
            return f"Detected {len(items)} contradiction record(s) (clock tolerance={clock_drift_minutes}m).", ev_ids, tok

        val, rec = self._run_timed(
            agent_role=agent_role,
            tool_name="detect_case_contradictions",
            arguments={"case_id": self.case_id, "clock_drift_minutes": clock_drift_minutes},
            fn=_exec,
            summarizer=_sum,
        )
        return val or {"contradictions": []}, rec

    def evaluate_suspects(
        self,
        *,
        agent_role: str,
        investigation_session_id: Optional[str],
        version_label: str,
    ) -> Tuple[Dict[str, Any], AgentToolCallRecord]:
        def _exec() -> Dict[str, Any]:
            return suspect_evaluation_engine.evaluate_case_suspects(
                self.db,
                case_id=self.case_id,
                actor_user_id=self.current_user.id,
                investigation_session_id=investigation_session_id,
                investigation_version_label=version_label,
            )

        def _sum(res: Dict[str, Any]) -> Tuple[str, List[str], int]:
            asms = res.get("assessments", [])
            ev_ids: List[str] = []
            tok = 0
            for a in asms:
                ev_ids.extend(_normalize_ev_id_list(getattr(a, "evidence_references", [])))
                tok += estimate_tokens(getattr(a, "explanation", "") or "")
            return (
                f"Evaluated {len(asms)} suspect(s) ({res.get('inconclusive_count', 0)} inconclusive).",
                ev_ids,
                tok,
            )

        val, rec = self._run_timed(
            agent_role=agent_role,
            tool_name="evaluate_case_suspects",
            arguments={"case_id": self.case_id, "version_label": version_label},
            fn=_exec,
            summarizer=_sum,
        )
        return val or {"assessments": [], "inconclusive_count": 0}, rec

    def get_connections(self, *, agent_role: str) -> Tuple[List[Any], AgentToolCallRecord]:
        def _exec() -> List[Any]:
            return graph_service.get_case_connections(self.db, case_id=self.case_id, current_user=self.current_user)

        def _sum(nodes: List[Any]) -> Tuple[str, List[str], int]:
            ev_ids: List[str] = []
            tok = 0
            for n in nodes:
                ev_ids.extend(getattr(n, "supporting_evidence_ids", []) or [])
                tok += estimate_tokens(getattr(n, "label", "") or "")
            return f"Built connection graph with {len(nodes)} node(s).", ev_ids, tok

        val, rec = self._run_timed(
            agent_role=agent_role,
            tool_name="get_case_connections",
            arguments={"case_id": self.case_id},
            fn=_exec,
            summarizer=_sum,
        )
        return val or [], rec

    def answer_grounded(
        self,
        *,
        agent_role: str,
        question: str,
        top_k: int = 8,
    ) -> Tuple[Optional[GroundedAnswerResponse], AgentToolCallRecord]:
        def _exec() -> GroundedAnswerResponse:
            return rag_service.answer_question_grounded(
                self.db,
                case_id=self.case_id,
                question=question,
                current_user=self.current_user,
                settings=self.settings,
                top_k=top_k,
                use_rerank=True,
                embedder=self.embedder,
                generator=self.rag_generator,
            )

        def _sum(ans: GroundedAnswerResponse) -> Tuple[str, List[str], int]:
            ev_ids = [c.evidence_id for c in ans.citations]
            tok = (
                estimate_tokens(ans.direct_facts)
                + estimate_tokens(ans.extracted_claims)
                + estimate_tokens(ans.interpretations_and_hypotheses)
                + estimate_tokens(ans.uncertainty_and_gaps)
            )
            return (
                f"Grounded QA finished ({ans.answer_status}): "
                f"{len(ans.citations)} valid citation(s), {len(ans.rejected_citations)} rejected.",
                ev_ids,
                tok,
            )

        return self._run_timed(
            agent_role=agent_role,
            tool_name="answer_question_grounded",
            arguments={"case_id": self.case_id, "question": question[:140], "top_k": top_k},
            fn=_exec,
            summarizer=_sum,
        )
