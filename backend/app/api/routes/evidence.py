from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.enums import EvidenceVerificationStatus
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.evidence import (
    EvidenceContentRead,
    EvidenceCreate,
    EvidenceProcessingResult,
    EvidenceRead,
    EvidenceSearchHit,
    EvidenceSearchResponse,
    EvidenceUploadBatchResponse,
)
from app.services import evidence_service
from app.services.ai_engine import InvestigationEngineInterface, get_investigation_engine
from app.services.embedding_service import EmbeddingProviderInterface, get_embedding_provider
from app.services.extraction_service import (
    StructuredExtractorInterface,
    get_structured_extractor,
)

router = APIRouter(prefix="/cases/{case_id}/evidence", tags=["Evidence"])


def resolve_extractor(
    settings: Settings = Depends(get_settings),
) -> Optional[StructuredExtractorInterface]:
    return get_structured_extractor(settings)


def resolve_embedder(
    settings: Settings = Depends(get_settings),
) -> Optional[EmbeddingProviderInterface]:
    return get_embedding_provider(settings)


@router.post(
    "/upload",
    response_model=EvidenceUploadBatchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload Multiple Evidence Files",
    description="Upload one or more evidence files with type/size validation, SHA-256 hashing, and secure disk storage.",
)
async def upload_evidence_files(
    case_id: str,
    files: List[UploadFile] = File(...),
    source_category: str = Form(default="Document"),
    verification_status: EvidenceVerificationStatus = Form(
        default=EvidenceVerificationStatus.PENDING
    ),
    suspect: str = Form(default="Unidentified"),
    location: str = Form(default="Unspecified"),
    introduced_in_session_id: Optional[str] = Form(default=None),
    introduced_in_report_version_id: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: InvestigationEngineInterface = Depends(get_investigation_engine),
    extractor: Optional[StructuredExtractorInterface] = Depends(resolve_extractor),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_embedder),
) -> EvidenceUploadBatchResponse:
    return await evidence_service.upload_evidence_files(
        db,
        case_id,
        files,
        current_user,
        settings,
        engine,
        source_category=source_category,
        verification_status=verification_status,
        suspect=suspect,
        location=location,
        introduced_in_session_id=introduced_in_session_id,
        introduced_in_report_version_id=introduced_in_report_version_id,
        extractor=extractor,
        embedder=embedder,
    )


@router.get(
    "",
    response_model=PaginatedResponse[EvidenceRead],
    summary="List Evidence Documents",
    description="List evidence documents for a case with pagination and filtering.",
)
def list_evidence(
    case_id: str,
    pagination: PaginationParams = Depends(),
    verification_status: Optional[EvidenceVerificationStatus] = Query(default=None),
    file_type: Optional[str] = Query(default=None, max_length=32),
    source_category: Optional[str] = Query(default=None, max_length=64),
    is_post_report_evidence: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EvidenceRead]:
    docs, total, total_pages = evidence_service.list_case_evidence(
        db,
        case_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        verification_status=verification_status,
        file_type=file_type,
        source_category=source_category,
        is_post_report_evidence=is_post_report_evidence,
        search=search,
    )
    return PaginatedResponse[EvidenceRead](
        items=[EvidenceRead.model_validate(doc) for doc in docs],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.post(
    "",
    response_model=EvidenceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register Indexed Evidence Document",
    description="Register an evidence document and optional pre-parsed claims via JSON payload.",
)
def create_evidence(
    case_id: str,
    payload: EvidenceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvidenceRead:
    doc = evidence_service.create_evidence(db, case_id, payload, current_user)
    return EvidenceRead.model_validate(doc)


@router.get(
    "/search",
    response_model=EvidenceSearchResponse,
    summary="Semantic Search Evidence Chunks",
    description="Search embedded evidence chunks within a case using pgvector cosine similarity.",
)
def search_evidence_chunks(
    case_id: str,
    q: str = Query(min_length=1, max_length=500),
    top_k: int = Query(default=5, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_embedder),
) -> EvidenceSearchResponse:
    if embedder is None:
        return EvidenceSearchResponse(case_id=case_id, query=q, hits=[])
    matches = evidence_service.semantic_search_case_evidence(
        db,
        case_id,
        current_user,
        query_text=q,
        top_k=top_k,
        embedder=embedder,
    )
    return EvidenceSearchResponse(
        case_id=case_id,
        query=q,
        hits=[
            EvidenceSearchHit(
                chunk_id=cid,
                evidence_document_id=ev_id,
                chunk_text=txt,
                similarity_score=score,
            )
            for cid, ev_id, txt, score in matches
        ],
    )


@router.get(
    "/{evidence_id}",
    response_model=EvidenceRead,
    summary="Get Evidence Details",
    description="Retrieve metadata and provenance for a single evidence document.",
)
def get_evidence(
    case_id: str,
    evidence_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvidenceRead:
    doc = evidence_service.get_evidence_or_404(db, case_id, evidence_id, current_user)
    return EvidenceRead.model_validate(doc)


@router.delete(
    "/{evidence_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Evidence Document",
    description="Soft-delete an evidence document while preserving audit history.",
)
def delete_evidence(
    case_id: str,
    evidence_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    evidence_service.delete_evidence(db, case_id, evidence_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{evidence_id}/download",
    summary="Download Original Evidence",
    description="Download the original uploaded evidence file with attachment headers.",
)
def download_evidence(
    case_id: str,
    evidence_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    doc, file_path = evidence_service.get_evidence_download_target(
        db, case_id, evidence_id, current_user, settings
    )
    if file_path is not None:
        return FileResponse(
            path=file_path,
            media_type=doc.mime_type or "application/octet-stream",
            filename=doc.file_name,
        )
    return Response(
        content=doc.raw_content.encode("utf-8"),
        media_type=doc.mime_type or "text/plain",
        headers={"Content-Disposition": f'attachment; filename="{doc.file_name}"'},
    )


@router.get(
    "/{evidence_id}/content",
    response_model=EvidenceContentRead,
    summary="View Extracted Evidence Content",
    description="Return original source text/lines alongside extracted claims and AI extraction status.",
)
def view_evidence_content(
    case_id: str,
    evidence_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvidenceContentRead:
    return evidence_service.get_evidence_content(db, case_id, evidence_id, current_user)


@router.post(
    "/{evidence_id}/process",
    response_model=EvidenceProcessingResult,
    summary="Process or Retry Evidence Extraction & Embeddings",
    description="Execute or retry chunking, structured LLM extraction, Pydantic validation, and pgvector embeddings.",
)
def process_or_retry_evidence(
    case_id: str,
    evidence_id: str,
    force: bool = Query(default=False, description="Force reprocessing even if already COMPLETED"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    extractor: Optional[StructuredExtractorInterface] = Depends(resolve_extractor),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_embedder),
) -> EvidenceProcessingResult:
    return evidence_service.reprocess_evidence_document(
        db,
        case_id,
        evidence_id,
        current_user,
        settings,
        force=force,
        extractor=extractor,
        embedder=embedder,
    )
