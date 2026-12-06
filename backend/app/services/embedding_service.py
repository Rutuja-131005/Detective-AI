"""Embedding generation and pgvector/fallback similarity retrieval service."""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime
from typing import List, Optional, Protocol, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.pgvector_support import PGVECTOR_PACKAGE_INSTALLED
from app.models.evidence import EvidenceChunk, EvidenceDocument

logger = logging.getLogger("ai_detective.embeddings")


class EmbeddingServiceError(RuntimeError):
    """Raised when embedding generation fails across configured retries."""


class EmbeddingProviderInterface(Protocol):
    model_name: str
    dimensions: int

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        """Generate dense embedding vectors for the given texts."""


def _normalize_vector(vec: Sequence[float], target_dim: int) -> List[float]:
    values = [float(x) for x in vec[:target_dim]]
    if len(values) < target_dim:
        values.extend([0.0] * (target_dim - len(values)))
    norm = math.sqrt(sum(v * v for v in values))
    if norm > 0:
        return [v / norm for v in values]
    return values


def average_vectors(vectors: Sequence[Sequence[float]], target_dim: int) -> Optional[List[float]]:
    if not vectors:
        return None
    accum = [0.0] * target_dim
    count = 0
    for vec in vectors:
        normed = _normalize_vector(vec, target_dim)
        for i, val in enumerate(normed):
            accum[i] += val
        count += 1
    if count == 0:
        return None
    averaged = [v / count for v in accum]
    return _normalize_vector(averaged, target_dim)


class GeminiEmbeddingProvider:
    """Google GenAI embedding provider with retries and dimension normalization."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "text-embedding-004",
        dimensions: int = 768,
        max_retries: int = 2,
        backoff_seconds: float = 0.25,
    ) -> None:
        self.api_key = api_key
        self.model_name = model_name
        self.dimensions = dimensions
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        if not texts:
            return []

        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        last_exc: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                vectors: List[List[float]] = []
                # Batch cleanly in groups of 16
                for start in range(0, len(texts), 16):
                    batch = list(texts[start : start + 16])
                    res = client.models.embed_content(
                        model=self.model_name,
                        contents=batch,
                        config=types.EmbedContentConfig(output_dimensionality=self.dimensions),
                    )
                    embeddings = getattr(res, "embeddings", None) or []
                    if len(embeddings) != len(batch):
                        raise EmbeddingServiceError(
                            f"Embedding count mismatch: expected {len(batch)}, got {len(embeddings)}."
                        )
                    for item in embeddings:
                        raw_vals = getattr(item, "values", None) or []
                        vectors.append(_normalize_vector(raw_vals, self.dimensions))
                return vectors
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Gemini embedding attempt %s/%s failed: %s",
                    attempt + 1,
                    self.max_retries + 1,
                    exc,
                )
                err_upper = str(exc).upper()
                if any(tok in err_upper for tok in ("API_KEY_INVALID", "PERMISSION_DENIED", "UNAUTHENTICATED", "401", "403")):
                    break
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2**attempt))

        raise EmbeddingServiceError(f"Embedding generation failed: {last_exc}") from last_exc


def _is_usable_api_key(api_key: Optional[str]) -> bool:
    if not api_key:
        return False
    cleaned = api_key.strip()
    if len(cleaned) < 20:
        return False
    upper = cleaned.upper()
    if upper.startswith(("MY_", "YOUR_", "REPLACE_", "PLACEHOLDER", "CHANGE_ME", "TEST_")):
        return False
    return True


class OpenAIEmbeddingProvider:
    """OpenAI embedding provider (text-embedding-3-small / large) with retries and normalization."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "text-embedding-3-small",
        dimensions: int = 768,
        max_retries: int = 2,
        backoff_seconds: float = 0.25,
    ) -> None:
        self.api_key = api_key
        self.model_name = model_name
        self.dimensions = dimensions
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        if not texts:
            return []

        from openai import OpenAI

        client = OpenAI(api_key=self.api_key)
        last_exc: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                vectors: List[List[float]] = []
                for start in range(0, len(texts), 32):
                    batch = list(texts[start : start + 32])
                    kwargs = {"model": self.model_name, "input": batch}
                    if self.model_name.startswith("text-embedding-3-"):
                        kwargs["dimensions"] = self.dimensions
                    res = client.embeddings.create(**kwargs)
                    data_items = sorted(res.data, key=lambda d: d.index)
                    if len(data_items) != len(batch):
                        raise EmbeddingServiceError(
                            f"OpenAI embedding count mismatch: expected {len(batch)}, got {len(data_items)}."
                        )
                    for item in data_items:
                        vectors.append(_normalize_vector(item.embedding, self.dimensions))
                return vectors
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "OpenAI embedding attempt %s/%s failed: %s",
                    attempt + 1,
                    self.max_retries + 1,
                    exc,
                )
                err_upper = str(exc).upper()
                if any(tok in err_upper for tok in ("INVALID_API_KEY", "AUTHENTICATIONERROR", "PERMISSION_DENIED", "401", "403")):
                    break
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2**attempt))

        raise EmbeddingServiceError(f"OpenAI embedding generation failed: {last_exc}") from last_exc


def get_embedding_provider(settings: Settings) -> EmbeddingProviderInterface | None:
    """Return cloud embeddings (with resilient local fallback if enabled) or local hash embedder."""
    from app.services.local_ai_fallback import DeterministicHashEmbedder, ResilientEmbeddingProvider

    if _is_usable_api_key(settings.openai_api_key):
        primary = OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key.strip(),  # type: ignore[union-attr]
            model_name=settings.openai_embedding_model,
            dimensions=settings.embedding_dimensions,
            max_retries=settings.llm_max_retries,
            backoff_seconds=settings.llm_retry_backoff_seconds,
        )
        return (
            ResilientEmbeddingProvider(
                primary=primary,
                api_key=settings.openai_api_key.strip(),  # type: ignore[union-attr]
                provider_tag="openai_embed",
            )
            if settings.enable_local_ai_fallback
            else primary
        )
    if _is_usable_api_key(settings.gemini_api_key):
        primary_gem = GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key.strip(),  # type: ignore[union-attr]
            model_name=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            max_retries=settings.llm_max_retries,
            backoff_seconds=settings.llm_retry_backoff_seconds,
        )
        return (
            ResilientEmbeddingProvider(
                primary=primary_gem,
                api_key=settings.gemini_api_key.strip(),  # type: ignore[union-attr]
                provider_tag="gemini_embed",
            )
            if settings.enable_local_ai_fallback
            else primary_gem
        )
    if settings.enable_local_ai_fallback:
        return DeterministicHashEmbedder()
    return None


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _apply_doc_filters(
    stmt,
    *,
    file_types: Optional[Sequence[str]] = None,
    source_categories: Optional[Sequence[str]] = None,
    verification_statuses: Optional[Sequence[str]] = None,
    suspect: Optional[str] = None,
    location: Optional[str] = None,
    evidence_ids: Optional[Sequence[str]] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
):
    if file_types:
        normalized_ft = [ft.strip().upper() for ft in file_types if ft and ft.strip()]
        if normalized_ft:
            stmt = stmt.where(EvidenceDocument.file_type.in_(normalized_ft))
    if source_categories:
        cleaned_sc = [sc.strip() for sc in source_categories if sc and sc.strip()]
        if cleaned_sc:
            stmt = stmt.where(EvidenceDocument.source_category.in_(cleaned_sc))
    if verification_statuses:
        cleaned_vs = [vs.strip() for vs in verification_statuses if vs and vs.strip()]
        if cleaned_vs:
            stmt = stmt.where(EvidenceDocument.verification_status.in_(cleaned_vs))
    if suspect and suspect.strip():
        stmt = stmt.where(EvidenceDocument.suspect.ilike(f"%{suspect.strip()}%"))
    if location and location.strip():
        stmt = stmt.where(EvidenceDocument.location.ilike(f"%{location.strip()}%"))
    if evidence_ids:
        cleaned_ids = [eid.strip() for eid in evidence_ids if eid and eid.strip()]
        if cleaned_ids:
            stmt = stmt.where(EvidenceDocument.id.in_(cleaned_ids))
    if date_from is not None:
        stmt = stmt.where(
            EvidenceDocument.source_recorded_at.is_not(None),
            EvidenceDocument.source_recorded_at >= date_from,
        )
    if date_to is not None:
        stmt = stmt.where(
            EvidenceDocument.source_recorded_at.is_not(None),
            EvidenceDocument.source_recorded_at <= date_to,
        )
    return stmt


def search_similar_chunks(
    db: Session,
    *,
    case_id: str,
    query_embedding: Sequence[float],
    top_k: int = 5,
    file_types: Optional[Sequence[str]] = None,
    source_categories: Optional[Sequence[str]] = None,
    verification_statuses: Optional[Sequence[str]] = None,
    suspect: Optional[str] = None,
    location: Optional[str] = None,
    evidence_ids: Optional[Sequence[str]] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
) -> List[Tuple[EvidenceChunk, float]]:
    """Retrieve top-K matching chunks strictly scoped to active evidence inside a case."""
    bind = db.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql" and PGVECTOR_PACKAGE_INSTALLED

    if is_pg:
        distance_col = EvidenceChunk.embedding.cosine_distance(list(query_embedding)).label("distance")
        stmt = (
            select(EvidenceChunk, distance_col)
            .join(EvidenceDocument, EvidenceChunk.evidence_document_id == EvidenceDocument.id)
            .where(
                EvidenceChunk.case_id == case_id,
                EvidenceDocument.deleted_at.is_(None),
                EvidenceChunk.embedding.is_not(None),
            )
        )
        stmt = _apply_doc_filters(
            stmt,
            file_types=file_types,
            source_categories=source_categories,
            verification_statuses=verification_statuses,
            suspect=suspect,
            location=location,
            evidence_ids=evidence_ids,
            date_from=date_from,
            date_to=date_to,
        )
        stmt = stmt.order_by(distance_col.asc()).limit(top_k)
        rows = db.execute(stmt).all()
        return [(chunk, max(0.0, 1.0 - float(dist))) for chunk, dist in rows]

    # SQLite / JSON fallback cosine similarity
    stmt = (
        select(EvidenceChunk)
        .join(EvidenceDocument, EvidenceChunk.evidence_document_id == EvidenceDocument.id)
        .where(
            EvidenceChunk.case_id == case_id,
            EvidenceDocument.deleted_at.is_(None),
            EvidenceChunk.embedding.is_not(None),
        )
    )
    stmt = _apply_doc_filters(
        stmt,
        file_types=file_types,
        source_categories=source_categories,
        verification_statuses=verification_statuses,
        suspect=suspect,
        location=location,
        evidence_ids=evidence_ids,
        date_from=date_from,
        date_to=date_to,
    )
    chunks = db.scalars(stmt).all()
    scored: List[Tuple[EvidenceChunk, float]] = []
    for chunk in chunks:
        if isinstance(chunk.embedding, list) and chunk.embedding:
            sim = _cosine_similarity(query_embedding, chunk.embedding)
            scored.append((chunk, sim))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:top_k]
