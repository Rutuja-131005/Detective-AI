from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import get_settings
from app.database.base import Base
from app.database.pgvector_support import get_embedding_column_type

_settings = get_settings()


class EvidenceDocument(Base):
    """Immutable evidence artifact with optional pgvector semantic embedding."""

    __tablename__ = "evidence_documents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, index=True)
    case_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False, default="TXT")
    source_category: Mapped[str] = mapped_column(String(64), nullable=False, default="Document")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="Verified")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suspect: Mapped[str] = mapped_column(String(120), nullable=False, default="Unidentified")
    location: Mapped[str] = mapped_column(String(160), nullable=False, default="Unspecified")
    extracted_claims: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    embedding: Mapped[Optional[Any]] = mapped_column(
        get_embedding_column_type(_settings.embedding_dimensions),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    case: Mapped["Case"] = relationship(back_populates="evidence_documents")  # noqa: F821
