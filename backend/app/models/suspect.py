from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Suspect(Base):
    """Suspect or person-of-interest profile tied to an investigation case."""

    __tablename__ = "suspects"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, index=True)
    case_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    role: Mapped[str] = mapped_column(String(140), nullable=False)
    alibi_status: Mapped[str] = mapped_column(String(32), nullable=False, default="Unverified")
    confidence_assessment: Mapped[str] = mapped_column(Text, nullable=False, default="")

    case: Mapped["Case"] = relationship(back_populates="suspects")  # noqa: F821
