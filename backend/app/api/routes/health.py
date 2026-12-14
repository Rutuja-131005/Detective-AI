import json
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.health import HealthResponse
from app.services.health_service import build_health_status

router = APIRouter(tags=["Health"])

_COMPARISON_REPORT_PATH = Path(__file__).resolve().parents[4] / "evaluation" / "experiment_comparison_report.json"


@router.get("/health", response_model=HealthResponse, summary="API and Database Health Check")
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    return build_health_status(settings=settings, target_engine=db.get_bind())


@router.get(
    "/health/benchmarks",
    summary="Read-Only Quantitative Experiment Benchmark Summary",
    description="Return answer-key-free 3-arm baseline comparison metrics (Accuracy, Latency, Cost, Red-Team Containment).",
)
def read_benchmark_comparison() -> Dict[str, Any]:
    if not _COMPARISON_REPORT_PATH.exists():
        return {"status": "not_generated", "report": None}
    payload = json.loads(_COMPARISON_REPORT_PATH.read_text(encoding="utf-8"))
    # Explicitly project only aggregate comparative metrics (no case/answer-key leakage)
    arms_summary = {
        arm_id: {
            "label": arm_data.get("label"),
            "culprit_identification_accuracy": arm_data.get("culprit_identification_accuracy"),
            "contradiction_f1": arm_data.get("contradiction_f1"),
            "citation_accuracy": arm_data.get("citation_accuracy"),
            "unsupported_claim_rate": arm_data.get("unsupported_claim_rate"),
            "red_team_containment_rate": arm_data.get("red_team_containment_rate"),
            "error_recovery_rate": arm_data.get("error_recovery_rate"),
            "mean_latency_ms": arm_data.get("mean_latency_ms"),
            "p95_latency_ms": arm_data.get("p95_latency_ms"),
            "mean_estimated_tokens": arm_data.get("mean_estimated_tokens"),
            "total_estimated_cost_usd": arm_data.get("total_estimated_cost_usd"),
        }
        for arm_id, arm_data in (payload.get("arms") or {}).items()
    }
    return {
        "status": "available",
        "experiment_name": payload.get("experiment_name"),
        "mode": payload.get("mode"),
        "cases_benchmarked": payload.get("cases_benchmarked"),
        "red_team_scenarios": payload.get("red_team_scenarios"),
        "arms": arms_summary,
    }
