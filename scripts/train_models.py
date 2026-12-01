"""Offline ML training & inference pipeline script for NexusCRM AI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.database.session import build_engine
from app.ml.churn_prediction import predict_customer_churn, train_churn_models
from app.ml.forecasting_clv import train_and_generate_sales_forecast, train_and_predict_clv
from app.ml.lead_scoring import score_leads, train_lead_scoring_models
from app.ml.nlp_anomaly import analyze_feedback_sentiment, detect_business_anomalies
from app.ml.segmentation import train_and_assign_customer_segments
from app.rag.vector_store import ingest_crm_documents


def train_all_models(database_url: str | None = None) -> dict:
    """Train all ML models, score leads/customers, compute forecasts/CLV/sentiment, and index ChromaDB."""
    eng = build_engine(database_url)
    summary: dict = {}
    with Session(eng) as db:
        summary["segmentation"] = train_and_assign_customer_segments(db)
        summary["lead_scoring_train"] = train_lead_scoring_models(db)
        summary["lead_scoring_inference"] = score_leads(db)
        summary["churn_train"] = train_churn_models(db)
        summary["churn_inference"] = predict_customer_churn(db)
        summary["sales_forecast"] = train_and_generate_sales_forecast(db)
        summary["clv"] = train_and_predict_clv(db)
        summary["sentiment"] = analyze_feedback_sentiment(db)
        summary["anomalies"] = detect_business_anomalies(db)
        summary["rag_ingestion"] = ingest_crm_documents(db)
    eng.dispose()
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train all NexusCRM AI ML models.")
    parser.add_argument("--database-url", type=str, default=None)
    args = parser.parse_args()
    res = train_all_models(database_url=args.database_url)
    print(json.dumps(res, indent=2, default=str))
