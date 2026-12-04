from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Contradiction(Base):
    """Objective claim discrepancy between two indexed evidence artifacts."""

    __tablename__ = "contradictions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, index=True)
    case_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    suspect: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Possible")
    claim_a: Mapped[str] = mapped_column(Text, nullable=False)
    source_a: Mapped[str] = mapped_column(String(32), nullable=False)
    claim_b: Mapped[str] = mapped_column(Text, nullable=False)
    source_b: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    case: Mapped["Case"] = relationship(back_populates="contradictions")  # noqa: F821
