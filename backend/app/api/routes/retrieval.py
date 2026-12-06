"""REST endpoints for grounded hybrid RAG retrieval and investigator question answering."""

from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_case_access
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.retrieval import (
    GroundedAnswerResponse,
    GroundedQuestionRequest,
    RetrievalSearchRequest,
    RetrievalSearchResponse,
)
from app.services.embedding_service import EmbeddingProviderInterface, get_embedding_provider
from app.services.rag_service import (
    RAGAnswerGeneratorInterface,
    RerankerInterface,
    answer_question_grounded,
    get_rag_answer_generator,
    retrieve_case_evidence,
)

router = APIRouter(prefix="/cases/{case_id}/retrieval", tags=["Retrieval"])


def resolve_rag_embedder(
    settings: Settings = Depends(get_settings),
) -> Optional[EmbeddingProviderInterface]:
    return get_embedding_provider(settings)


def resolve_rag_generator(
    settings: Settings = Depends(get_settings),
) -> Optional[RAGAnswerGeneratorInterface]:
    return get_rag_answer_generator(settings)


def resolve_rag_reranker() -> Optional[RerankerInterface]:
    return None


@router.post(
    "/search",
    response_model=RetrievalSearchResponse,
    summary="Hybrid Semantic + Keyword Evidence Retrieval",
    description="Retrieve and rerank case-specific evidence chunks and claims with metadata filtering and source citations.",
)
def search_case_evidence(
    case_id: str,
    payload: RetrievalSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_rag_embedder),
    reranker: Optional[RerankerInterface] = Depends(resolve_rag_reranker),
) -> RetrievalSearchResponse:
    require_case_access(db, case_id, current_user, write=False)
    hits = retrieve_case_evidence(
        db,
        case_id=case_id,
        query=payload.query,
        top_k=payload.top_k,
        filters=payload.filters,
        use_semantic=payload.use_semantic and embedder is not None,
        use_keyword=payload.use_keyword,
        use_rerank=payload.use_rerank,
        embedder=embedder,
        reranker=reranker,
    )
    return RetrievalSearchResponse(
        case_id=case_id,
        query=payload.query,
        total_hits=len(hits),
        reranked=payload.use_rerank,
        hits=hits,
    )


@router.post(
    "/ask",
    response_model=GroundedAnswerResponse,
    summary="Ask Grounded RAG Investigator Question",
    description="Retrieve case evidence, synthesize an epistemic answer via LLM, and validate every citation against DB sources.",
)
def ask_grounded_question(
    case_id: str,
    payload: GroundedQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_rag_embedder),
    generator: Optional[RAGAnswerGeneratorInterface] = Depends(resolve_rag_generator),
    reranker: Optional[RerankerInterface] = Depends(resolve_rag_reranker),
) -> GroundedAnswerResponse:
    return answer_question_grounded(
        db,
        case_id=case_id,
        question=payload.question,
        current_user=current_user,
        settings=settings,
        top_k=payload.top_k,
        filters=payload.filters,
        use_rerank=payload.use_rerank,
        embedder=embedder,
        generator=generator,
        reranker=reranker,
    )
