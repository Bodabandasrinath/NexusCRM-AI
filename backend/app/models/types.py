"""Cross-dialect SQLAlchemy column types favoring PostgreSQL native types."""

from sqlalchemy import JSON, DateTime
from sqlalchemy.dialects.postgresql import JSONB

JSONType = JSON().with_variant(JSONB(), "postgresql")
TimestampTZ = DateTime(timezone=True)
