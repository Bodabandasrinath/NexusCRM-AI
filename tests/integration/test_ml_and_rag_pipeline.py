"""End-to-end integration test for Synthetic Data, Cleaning, EDA, ML Models, Registry, Recommendations, and RAG AI."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.generate_data import generate_synthetic_crm
from app.analytics.cleaning import run_cleaning_pipeline
from app.ml.churn_prediction import predict_customer_churn, train_churn_models
from app.ml.forecasting_clv import train_and_generate_sales_forecast, train_and_predict_clv
from app.ml.lead_scoring import score_leads, train_lead_scoring_models
from app.ml.nlp_anomaly import analyze_feedback_sentiment, detect_business_anomalies
from app.ml.segmentation import train_and_assign_customer_segments
from app.rag.vector_store import ingest_crm_documents


def test_full_data_science_ml_and_rag_pipeline(client, test_db, tmp_path, monkeypatch):
    test_engine, TestSession = test_db
    db_url = str(test_engine.url)

    # Isolate generated raw/processed/models/chroma paths inside tmp_path for clean test isolation
    raw_dir = tmp_path / "raw"
    proc_dir = tmp_path / "processed"
    models_dir = tmp_path / "models"
    chroma_dir = tmp_path / "chromadb"
    monkeypatch.setenv("MODELS_DIR", str(models_dir))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(chroma_dir))
    from app.core.config import get_settings
    get_settings.cache_clear()

    # 1. Generate realistic synthetic dataset (scale=0.025 -> ~250 customers, 375 leads, 500 transactions)
    counts = generate_synthetic_crm(
        database_url=db_url,
        scale=0.025,
        seed=42,
        raw_dir=raw_dir,
        reset_synthetic=True,
    )
    assert counts["customers"] >= 250
    assert counts["leads"] >= 375
    assert (raw_dir / "customers_raw.csv").exists()
    assert (raw_dir / "leads_raw.csv").exists()

    # 2. Data cleaning pipeline
    clean_reports = run_cleaning_pipeline(raw_dir=raw_dir, processed_dir=proc_dir)
    assert len(clean_reports) == 3
    cust_rep = next(r for r in clean_reports if r["dataset_name"] == "customers")
    assert cust_rep["duplicates_removed"] > 0
    assert cust_rep["missing_values_after"] <= cust_rep["missing_values_before"]

    # 3. Train & evaluate all ML models + sentiment + anomalies + ChromaDB ingestion
    with TestSession() as db:
        seg_res = train_and_assign_customer_segments(db)
        assert seg_res["total_customers_segmented"] >= 250
        assert -1.0 <= seg_res["silhouette_score"] <= 1.0

        lead_train = train_lead_scoring_models(db)
        assert len(lead_train["comparison"]) == 3
        assert lead_train["best_metrics"]["roc_auc"] > 0.55
        lead_inf = score_leads(db)
        assert lead_inf["scored"] >= 375

        churn_train = train_churn_models(db)
        assert len(churn_train["comparison"]) == 3
        churn_inf = predict_customer_churn(db)
        assert churn_inf["total_evaluated"] >= 250

        fc_res = train_and_generate_sales_forecast(db)
        assert fc_res["next_month_prediction"] >= 0
        assert "rmse" in fc_res["evaluation"]

        clv_res = train_and_predict_clv(db)
        assert clv_res["customers_scored"] >= 250

        sent_res = analyze_feedback_sentiment(db)
        assert sent_res["analyzed"] >= 200

        anom_res = detect_business_anomalies(db)
        assert "anomalies" in anom_res

        rag_ingest = ingest_crm_documents(db, max_records_per_source=100)
        assert rag_ingest["chunks_indexed"] > 0

    # 4. Login as seeded Super Admin and test Analytics, ML, Recommendations, and AI Assistant APIs
    login_res = client.post(
        "/api/auth/login",
        json={"email": "superadmin@nexuscrm.ai", "password": "NexusDemo123!"},
    )
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    eda_res = client.get("/api/analytics/eda", headers=headers)
    assert eda_res.status_code == 200
    assert eda_res.json()["row_counts"]["customers"] >= 250

    bi_res = client.get("/api/analytics/executive-bi", headers=headers)
    assert bi_res.status_code == 200
    assert bi_res.json()["revenue"]["total_revenue"] > 0

    models_res = client.get("/api/ml/models", headers=headers)
    assert models_res.status_code == 200
    assert len(models_res.json()["models"]) >= 9

    recs_res = client.get("/api/recommendations", headers=headers)
    assert recs_res.status_code == 200
    assert len(recs_res.json()["recommendations"]) >= 1

    for q in [
        "Who are our highest-value customers?",
        "Show customers with high churn risk.",
        "Which leads have the highest conversion probability?",
        "What is our predicted revenue next month?",
        "What are the most common customer complaints?",
    ]:
        ai_res = client.post("/api/ai/chat", headers=headers, json={"question": q})
        assert ai_res.status_code == 200
        body = ai_res.json()
        assert body["answer"]
        assert body["explanation"]
        assert isinstance(body["recommended_actions"], list)

    get_settings.cache_clear()
