"""Machine Learning inference, training, and Model Registry API endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.ml.churn_prediction import predict_customer_churn, train_churn_models
from app.ml.forecasting_clv import train_and_generate_sales_forecast, train_and_predict_clv
from app.ml.lead_scoring import score_leads, train_lead_scoring_models
from app.ml.nlp_anomaly import analyze_feedback_sentiment, detect_business_anomalies
from app.ml.registry import activate_model_version
from app.ml.segmentation import train_and_assign_customer_segments
from app.models.auth import User
from app.models.crm import Customer
from app.models.ml import ChurnPrediction, CustomerSegment, LeadPrediction, ModelRegistry, SalesForecast
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/ml", tags=["Machine Learning & Model Registry"])


class ScoreIdsRequest(BaseModel):
    ids: Optional[list[int]] = None


@router.post("/lead-scoring/train")
def train_lead_scoring(
    request: Request,
    current_user: User = Depends(require_permission("ml", "train")),
    db: Session = Depends(get_db),
):
    result = train_lead_scoring_models(db, created_by_id=current_user.id)
    record_audit_log(
        db,
        user_id=current_user.id,
        action="ML_TRAIN_LEAD_SCORING",
        resource_type="model_registry",
        details={"active_model": result["active_model"], "version": result["version"]},
        request=request,
    )
    db.commit()
    return result


@router.post("/lead-scoring")
def run_lead_scoring(
    payload: Optional[ScoreIdsRequest] = None,
    current_user: User = Depends(require_permission("ml", "read")),
    db: Session = Depends(get_db),
):
    try:
        return score_leads(db, lead_ids=payload.ids if payload else None)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/lead-scoring/summary")
def get_lead_scoring_summary(
    current_user: User = Depends(require_permission("ml", "read")),
    db: Session = Depends(get_db),
):
    counts = [
        {"category": r.lead_category, "count": int(r.cnt), "avg_probability": round(float(r.avg_p), 2)}
        for r in db.execute(
            select(
                LeadPrediction.lead_category,
                func.count(LeadPrediction.id).label("cnt"),
                func.avg(LeadPrediction.conversion_probability).label("avg_p"),
            ).group_by(LeadPrediction.lead_category)
        ).all()
    ]
    return {"breakdown": counts}


@router.post("/churn-prediction/train")
def train_churn(
    request: Request,
    current_user: User = Depends(require_permission("ml", "train")),
    db: Session = Depends(get_db),
):
    result = train_churn_models(db, created_by_id=current_user.id)
    record_audit_log(
        db,
        user_id=current_user.id,
        action="ML_TRAIN_CHURN",
        resource_type="model_registry",
        details={"active_model": result["active_model"], "version": result["version"]},
        request=request,
    )
    db.commit()
    return result


@router.post("/churn-prediction")
def run_churn_prediction(
    payload: Optional[ScoreIdsRequest] = None,
    current_user: User = Depends(require_permission("ml", "read")),
    db: Session = Depends(get_db),
):
    try:
        return predict_customer_churn(db, customer_ids=payload.ids if payload else None)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/churn-prediction/high-risk")
def get_high_risk_churn_dashboard(
    limit: int = 50,
    current_user: User = Depends(require_permission("ml", "read")),
    db: Session = Depends(get_db),
):
    """Return high-risk active customers (explicitly separated from confirmed churn)."""
    rows = db.execute(
        select(ChurnPrediction, Customer)
        .join(Customer, Customer.id == ChurnPrediction.customer_id)
        .where(ChurnPrediction.is_confirmed_churn.is_(False))
        .order_by(ChurnPrediction.churn_probability.desc())
        .limit(min(limit, 200))
    ).all()
    confirmed_count = db.scalar(
        select(func.count(Customer.id)).where(Customer.status == "churned_confirmed")
    ) or 0
    return {
        "confirmed_churn_count": int(confirmed_count),
        "predictions": [
            {
                "customer_id": cust.id,
                "customer_code": cust.customer_code,
                "name": cust.name,
                "company": cust.company,
                "industry": cust.industry,
                "total_revenue": cust.total_revenue,
                "churn_probability": round(float(pred.churn_probability), 4),
                "risk_category": pred.risk_category,
                "is_confirmed_churn": pred.is_confirmed_churn,
                "contributing_factors": pred.contributing_factors_json or [],
                "recommended_actions": pred.recommended_actions_json or [],
            }
            for pred, cust in rows
        ],
    }


@router.post("/customer-segmentation/run")
def run_customer_segmentation(
    n_clusters: int = 6,
    current_user: User = Depends(require_permission("ml", "train")),
    db: Session = Depends(get_db),
):
    return train_and_assign_customer_segments(db, n_clusters=n_clusters, created_by_id=current_user.id)


@router.get("/customer-segmentation")
def get_customer_segmentation(
    current_user: User = Depends(require_permission("ml", "read")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(
            CustomerSegment.segment_name,
            func.count(CustomerSegment.id).label("customer_count"),
            func.avg(CustomerSegment.recency_days).label("avg_recency_days"),
            func.avg(CustomerSegment.frequency).label("avg_frequency"),
            func.avg(CustomerSegment.monetary_value).label("avg_monetary_value"),
            func.avg(CustomerSegment.silhouette_score).label("silhouette_score"),
        ).group_by(CustomerSegment.segment_name)
    ).all()

    return {
        "segments": [
            {
                "segment_name": r.segment_name,
                "customer_count": int(r.customer_count),
                "avg_recency_days": round(float(r.avg_recency_days or 0), 1),
                "avg_frequency": round(float(r.avg_frequency or 0), 2),
                "avg_monetary_value": round(float(r.avg_monetary_value or 0), 2),
                "silhouette_score": round(float(r.silhouette_score or 0), 4),
            }
            for r in rows
        ]
    }


@router.post("/sales-forecast/run")
def run_sales_forecast(
    horizon_months: int = 3,
    current_user: User = Depends(require_permission("ml", "train")),
    db: Session = Depends(get_db),
):
    return train_and_generate_sales_forecast(db, horizon_months=horizon_months, created_by_id=current_user.id)


@router.get("/sales-forecast")
def get_sales_forecast(
    current_user: User = Depends(require_permission("ml", "read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(SalesForecast).order_by(SalesForecast.period_start.asc())).all()
    future_rows = [r for r in rows if r.actual_revenue is None]
    return {
        "algorithm": rows[0].algorithm if rows else None,
        "metrics": {
            "mae": rows[0].mae if rows else None,
            "rmse": rows[0].rmse if rows else None,
            "mape": rows[0].mape if rows else None,
        },
        "next_month_prediction": future_rows[0].predicted_revenue if future_rows else None,
        "next_quarter_prediction": round(sum(r.predicted_revenue for r in future_rows[:3]), 2)
        if future_rows
        else None,
        "series": [
            {
                "period": r.period_start.strftime("%Y-%m"),
                "actual_revenue": r.actual_revenue,
                "predicted_revenue": r.predicted_revenue,
                "lower_ci": r.lower_ci,
                "upper_ci": r.upper_ci,
            }
            for r in rows[-24:]
        ],
    }


@router.post("/clv/run")
def run_clv_prediction(
    current_user: User = Depends(require_permission("ml", "train")),
    db: Session = Depends(get_db),
):
    return train_and_predict_clv(db, created_by_id=current_user.id)


@router.post("/sentiment/run")
def run_sentiment_analysis(
    use_transformer: bool = False,
    current_user: User = Depends(require_permission("ml", "train")),
    db: Session = Depends(get_db),
):
    return analyze_feedback_sentiment(db, use_transformer=use_transformer)


@router.get("/anomalies")
def get_anomalies(
    current_user: User = Depends(require_permission("ml", "read")),
    db: Session = Depends(get_db),
):
    return detect_business_anomalies(db)


@router.get("/models")
def list_registered_models(
    current_user: User = Depends(require_permission("ml", "read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(ModelRegistry).order_by(ModelRegistry.trained_at.desc())).all()
    return {
        "models": [
            {
                "id": r.id,
                "model_name": r.model_name,
                "model_type": r.model_type,
                "algorithm": r.algorithm,
                "version": r.version,
                "is_active": r.is_active,
                "training_rows": r.training_rows,
                "metrics": r.metrics_json,
                "feature_names": r.feature_names_json,
                "trained_at": r.trained_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/models/{model_id}/activate")
def activate_registered_model(
    model_id: int,
    current_user: User = Depends(require_permission("ml", "train")),
    db: Session = Depends(get_db),
):
    try:
        reg = activate_model_version(db, model_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": reg.id, "model_name": reg.model_name, "version": reg.version, "is_active": True}
