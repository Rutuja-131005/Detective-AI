"""Clearly marked AI investigation engine interface and non-fabricating pending adapter.

This module enforces the rule against generating fake AI results prior to wiring the
real investigation engine. All AI-dependent workflows return explicit PENDING statuses.
"""

from dataclasses import dataclass
from typing import Protocol

from app.models.enums import EpistemicCategory


@dataclass(frozen=True)
class EngineDispatchResult:
    """Status envelope returned by AI engine interfaces until real inference runs."""

    engine_status: str
    model_name: str | None
    message: str


class InvestigationEngineInterface(Protocol):
    """Port interface for asynchronous or synchronous forensic AI engine integration."""

    def queue_evidence_extraction(self, *, case_id: str, evidence_id: str) -> EngineDispatchResult:
        """Schedule claim/entity/timeline extraction for a newly ingested document."""

    def submit_question(
        self,
        *,
        case_id: str,
        session_id: str,
        qa_id: str,
        question_text: str,
    ) -> EngineDispatchResult:
        """Submit an investigator question to the AI synthesis pipeline."""

    def synthesize_report(
        self,
        *,
        case_id: str,
        report_id: str,
        report_version_id: str,
        version_label: str,
    ) -> EngineDispatchResult:
        """Request epistemic report synthesis across indexed case evidence."""


class PendingInvestigationEngine:
    """Explicit placeholder adapter that never fabricates AI findings or claims."""

    PENDING_STATUS = "PENDING_AI_ENGINE"

    def queue_evidence_extraction(self, *, case_id: str, evidence_id: str) -> EngineDispatchResult:
        return EngineDispatchResult(
            engine_status=self.PENDING_STATUS,
            model_name=None,
            message=(
                f"Evidence '{evidence_id}' in case '{case_id}' stored as "
                f"{EpistemicCategory.ORIGINAL_SOURCE.value}; AI claim extraction is pending engine execution."
            ),
        )

    def submit_question(
        self,
        *,
        case_id: str,
        session_id: str,
        qa_id: str,
        question_text: str,
    ) -> EngineDispatchResult:
        return EngineDispatchResult(
            engine_status=self.PENDING_STATUS,
            model_name=None,
            message=(
                f"Question '{qa_id}' recorded in session '{session_id}' for case '{case_id}'. "
                "Answer synthesis is pending real AI investigation engine implementation."
            ),
        )

    def synthesize_report(
        self,
        *,
        case_id: str,
        report_id: str,
        report_version_id: str,
        version_label: str,
    ) -> EngineDispatchResult:
        return EngineDispatchResult(
            engine_status=self.PENDING_STATUS,
            model_name=None,
            message=(
                f"Report '{report_id}' ({version_label}, version_id='{report_version_id}') created in draft "
                "state; AI narrative synthesis is pending real investigation engine implementation."
            ),
        )


def get_investigation_engine() -> InvestigationEngineInterface:
    """FastAPI dependency returning the active investigation engine implementation."""
    return PendingInvestigationEngine()
