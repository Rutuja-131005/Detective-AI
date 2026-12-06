import hashlib
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from uuid import uuid4

from fastapi import UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_case_access
from app.core.config import Settings
from app.core.exceptions import AppError
from app.models.audit import InvestigationAuditHistory
from app.models.enums import (
    AuditSeverity,
    EpistemicCategory,
    EvidenceVerificationStatus,
    ProvenanceOrigin,
)
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.models.user import User
from app.schemas.evidence import (
    EvidenceClaimRead,
    EvidenceContentRead,
    EvidenceCreate,
    EvidenceProcessingResult,
    EvidenceRead,
    EvidenceUploadBatchResponse,
)
from app.services.ai_engine import InvestigationEngineInterface
from app.services.document_parser import ParsedDocument
from app.services.embedding_service import EmbeddingProviderInterface, search_similar_chunks
from app.services.extraction_service import (
    StructuredExtractorInterface,
    process_evidence_document,
)
from app.services.pagination import paginate_scalars
from app.services.storage_service import resolve_stored_file_path, validate_and_store_upload

_PAGE_RE = re.compile(r"\bpage\s+(\d+)\b", re.IGNORECASE)
_PARA_RE = re.compile(r"\bpara(?:graph)?\s+(\d+)\b", re.IGNORECASE)
_ROW_RE = re.compile(r"\brow\s+(\d+)\b", re.IGNORECASE)
_LINE_RE = re.compile(r"\blines?\s+(\d+)(?:\s*-\s*(\d+))?\b", re.IGNORECASE)


def _parse_citation_locators(citation: str) -> Dict[str, Optional[int]]:
    page_match = _PAGE_RE.search(citation)
    para_match = _PARA_RE.search(citation)
    row_match = _ROW_RE.search(citation)
    line_match = _LINE_RE.search(citation)
    return {
        "source_page": int(page_match.group(1)) if page_match else None,
        "source_paragraph": int(para_match.group(1)) if para_match else None,
        "source_row": int(row_match.group(1)) if row_match else None,
        "source_line_start": int(line_match.group(1)) if line_match else None,
        "source_line_end": int(line_match.group(2) or line_match.group(1)) if line_match else None,
    }


def list_case_evidence(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    verification_status: Optional[EvidenceVerificationStatus] = None,
    file_type: Optional[str] = None,
    source_category: Optional[str] = None,
    is_post_report_evidence: Optional[bool] = None,
    search: Optional[str] = None,
) -> Tuple[List[EvidenceDocument], int, int]:
    require_case_access(db, case_id, current_user, write=False)
    stmt = (
        select(EvidenceDocument)
        .options(selectinload(EvidenceDocument.claims))
        .where(
            EvidenceDocument.case_id == case_id,
            EvidenceDocument.deleted_at.is_(None),
        )
    )
    if verification_status is not None:
        stmt = stmt.where(EvidenceDocument.verification_status == verification_status.value)
    if file_type and file_type.strip():
        stmt = stmt.where(EvidenceDocument.file_type == file_type.strip().upper())
    if source_category and source_category.strip():
        stmt = stmt.where(EvidenceDocument.source_category == source_category.strip())
    if is_post_report_evidence is not None:
        stmt = stmt.where(EvidenceDocument.is_post_report_evidence == is_post_report_evidence)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                EvidenceDocument.file_name.ilike(pattern),
                EvidenceDocument.summary.ilike(pattern),
                EvidenceDocument.suspect.ilike(pattern),
                EvidenceDocument.location.ilike(pattern),
            )
        )
    stmt = stmt.order_by(EvidenceDocument.created_at.desc())
    return paginate_scalars(db, stmt, page, page_size)


def get_evidence_or_404(
    db: Session,
    case_id: str,
    evidence_id: str,
    current_user: User,
) -> EvidenceDocument:
    require_case_access(db, case_id, current_user, write=False)
    doc = db.scalar(
        select(EvidenceDocument)
        .options(selectinload(EvidenceDocument.claims))
        .where(
            EvidenceDocument.id == evidence_id,
            EvidenceDocument.case_id == case_id,
            EvidenceDocument.deleted_at.is_(None),
        )
    )
    if doc is None:
        raise AppError(
            message=f"Evidence '{evidence_id}' was not found in case '{case_id}'.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="EVIDENCE_NOT_FOUND",
        )
    return doc


def create_evidence(
    db: Session,
    case_id: str,
    payload: EvidenceCreate,
    current_user: User,
) -> EvidenceDocument:
    require_case_access(db, case_id, current_user, write=True)
    evidence_id = payload.id or f"EV-{uuid4().hex[:6].upper()}"
    if db.get(EvidenceDocument, evidence_id) is not None:
        raise AppError(
            message=f"Evidence '{evidence_id}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
            code="EVIDENCE_ALREADY_EXISTS",
        )

    raw_content = payload.raw_content
    if not raw_content and payload.raw_lines:
        raw_content = "\n".join(payload.raw_lines)

    source_sha256 = payload.source_sha256
    if source_sha256 is None and raw_content:
        source_sha256 = hashlib.sha256(raw_content.encode("utf-8")).hexdigest()

    if source_sha256:
        dup = db.scalar(
            select(EvidenceDocument).where(
                EvidenceDocument.case_id == case_id,
                EvidenceDocument.source_sha256 == source_sha256,
            )
        )
        if dup is not None:
            raise AppError(
                message="Identical evidence content (matching SHA-256) already exists in this case.",
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_EVIDENCE_HASH",
            )

    byte_size = payload.byte_size or len(raw_content.encode("utf-8"))

    doc = EvidenceDocument(
        id=evidence_id,
        case_id=case_id,
        ingested_by_id=payload.ingested_by_id or current_user.id,
        introduced_in_session_id=payload.introduced_in_session_id,
        introduced_in_report_version_id=payload.introduced_in_report_version_id,
        is_post_report_evidence=payload.is_post_report_evidence,
        file_name=payload.file_name.strip(),
        file_type=payload.file_type.strip().upper(),
        mime_type=payload.mime_type.strip(),
        byte_size=byte_size,
        source_category=payload.source_category.strip(),
        source_uri=payload.source_uri.strip(),
        source_sha256=source_sha256,
        source_recorded_at=payload.source_recorded_at,
        verification_status=payload.verification_status.value,
        epistemic_category=EpistemicCategory.ORIGINAL_SOURCE.value,
        raw_content=raw_content,
        raw_lines=payload.raw_lines,
        summary=payload.summary.strip(),
        suspect=payload.suspect.strip(),
        location=payload.location.strip(),
        provenance_metadata=payload.provenance_metadata,
    )
    db.add(doc)
    db.flush()

    for claim_item in payload.extracted_claims:
        locators = _parse_citation_locators(claim_item.citation)
        db.add(
            EvidenceClaim(
                case_id=case_id,
                evidence_document_id=doc.id,
                claim_text=claim_item.text.strip(),
                source_excerpt=claim_item.text.strip(),
                source_location_label=claim_item.citation.strip(),
                epistemic_category=EpistemicCategory.EXTRACTED_CLAIM.value,
                generated_by=ProvenanceOrigin.SYSTEM_PARSER.value,
                is_ai_generated=False,
                **locators,
            )
        )

    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            session_id=doc.introduced_in_session_id,
            report_version_id=doc.introduced_in_report_version_id,
            action="EVIDENCE_INGESTED",
            entity_type="evidence_document",
            entity_id=doc.id,
            severity=AuditSeverity.VERIFIED.value
            if payload.verification_status == EvidenceVerificationStatus.VERIFIED
            else AuditSeverity.INFO.value,
            message=f"Ingested evidence '{doc.file_name}' ({len(payload.extracted_claims)} claims).",
            highlight_ref=doc.id,
        )
    )

    db.commit()
    db.refresh(doc)
    return doc


async def upload_evidence_files(
    db: Session,
    case_id: str,
    files: List[UploadFile],
    current_user: User,
    settings: Settings,
    engine: InvestigationEngineInterface,
    *,
    source_category: str = "Document",
    verification_status: EvidenceVerificationStatus = EvidenceVerificationStatus.PENDING,
    suspect: str = "Unidentified",
    location: str = "Unspecified",
    introduced_in_session_id: Optional[str] = None,
    introduced_in_report_version_id: Optional[str] = None,
    extractor: Optional[StructuredExtractorInterface] = None,
    embedder: Optional[EmbeddingProviderInterface] = None,
) -> EvidenceUploadBatchResponse:
    """Validate and securely store multiple uploaded files, queueing AI extraction cleanly."""
    require_case_access(db, case_id, current_user, write=True)
    if not files:
        raise AppError(
            message="At least one evidence file must be provided.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="NO_FILES_PROVIDED",
        )

    created_docs: List[EvidenceDocument] = []
    engine_statuses: List[str] = []

    for upload in files:
        stored = await validate_and_store_upload(upload, case_id, settings)
        dup = db.scalar(
            select(EvidenceDocument).where(
                EvidenceDocument.case_id == case_id,
                EvidenceDocument.source_sha256 == stored.sha256_hex,
            )
        )
        if dup is not None:
            stored_path = resolve_stored_file_path(stored.storage_uri, settings)
            if stored_path.exists():
                stored_path.unlink(missing_ok=True)
            raise AppError(
                message=f"File '{stored.original_filename}' matches existing evidence '{dup.id}' (duplicate SHA-256).",
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_EVIDENCE_FILE",
            )

        evidence_id = f"EV-{uuid4().hex[:6].upper()}"
        dispatch = engine.queue_evidence_extraction(case_id=case_id, evidence_id=evidence_id)

        doc = EvidenceDocument(
            id=evidence_id,
            case_id=case_id,
            ingested_by_id=current_user.id,
            introduced_in_session_id=introduced_in_session_id,
            introduced_in_report_version_id=introduced_in_report_version_id,
            is_post_report_evidence=bool(introduced_in_report_version_id),
            file_name=stored.original_filename,
            file_type=stored.file_type,
            mime_type=stored.mime_type,
            byte_size=stored.byte_size,
            source_category=source_category.strip() or "Document",
            source_uri=stored.storage_uri,
            source_sha256=stored.sha256_hex,
            source_recorded_at=stored.source_recorded_at,
            verification_status=verification_status.value,
            processing_status="PENDING",
            epistemic_category=EpistemicCategory.ORIGINAL_SOURCE.value,
            raw_content=stored.raw_content,
            raw_lines=stored.raw_lines,
            summary="",
            suspect=suspect.strip() or "Unidentified",
            location=location.strip() or "Unspecified",
            provenance_metadata={
                "ai_extraction_status": dispatch.engine_status,
                "uploaded_by_username": current_user.username,
                "parser_metadata": stored.parser_metadata,
            },
        )
        db.add(doc)
        db.flush()

        db.add(
            InvestigationAuditHistory(
                case_id=case_id,
                actor_user_id=current_user.id,
                session_id=introduced_in_session_id,
                report_version_id=introduced_in_report_version_id,
                action="EVIDENCE_FILE_UPLOADED",
                entity_type="evidence_document",
                entity_id=doc.id,
                severity=AuditSeverity.INFO.value,
                message=f"Uploaded original file '{doc.file_name}' ({doc.byte_size} bytes).",
                highlight_ref=doc.id,
            )
        )
        db.commit()
        db.refresh(doc)

        parsed_obj = ParsedDocument(
            raw_content=stored.raw_content,
            raw_lines=stored.raw_lines,
            segments=stored.parsed_segments,
            source_recorded_at=stored.source_recorded_at,
            provenance_metadata=stored.parser_metadata,
        )
        proc_res = process_evidence_document(
            db,
            doc=doc,
            actor_user=current_user,
            settings=settings,
            extractor=extractor,
            embedder=embedder,
            parsed_doc=parsed_obj,
        )
        engine_statuses.append(
            "COMPLETED"
            if proc_res.processing_status == "COMPLETED"
            else "FAILED"
            if proc_res.processing_status == "FAILED"
            else dispatch.engine_status
        )
        db.refresh(doc)
        created_docs.append(doc)

    batch_status = engine_statuses[0] if engine_statuses else "PENDING_AI_ENGINE"
    return EvidenceUploadBatchResponse(
        uploaded=[EvidenceRead.model_validate(doc) for doc in created_docs],
        ai_extraction_status=batch_status,
        message=f"Stored {len(created_docs)} evidence file(s). Processing status: {batch_status}.",
    )


def reprocess_evidence_document(
    db: Session,
    case_id: str,
    evidence_id: str,
    current_user: User,
    settings: Settings,
    *,
    force: bool = False,
    extractor: Optional[StructuredExtractorInterface] = None,
    embedder: Optional[EmbeddingProviderInterface] = None,
) -> EvidenceProcessingResult:
    require_case_access(db, case_id, current_user, write=True)
    doc = get_evidence_or_404(db, case_id, evidence_id, current_user)
    return process_evidence_document(
        db,
        doc=doc,
        actor_user=current_user,
        settings=settings,
        extractor=extractor,
        embedder=embedder,
        force=force,
    )


def semantic_search_case_evidence(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    query_text: str,
    top_k: int,
    embedder: EmbeddingProviderInterface,
) -> List[Tuple[str, str, str, float]]:
    require_case_access(db, case_id, current_user, write=False)
    vectors = embedder.embed_texts([query_text])
    if not vectors:
        return []
    matches = search_similar_chunks(db, case_id=case_id, query_embedding=vectors[0], top_k=top_k)
    return [
        (chunk.id, chunk.evidence_document_id, chunk.chunk_text, round(score, 4))
        for chunk, score in matches
    ]


def delete_evidence(
    db: Session,
    case_id: str,
    evidence_id: str,
    current_user: User,
) -> None:
    require_case_access(db, case_id, current_user, write=True)
    doc = get_evidence_or_404(db, case_id, evidence_id, current_user)
    doc.mark_deleted(actor_user_id=current_user.id)
    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            action="EVIDENCE_SOFT_DELETED",
            entity_type="evidence_document",
            entity_id=doc.id,
            severity=AuditSeverity.WARNING.value,
            message=f"Soft-deleted evidence '{doc.file_name}'.",
            highlight_ref=doc.id,
        )
    )
    db.commit()


def get_evidence_download_target(
    db: Session,
    case_id: str,
    evidence_id: str,
    current_user: User,
    settings: Settings,
) -> tuple[EvidenceDocument, Optional[Path]]:
    doc = get_evidence_or_404(db, case_id, evidence_id, current_user)
    if doc.source_uri:
        candidate = resolve_stored_file_path(doc.source_uri, settings)
        if candidate.exists() and candidate.is_file():
            return doc, candidate
    if not doc.raw_content:
        raise AppError(
            message=f"Original file content for evidence '{evidence_id}' is not available on storage.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="EVIDENCE_FILE_MISSING",
        )
    return doc, None


def get_evidence_content(
    db: Session,
    case_id: str,
    evidence_id: str,
    current_user: User,
) -> EvidenceContentRead:
    doc = get_evidence_or_404(db, case_id, evidence_id, current_user)
    active_claims = [
        EvidenceClaimRead.model_validate(claim)
        for claim in doc.claims
        if claim.deleted_at is None
    ]
    meta = doc.provenance_metadata if isinstance(doc.provenance_metadata, dict) else {}
    ai_status = str(meta.get("ai_extraction_status") or (
        "COMPLETED" if active_claims else "PENDING_AI_ENGINE"
    ))
    return EvidenceContentRead(
        id=doc.id,
        case_id=doc.case_id,
        file_name=doc.file_name,
        file_type=doc.file_type,
        source_sha256=doc.source_sha256,
        verification_status=doc.verification_status,
        processing_status=doc.processing_status,
        processing_error=doc.processing_error,
        epistemic_category=EpistemicCategory(doc.epistemic_category),
        ai_extraction_status=ai_status,
        raw_content=doc.raw_content,
        raw_lines=list(doc.raw_lines or []),
        claims=active_claims,
    )
