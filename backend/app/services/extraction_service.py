"""Structured LLM document intelligence pipeline with strict provenance and epistemic separation."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict, List, Literal, Optional, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.audit import InvestigationAuditHistory
from app.models.entity import ClaimEntityMention, EntityRelationship, ExtractedEntity
from app.models.enums import (
    AuditSeverity,
    ClaimType,
    EntityType,
    EpistemicCategory,
    EventSupportRole,
    EventVerificationStatus,
    MentionRole,
    ProvenanceOrigin,
    RelationshipVerificationStatus,
    TimestampCertainty,
)
from app.models.event import Event, EventClaimSupport
from app.models.evidence import EvidenceChunk, EvidenceClaim, EvidenceDocument
from app.models.mixins import utc_now
from app.models.user import User
from app.schemas.evidence import EvidenceProcessingResult
from app.services.chunking_service import ChunkCandidate, build_document_chunks
from app.services.document_parser import ParsedDocument, parse_evidence_bytes
from app.services.embedding_service import (
    EmbeddingProviderInterface,
    EmbeddingServiceError,
    average_vectors,
    get_embedding_provider,
)
from app.services.storage_service import resolve_stored_file_path
from app.services.timeline_engine import normalize_timestamp

logger = logging.getLogger("ai_detective.extraction")

_PAGE_RE = re.compile(r"\bpage\s+(\d+)\b", re.IGNORECASE)
_PARA_RE = re.compile(r"\bpara(?:graph)?\s+(\d+)\b", re.IGNORECASE)
_ROW_RE = re.compile(r"\brow\s+(\d+)\b", re.IGNORECASE)
_LINE_RE = re.compile(r"\blines?\s+(\d+)(?:\s*-\s*(\d+))?\b", re.IGNORECASE)


class ExtractionServiceError(RuntimeError):
    """Raised when structured LLM extraction fails or returns malformed output."""


class ExtractedPersonSchema(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    role_hint: Literal["person", "suspect", "witness"] = "person"
    description: str = Field(default="", max_length=1000)
    source_location: str = Field(default="Unspecified", max_length=200)


class ExtractedLocationSchema(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    source_location: str = Field(default="Unspecified", max_length=200)


class ExtractedObjectSchema(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    object_category: Literal["DEVICE", "BADGE_OR_CREDENTIAL", "DOCUMENT_ARTIFACT", "VEHICLE", "FINANCIAL_ACCOUNT", "OTHER"] = "OTHER"
    description: str = Field(default="", max_length=1000)
    source_location: str = Field(default="Unspecified", max_length=200)


class ExtractedClaimItemSchema(BaseModel):
    claim_text: str = Field(min_length=1, max_length=4000)
    source_excerpt: str = Field(default="", max_length=4000)
    source_location: str = Field(min_length=1, max_length=200)
    claim_type: Literal["WITNESS_CLAIM", "REPORTED_OBSERVATION"] = "REPORTED_OBSERVATION"
    epistemic_category: Literal["EXTRACTED_CLAIM", "ASSUMPTION", "HYPOTHESIS", "SPECULATION"] = "EXTRACTED_CLAIM"
    explicit_statement: str = Field(default="", max_length=2000)
    ai_interpretation: str = Field(default="", max_length=2000)
    unknown_gaps: str = Field(default="", max_length=2000)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    dates_mentioned: List[str] = Field(default_factory=list)
    timestamps_mentioned: List[str] = Field(default_factory=list)
    referenced_entities: List[str] = Field(default_factory=list)


class ExtractedEventSchema(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=4000)
    people_involved: List[str] = Field(default_factory=list)
    location: str = Field(default="Unspecified", max_length=160)
    original_timestamp: Optional[str] = Field(default=None, max_length=160)
    timezone_hint: Optional[str] = Field(default=None, max_length=64)
    timestamp_certainty_hint: Literal["exact", "approximate", "missing", "conflicting"] = "exact"
    is_witness_allegation: bool = False
    source_location: str = Field(min_length=1, max_length=200)
    source_excerpt: str = Field(default="", max_length=2000)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)


class ExtractedRelationshipSchema(BaseModel):
    source_entity: str = Field(min_length=1, max_length=200)
    target_entity: str = Field(min_length=1, max_length=200)
    relationship_type: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=2000)
    source_location: str = Field(min_length=1, max_length=200)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)


class ExtractedUncertaintySchema(BaseModel):
    description: str = Field(min_length=1, max_length=2000)
    epistemic_category: Literal["ASSUMPTION", "SPECULATION"] = "ASSUMPTION"
    source_location: str = Field(default="Document-wide", max_length=200)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class StructuredExtractionPayload(BaseModel):
    """Pydantic contract validated on every structured LLM extraction response."""

    document_summary: str = Field(default="", max_length=4000)
    people: List[ExtractedPersonSchema] = Field(default_factory=list)
    suspects: List[ExtractedPersonSchema] = Field(default_factory=list)
    witnesses: List[ExtractedPersonSchema] = Field(default_factory=list)
    locations: List[ExtractedLocationSchema] = Field(default_factory=list)
    objects: List[ExtractedObjectSchema] = Field(default_factory=list)
    events: List[ExtractedEventSchema] = Field(default_factory=list)
    dates: List[str] = Field(default_factory=list)
    timestamps: List[str] = Field(default_factory=list)
    witness_claims: List[ExtractedClaimItemSchema] = Field(default_factory=list)
    reported_observations: List[ExtractedClaimItemSchema] = Field(default_factory=list)
    relationships: List[ExtractedRelationshipSchema] = Field(default_factory=list)
    uncertainties: List[ExtractedUncertaintySchema] = Field(default_factory=list)


class StructuredExtractorInterface(Protocol):
    model_name: str

    def extract_from_chunk(
        self,
        *,
        chunk_text: str,
        document_name: str,
        file_type: str,
        default_location_label: str,
    ) -> StructuredExtractionPayload:
        """Extract forensic structured data from a single document chunk."""


_EXTRACTION_SYSTEM_PROMPT = """You are a forensic document intelligence extractor for AI Detective.
Strict forensic & epistemic rules:
1. Distinguish rigorously between:
   - What the document EXPLICITLY states (verbatim quote / source_excerpt).
   - What the AI interprets (put strictly in ai_interpretation or ASSUMPTION/SPECULATION).
   - What remains UNKNOWN (list explicitly in uncertainties and unknown_gaps).
2. NEVER invent missing timestamps, dates, names, locations, or facts. If a timestamp is missing or approximate, set original_timestamp to null or the exact phrase ("around 21:15", "early evening") and set timestamp_certainty_hint accordingly.
3. NEVER convert witness statements or allegations into verified facts. Classify them under witness_claims with claim_type='WITNESS_CLAIM' and is_witness_allegation=true on events.
4. Anchor every claim, event, relationship, and entity to the exact source_location tag present in the chunk (e.g. 'Page 2, Para 1', 'Row 4', 'Email Headers', 'Lines 10-14').
"""


class GeminiStructuredExtractor:
    """Google GenAI structured JSON extractor with retries and strict Pydantic validation."""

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

    def extract_from_chunk(
        self,
        *,
        chunk_text: str,
        document_name: str,
        file_type: str,
        default_location_label: str,
    ) -> StructuredExtractionPayload:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        prompt = (
            f"Document: {document_name} (Format: {file_type}, Default Location: {default_location_label})\n\n"
            f"Extract all people, suspects, witnesses, locations, objects, events, dates, timestamps, "
            f"witness_claims, reported_observations, relationships, and uncertainties from the excerpt below.\n\n"
            f"EXCERPT:\n{chunk_text}"
        )

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=_EXTRACTION_SYSTEM_PROMPT,
                        temperature=0.1,
                        response_mime_type="application/json",
                        response_schema=StructuredExtractionPayload,
                    ),
                )
                raw_text = (getattr(response, "text", None) or "").strip()
                if not raw_text:
                    raise ExtractionServiceError("Model returned empty structured extraction response.")
                parsed_json = json.loads(raw_text)
                return StructuredExtractionPayload.model_validate(parsed_json)
            except (json.JSONDecodeError, ValidationError) as parse_exc:
                raise ExtractionServiceError(
                    f"Malformed LLM structured output for '{document_name}': {parse_exc}"
                ) from parse_exc
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "LLM extraction attempt %s/%s failed for '%s': %s",
                    attempt + 1,
                    self.max_retries + 1,
                    document_name,
                    exc,
                )
                err_upper = str(exc).upper()
                if any(tok in err_upper for tok in ("API_KEY_INVALID", "PERMISSION_DENIED", "UNAUTHENTICATED", "401", "403")):
                    break
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2**attempt))

        raise ExtractionServiceError(
            f"LLM extraction API failed after retries for '{document_name}': {last_exc}"
        ) from last_exc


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


def get_structured_extractor(settings: Settings) -> StructuredExtractorInterface | None:
    """Return cloud structured extractor (with resilient local fallback if enabled) or local extractor."""
    from app.services.local_ai_fallback import (
        LocalForensicRuleExtractor,
        ResilientStructuredExtractor,
    )

    if _is_usable_api_key(settings.gemini_api_key):
        primary = GeminiStructuredExtractor(
            api_key=settings.gemini_api_key.strip(),  # type: ignore[union-attr]
            model_name=settings.gemini_model,
            max_retries=settings.llm_max_retries,
            backoff_seconds=settings.llm_retry_backoff_seconds,
        )
        return (
            ResilientStructuredExtractor(
                primary=primary,
                api_key=settings.gemini_api_key.strip(),  # type: ignore[union-attr]
                provider_tag="gemini_extract",
            )
            if settings.enable_local_ai_fallback
            else primary
        )
    if settings.enable_local_ai_fallback:
        return LocalForensicRuleExtractor()
    return None


def _parse_location_fields(label: str, chunk: Optional[EvidenceChunk]) -> Dict[str, Optional[int]]:
    page_m = _PAGE_RE.search(label or "")
    para_m = _PARA_RE.search(label or "")
    row_m = _ROW_RE.search(label or "")
    line_m = _LINE_RE.search(label or "")
    return {
        "source_page": int(page_m.group(1)) if page_m else (chunk.source_page if chunk else None),
        "source_paragraph": int(para_m.group(1)) if para_m else None,
        "source_row": int(row_m.group(1)) if row_m else None,
        "source_line_start": int(line_m.group(1)) if line_m else (chunk.source_line_start if chunk else None),
        "source_line_end": int(line_m.group(2) or line_m.group(1)) if line_m else (chunk.source_line_end if chunk else None),
        "source_char_start": chunk.source_char_start if chunk else 0,
        "source_char_end": chunk.source_char_end if chunk else 0,
    }


def _upsert_entity(
    db: Session,
    cache: Dict[tuple[str, str], ExtractedEntity],
    *,
    case_id: str,
    entity_type: EntityType,
    name: str,
    description: str = "",
    attributes: Optional[Dict[str, Any]] = None,
) -> ExtractedEntity:
    clean_name = name.strip()[:200]
    norm = re.sub(r"\s+", " ", clean_name).lower()
    key = (entity_type.value, norm)
    existing = cache.get(key)
    if existing is None:
        existing = db.scalar(
            select(ExtractedEntity).where(
                ExtractedEntity.case_id == case_id,
                ExtractedEntity.entity_type == entity_type.value,
                ExtractedEntity.normalized_name == norm,
                ExtractedEntity.deleted_at.is_(None),
            )
        )
    if existing is not None:
        merged_attrs = dict(existing.attributes or {})
        if attributes:
            merged_attrs.update(attributes)
            existing.attributes = merged_attrs
        if description and not existing.description:
            existing.description = description
        cache[key] = existing
        return existing

    entity = ExtractedEntity(
        id=f"ENT-{uuid4().hex[:6].upper()}",
        case_id=case_id,
        entity_type=entity_type.value,
        canonical_name=clean_name,
        normalized_name=norm,
        description=description[:2000],
        attributes=attributes or {},
        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
        is_ai_generated=True,
    )
    db.add(entity)
    db.flush()
    cache[key] = entity
    return entity


def _find_best_entity_in_cache(
    cache: Dict[tuple[str, str], ExtractedEntity],
    name: str,
) -> Optional[ExtractedEntity]:
    norm = re.sub(r"\s+", " ", name.strip()).lower()
    for (_etype, ename), ent in cache.items():
        if ename == norm:
            return ent
    return None


def _reconstruct_parsed_document(doc: EvidenceDocument, settings: Settings) -> ParsedDocument:
    """Load original bytes if present on disk or reconstruct from stored text."""
    if doc.source_uri:
        try:
            path = resolve_stored_file_path(doc.source_uri, settings)
            if path.exists() and path.is_file():
                return parse_evidence_bytes(path.read_bytes(), doc.file_name)
        except Exception:
            pass
    text = doc.raw_content or "\n".join(doc.raw_lines or [])
    return parse_evidence_bytes(text.encode("utf-8"), doc.file_name or "evidence.txt")


def _clear_previous_ai_artifacts(db: Session, doc: EvidenceDocument) -> None:
    """Safely remove prior AI-generated chunks/unverified claims before a retry."""
    old_ai_claims = list(
        db.scalars(
            select(EvidenceClaim).where(
                EvidenceClaim.evidence_document_id == doc.id,
                EvidenceClaim.is_ai_generated.is_(True),
                EvidenceClaim.human_verified_by_id.is_(None),
            )
        ).all()
    )
    old_claim_ids = [c.id for c in old_ai_claims]
    if old_claim_ids:
        db.execute(delete(EventClaimSupport).where(EventClaimSupport.claim_id.in_(old_claim_ids)))
        db.execute(delete(ClaimEntityMention).where(ClaimEntityMention.claim_id.in_(old_claim_ids)))
        db.execute(
            delete(EntityRelationship).where(
                EntityRelationship.supporting_claim_id.in_(old_claim_ids),
                EntityRelationship.human_verified_by_id.is_(None),
            )
        )
        for claim in old_ai_claims:
            db.delete(claim)

    db.execute(
        delete(Event).where(
            Event.primary_evidence_id == doc.id,
            Event.is_ai_generated.is_(True),
            Event.human_verified_by_id.is_(None),
        )
    )
    db.execute(delete(EvidenceChunk).where(EvidenceChunk.evidence_document_id == doc.id))
    db.flush()


def process_evidence_document(
    db: Session,
    *,
    doc: EvidenceDocument,
    actor_user: Optional[User],
    settings: Settings,
    extractor: Optional[StructuredExtractorInterface] = None,
    embedder: Optional[EmbeddingProviderInterface] = None,
    parsed_doc: Optional[ParsedDocument] = None,
    force: bool = False,
) -> EvidenceProcessingResult:
    """Execute steps 4-12 of the evidence processing pipeline cleanly and retryably."""
    if doc.processing_status == "COMPLETED" and not force:
        existing_claims = db.query(EvidenceClaim).filter(
            EvidenceClaim.evidence_document_id == doc.id,
            EvidenceClaim.deleted_at.is_(None),
        ).count()
        existing_chunks = db.query(EvidenceChunk).filter(
            EvidenceChunk.evidence_document_id == doc.id
        ).count()
        return EvidenceProcessingResult(
            evidence_id=doc.id,
            case_id=doc.case_id,
            processing_status="COMPLETED",
            chunks_stored=existing_chunks,
            claims_extracted=existing_claims,
            already_processed=True,
            message=f"Evidence '{doc.id}' was already processed; skipped duplicate ingestion.",
        )

    active_extractor = extractor if extractor is not None else get_structured_extractor(settings)
    active_embedder = embedder if embedder is not None else get_embedding_provider(settings)

    doc.processing_attempts = (doc.processing_attempts or 0) + 1
    doc.processing_error = None
    doc.processing_status = "EXTRACTING_TEXT"
    db.flush()

    try:
        # Step 4-5: Parse text + source-location metadata if needed
        parsed = parsed_doc or _reconstruct_parsed_document(doc, settings)
        if not doc.raw_content and parsed.raw_content:
            doc.raw_content = parsed.raw_content
            doc.raw_lines = parsed.raw_lines
        if parsed.source_recorded_at and doc.source_recorded_at is None:
            doc.source_recorded_at = parsed.source_recorded_at

        # Prepare clean retry state
        _clear_previous_ai_artifacts(db, doc)

        # Step 6: Chunk document preserving offsets
        doc.processing_status = "CHUNKING"
        chunk_candidates: List[ChunkCandidate] = build_document_chunks(
            parsed,
            max_chars=settings.chunk_max_chars,
            overlap_chars=settings.chunk_overlap_chars,
        )

        chunk_rows: List[EvidenceChunk] = []
        for cand in chunk_candidates:
            chk = EvidenceChunk(
                id=f"CHK-{uuid4().hex[:6].upper()}",
                case_id=doc.case_id,
                evidence_document_id=doc.id,
                chunk_index=cand.chunk_index,
                chunk_text=cand.chunk_text,
                token_count=cand.token_count,
                source_page=cand.source_page,
                source_line_start=cand.source_line_start,
                source_line_end=cand.source_line_end,
                source_char_start=cand.source_char_start,
                source_char_end=cand.source_char_end,
                embedding_model=active_embedder.model_name if active_embedder else settings.embedding_model,
                content_sha256=cand.content_sha256,
            )
            db.add(chk)
            chunk_rows.append(chk)
        db.flush()

        # Step 10-11 (Embeddings): generate & store chunk + doc vectors if embedder available
        embeddings_stored = 0
        if active_embedder is not None and chunk_rows:
            doc.processing_status = "EMBEDDING"
            vectors = active_embedder.embed_texts([c.chunk_text for c in chunk_rows])
            for chk, vec in zip(chunk_rows, vectors):
                chk.embedding = vec
                embeddings_stored += 1
            doc_vec = average_vectors(vectors, settings.embedding_dimensions)
            if doc_vec is not None:
                doc.embedding = doc_vec

        # If no LLM extractor is configured, do NOT fabricate fake claims!
        if active_extractor is None:
            meta = dict(doc.provenance_metadata or {})
            meta["ai_extraction_status"] = "PENDING_AI_ENGINE"
            meta["parser_metadata"] = parsed.provenance_metadata
            doc.provenance_metadata = meta
            doc.processing_status = "PENDING"
            db.commit()
            db.refresh(doc)
            return EvidenceProcessingResult(
                evidence_id=doc.id,
                case_id=doc.case_id,
                processing_status="PENDING",
                chunks_stored=len(chunk_rows),
                embeddings_stored=embeddings_stored,
                message=(
                    f"Stored {len(chunk_rows)} source-tracked chunks for '{doc.file_name}'. "
                    "LLM extraction pending configuration (PENDING_AI_ENGINE)."
                ),
            )

        # Step 7-9: Structured LLM extraction + Pydantic validation + persistence
        doc.processing_status = "EXTRACTING_ENTITIES"
        entity_cache: Dict[tuple[str, str], ExtractedEntity] = {}
        seen_rel_keys: set[tuple[str, str, str, Optional[str]]] = set()
        claims_count = 0
        entities_count = 0
        events_count = 0
        relationships_count = 0
        uncertainties_count = 0
        summaries: List[str] = []

        for idx, chk in enumerate(chunk_rows):
            loc_label = chunk_candidates[idx].source_location_label
            payload: StructuredExtractionPayload = active_extractor.extract_from_chunk(
                chunk_text=chk.chunk_text,
                document_name=doc.file_name,
                file_type=doc.file_type,
                default_location_label=loc_label,
            )
            if payload.document_summary:
                summaries.append(payload.document_summary.strip())

            # Entities: People / Suspects / Witnesses / Locations / Objects
            for person_list, forced_role in (
                (payload.people, None),
                (payload.suspects, "suspect"),
                (payload.witnesses, "witness"),
            ):
                for p in person_list:
                    role_val = forced_role or p.role_hint
                    before = len(entity_cache)
                    _upsert_entity(
                        db,
                        entity_cache,
                        case_id=doc.case_id,
                        entity_type=EntityType.PERSON,
                        name=p.name,
                        description=p.description,
                        attributes={"person_role": role_val, "source_location": p.source_location},
                    )
                    if len(entity_cache) > before:
                        entities_count += 1

            for loc in payload.locations:
                before = len(entity_cache)
                _upsert_entity(
                    db,
                    entity_cache,
                    case_id=doc.case_id,
                    entity_type=EntityType.LOCATION,
                    name=loc.name,
                    description=loc.description,
                    attributes={"source_location": loc.source_location},
                )
                if len(entity_cache) > before:
                    entities_count += 1

            for obj in payload.objects:
                before = len(entity_cache)
                _upsert_entity(
                    db,
                    entity_cache,
                    case_id=doc.case_id,
                    entity_type=EntityType(obj.object_category),
                    name=obj.name,
                    description=obj.description,
                    attributes={"source_location": obj.source_location},
                )
                if len(entity_cache) > before:
                    entities_count += 1

            # Claims: Witness claims & Reported observations (NEVER marked VERIFIED_OBSERVATION by AI!)
            all_claims = list(payload.witness_claims) + list(payload.reported_observations)
            created_chunk_claims: List[EvidenceClaim] = []
            for item in all_claims:
                ep_cat = item.epistemic_category
                if ep_cat in {EpistemicCategory.ORIGINAL_SOURCE.value, EpistemicCategory.VERIFIED_OBSERVATION.value}:
                    ep_cat = EpistemicCategory.EXTRACTED_CLAIM.value
                resolved_type = (
                    ClaimType.WITNESS_CLAIM.value
                    if item in payload.witness_claims or item.claim_type == "WITNESS_CLAIM"
                    else ClaimType.REPORTED_OBSERVATION.value
                )
                loc_fields = _parse_location_fields(item.source_location, chk)
                claim_row = EvidenceClaim(
                    id=f"CLM-{uuid4().hex[:6].upper()}",
                    case_id=doc.case_id,
                    evidence_document_id=doc.id,
                    chunk_id=chk.id,
                    claim_text=item.claim_text.strip(),
                    source_excerpt=(item.source_excerpt or item.claim_text).strip(),
                    source_location_label=item.source_location.strip()[:200],
                    epistemic_category=ep_cat,
                    claim_type=resolved_type,
                    claim_metadata={
                        "source_document_name": doc.file_name,
                        "explicit_statement": item.explicit_statement or item.source_excerpt,
                        "ai_interpretation": item.ai_interpretation,
                        "unknown_gaps": item.unknown_gaps,
                        "dates_mentioned": item.dates_mentioned or payload.dates,
                        "timestamps_mentioned": item.timestamps_mentioned or payload.timestamps,
                    },
                    generated_by=ProvenanceOrigin.AI_MODEL.value,
                    is_ai_generated=True,
                    extraction_confidence=item.confidence,
                    model_name=active_extractor.model_name,
                    **loc_fields,
                )
                db.add(claim_row)
                db.flush()
                claims_count += 1
                created_chunk_claims.append(claim_row)

                for ent_name in item.referenced_entities:
                    ent_obj = _find_best_entity_in_cache(entity_cache, ent_name)
                    if ent_obj is not None:
                        role = (
                            MentionRole.LOCATION
                            if ent_obj.entity_type == EntityType.LOCATION.value
                            else MentionRole.WITNESS
                            if resolved_type == ClaimType.WITNESS_CLAIM.value
                            else MentionRole.REFERENCED
                        )
                        existing_mention = db.scalar(
                            select(ClaimEntityMention).where(
                                ClaimEntityMention.claim_id == claim_row.id,
                                ClaimEntityMention.entity_id == ent_obj.id,
                                ClaimEntityMention.mention_role == role.value,
                            )
                        )
                        if existing_mention is None:
                            db.add(
                                ClaimEntityMention(
                                    claim_id=claim_row.id,
                                    entity_id=ent_obj.id,
                                    mention_role=role.value,
                                    mention_text=ent_name[:200],
                                )
                            )

            # Uncertainties (explicitly tagged ASSUMPTION / SPECULATION)
            for unc in payload.uncertainties:
                loc_fields = _parse_location_fields(unc.source_location, chk)
                db.add(
                    EvidenceClaim(
                        id=f"CLM-{uuid4().hex[:6].upper()}",
                        case_id=doc.case_id,
                        evidence_document_id=doc.id,
                        chunk_id=chk.id,
                        claim_text=unc.description.strip(),
                        source_excerpt="",
                        source_location_label=(unc.source_location or loc_label)[:200],
                        epistemic_category=unc.epistemic_category,
                        claim_type=ClaimType.UNCERTAINTY.value,
                        claim_metadata={
                            "source_document_name": doc.file_name,
                            "unknown_gaps": unc.description.strip(),
                        },
                        generated_by=ProvenanceOrigin.AI_MODEL.value,
                        is_ai_generated=True,
                        extraction_confidence=unc.confidence,
                        model_name=active_extractor.model_name,
                        **loc_fields,
                    )
                )
                uncertainties_count += 1

            # Events -> normalized via Timeline Engine without inventing missing timestamps
            anchor_claim = created_chunk_claims[0] if created_chunk_claims else None
            for ev_item in payload.events:
                norm_ts = normalize_timestamp(
                    ev_item.original_timestamp,
                    default_date=doc.source_recorded_at,
                    default_timezone=ev_item.timezone_hint,
                )
                certainty = norm_ts.timestamp_certainty
                if ev_item.timestamp_certainty_hint == "approximate" and certainty == TimestampCertainty.EXACT:
                    certainty = TimestampCertainty.APPROXIMATE
                if ev_item.timestamp_certainty_hint == "missing" or norm_ts.occurred_at is None and certainty == TimestampCertainty.MISSING:
                    certainty = TimestampCertainty.MISSING

                # Never convert witness allegations into verified events!
                if certainty == TimestampCertainty.MISSING:
                    ev_status = EventVerificationStatus.UNKNOWN.value
                elif certainty == TimestampCertainty.CONFLICTING:
                    ev_status = EventVerificationStatus.CONFLICTING.value
                elif certainty == TimestampCertainty.APPROXIMATE:
                    ev_status = EventVerificationStatus.APPROXIMATE.value
                else:
                    # System-extracted AI events remain 'witness' until human-verified, matching epistemic policy
                    ev_status = EventVerificationStatus.WITNESS.value

                actor_ent = (
                    _find_best_entity_in_cache(entity_cache, ev_item.people_involved[0])
                    if ev_item.people_involved
                    else None
                )
                loc_ent = _find_best_entity_in_cache(entity_cache, ev_item.location)

                # Ensure at least one supporting claim exists for traceability
                ev_claim = anchor_claim
                if ev_claim is None:
                    loc_fields = _parse_location_fields(ev_item.source_location, chk)
                    ev_claim = EvidenceClaim(
                        id=f"CLM-{uuid4().hex[:6].upper()}",
                        case_id=doc.case_id,
                        evidence_document_id=doc.id,
                        chunk_id=chk.id,
                        claim_text=ev_item.description or ev_item.title,
                        source_excerpt=ev_item.source_excerpt or ev_item.title,
                        source_location_label=ev_item.source_location[:200],
                        epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
                        claim_type=(
                            ClaimType.WITNESS_CLAIM.value
                            if ev_item.is_witness_allegation
                            else ClaimType.EVENT_CLAIM.value
                        ),
                        claim_metadata={
                            "source_document_name": doc.file_name,
                            "timestamps_mentioned": [ev_item.original_timestamp] if ev_item.original_timestamp else [],
                        },
                        generated_by=ProvenanceOrigin.AI_MODEL.value,
                        is_ai_generated=True,
                        extraction_confidence=ev_item.confidence,
                        model_name=active_extractor.model_name,
                        **loc_fields,
                    )
                    db.add(ev_claim)
                    db.flush()
                    claims_count += 1

                new_event = Event(
                    id=f"EVT-{uuid4().hex[:6].upper()}",
                    case_id=doc.case_id,
                    primary_evidence_id=doc.id,
                    actor_entity_id=actor_ent.id if actor_ent else None,
                    location_entity_id=loc_ent.id if loc_ent else None,
                    occurred_at=norm_ts.occurred_at,
                    occurred_end_at=norm_ts.occurred_end_at,
                    original_timestamp_text=norm_ts.original_timestamp_text,
                    timezone_name=norm_ts.timezone_name,
                    timestamp_certainty=certainty.value,
                    date_label=norm_ts.date_label,
                    time_label=norm_ts.time_label,
                    title=ev_item.title[:255],
                    description=ev_item.description or ev_item.title,
                    actor_name=(ev_item.people_involved[0] if ev_item.people_involved else "Unidentified")[:140],
                    people_involved=ev_item.people_involved,
                    location_name=ev_item.location[:160],
                    ordering_uncertain=norm_ts.ordering_uncertain or (certainty != TimestampCertainty.EXACT),
                    ordering_note=norm_ts.ordering_note,
                    verification_status=ev_status,
                    epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
                    is_ai_generated=True,
                )
                db.add(new_event)
                db.flush()
                db.add(
                    EventClaimSupport(
                        event_id=new_event.id,
                        claim_id=ev_claim.id,
                        support_role=EventSupportRole.PRIMARY.value,
                        confidence=ev_item.confidence,
                    )
                )
                events_count += 1

            # Relationships grounded in source claims
            for rel in payload.relationships:
                src_ent = _upsert_entity(
                    db,
                    entity_cache,
                    case_id=doc.case_id,
                    entity_type=EntityType.PERSON,
                    name=rel.source_entity,
                )
                tgt_ent = _find_best_entity_in_cache(entity_cache, rel.target_entity)
                if tgt_ent is None:
                    tgt_ent = _upsert_entity(
                        db,
                        entity_cache,
                        case_id=doc.case_id,
                        entity_type=EntityType.OTHER,
                        name=rel.target_entity,
                    )
                if src_ent.id == tgt_ent.id:
                    continue

                rel_claim = created_chunk_claims[0] if created_chunk_claims else None
                rel_claim_id = rel_claim.id if rel_claim else None
                rel_key = (src_ent.id, tgt_ent.id, rel.relationship_type[:64], rel_claim_id)
                if rel_key in seen_rel_keys:
                    continue
                dup_rel = db.scalar(
                    select(EntityRelationship).where(
                        EntityRelationship.case_id == doc.case_id,
                        EntityRelationship.source_entity_id == src_ent.id,
                        EntityRelationship.target_entity_id == tgt_ent.id,
                        EntityRelationship.relationship_type == rel.relationship_type[:64],
                        EntityRelationship.supporting_claim_id == rel_claim_id,
                    )
                )
                if dup_rel is None:
                    seen_rel_keys.add(rel_key)
                    db.add(
                        EntityRelationship(
                            id=f"REL-{uuid4().hex[:6].upper()}",
                            case_id=doc.case_id,
                            source_entity_id=src_ent.id,
                            target_entity_id=tgt_ent.id,
                            relationship_type=rel.relationship_type[:64],
                            description=rel.description[:2000],
                            supporting_claim_id=rel_claim.id if rel_claim else None,
                            supporting_evidence_id=doc.id,
                            verification_status=RelationshipVerificationStatus.EXTRACTED.value,
                            epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
                            is_ai_generated=True,
                            confidence=rel.confidence,
                        )
                    )
                    relationships_count += 1

        if summaries and not doc.summary:
            doc.summary = " ".join(summaries)[:4000]

        meta = dict(doc.provenance_metadata or {})
        meta["ai_extraction_status"] = "COMPLETED"
        meta["model_name"] = active_extractor.model_name
        meta["parser_metadata"] = parsed.provenance_metadata
        doc.provenance_metadata = meta
        doc.processing_status = "COMPLETED"
        doc.processing_error = None
        doc.processed_at = utc_now()

        db.add(
            InvestigationAuditHistory(
                case_id=doc.case_id,
                actor_user_id=actor_user.id if actor_user else None,
                action="EVIDENCE_PROCESSED",
                entity_type="evidence_document",
                entity_id=doc.id,
                severity=AuditSeverity.VERIFIED.value,
                message=(
                    f"Processed '{doc.file_name}': {len(chunk_rows)} chunks, "
                    f"{claims_count} claims, {events_count} events, {uncertainties_count} uncertainties."
                ),
                highlight_ref=doc.id,
            )
        )
        db.commit()
        db.refresh(doc)

        return EvidenceProcessingResult(
            evidence_id=doc.id,
            case_id=doc.case_id,
            processing_status="COMPLETED",
            chunks_stored=len(chunk_rows),
            embeddings_stored=embeddings_stored,
            claims_extracted=claims_count,
            entities_extracted=entities_count,
            events_extracted=events_count,
            relationships_extracted=relationships_count,
            uncertainties_recorded=uncertainties_count,
            message=(
                f"Processed '{doc.file_name}' successfully ({claims_count} claims, "
                f"{events_count} timeline events, {embeddings_stored} embeddings)."
            ),
        )

    except (ExtractionServiceError, EmbeddingServiceError, Exception) as exc:
        db.rollback()
        failed_doc = db.get(EvidenceDocument, doc.id)
        err_msg = str(exc)[:2000]
        if failed_doc is not None:
            failed_doc.processing_attempts = (failed_doc.processing_attempts or 0) + 1
            failed_doc.processing_status = "FAILED"
            failed_doc.processing_error = err_msg
            meta = dict(failed_doc.provenance_metadata or {})
            meta["ai_extraction_status"] = "FAILED"
            failed_doc.provenance_metadata = meta
            db.add(
                InvestigationAuditHistory(
                    case_id=failed_doc.case_id,
                    actor_user_id=actor_user.id if actor_user else None,
                    action="EVIDENCE_PROCESSING_FAILED",
                    entity_type="evidence_document",
                    entity_id=failed_doc.id,
                    severity=AuditSeverity.WARNING.value,
                    message=f"Processing failed for '{failed_doc.file_name}': {err_msg[:300]}",
                    highlight_ref=failed_doc.id,
                )
            )
            db.commit()
        return EvidenceProcessingResult(
            evidence_id=doc.id,
            case_id=doc.case_id,
            processing_status="FAILED",
            processing_error=err_msg,
            message=f"Evidence processing failed cleanly and can be retried: {err_msg}",
        )
