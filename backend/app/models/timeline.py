from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class TimelineEvent(Base):
    """Chronological event extracted from case evidence."""

    __tablename__ = "timeline_events"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, index=True)
    case_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    date_label: Mapped[str] = mapped_column(String(64), nullable=False)
    time_label: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    location: Mapped[str] = mapped_column(String(160), nullable=False)
    verification: Mapped[str] = mapped_column(String(32), nullable=False, default="verified")

    case: Mapped["Case"] = relationship(back_populates="timeline_events")  # noqa: F821
