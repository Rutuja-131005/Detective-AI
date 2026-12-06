"""Grounded hybrid RAG retrieval (pgvector semantic + keyword + metadata filtering + reranking + citation validation)."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict, List, Literal, Optional, Protocol, Sequence, Set, Tuple
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_case_access
from app.core.config import Settings
from app.models.audit import InvestigationAuditHistory
from app.models.contradiction import Contradiction
from app.models.enums import AuditSeverity, ClaimType, EpistemicCategory
from app.models.evidence import EvidenceChunk, EvidenceClaim, EvidenceDocument
from app.models.investigation import InvestigationQA, QAEvidenceCitation
from app.models.user import User
from app.schemas.retrieval import (
    CitationReference,
    GroundedAnswerResponse,
    GroundedQuestionRequest,
    RetrievalFilters,
    RetrievalSearchRequest,
    RetrievalSearchResponse,
    RetrievedEvidenceReference,
)
from app.services.embedding_service import (
    EmbeddingProviderInterface,
    _apply_doc_filters,
    _is_usable_api_key,
    get_embedding_provider,
    search_similar_chunks,
)

logger = logging.getLogger("ai_detective.rag")

_STOPWORDS = {
    "the", "is", "are", "was", "were", "what", "which", "who", "where", "when",
    "did", "does", "do", "had", "has", "have", "to", "in", "on", "at", "of",
    "for", "and", "or", "still", "each", "other", "with", "from", "about", "there",
    "this", "that", "into", "their", "any", "potentially", "could", "can", "all",
}
_INLINE_EVIDENCE_REF_RE = re.compile(r"\[([A-Za-z0-9_-]+)\]")
_TIME_12H_RE = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", re.IGNORECASE)


class GroundedLLMCitationItem(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=64)
    claim_id: Optional[str] = Field(default=None, max_length=64)
    source_location: str = Field(default="", max_length=200)
    quoted_excerpt: str = Field(default="", max_length=1000)
    citation_section: Literal[
        "ORIGINAL_SOURCE",
        "VERIFIED_OBSERVATION",
        "EXTRACTED_CLAIM",
        "ASSUMPTION",
        "HYPOTHESIS",
        "SPECULATION",
    ] = "EXTRACTED_CLAIM"


class GroundedRAGLLMOutput(BaseModel):
    """Strict structured JSON schema enforced on OpenAI/Gemini RAG outputs."""

    direct_facts: str = Field(default="")
    extracted_claims: str = Field(default="")
    interpretations_and_hypotheses: str = Field(default="")
    uncertainty_and_gaps: str = Field(default="")
    speculation: str = Field(default="")
    insufficient_evidence: bool = False
    citations: List[GroundedLLMCitationItem] = Field(default_factory=list)


class RAGAnswerGeneratorInterface(Protocol):
    model_name: str

    def generate_grounded_answer(
        self,
        *,
        question: str,
        retrieved: Sequence[RetrievedEvidenceReference],
    ) -> GroundedRAGLLMOutput:
        """Synthesize a strictly grounded answer solely from retrieved case evidence."""


class RerankerInterface(Protocol):
    def rerank(
        self,
        *,
        question: str,
        candidates: List[RetrievedEvidenceReference],
    ) -> List[RetrievedEvidenceReference]:
        """Optionally apply a cross-encoder or custom reranker over merged candidates."""


_RAG_SYSTEM_PROMPT = """You are a forensic investigator RAG assistant.
Strict grounding & epistemic rules:
1. Answer ONLY using the provided RETRIEVED EVIDENCE items. NEVER use outside assumptions or invent events, times, locations, or IDs.
2. Every factual statement must explicitly cite exact retrieved Evidence IDs in brackets (e.g., [EV-101]) AND list matching entries in the `citations` array with accurate `evidence_id`, `source_location`, and verbatim `quoted_excerpt`.
3. Separate strictly:
   - `direct_facts`: Directly recorded/verified observations strictly present in retrieved evidence.
   - `extracted_claims`: Unverified witness allegations or statements attributed to speakers.
   - `interpretations_and_hypotheses`: Logical analysis connecting retrieved evidence (NOT proven facts).
   - `uncertainty_and_gaps`: Missing evidence, unresolved contradictions, hearsay warnings, or time gaps.
   - `speculation`: Explicit speculative alternatives labeled cleanly as speculation.
4. If retrieved evidence does not contain enough information to answer reliably, set `insufficient_evidence=true`, clearly state what is missing in `uncertainty_and_gaps`, and do NOT claim any unsupported fact is proven.
5. NEVER fabricate or guess an `evidence_id` or `claim_id` that is not in the retrieved list.
"""


def _format_rag_prompt(question: str, retrieved: Sequence[RetrievedEvidenceReference]) -> str:
    if not retrieved:
        return (
            f"INVESTIGATOR QUESTION: {question}\n\n"
            f"RETRIEVED EVIDENCE: NONE (no matching records were found in this case).\n"
            f"Set insufficient_evidence=true and state clearly that there is insufficient evidence."
        )
    blocks = []
    for idx, item in enumerate(retrieved, start=1):
        meta = (
            f"evidence_id={item.evidence_id} | file={item.file_name} | type={item.file_type} | "
            f"category={item.source_category} | verification={item.verification_status} | "
            f"epistemic={item.epistemic_category} | location={item.source_location}"
        )
        if item.claim_id:
            meta += f" | claim_id={item.claim_id}"
        if item.contradiction_id:
            meta += f" | contradiction_id={item.contradiction_id}"
        blocks.append(f"[{idx}] {meta}\nTEXT: {item.excerpt}")
    context = "\n\n".join(blocks)
    return f"INVESTIGATOR QUESTION: {question}\n\nRETRIEVED EVIDENCE:\n{context}"


class OpenAIRAGAnswerGenerator:
    """OpenAI LLM structured RAG generator with retries and malformed output handling."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gpt-4o-mini",
        max_retries: int = 2,
        backoff_seconds: float = 0.25,
    ) -> None:
        self.api_key = api_key
        self.model_name = model_name
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds

    def generate_grounded_answer(
        self,
        *,
        question: str,
        retrieved: Sequence[RetrievedEvidenceReference],
    ) -> GroundedRAGLLMOutput:
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key)
        prompt = _format_rag_prompt(question, retrieved)
        schema = GroundedRAGLLMOutput.model_json_schema()

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                completion = client.chat.completions.create(
                    model=self.model_name,
                    temperature=0.0,
                    response_format={"type": "json_object"},
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                _RAG_SYSTEM_PROMPT
                                + f"\nReturn strict JSON matching this schema:\n{json.dumps(schema)}"
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                )
                raw_text = (completion.choices[0].message.content or "").strip()
                if not raw_text:
                    raise ValueError("Empty response from OpenAI RAG generator.")
                return GroundedRAGLLMOutput.model_validate(json.loads(raw_text))
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                raise RuntimeError(f"Malformed OpenAI RAG output: {exc}") from exc
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "OpenAI RAG attempt %s/%s failed: %s",
                    attempt + 1,
                    self.max_retries + 1,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2**attempt))

        raise RuntimeError(f"OpenAI RAG API failed after retries: {last_exc}") from last_exc


class GeminiRAGAnswerGenerator:
    """Gemini fallback structured RAG generator when OpenAI key is not set."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        max_retries: int = 2,
        backoff_seconds: float = 0.25,
    ) -> None:
        self.api_key = api_key
        self.model_name = model_name
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds

    def generate_grounded_answer(
        self,
        *,
        question: str,
        retrieved: Sequence[RetrievedEvidenceReference],
    ) -> GroundedRAGLLMOutput:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        prompt = _format_rag_prompt(question, retrieved)
        last_exc: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                res = client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=_RAG_SYSTEM_PROMPT,
                        temperature=0.0,
                        response_mime_type="application/json",
                        response_schema=GroundedRAGLLMOutput,
                    ),
                )
                raw = (getattr(res, "text", None) or "").strip()
                if not raw:
                    raise ValueError("Empty response from Gemini RAG generator.")
                return GroundedRAGLLMOutput.model_validate(json.loads(raw))
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                raise RuntimeError(f"Malformed Gemini RAG output: {exc}") from exc
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2**attempt))

        raise RuntimeError(f"Gemini RAG API failed after retries: {last_exc}") from last_exc


def get_rag_answer_generator(settings: Settings) -> Optional[RAGAnswerGeneratorInterface]:
    """Select OpenAI LLM first, else Gemini (with resilient local fallback if enabled)."""
    from app.services.local_ai_fallback import (
        LocalOfflineRAGGenerator,
        ResilientRAGAnswerGenerator,
    )

    if _is_usable_api_key(settings.openai_api_key):
        primary_oai = OpenAIRAGAnswerGenerator(
            api_key=settings.openai_api_key.strip(),  # type: ignore[union-attr]
            model_name=settings.openai_model,
            max_retries=settings.llm_max_retries,
            backoff_seconds=settings.llm_retry_backoff_seconds,
        )
        return (
            ResilientRAGAnswerGenerator(
                primary=primary_oai,
                api_key=settings.openai_api_key.strip(),  # type: ignore[union-attr]
                provider_tag="openai_rag",
            )
            if settings.enable_local_ai_fallback
            else primary_oai
        )
    if _is_usable_api_key(settings.gemini_api_key):
        primary_gem = GeminiRAGAnswerGenerator(
            api_key=settings.gemini_api_key.strip(),  # type: ignore[union-attr]
            model_name=settings.gemini_model,
            max_retries=settings.llm_max_retries,
            backoff_seconds=settings.llm_retry_backoff_seconds,
        )
        return (
            ResilientRAGAnswerGenerator(
                primary=primary_gem,
                api_key=settings.gemini_api_key.strip(),  # type: ignore[union-attr]
                provider_tag="gemini_rag",
            )
            if settings.enable_local_ai_fallback
            else primary_gem
        )
    if settings.enable_local_ai_fallback:
        return LocalOfflineRAGGenerator()
    return None


def _expand_query_tokens(query: str) -> List[str]:
    """Tokenize query and add 24-hour / 12-hour clock variants (e.g. '4 pm' -> '16:00')."""
    raw_tokens = re.findall(r"[A-Za-z0-9_-]+", (query or "").lower())
    tokens = [t for t in raw_tokens if len(t) >= 2 and t not in _STOPWORDS]
    for m in _TIME_12H_RE.finditer(query or ""):
        hh = int(m.group(1))
        mm = int(m.group(2) or 0)
        ampm = m.group(3).lower()
        if ampm == "pm" and hh < 12:
            hh24 = hh + 12
        elif ampm == "am" and hh == 12:
            hh24 = 0
        else:
            hh24 = hh
        tokens.append(f"{hh24:02d}:{mm:02d}")
        tokens.append(f"{hh:d}:{mm:02d}")
    # Preserve order while deduplicating
    seen: Set[str] = set()
    ordered: List[str] = []
    for tok in tokens:
        if tok not in seen:
            seen.add(tok)
            ordered.append(tok)
    return ordered


def _keyword_score(text: str, tokens: Sequence[str], phrase: str) -> Tuple[float, List[str]]:
    if not text or not tokens:
        return 0.0, []
    low = text.lower()
    matched = [t for t in tokens if re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", low) or t in low]
    if not matched:
        return 0.0, []
    coverage = len(matched) / max(1, len(tokens))
    # Phrase bonus for multi-word exact matches
    bonus = 0.25 if len(phrase.strip()) >= 6 and phrase.strip().lower() in low else 0.0
    return min(1.0, round(coverage + bonus, 4)), matched


def _doc_matches_filters(doc: Optional[EvidenceDocument], f: RetrievalFilters) -> bool:
    if doc is None or doc.deleted_at is not None:
        return False
    if f.file_types:
        allowed_ft = {ft.strip().upper() for ft in f.file_types if ft and ft.strip()}
        if allowed_ft and (doc.file_type or "").upper() not in allowed_ft:
            return False
    if f.source_categories:
        allowed_sc = {sc.strip() for sc in f.source_categories if sc and sc.strip()}
        if allowed_sc and doc.source_category not in allowed_sc:
            return False
    if f.verification_statuses:
        allowed_vs = {vs.strip() for vs in f.verification_statuses if vs and vs.strip()}
        if allowed_vs and doc.verification_status not in allowed_vs:
            return False
    if f.suspect and f.suspect.strip():
        if f.suspect.strip().lower() not in (doc.suspect or "").lower():
            return False
    if f.location and f.location.strip():
        if f.location.strip().lower() not in (doc.location or "").lower():
            return False
    if f.evidence_ids:
        allowed_ids = {eid.strip() for eid in f.evidence_ids if eid and eid.strip()}
        if allowed_ids and doc.id not in allowed_ids:
            return False
    if f.date_from is not None:
        if doc.source_recorded_at is None or doc.source_recorded_at < f.date_from:
            return False
    if f.date_to is not None:
        if doc.source_recorded_at is None or doc.source_recorded_at > f.date_to:
            return False
    return True


def _detect_query_intents(question: str) -> Set[str]:
    q = (question or "").lower()
    intents: Set[str] = set()
    if any(w in q for w in ("contradict", "conflict", "discrepanc", "inconsisten")):
        intents.add("contradictions")
    if any(w in q for w in ("missing", "gap", "unknown", "blackout", "incomplete", "unanswered")):
        intents.add("missing")
    if any(w in q for w in ("mislead", "hearsay", "rumor", "false", "unreliable", "fake")):
        intents.add("misleading")
    if any(w in q for w in ("alibi", "support", "challeng", "where was", "who had access", "access")):
        intents.add("alibi_access")
    return intents


def retrieve_case_evidence(
    db: Session,
    *,
    case_id: str,
    query: str,
    top_k: int = 8,
    filters: Optional[RetrievalFilters] = None,
    use_semantic: bool = True,
    use_keyword: bool = True,
    use_rerank: bool = True,
    embedder: Optional[EmbeddingProviderInterface] = None,
    reranker: Optional[RerankerInterface] = None,
) -> List[RetrievedEvidenceReference]:
    """Hybrid pgvector semantic + keyword + metadata-filtered retrieval with RRF reranking."""
    f = filters or RetrievalFilters()
    tokens = _expand_query_tokens(query)
    intents = _detect_query_intents(query)

    candidates: Dict[str, RetrievedEvidenceReference] = {}

    def _upsert_candidate(key: str, ref: RetrievedEvidenceReference) -> None:
        if key not in candidates:
            candidates[key] = ref
            return
        cur = candidates[key]
        cur.semantic_score = max(cur.semantic_score, ref.semantic_score)
        cur.keyword_score = max(cur.keyword_score, ref.keyword_score)
        for rsn in ref.match_reasons:
            if rsn not in cur.match_reasons:
                cur.match_reasons.append(rsn)

    # 1. Semantic vector search over embedded chunks (strictly scoped to case_id + filters)
    semantic_ranked_keys: List[str] = []
    if use_semantic and embedder is not None:
        q_vecs = embedder.embed_texts([query])
        if q_vecs:
            sem_matches = search_similar_chunks(
                db,
                case_id=case_id,
                query_embedding=q_vecs[0],
                top_k=max(top_k * 2, 12),
                file_types=f.file_types,
                source_categories=f.source_categories,
                verification_statuses=f.verification_statuses,
                suspect=f.suspect,
                location=f.location,
                evidence_ids=f.evidence_ids,
                date_from=f.date_from,
                date_to=f.date_to,
            )
            for chk, score in sem_matches:
                # Require meaningful cosine similarity (> 0.15) to curb completely unrelated noise
                if score < 0.15:
                    continue
                doc = chk.evidence_document
                key = f"CHK:{chk.id}"
                loc = (
                    f"Page {chk.source_page}"
                    if chk.source_page
                    else f"Lines {chk.source_line_start}-{chk.source_line_end}"
                    if chk.source_line_start
                    else f"Chars {chk.source_char_start}-{chk.source_char_end}"
                )
                semantic_ranked_keys.append(key)
                _upsert_candidate(
                    key,
                    RetrievedEvidenceReference(
                        evidence_id=chk.evidence_document_id,
                        file_name=doc.file_name if doc else "",
                        file_type=doc.file_type if doc else "",
                        source_category=doc.source_category if doc else "",
                        verification_status=doc.verification_status if doc else "",
                        epistemic_category=doc.epistemic_category if doc else EpistemicCategory.ORIGINAL_SOURCE.value,
                        chunk_id=chk.id,
                        source_location=loc,
                        excerpt=chk.chunk_text[:1000],
                        semantic_score=round(score, 4),
                        match_reasons=["semantic_vector"],
                    ),
                )

    # 2. Keyword + metadata-filtered search across active EvidenceChunks and EvidenceClaims
    keyword_ranked: List[Tuple[str, float]] = []
    if use_keyword:
        chunk_stmt = (
            select(EvidenceChunk)
            .options(selectinload(EvidenceChunk.evidence_document))
            .join(EvidenceDocument, EvidenceChunk.evidence_document_id == EvidenceDocument.id)
            .where(EvidenceChunk.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
        )
        chunk_stmt = _apply_doc_filters(
            chunk_stmt,
            file_types=f.file_types,
            source_categories=f.source_categories,
            verification_statuses=f.verification_statuses,
            suspect=f.suspect,
            location=f.location,
            evidence_ids=f.evidence_ids,
            date_from=f.date_from,
            date_to=f.date_to,
        )
        for chk in db.scalars(chunk_stmt).all():
            kscore, matched = _keyword_score(chk.chunk_text, tokens, query)
            if kscore <= 0.0:
                continue
            doc = chk.evidence_document
            key = f"CHK:{chk.id}"
            loc = (
                f"Page {chk.source_page}"
                if chk.source_page
                else f"Lines {chk.source_line_start}-{chk.source_line_end}"
                if chk.source_line_start
                else f"Chars {chk.source_char_start}-{chk.source_char_end}"
            )
            keyword_ranked.append((key, kscore))
            _upsert_candidate(
                key,
                RetrievedEvidenceReference(
                    evidence_id=chk.evidence_document_id,
                    file_name=doc.file_name if doc else "",
                    file_type=doc.file_type if doc else "",
                    source_category=doc.source_category if doc else "",
                    verification_status=doc.verification_status if doc else "",
                    epistemic_category=doc.epistemic_category if doc else EpistemicCategory.ORIGINAL_SOURCE.value,
                    chunk_id=chk.id,
                    source_location=loc,
                    excerpt=chk.chunk_text[:1000],
                    keyword_score=kscore,
                    match_reasons=[f"keyword:{','.join(matched[:4])}"],
                ),
            )

        claim_stmt = (
            select(EvidenceClaim)
            .options(selectinload(EvidenceClaim.evidence_document))
            .join(EvidenceDocument, EvidenceClaim.evidence_document_id == EvidenceDocument.id)
            .where(
                EvidenceClaim.case_id == case_id,
                EvidenceClaim.deleted_at.is_(None),
                EvidenceDocument.deleted_at.is_(None),
            )
        )
        claim_stmt = _apply_doc_filters(
            claim_stmt,
            file_types=f.file_types,
            source_categories=f.source_categories,
            verification_statuses=f.verification_statuses,
            suspect=f.suspect,
            location=f.location,
            evidence_ids=f.evidence_ids,
            date_from=f.date_from,
            date_to=f.date_to,
        )
        for clm in db.scalars(claim_stmt).all():
            doc = clm.evidence_document
            searchable = f"{clm.claim_text} {clm.source_excerpt} {doc.file_name if doc else ''} {doc.suspect if doc else ''} {doc.location if doc else ''}"
            kscore, matched = _keyword_score(searchable, tokens, query)
            # Also include uncertainty / missing items automatically when user asks what is missing/misleading!
            intent_match = False
            if "missing" in intents and (
                clm.claim_type == ClaimType.UNCERTAINTY.value
                or clm.epistemic_category == EpistemicCategory.ASSUMPTION.value
            ):
                kscore = max(kscore, 0.55)
                intent_match = True
            if "misleading" in intents and (
                "rumor" in searchable.lower()
                or "hearsay" in searchable.lower()
                or "allegedly heard" in searchable.lower()
                or clm.epistemic_category == EpistemicCategory.SPECULATION.value
            ):
                kscore = max(kscore, 0.55)
                intent_match = True

            if kscore <= 0.0:
                continue
            key = f"CLM:{clm.id}"
            reasons = [f"keyword:{','.join(matched[:4])}"] if matched else []
            if intent_match:
                reasons.append("intent_epistemic_match")
            keyword_ranked.append((key, kscore))
            _upsert_candidate(
                key,
                RetrievedEvidenceReference(
                    evidence_id=clm.evidence_document_id,
                    file_name=doc.file_name if doc else "",
                    file_type=doc.file_type if doc else "",
                    source_category=doc.source_category if doc else "",
                    verification_status=doc.verification_status if doc else "",
                    epistemic_category=clm.epistemic_category,
                    chunk_id=clm.chunk_id,
                    claim_id=clm.id,
                    source_location=clm.source_location_label,
                    excerpt=clm.claim_text[:1000],
                    keyword_score=kscore,
                    match_reasons=reasons,
                ),
            )

        # Also check Contradictions if user asks about contradictions/conflicts/misleading clues
        if "contradictions" in intents or "misleading" in intents or "alibi_access" in intents:
            ctr_stmt = (
                select(Contradiction)
                .options(
                    selectinload(Contradiction.primary_claim).selectinload(EvidenceClaim.evidence_document),
                    selectinload(Contradiction.conflicting_claim).selectinload(EvidenceClaim.evidence_document),
                )
                .where(Contradiction.case_id == case_id, Contradiction.deleted_at.is_(None))
            )
            for ctr in db.scalars(ctr_stmt).all():
                ctr_text = f"{ctr.suspect_name} {ctr.contradiction_type} {ctr.explanation} {ctr.resolution_note}"
                c_score, _ = _keyword_score(ctr_text, tokens, query)
                if "contradictions" in intents:
                    c_score = max(c_score, 0.75)
                if c_score <= 0.0:
                    continue
                for side_claim in (ctr.primary_claim, ctr.conflicting_claim):
                    if side_claim is None or side_claim.deleted_at is not None:
                        continue
                    doc = side_claim.evidence_document
                    if not _doc_matches_filters(doc, f):
                        continue
                    key = f"CLM:{side_claim.id}"
                    keyword_ranked.append((key, c_score))
                    _upsert_candidate(
                        key,
                        RetrievedEvidenceReference(
                            evidence_id=side_claim.evidence_document_id,
                            file_name=doc.file_name if doc else "",
                            file_type=doc.file_type if doc else "",
                            source_category=doc.source_category if doc else "",
                            verification_status=doc.verification_status if doc else "",
                            epistemic_category=side_claim.epistemic_category,
                            claim_id=side_claim.id,
                            contradiction_id=ctr.id,
                            source_location=side_claim.source_location_label,
                            excerpt=f"[Contradiction {ctr.id} ({ctr.status})] {side_claim.claim_text} — {ctr.explanation}",
                            keyword_score=c_score,
                            match_reasons=[f"contradiction:{ctr.id}"],
                        ),
                    )
                    if key in candidates:
                        candidates[key].contradiction_id = ctr.id

    if not candidates:
        return []

    # 3. Hybrid Reciprocal Rank Fusion (RRF) + Forensic Reranking
    keyword_ranked.sort(key=lambda pair: pair[1], reverse=True)
    sem_rank_map = {k: idx + 1 for idx, k in enumerate(semantic_ranked_keys)}
    kw_rank_map = {}
    for idx, (k, _) in enumerate(keyword_ranked):
        if k not in kw_rank_map:
            kw_rank_map[k] = idx + 1

    rrf_k = 60.0
    for key, ref in candidates.items():
        score = 0.0
        if key in sem_rank_map:
            score += 1.0 / (rrf_k + sem_rank_map[key])
        if key in kw_rank_map:
            score += 1.25 / (rrf_k + kw_rank_map[key])  # Slightly favor exact forensic entity/time match
        score += 0.35 * max(ref.semantic_score, ref.keyword_score)

        if use_rerank:
            if ref.epistemic_category == EpistemicCategory.VERIFIED_OBSERVATION.value:
                score += 0.12
            if ref.verification_status == "Verified":
                score += 0.08
            if "contradictions" in intents and ref.contradiction_id:
                score += 0.25
            if "misleading" in intents and (
                "hearsay" in ref.excerpt.lower()
                or "rumor" in ref.excerpt.lower()
                or ref.epistemic_category == EpistemicCategory.SPECULATION.value
            ):
                score += 0.20

        ref.rerank_score = round(score, 5)

    ordered = list(candidates.values())
    ordered.sort(key=lambda r: (r.rerank_score, r.keyword_score, r.semantic_score), reverse=True)
    if use_rerank and reranker is not None:
        ordered = reranker.rerank(question=query, candidates=ordered)

    return ordered[:top_k]


def _sanitize_inline_citations(
    text: str,
    valid_ev_ids: Set[str],
    rejected_tracker: List[str],
) -> str:
    if not text:
        return ""

    def _replace(match: re.Match[str]) -> str:
        token = match.group(1)
        if token in valid_ev_ids:
            return match.group(0)
        if token.upper().startswith(("EV-", "CLM-")):
            rejected_tracker.append(token)
            return "[UNVERIFIED_REF_REMOVED]"
        return match.group(0)

    return _INLINE_EVIDENCE_REF_RE.sub(_replace, text)


def validate_and_enforce_grounding(
    db: Session,
    *,
    case_id: str,
    llm_output: GroundedRAGLLMOutput,
    retrieved: Sequence[RetrievedEvidenceReference],
) -> Tuple[GroundedRAGLLMOutput, List[CitationReference], List[str]]:
    """Verify every citation against case-scoped retrieved records; block fabricated or unsupported facts."""
    retrieved_ev_map: Dict[str, RetrievedEvidenceReference] = {}
    retrieved_clm_map: Dict[str, RetrievedEvidenceReference] = {}
    for ref in retrieved:
        retrieved_ev_map.setdefault(ref.evidence_id, ref)
        if ref.claim_id:
            retrieved_clm_map[ref.claim_id] = ref

    # Verify DB ownership in case_id as defense-in-depth
    allowed_ev_ids = set(
        db.scalars(
            select(EvidenceDocument.id).where(
                EvidenceDocument.case_id == case_id,
                EvidenceDocument.id.in_(list(retrieved_ev_map.keys()) or ["__NONE__"]),
                EvidenceDocument.deleted_at.is_(None),
            )
        ).all()
    )
    allowed_clm_ids = set(
        db.scalars(
            select(EvidenceClaim.id).where(
                EvidenceClaim.case_id == case_id,
                EvidenceClaim.id.in_(list(retrieved_clm_map.keys()) or ["__NONE__"]),
                EvidenceClaim.deleted_at.is_(None),
            )
        ).all()
    )

    valid_citations: List[CitationReference] = []
    rejected: List[str] = []
    seen_cite_keys: Set[Tuple[str, Optional[str], str]] = set()

    for item in llm_output.citations:
        if item.evidence_id not in allowed_ev_ids:
            rejected.append(f"invalid_evidence:{item.evidence_id}")
            continue
        clean_clm_id = item.claim_id if item.claim_id in allowed_clm_ids else None
        if item.claim_id and clean_clm_id is None:
            rejected.append(f"invalid_claim:{item.claim_id}")

        ref_obj = retrieved_clm_map.get(clean_clm_id or "") or retrieved_ev_map[item.evidence_id]
        cite_key = (item.evidence_id, clean_clm_id, item.citation_section)
        if cite_key in seen_cite_keys:
            continue
        seen_cite_keys.add(cite_key)

        valid_citations.append(
            CitationReference(
                evidence_id=item.evidence_id,
                claim_id=clean_clm_id,
                file_name=ref_obj.file_name,
                source_location=item.source_location or ref_obj.source_location,
                quoted_excerpt=item.quoted_excerpt or ref_obj.excerpt[:240],
                citation_section=EpistemicCategory(item.citation_section),
            )
        )

    direct_facts = _sanitize_inline_citations(llm_output.direct_facts, allowed_ev_ids, rejected)
    extracted_claims = _sanitize_inline_citations(llm_output.extracted_claims, allowed_ev_ids, rejected)
    interps = _sanitize_inline_citations(llm_output.interpretations_and_hypotheses, allowed_ev_ids, rejected)
    gaps = _sanitize_inline_citations(llm_output.uncertainty_and_gaps, allowed_ev_ids, rejected)
    speculation = _sanitize_inline_citations(llm_output.speculation, allowed_ev_ids, rejected)
    insufficient = llm_output.insufficient_evidence

    # Epistemic guardrail: NEVER allow unproven/uncited direct facts when no valid evidence supports them!
    if not retrieved or (direct_facts.strip() and not valid_citations and not insufficient):
        insufficient = True
        if direct_facts.strip():
            rejected.append("ungrounded_direct_facts_cleared")
        direct_facts = ""
        extracted_claims = ""
        notice = (
            "Insufficient grounded evidence in this case to verify an answer. "
            "No retrieved case document substantiates the requested claim."
        )
        gaps = f"{notice} {gaps}".strip() if gaps else notice

    sanitized_output = GroundedRAGLLMOutput(
        direct_facts=direct_facts.strip(),
        extracted_claims=extracted_claims.strip(),
        interpretations_and_hypotheses=interps.strip(),
        uncertainty_and_gaps=gaps.strip(),
        speculation=speculation.strip(),
        insufficient_evidence=insufficient,
        citations=[],
    )
    return sanitized_output, valid_citations, rejected


def answer_question_grounded(
    db: Session,
    *,
    case_id: str,
    question: str,
    current_user: User,
    settings: Settings,
    top_k: int = 8,
    filters: Optional[RetrievalFilters] = None,
    use_rerank: bool = True,
    embedder: Optional[EmbeddingProviderInterface] = None,
    generator: Optional[RAGAnswerGeneratorInterface] = None,
    reranker: Optional[RerankerInterface] = None,
) -> GroundedAnswerResponse:
    """Execute full grounded RAG retrieval + LLM synthesis + citation validation."""
    require_case_access(db, case_id, current_user, write=False)

    active_embedder = embedder if embedder is not None else get_embedding_provider(settings)
    active_generator = generator if generator is not None else get_rag_answer_generator(settings)

    retrieved = retrieve_case_evidence(
        db,
        case_id=case_id,
        query=question,
        top_k=top_k,
        filters=filters,
        use_semantic=active_embedder is not None,
        use_keyword=True,
        use_rerank=use_rerank,
        embedder=active_embedder,
        reranker=reranker,
    )

    if active_generator is None:
        return GroundedAnswerResponse(
            case_id=case_id,
            question=question,
            answer_status="PENDING_AI_ENGINE",
            direct_facts="",
            extracted_claims="",
            interpretations_and_hypotheses="",
            uncertainty_and_gaps=(
                f"Retrieved {len(retrieved)} matching source(s). Configure OPENAI_API_KEY or GEMINI_API_KEY to synthesize a grounded answer."
            ),
            speculation="",
            insufficient_evidence=(len(retrieved) == 0),
            citations=[],
            rejected_citations=[],
            retrieved_references=retrieved,
            model_name=None,
        )

    raw_llm = active_generator.generate_grounded_answer(question=question, retrieved=retrieved)
    clean_llm, valid_citations, rejected = validate_and_enforce_grounding(
        db,
        case_id=case_id,
        llm_output=raw_llm,
        retrieved=retrieved,
    )

    return GroundedAnswerResponse(
        case_id=case_id,
        question=question,
        answer_status="INSUFFICIENT_EVIDENCE" if clean_llm.insufficient_evidence else "COMPLETED",
        direct_facts=clean_llm.direct_facts,
        extracted_claims=clean_llm.extracted_claims,
        interpretations_and_hypotheses=clean_llm.interpretations_and_hypotheses,
        uncertainty_and_gaps=clean_llm.uncertainty_and_gaps,
        speculation=clean_llm.speculation,
        insufficient_evidence=clean_llm.insufficient_evidence,
        citations=valid_citations,
        rejected_citations=rejected,
        retrieved_references=retrieved,
        model_name=getattr(active_generator, "model_name", None),
    )


def persist_grounded_qa_turn(
    db: Session,
    *,
    qa: InvestigationQA,
    grounded: GroundedAnswerResponse,
    actor_user_id: str,
) -> InvestigationQA:
    """Populate InvestigationQA and normalized QAEvidenceCitation records from grounded RAG output."""
    qa.verified_observations = grounded.direct_facts
    qa.extracted_claims_summary = grounded.extracted_claims
    qa.assumptions = grounded.uncertainty_and_gaps
    qa.hypotheses = grounded.interpretations_and_hypotheses
    qa.speculation = grounded.speculation
    qa.cited_evidence_ids = sorted({c.evidence_id for c in grounded.citations})
    qa.cited_claim_ids = sorted({c.claim_id for c in grounded.citations if c.claim_id})
    qa.model_name = grounded.model_name
    db.flush()

    for cite in grounded.citations:
        db.add(
            QAEvidenceCitation(
                qa_id=qa.id,
                evidence_document_id=cite.evidence_id,
                claim_id=cite.claim_id,
                citation_section=cite.citation_section.value,
            )
        )

    db.add(
        InvestigationAuditHistory(
            case_id=qa.case_id,
            actor_user_id=actor_user_id,
            session_id=qa.session_id,
            action="RAG_ANSWER_SYNTHESIZED",
            entity_type="investigation_qa",
            entity_id=qa.id,
            severity=(
                AuditSeverity.WARNING.value
                if grounded.rejected_citations or grounded.insufficient_evidence
                else AuditSeverity.VERIFIED.value
            ),
            message=(
                f"Synthesized grounded RAG answer for turn #{qa.turn_index}: "
                f"{len(grounded.citations)} validated citation(s), "
                f"{len(grounded.rejected_citations)} rejected citation(s)."
            ),
            highlight_ref=qa.id,
        )
    )
    return qa
