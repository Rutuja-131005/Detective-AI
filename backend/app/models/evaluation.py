from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, generate_prefixed_id, utc_now

EVALUATION_SCHEMA = "evaluation"


class EvalBenchmark(Base, TimestampMixin):
    """Isolated benchmark prompt stored outside operational investigation tables."""

    __tablename__ = "eval_benchmarks"
    __table_args__ = (
        Index("ix_eval_benchmarks_case_ref", "benchmark_case_ref"),
        {"schema": EVALUATION_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("EVAL"),
    )
    # Intentionally NOT a foreign key to public.cases to preserve strict isolation.
    benchmark_case_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    prompt_question: Mapped[str] = mapped_column(Text, nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    difficulty: Mapped[str] = mapped_column(String(32), nullable=False, default="High")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    answer_key: Mapped[Optional["EvalAnswerKey"]] = relationship(
        back_populates="benchmark",
        uselist=False,
        cascade="all, delete-orphan",
    )
    eval_runs: Mapped[List["EvalRun"]] = relationship(
        back_populates="benchmark",
        cascade="all, delete-orphan",
    )


class EvalAnswerKey(Base, TimestampMixin):
    """Ground-truth evaluation answer key strictly isolated from normal investigation data."""

    __tablename__ = "eval_answer_keys"
    __table_args__ = {"schema": EVALUATION_SCHEMA}

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("KEY"),
    )
    benchmark_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{EVALUATION_SCHEMA}.eval_benchmarks.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    expected_culprit: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    expected_citations: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    must_note_gaps: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    expected_contradictions: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    forbidden_conclusions: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    reference_answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rubric_weights: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)

    benchmark: Mapped["EvalBenchmark"] = relationship(back_populates="answer_key")


class EvalRun(Base):
    """Offline evaluation scoring record referencing operational targets without foreign keys."""

    __tablename__ = "eval_runs"
    __table_args__ = (
        CheckConstraint(
            "citation_grounding_score >= 0.0 AND citation_grounding_score <= 1.0",
            name="valid_citation_score",
        ),
        CheckConstraint(
            "epistemic_separation_score >= 0.0 AND epistemic_separation_score <= 1.0",
            name="valid_epistemic_score",
        ),
        CheckConstraint(
            "objectivity_score >= 0.0 AND objectivity_score <= 1.0",
            name="valid_objectivity_score",
        ),
        CheckConstraint(
            "contradiction_recall_score >= 0.0 AND contradiction_recall_score <= 1.0",
            name="valid_contradiction_score",
        ),
        CheckConstraint(
            "overall_score >= 0.0 AND overall_score <= 1.0",
            name="valid_overall_score",
        ),
        Index("ix_eval_runs_benchmark", "benchmark_id"),
        {"schema": EVALUATION_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: generate_prefixed_id("ERUN"),
    )
    benchmark_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{EVALUATION_SCHEMA}.eval_benchmarks.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Intentionally unlinked string references to keep evaluation isolated from production tables.
    evaluated_case_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluated_target_type: Mapped[str] = mapped_column(String(32), nullable=False, default="QA")
    evaluated_target_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)

    citation_grounding_score: Mapped[float] = mapped_column(Float, nullable=False)
    epistemic_separation_score: Mapped[float] = mapped_column(Float, nullable=False)
    objectivity_score: Mapped[float] = mapped_column(Float, nullable=False)
    contradiction_recall_score: Mapped[float] = mapped_column(Float, nullable=False)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    grader_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    benchmark: Mapped["EvalBenchmark"] = relationship(back_populates="eval_runs")
