"""Investigation session, question submission, and answer retrieval service."""

from typing import Optional, Tuple
from uuid import uuid4

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_case_access
from app.core.config import Settings
from app.core.exceptions import AppError
from app.models.audit import InvestigationAuditHistory
from app.models.enums import AuditSeverity, SessionStatus
from app.models.event import Event
from app.models.evidence import EvidenceDocument
from app.models.investigation import (
    InvestigationQA,
    InvestigationReasoningStep,
    InvestigationSession,
)
from app.models.report import ReportVersion
from app.models.suspect import Suspect
from app.models.user import User
from app.schemas.audit import AuditHistoryRead
from app.schemas.common import PaginatedResponse
from app.schemas.investigation import (
    InvestigationAnswerRead,
    InvestigationHistoryResponse,
    InvestigationQuestionRequest,
    InvestigationQuestionResponse,
    InvestigationReasoningStepRead,
    InvestigationSessionRead,
    InvestigationStartRequest,
    InvestigationStatusResponse,
)
from app.services.ai_engine import InvestigationEngineInterface
from app.services.embedding_service import EmbeddingProviderInterface
from app.services.pagination import paginate_scalars
from app.services.rag_service import (
    RAGAnswerGeneratorInterface,
    answer_question_grounded,
    persist_grounded_qa_turn,
)


def _qa_answer_status(qa: InvestigationQA) -> str:
    has_answer = any(
        bool((value or "").strip())
        for value in (
            qa.verified_observations,
            qa.extracted_claims_summary,
            qa.assumptions,
            qa.hypotheses,
            qa.speculation,
        )
    )
    return "COMPLETED" if has_answer else "PENDING_AI_ENGINE"


def _to_answer_read(qa: InvestigationQA) -> InvestigationAnswerRead:
    base = InvestigationAnswerRead.model_validate(
        {
            **{
                field: getattr(qa, field)
                for field in (
                    "id",
                    "case_id",
                    "session_id",
                    "asked_by_id",
                    "turn_index",
                    "question_text",
                    "verified_observations",
                    "extracted_claims_summary",
                    "assumptions",
                    "hypotheses",
                    "speculation",
                    "cited_evidence_ids",
                    "cited_claim_ids",
                    "is_ai_generated",
                    "model_name",
                    "prompt_tokens",
                    "completion_tokens",
                    "human_reviewed_by_id",
                    "human_reviewed_at",
                    "created_at",
                    "updated_at",
                    "deleted_at",
                    "deleted_by_id",
                )
            },
            "answer_status": _qa_answer_status(qa),
        }
    )
    return base


def _get_session_or_404(
    db: Session,
    case_id: str,
    session_id: str,
    current_user: User,
    *,
    write: bool = False,
) -> InvestigationSession:
    require_case_access(db, case_id, current_user, write=write)
    session_obj = db.get(InvestigationSession, session_id)
    if (
        session_obj is None
        or session_obj.case_id != case_id
        or session_obj.deleted_at is not None
    ):
        raise AppError(
            message=f"Investigation session '{session_id}' was not found in case '{case_id}'.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="INVESTIGATION_SESSION_NOT_FOUND",
        )
    return session_obj


def start_investigation(
    db: Session,
    case_id: str,
    payload: InvestigationStartRequest,
    current_user: User,
) -> InvestigationSession:
    require_case_access(db, case_id, current_user, write=True)

    if payload.baseline_report_version_id:
        baseline = db.get(ReportVersion, payload.baseline_report_version_id)
        if baseline is None or baseline.case_id != case_id:
            raise AppError(
                message=f"Baseline report version '{payload.baseline_report_version_id}' not found in case '{case_id}'.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="REPORT_VERSION_NOT_FOUND",
            )

    session_obj = InvestigationSession(
        id=f"SES-{uuid4().hex[:8].upper()}",
        case_id=case_id,
        started_by_id=current_user.id,
        baseline_report_version_id=payload.baseline_report_version_id,
        title=payload.title.strip(),
        session_type=payload.session_type.value,
        status=SessionStatus.ACTIVE.value,
        context_summary=payload.context_summary.strip(),
    )
    db.add(session_obj)
    db.flush()

    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            session_id=session_obj.id,
            report_version_id=payload.baseline_report_version_id,
            action="INVESTIGATION_STARTED",
            entity_type="investigation_session",
            entity_id=session_obj.id,
            severity=AuditSeverity.INFO.value,
            message=f"Started investigation session '{session_obj.title}'.",
            highlight_ref=session_obj.id,
        )
    )
    db.commit()
    db.refresh(session_obj)
    return session_obj


def list_investigations(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    status_filter: Optional[SessionStatus] = None,
) -> Tuple[list[InvestigationSession], int, int]:
    require_case_access(db, case_id, current_user, write=False)
    stmt = select(InvestigationSession).where(
        InvestigationSession.case_id == case_id,
        InvestigationSession.deleted_at.is_(None),
    )
    if status_filter is not None:
        stmt = stmt.where(InvestigationSession.status == status_filter.value)
    stmt = stmt.order_by(InvestigationSession.started_at.desc())
    return paginate_scalars(db, stmt, page, page_size)


def get_investigation_status(
    db: Session,
    case_id: str,
    session_id: str,
    current_user: User,
) -> InvestigationStatusResponse:
    session_obj = _get_session_or_404(db, case_id, session_id, current_user, write=False)
    qas = list(
        db.scalars(
            select(InvestigationQA).where(
                InvestigationQA.session_id == session_id,
                InvestigationQA.deleted_at.is_(None),
            )
        ).all()
    )
    pending_count = sum(1 for qa in qas if _qa_answer_status(qa) == "PENDING_AI_ENGINE")
    evidence_count = int(
        db.scalar(
            select(func.count()).select_from(EvidenceDocument).where(
                EvidenceDocument.case_id == case_id,
                EvidenceDocument.deleted_at.is_(None),
            )
        )
        or 0
    )

    return InvestigationStatusResponse(
        session_id=session_obj.id,
        case_id=session_obj.case_id,
        title=session_obj.title,
        session_type=session_obj.session_type,
        status=session_obj.status,
        ai_engine_status="PENDING_AI_ENGINE" if pending_count > 0 or len(qas) == 0 else "READY",
        qa_count=len(qas),
        pending_qa_count=pending_count,
        evidence_count=evidence_count,
        baseline_report_version_id=session_obj.baseline_report_version_id,
        started_at=session_obj.started_at,
        ended_at=session_obj.ended_at,
    )


def get_investigation_history(
    db: Session,
    case_id: str,
    session_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
) -> InvestigationHistoryResponse:
    session_obj = _get_session_or_404(db, case_id, session_id, current_user, write=False)
    qa_stmt = (
        select(InvestigationQA)
        .where(
            InvestigationQA.session_id == session_id,
            InvestigationQA.deleted_at.is_(None),
        )
        .order_by(InvestigationQA.turn_index.asc())
    )
    qas, total, total_pages = paginate_scalars(db, qa_stmt, page, page_size)

    audits = list(
        db.scalars(
            select(InvestigationAuditHistory)
            .where(
                InvestigationAuditHistory.case_id == case_id,
                InvestigationAuditHistory.session_id == session_id,
            )
            .order_by(InvestigationAuditHistory.created_at.desc())
            .limit(50)
        ).all()
    )

    return InvestigationHistoryResponse(
        session=InvestigationSessionRead.model_validate(session_obj),
        qas=PaginatedResponse[InvestigationAnswerRead](
            items=[_to_answer_read(qa) for qa in qas],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
        audit_events=[AuditHistoryRead.model_validate(entry) for entry in audits],
    )


def submit_question(
    db: Session,
    case_id: str,
    session_id: str,
    payload: InvestigationQuestionRequest,
    current_user: User,
    engine: InvestigationEngineInterface,
    *,
    settings: Optional[Settings] = None,
    embedder: Optional[EmbeddingProviderInterface] = None,
    rag_generator: Optional[RAGAnswerGeneratorInterface] = None,
) -> InvestigationQuestionResponse:
    session_obj = _get_session_or_404(db, case_id, session_id, current_user, write=True)

    max_turn = db.scalar(
        select(func.max(InvestigationQA.turn_index)).where(
            InvestigationQA.session_id == session_obj.id
        )
    )
    next_turn = int(max_turn or 0) + 1
    qa_id = f"QA-{uuid4().hex[:8].upper()}"

    if rag_generator is not None and settings is not None:
        grounded = answer_question_grounded(
            db,
            case_id=case_id,
            question=payload.question_text.strip(),
            current_user=current_user,
            settings=settings,
            embedder=embedder,
            generator=rag_generator,
        )
        qa = InvestigationQA(
            id=qa_id,
            case_id=case_id,
            session_id=session_id,
            asked_by_id=current_user.id,
            turn_index=next_turn,
            question_text=payload.question_text.strip(),
            is_ai_generated=True,
            model_name=grounded.model_name,
        )
        db.add(qa)
        db.flush()
        persist_grounded_qa_turn(db, qa=qa, grounded=grounded, actor_user_id=current_user.id)

        # Identify relevant timeline events & suspects matching question tokens for traceable reasoning record
        q_low = payload.question_text.lower()
        matched_events = [
            ev.id
            for ev in db.scalars(select(Event).where(Event.case_id == case_id, Event.deleted_at.is_(None))).all()
            if any(tok in f"{ev.title} {ev.actor_name} {ev.location_name}".lower() for tok in q_low.split() if len(tok) >= 4)
        ]
        matched_suspects = [
            sus.id
            for sus in db.scalars(select(Suspect).where(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))).all()
            if any(p in q_low for p in sus.name.lower().split() if len(p) >= 3)
        ]
        max_step = db.scalar(
            select(func.max(InvestigationReasoningStep.step_order)).where(
                InvestigationReasoningStep.investigation_id == session_id
            )
        )
        db.add(
            InvestigationReasoningStep(
                id=f"RST-{uuid4().hex[:6].upper()}",
                case_id=case_id,
                investigation_id=session_id,
                step_order=int(max_step or 0) + 1,
                step_name="INVESTIGATOR_CHAT_QUERY",
                input_references=[qa_id, *matched_suspects[:5], *matched_events[:5]],
                retrieved_evidence_ids=sorted({r.evidence_id for r in grounded.retrieved_references}),
                processing_result=(
                    f"Retrieved {len(grounded.retrieved_references)} ref(s), {len(matched_events)} event(s), "
                    f"{len(matched_suspects)} suspect(s); status={grounded.answer_status}."
                ),
                explanation=(
                    f"Answered investigator follow-up question citing {len(grounded.citations)} verified case source(s)."
                ),
                status="COMPLETED",
            )
        )
        db.commit()
        db.refresh(qa)

        answer_read = _to_answer_read(qa)
        return InvestigationQuestionResponse(
            qa=answer_read,
            answer_status=grounded.answer_status,
            ai_engine_status="COMPLETED",
            message=(
                f"Synthesized grounded answer with {len(grounded.citations)} validated source citation(s)."
            ),
        )

    dispatch = engine.submit_question(
        case_id=case_id,
        session_id=session_id,
        qa_id=qa_id,
        question_text=payload.question_text.strip(),
    )

    # Never synthesize fake AI facts/answers when real engine is pending.
    qa = InvestigationQA(
        id=qa_id,
        case_id=case_id,
        session_id=session_id,
        asked_by_id=current_user.id,
        turn_index=next_turn,
        question_text=payload.question_text.strip(),
        verified_observations="",
        extracted_claims_summary="",
        assumptions="",
        hypotheses="",
        speculation="",
        cited_evidence_ids=[],
        cited_claim_ids=[],
        is_ai_generated=True,
        model_name=dispatch.model_name,
    )
    db.add(qa)
    db.flush()

    db.add(
        InvestigationAuditHistory(
            case_id=case_id,
            actor_user_id=current_user.id,
            session_id=session_id,
            action="INVESTIGATION_QUESTION_SUBMITTED",
            entity_type="investigation_qa",
            entity_id=qa.id,
            severity=AuditSeverity.INFO.value,
            message=f"Submitted question turn #{next_turn} ({dispatch.engine_status}).",
            highlight_ref=qa.id,
        )
    )
    db.commit()
    db.refresh(qa)

    answer_read = _to_answer_read(qa)
    return InvestigationQuestionResponse(
        qa=answer_read,
        answer_status=answer_read.answer_status,
        ai_engine_status=dispatch.engine_status,
        message=dispatch.message,
    )


def list_investigation_answers(
    db: Session,
    case_id: str,
    session_id: str,
    current_user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    pending_only: Optional[bool] = None,
) -> PaginatedResponse[InvestigationAnswerRead]:
    _get_session_or_404(db, case_id, session_id, current_user, write=False)
    stmt = select(InvestigationQA).where(
        InvestigationQA.session_id == session_id,
        InvestigationQA.deleted_at.is_(None),
    )
    if pending_only is True:
        stmt = stmt.where(
            InvestigationQA.verified_observations == "",
            InvestigationQA.extracted_claims_summary == "",
            InvestigationQA.hypotheses == "",
        )
    elif pending_only is False:
        stmt = stmt.where(
            (InvestigationQA.verified_observations != "")
            | (InvestigationQA.extracted_claims_summary != "")
            | (InvestigationQA.hypotheses != "")
        )
    stmt = stmt.order_by(InvestigationQA.turn_index.asc())
    qas, total, total_pages = paginate_scalars(db, stmt, page, page_size)
    return PaginatedResponse[InvestigationAnswerRead](
        items=[_to_answer_read(qa) for qa in qas],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_reasoning_steps(
    db: Session,
    case_id: str,
    session_id: str,
    current_user: User,
) -> list[InvestigationReasoningStepRead]:
    _get_session_or_404(db, case_id, session_id, current_user, write=False)
    rows = list(
        db.scalars(
            select(InvestigationReasoningStep)
            .where(
                InvestigationReasoningStep.case_id == case_id,
                InvestigationReasoningStep.investigation_id == session_id,
            )
            .order_by(InvestigationReasoningStep.step_order.asc())
        ).all()
    )
    return [InvestigationReasoningStepRead.model_validate(r) for r in rows]
