from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user
from app.api.routes.contradictions import resolve_contradiction_comparator
from app.api.routes.evidence import resolve_extractor
from app.api.routes.retrieval import resolve_rag_embedder, resolve_rag_generator
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.enums import SessionStatus
from app.models.user import User
from app.schemas.agent import AgentRunRequest, AgentRunResponse
from app.schemas.common import PaginatedResponse
from app.schemas.investigation import (
    FullInvestigationRunRequest,
    FullInvestigationRunResponse,
    InvestigationAnswerRead,
    InvestigationHistoryResponse,
    InvestigationQuestionRequest,
    InvestigationQuestionResponse,
    InvestigationReasoningStepRead,
    InvestigationSessionRead,
    InvestigationStartRequest,
    InvestigationStatusResponse,
    ReinvestigationRequest,
    ReinvestigationResponse,
)
from app.services import investigation_orchestrator, investigation_service
from app.services.ai_engine import InvestigationEngineInterface, get_investigation_engine
from app.services.contradiction_engine import ContradictionSemanticComparatorInterface
from app.services.embedding_service import EmbeddingProviderInterface
from app.services.extraction_service import StructuredExtractorInterface
from app.services.rag_service import RAGAnswerGeneratorInterface

router = APIRouter(prefix="/cases/{case_id}/investigations", tags=["Investigations"])


@router.post(
    "/run",
    response_model=FullInvestigationRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run Coordinated Full Investigation",
    description="Execute all 14 investigation steps (extraction, timeline, contradictions, connections, suspect rubric, competing explanations, summary, and reasoning records).",
)
def run_full_investigation(
    case_id: str,
    payload: FullInvestigationRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    extractor: Optional[StructuredExtractorInterface] = Depends(resolve_extractor),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_rag_embedder),
    comparator: Optional[ContradictionSemanticComparatorInterface] = Depends(
        resolve_contradiction_comparator
    ),
) -> FullInvestigationRunResponse:
    return investigation_orchestrator.run_full_investigation(
        db,
        case_id=case_id,
        current_user=current_user,
        settings=settings,
        payload=payload,
        extractor=extractor,
        embedder=embedder,
        comparator=comparator,
    )


@router.post(
    "/reinvestigate",
    response_model=ReinvestigationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run Post-Report Evidence Reinvestigation",
    description="Process new evidence, recompute timelines/contradictions/suspects, preserve prior report versions, and generate an updated version explaining what changed.",
)
def run_reinvestigation(
    case_id: str,
    payload: ReinvestigationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    extractor: Optional[StructuredExtractorInterface] = Depends(resolve_extractor),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_rag_embedder),
    comparator: Optional[ContradictionSemanticComparatorInterface] = Depends(
        resolve_contradiction_comparator
    ),
) -> ReinvestigationResponse:
    return investigation_orchestrator.run_evidence_reinvestigation(
        db,
        case_id=case_id,
        current_user=current_user,
        settings=settings,
        payload=payload,
        extractor=extractor,
        embedder=embedder,
        comparator=comparator,
    )


@router.post(
    "/agent-run",
    response_model=AgentRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run Multi-Agent Tool-Calling Investigation",
    description=(
        "Execute collaborating specialist agents (EvidencePlannerAgent, ForensicAnalystAgent, "
        "CriticVerifierAgent) using typed forensic tools, prompt-injection defense, and bounded Critic verification."
    ),
)
def run_multi_agent_investigation_endpoint(
    case_id: str,
    payload: AgentRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    extractor: Optional[StructuredExtractorInterface] = Depends(resolve_extractor),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_rag_embedder),
    comparator: Optional[ContradictionSemanticComparatorInterface] = Depends(
        resolve_contradiction_comparator
    ),
    rag_generator: Optional[RAGAnswerGeneratorInterface] = Depends(resolve_rag_generator),
) -> AgentRunResponse:
    from app.services import multi_agent_runner

    return multi_agent_runner.run_multi_agent_investigation(
        db,
        case_id=case_id,
        current_user=current_user,
        settings=settings,
        payload=payload,
        extractor=extractor,
        embedder=embedder,
        comparator=comparator,
        rag_generator=rag_generator,
    )


@router.post(
    "",
    response_model=InvestigationSessionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Start Investigation",
    description="Start a bounded investigation or interactive Q&A session for a case.",
)
def start_investigation(
    case_id: str,
    payload: InvestigationStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvestigationSessionRead:
    session_obj = investigation_service.start_investigation(db, case_id, payload, current_user)
    return InvestigationSessionRead.model_validate(session_obj)


@router.get(
    "",
    response_model=PaginatedResponse[InvestigationSessionRead],
    summary="List Investigation Sessions",
    description="List investigation sessions for a case with pagination and status filtering.",
)
def list_investigations(
    case_id: str,
    pagination: PaginationParams = Depends(),
    status_filter: Optional[SessionStatus] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InvestigationSessionRead]:
    items, total, total_pages = investigation_service.list_investigations(
        db,
        case_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        status_filter=status_filter,
    )
    return PaginatedResponse[InvestigationSessionRead](
        items=[InvestigationSessionRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{session_id}/status",
    response_model=InvestigationStatusResponse,
    summary="Get Investigation Status",
    description="Return session progress, AI engine status, and question/evidence counts.",
)
def get_investigation_status(
    case_id: str,
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvestigationStatusResponse:
    return investigation_service.get_investigation_status(db, case_id, session_id, current_user)


@router.get(
    "/{session_id}/history",
    response_model=InvestigationHistoryResponse,
    summary="Get Investigation History",
    description="Retrieve Q&A turns and audit trail events for an investigation session.",
)
def get_investigation_history(
    case_id: str,
    session_id: str,
    pagination: PaginationParams = Depends(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvestigationHistoryResponse:
    return investigation_service.get_investigation_history(
        db,
        case_id,
        session_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.post(
    "/{session_id}/questions",
    response_model=InvestigationQuestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit Investigator Question",
    description="Record an investigator question and dispatch it to the AI engine interface (returns PENDING_AI_ENGINE until wired).",
)
def submit_question(
    case_id: str,
    session_id: str,
    payload: InvestigationQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    engine: InvestigationEngineInterface = Depends(get_investigation_engine),
    embedder: Optional[EmbeddingProviderInterface] = Depends(resolve_rag_embedder),
    rag_generator: Optional[RAGAnswerGeneratorInterface] = Depends(resolve_rag_generator),
) -> InvestigationQuestionResponse:
    return investigation_service.submit_question(
        db,
        case_id,
        session_id,
        payload,
        current_user,
        engine,
        settings=settings,
        embedder=embedder,
        rag_generator=rag_generator,
    )


@router.get(
    "/{session_id}/answers",
    response_model=PaginatedResponse[InvestigationAnswerRead],
    summary="Retrieve Investigation Answers",
    description="List Q&A turns for a session with explicit answer_status (PENDING_AI_ENGINE or COMPLETED).",
)
def retrieve_answers(
    case_id: str,
    session_id: str,
    pagination: PaginationParams = Depends(),
    pending_only: Optional[bool] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InvestigationAnswerRead]:
    return investigation_service.list_investigation_answers(
        db,
        case_id,
        session_id,
        current_user,
        page=pagination.page,
        page_size=pagination.page_size,
        pending_only=pending_only,
    )


@router.get(
    "/{session_id}/reasoning",
    response_model=List[InvestigationReasoningStepRead],
    summary="Get Verifiable Investigation Reasoning Trace",
    description="Return concise, evidence-grounded per-step reasoning records for an investigation session.",
)
def get_reasoning_steps(
    case_id: str,
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[InvestigationReasoningStepRead]:
    return investigation_service.list_reasoning_steps(db, case_id, session_id, current_user)
