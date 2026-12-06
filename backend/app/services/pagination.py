"""Shared SQLAlchemy pagination helper."""

import math
from typing import Any, List, Tuple

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def paginate_scalars(
    db: Session,
    stmt: Select[Any],
    page: int,
    page_size: int,
) -> Tuple[List[Any], int, int]:
    """Execute a paginated scalar query and return (items, total, total_pages)."""
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(db.scalar(count_stmt) or 0)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size
    items = list(db.scalars(stmt.offset(offset).limit(page_size)).all())
    return items, total, total_pages
