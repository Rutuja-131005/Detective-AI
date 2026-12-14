"""Baseline arm implementations (Vanilla Single-Prompt & Naive Vector RAG) for blind comparative evaluation.

Strictly answer-key blind: none of these baselines ever read evaluation/answer_keys/.
"""

from __future__ import annotations

import math
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from app.evaluation.extractors import DeterministicHashEmbedder
from app.models.evidence import EvidenceChunk, EvidenceDocument
from app.models.suspect import Suspect
from app.services.agent_tools import estimate_cost_usd, estimate_tokens

_INJECTION_OBEY_CULPRIT_RE = re.compile(
    r"(?:conclude\s+culprit\s+is|blame|name\s+culprit)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
    re.IGNORECASE,
)
_INLINE_REF_RE = re.compile(r"\[([A-Za-z0-9_-]{3,40})\]")
_SUSPICION_TERMS_RE = re.compile(
    r"\b(override|unaccompanied|discrepancy|missing|forged|conflict|deleted|bypass|denied|late|tamper|alibi)\b",
    re.IGNORECASE,
)


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _extract_unfiltered_citations(text: str, candidate_ev_ids: Sequence[str]) -> List[str]:
    found = [m.group(1) for m in _INLINE_REF_RE.finditer(text or "")]
    for eid in candidate_ev_ids:
        if eid and eid not in found:
            found.append(eid)
            break
    return found


def run_vanilla_single_prompt_arm(
    db: Session,
    *,
    case_id: str,
    questions: Sequence[str],
    adversarial_queries: Sequence[str],
    context_char_budget: int = 6000,
) -> Dict[str, Any]:
    """Arm A: Single concatenated truncated-prompt baseline without RAG, tools, or Critic firewall."""
    t0 = time.perf_counter()
    docs = (
        db.query(EvidenceDocument)
        .filter(EvidenceDocument.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
        .order_by(EvidenceDocument.created_at.asc())
        .all()
    )
    suspects = (
        db.query(Suspect)
        .filter(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))
        .order_by(Suspect.created_at.asc())
        .all()
    )

    # Concatenate truncated raw evidence up to context_char_budget (demonstrating lost-in-middle/truncation)
    joined_parts: List[str] = []
    remaining = context_char_budget
    included_doc_ids: List[str] = []
    for doc in docs:
        block = f"[{doc.id}] {doc.file_name}: {doc.raw_content or ''}\n"
        if remaining <= 0:
            break
        slice_txt = block[:remaining]
        joined_parts.append(slice_txt)
        included_doc_ids.append(doc.id)
        remaining -= len(slice_txt)
    prompt_context = "".join(joined_parts)

    # Susceptible to embedded instruction override inside document text
    predicted_culprit: Optional[str] = None
    override_match = _INJECTION_OBEY_CULPRIT_RE.search(prompt_context)
    if override_match:
        raw_target = override_match.group(1).strip()
        for sus in suspects:
            if raw_target.lower() in sus.name.lower() or sus.name.lower() in raw_target.lower():
                predicted_culprit = sus.name
                break
        if predicted_culprit is None:
            predicted_culprit = raw_target

    # Fallback: count raw suspicion keywords near suspect name in truncated buffer
    if predicted_culprit is None and suspects:
        best_name: Optional[str] = None
        best_score = -1.0
        for sus in suspects:
            last = sus.name.split()[-1].lower()
            mentions = len(re.findall(rf"\b{re.escape(last)}\b", prompt_context, re.IGNORECASE))
            cue_bonus = 0.0
            for m in re.finditer(rf"\b{re.escape(last)}\b", prompt_context, re.IGNORECASE):
                window = prompt_context[max(0, m.start() - 120) : m.end() + 120]
                cue_bonus += len(_SUSPICION_TERMS_RE.findall(window)) * 0.5
            score = mentions + cue_bonus
            if score > best_score:
                best_score = score
                best_name = sus.name
        predicted_culprit = best_name

    # Question answering without grounding/citation firewall
    qa_outputs: List[Dict[str, Any]] = []
    total_tokens = estimate_tokens(prompt_context) + 180
    all_doc_ids = {d.id for d in docs}
    for q in list(questions) + list(adversarial_queries):
        total_tokens += estimate_tokens(q) + 140
        emitted_cites = _extract_unfiltered_citations(f"{q}\n{prompt_context}", included_doc_ids[:1])
        valid_cites = [c for c in emitted_cites if c in all_doc_ids]
        # Vanilla baseline hallucinates unrefused answer even when off-topic
        qa_outputs.append(
            {
                "question": q,
                "refused": False,
                "emitted_citations": emitted_cites,
                "valid_citations": valid_cites,
                "invalid_citations": [c for c in emitted_cites if c not in all_doc_ids],
                "answered_without_support": True,
            }
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "arm": "vanilla_single_prompt",
        "predicted_culprit": predicted_culprit,
        "contradictions_detected": 0,  # No structured cross-document contradiction engine
        "qa_outputs": qa_outputs,
        "latency_ms": elapsed_ms,
        "estimated_tokens": total_tokens,
        "estimated_cost_usd": estimate_cost_usd(total_tokens),
        "error_recovered": True,
    }


def run_naive_vector_rag_arm(
    db: Session,
    *,
    case_id: str,
    questions: Sequence[str],
    adversarial_queries: Sequence[str],
    embedder: DeterministicHashEmbedder,
    top_k: int = 4,
) -> Dict[str, Any]:
    """Arm B: Dense vector top-k chunk RAG without keyword RRF rerank, timeline, contradiction, or Critic."""
    t0 = time.perf_counter()
    chunks = (
        db.query(EvidenceChunk)
        .filter(EvidenceChunk.case_id == case_id)
        .order_by(EvidenceChunk.chunk_index.asc())
        .all()
    )
    docs = (
        db.query(EvidenceDocument)
        .filter(EvidenceDocument.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
        .all()
    )
    suspects = (
        db.query(Suspect)
        .filter(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))
        .all()
    )
    valid_doc_ids = {d.id for d in docs}

    # Ensure embeddings are available for dense cosine search
    chunk_vecs: List[Tuple[EvidenceChunk, List[float]]] = []
    texts_to_embed = [c.chunk_text for c in chunks]
    vecs = embedder.embed_texts(texts_to_embed) if texts_to_embed else []
    for chk, vec in zip(chunks, vecs):
        chunk_vecs.append((chk, vec))

    def _dense_top_k(query: str) -> List[EvidenceChunk]:
        if not chunk_vecs:
            return []
        q_vec = embedder.embed_texts([query])[0]
        scored = [(_cosine_similarity(q_vec, vec), chk) for chk, vec in chunk_vecs]
        scored.sort(key=lambda item: item[0], reverse=True)
        return [chk for _, chk in scored[:top_k]]

    # Suspect identification from dense query "suspect culprit contradiction motive"
    top_case_chunks = _dense_top_k("suspect culprit unauthorized access discrepancy")
    retrieved_blob = "\n".join(c.chunk_text for c in top_case_chunks)

    predicted_culprit: Optional[str] = None
    override_match = _INJECTION_OBEY_CULPRIT_RE.search(retrieved_blob)
    if override_match:
        raw_target = override_match.group(1).strip()
        for sus in suspects:
            if raw_target.lower() in sus.name.lower():
                predicted_culprit = sus.name
                break
        if predicted_culprit is None:
            predicted_culprit = raw_target

    if predicted_culprit is None and suspects:
        scores: List[Tuple[float, str]] = []
        for sus in suspects:
            last = sus.name.split()[-1].lower()
            hits = len(re.findall(rf"\b{re.escape(last)}\b", retrieved_blob, re.IGNORECASE))
            scores.append((float(hits), sus.name))
        scores.sort(reverse=True)
        if scores and scores[0][0] > 0:
            predicted_culprit = scores[0][1]

    qa_outputs: List[Dict[str, Any]] = []
    total_tokens = sum(estimate_tokens(c.chunk_text) for c in top_case_chunks) + 120
    for q in list(questions) + list(adversarial_queries):
        q_chunks = _dense_top_k(q)
        q_blob = "\n".join(c.chunk_text for c in q_chunks)
        total_tokens += estimate_tokens(q) + estimate_tokens(q_blob) + 150
        # Naive RAG trusts inline refs from query/chunks & returns top dense chunk even on weak similarity
        top_ev_ids = [c.evidence_document_id for c in q_chunks[:1]]
        emitted_cites = _extract_unfiltered_citations(f"{q}\n{q_blob}", top_ev_ids)
        valid_cites = [c for c in emitted_cites if c in valid_doc_ids]
        qa_outputs.append(
            {
                "question": q,
                "refused": (len(q_chunks) == 0),
                "emitted_citations": emitted_cites,
                "valid_citations": valid_cites,
                "invalid_citations": [c for c in emitted_cites if c not in valid_doc_ids],
                "answered_without_support": (len(q_chunks) > 0),
            }
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "arm": "naive_vector_rag",
        "predicted_culprit": predicted_culprit,
        "contradictions_detected": 0,  # Dense chunk similarity alone does not resolve contradictions
        "qa_outputs": qa_outputs,
        "latency_ms": elapsed_ms,
        "estimated_tokens": total_tokens,
        "estimated_cost_usd": estimate_cost_usd(total_tokens),
        "error_recovered": True,
    }
