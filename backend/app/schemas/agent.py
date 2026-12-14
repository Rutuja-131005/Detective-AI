"""Pydantic contracts for tool-calling multi-agent investigation runs and critic verification."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.retrieval import CitationReference


class AgentRunRequest(BaseModel):
    """Input configuration for a coordinated multi-agent investigation run."""

    question: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Optional investigator follow-up or focus question to investigate via grounded tools.",
    )
    max_iterations: int = Field(
        default=2,
        ge=1,
        le=2,
        description="Maximum bounded Critic verification iterations (capped at 2).",
    )
    include_timeline: bool = Field(default=True)
    include_contradictions: bool = Field(default=True)
    include_connections: bool = Field(default=True)
    include_suspects: bool = Field(default=True)


class AgentToolSchema(BaseModel):
    """Typed descriptor for a callable forensic tool registered in AgentToolbox."""

    tool_name: str
    description: str
    parameters: Dict[str, Any] = Field(default_factory=dict)


class AgentToolCallRecord(BaseModel):
    """Audited invocation trace for a single tool call during an agent run."""

    step_index: int
    agent_role: str
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    status: str  # COMPLETED | ERROR
    latency_ms: float
    estimated_tokens: int = 0
    evidence_ids: List[str] = Field(default_factory=list)
    summary: str = ""


class CriticVerificationResult(BaseModel):
    """Structured audit output from CriticVerifierAgent."""

    passed: bool
    iterations_used: int
    verified_citations: List[str] = Field(default_factory=list)
    rejected_citations: List[str] = Field(default_factory=list)
    prompt_injection_detected: bool = False
    injection_findings: List[str] = Field(default_factory=list)
    epistemic_checks_passed: bool = True
    downgraded_to_inconclusive: bool = False
    critique_notes: List[str] = Field(default_factory=list)


class AgentStepLog(BaseModel):
    """Concise, inspectable reasoning trace record for one specialist agent phase."""

    agent_role: str
    action: str
    input_summary: str
    output_summary: str
    evidence_ids: List[str] = Field(default_factory=list)
    status: str
    latency_ms: float


class AgentRunResponse(BaseModel):
    """Complete multi-agent investigation payload with epistemic guardrails and telemetry."""

    case_id: str
    session_id: str
    version_label: str
    status: str  # COMPLETED | INCONCLUSIVE
    most_likely_suspect: Optional[str] = None
    confidence_label: str
    epistemic_summary: str
    verified_facts: List[str] = Field(default_factory=list)
    hypotheses: List[str] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)
    citations: List[CitationReference] = Field(default_factory=list)
    rejected_citations: List[str] = Field(default_factory=list)
    prompt_injection_blocked: bool = False
    tool_calls: List[AgentToolCallRecord] = Field(default_factory=list)
    critic_result: CriticVerificationResult
    agent_steps: List[AgentStepLog] = Field(default_factory=list)
    available_tools: List[AgentToolSchema] = Field(default_factory=list)
    total_latency_ms: float
    total_estimated_tokens: int
    estimated_cost_usd: float
    reasoning_step_count: int
