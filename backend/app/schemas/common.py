"""Shared Pydantic v2 schema mixins and epistemic validation helpers."""

from datetime import datetime
from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, ConfigDict

from app.models.enums import EpistemicCategory

T = TypeVar("T")


class OrmReadSchema(BaseModel):
    """Base schema configured for SQLAlchemy ORM attribute serialization."""

    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse(BaseModel, Generic[T]):
    """Consistent paginated list envelope across REST endpoints."""

    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class ActionResponse(BaseModel):
    """Consistent confirmation envelope for non-resource action endpoints."""

    ok: bool = True
    message: str


class TimestampSchema(OrmReadSchema):
    created_at: datetime
    updated_at: datetime


class SoftDeleteSchema(OrmReadSchema):
    deleted_at: Optional[datetime] = None
    deleted_by_id: Optional[str] = None


def validate_epistemic_integrity(
    is_ai_generated: bool,
    epistemic_category: EpistemicCategory | str,
    human_verified_by_id: Optional[str] = None,
) -> None:
    """Enforce that AI-generated interpretations are never stored as verified observations."""
    category = (
        epistemic_category.value
        if isinstance(epistemic_category, EpistemicCategory)
        else epistemic_category
    )
    if is_ai_generated and category in (
        EpistemicCategory.ORIGINAL_SOURCE.value,
        EpistemicCategory.VERIFIED_OBSERVATION.value,
    ):
        raise ValueError(
            "AI-generated content cannot be classified as ORIGINAL_SOURCE or VERIFIED_OBSERVATION."
        )
    if category == EpistemicCategory.VERIFIED_OBSERVATION.value and not human_verified_by_id:
        raise ValueError(
            "VERIFIED_OBSERVATION classification requires human_verified_by_id sign-off."
        )
