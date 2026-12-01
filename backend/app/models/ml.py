"""Machine Learning model registry and predictive analytics ORM models."""

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import Boolean, Date, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.auth import utcnow
from app.models.types import JSONType, TimestampTZ


class ModelRegistry(Base):
    """Versioned trained ML artifacts, evaluation metrics, and active deployment state."""

    __tablename__ = "model_registry"
    __table_args__ = (
        Index("ix_model_registry_name_active", "model_name", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    model_type: Mapped[str] = mapped_column(String(40), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(255), nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    feature_names_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False)
    training_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    trained_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )


class CustomerSegment(Base):
    """K-Means RFM+CLV customer segmentation assignments."""

    __tablename__ = "customer_segments"
    __table_args__ = (Index("ix_customer_segments_name", "segment_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_version_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("model_registry.id", ondelete="SET NULL"), index=True
    )
    cluster_id: Mapped[int] = mapped_column(Integer, nullable=False)
    segment_name: Mapped[str] = mapped_column(String(64), nullable=False)
    recency_days: Mapped[float] = mapped_column(Float, nullable=False)
    frequency: Mapped[int] = mapped_column(Integer, nullable=False)
    monetary_value: Mapped[float] = mapped_column(Float, nullable=False)
    silhouette_score: Mapped[Optional[float]] = mapped_column(Float)
    assigned_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)


class LeadPrediction(Base):
    """Persisted predictive lead scores, categories, and top explanation factors."""

    __tablename__ = "lead_predictions"
    __table_args__ = (
        Index("ix_lead_predictions_category", "lead_category"),
        Index("ix_lead_predictions_predicted_at", "predicted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_version_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("model_registry.id", ondelete="SET NULL"), index=True
    )
    conversion_probability: Mapped[float] = mapped_column(Float, nullable=False)
    lead_category: Mapped[str] = mapped_column(String(16), nullable=False)
    top_factors_json: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSONType)
    predicted_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)


class ChurnPrediction(Base):
    """Persisted customer churn risk probabilities (distinct from confirmed churn)."""

    __tablename__ = "churn_predictions"
    __table_args__ = (
        Index("ix_churn_predictions_risk", "risk_category"),
        Index("ix_churn_predictions_predicted_at", "predicted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_version_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("model_registry.id", ondelete="SET NULL"), index=True
    )
    churn_probability: Mapped[float] = mapped_column(Float, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(24), nullable=False)
    is_confirmed_churn: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    contributing_factors_json: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSONType)
    recommended_actions_json: Mapped[Optional[list[str]]] = mapped_column(JSONType)
    predicted_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)


class SalesForecast(Base):
    """Time-series sales revenue forecasts with confidence intervals and error metrics."""

    __tablename__ = "sales_forecasts"
    __table_args__ = (Index("ix_sales_forecasts_period", "granularity", "period_start"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("model_registry.id", ondelete="SET NULL"), index=True
    )
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    granularity: Mapped[str] = mapped_column(String(24), default="monthly", nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    actual_revenue: Mapped[Optional[float]] = mapped_column(Float)
    predicted_revenue: Mapped[float] = mapped_column(Float, nullable=False)
    lower_ci: Mapped[Optional[float]] = mapped_column(Float)
    upper_ci: Mapped[Optional[float]] = mapped_column(Float)
    mae: Mapped[Optional[float]] = mapped_column(Float)
    rmse: Mapped[Optional[float]] = mapped_column(Float)
    mape: Mapped[Optional[float]] = mapped_column(Float)
    generated_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
