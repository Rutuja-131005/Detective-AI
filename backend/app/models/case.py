from datetime import datetime, timezone
from typing import List

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Case(Base):
    """Investigation dossier model matching AI Detective case metadata."""

    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subtitle: Mapped[str] = mapped_column(String(200), nullable=False, default="Active Forensic Workspace")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    difficulty: Mapped[str] = mapped_column(String(32), nullable=False, default="Medium")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Active")
    extraction_progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    evidence_documents: Mapped[List["EvidenceDocument"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    timeline_events: Mapped[List["TimelineEvent"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    contradictions: Mapped[List["Contradiction"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
    suspects: Mapped[List["Suspect"]] = relationship(  # noqa: F821
        back_populates="case",
        cascade="all, delete-orphan",
    )
