"""Pagination and unique business code helpers."""

import math
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def paginate_query(db: Session, stmt: Any, page: int, page_size: int) -> tuple[list[Any], int, int]:
    """Execute a paginated SQLAlchemy 2.0 select statement."""
    safe_page = max(1, page)
    safe_size = min(max(1, page_size), 100)
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(db.scalar(count_stmt) or 0)
    total_pages = max(1, math.ceil(total / safe_size)) if total > 0 else 1
    rows = db.scalars(stmt.offset((safe_page - 1) * safe_size).limit(safe_size)).all()
    return list(rows), total, total_pages


def generate_code(prefix: str) -> str:
    """Generate a short collision-resistant business identifier."""
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"
