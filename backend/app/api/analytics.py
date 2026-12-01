"""Data Science, EDA, Data Cleaning, and Executive BI Analytics API routes."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analytics.cleaning import run_cleaning_pipeline
from app.analytics.eda import compute_eda_summary, compute_filtered_bi_analytics
from app.api.deps import require_permission
from app.core.config import get_settings
from app.database.session import get_db
from app.models.auth import User

router = APIRouter(prefix="/analytics", tags=["Data Analytics & BI"])


@router.get("/eda")
def get_eda_report(
    current_user: User = Depends(require_permission("analytics", "read")),
    db: Session = Depends(get_db),
):
    """Run live Exploratory Data Analysis on actual CRM PostgreSQL records."""
    return compute_eda_summary(db)


@router.post("/clean-pipeline")
def trigger_data_cleaning_pipeline(
    current_user: User = Depends(require_permission("ml", "train")),
):
    """Execute the automated raw -> processed data cleaning pipeline and return quality metrics."""
    settings = get_settings()
    data_dir = Path(settings.DATA_DIR)
    reports = run_cleaning_pipeline(
        raw_dir=data_dir / "raw",
        processed_dir=data_dir / "processed",
    )
    return {"reports": reports}


@router.get("/revenue")
def revenue_analytics(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    industry: Optional[str] = None,
    sales_rep_id: Optional[int] = None,
    segment_name: Optional[str] = None,
    current_user: User = Depends(require_permission("analytics", "read")),
    db: Session = Depends(get_db),
):
    bi = compute_filtered_bi_analytics(
        db,
        start_date=start_date,
        end_date=end_date,
        industry=industry,
        sales_rep_id=sales_rep_id,
        segment_name=segment_name,
    )
    return bi["revenue"]


@router.get("/customers")
def customer_analytics(
    industry: Optional[str] = None,
    sales_rep_id: Optional[int] = None,
    segment_name: Optional[str] = None,
    current_user: User = Depends(require_permission("analytics", "read")),
    db: Session = Depends(get_db),
):
    bi = compute_filtered_bi_analytics(
        db,
        industry=industry,
        sales_rep_id=sales_rep_id,
        segment_name=segment_name,
    )
    return bi["customers"]


@router.get("/sales")
def sales_analytics(
    industry: Optional[str] = None,
    sales_rep_id: Optional[int] = None,
    lead_source: Optional[str] = None,
    current_user: User = Depends(require_permission("analytics", "read")),
    db: Session = Depends(get_db),
):
    bi = compute_filtered_bi_analytics(
        db,
        industry=industry,
        sales_rep_id=sales_rep_id,
        lead_source=lead_source,
    )
    return bi["sales"]


@router.get("/conversion")
def conversion_analytics(
    current_user: User = Depends(require_permission("analytics", "read")),
    db: Session = Depends(get_db),
):
    eda = compute_eda_summary(db)
    return {"lead_conversion_by_source": eda["lead_conversion_by_source"]}


@router.get("/executive-bi")
def executive_bi_dashboard(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    industry: Optional[str] = Query(None),
    sales_rep_id: Optional[int] = Query(None),
    lead_source: Optional[str] = Query(None),
    segment_name: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("analytics", "read")),
    db: Session = Depends(get_db),
):
    """Combined filterable Executive Business Intelligence payload."""
    return compute_filtered_bi_analytics(
        db,
        start_date=start_date,
        end_date=end_date,
        industry=industry,
        sales_rep_id=sales_rep_id,
        lead_source=lead_source,
        segment_name=segment_name,
    )
