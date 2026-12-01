"""Predictive Lead Scoring (Logistic Regression, Random Forest, XGBoost) with strict anti-leakage pipelines."""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy import delete
from sqlalchemy.orm import Session
from xgboost import XGBClassifier

from app.ml.registry import load_active_model, save_model_artifact
from app.models.ml import LeadPrediction

CATEGORICAL_FEATURES = ["lead_source", "industry", "company_size", "assigned_rep_id"]
NUMERIC_FEATURES = [
    "budget",
    "num_interactions",
    "email_engagement",
    "meeting_frequency",
    "lead_age_days",
]
ALL_LEAD_FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES


def build_lead_feature_frame(db: Session, lead_ids: Optional[list[int]] = None) -> pd.DataFrame:
    """Assemble lead scoring feature matrix from PostgreSQL leads and sales_activities."""
    where_clause = ""
    if lead_ids:
        id_list = ",".join(str(int(i)) for i in lead_ids)
        where_clause = f"WHERE l.id IN ({id_list})"

    query = f"""
        SELECT
            l.id AS lead_id,
            l.lead_source,
            COALESCE(l.industry, 'Unknown') AS industry,
            COALESCE(l.company_size, '11-50') AS company_size,
            CAST(COALESCE(l.assigned_rep_id, 0) AS TEXT) AS assigned_rep_id,
            l.budget,
            l.status,
            l.created_at,
            COALESCE(a.total_acts, 0) AS num_interactions,
            COALESCE(a.email_acts, 0) AS email_engagement,
            COALESCE(a.meeting_acts, 0) AS meeting_frequency
        FROM leads l
        LEFT JOIN (
            SELECT
                lead_id,
                COUNT(*) AS total_acts,
                SUM(CASE WHEN activity_type = 'email' THEN 1 ELSE 0 END) AS email_acts,
                SUM(CASE WHEN activity_type = 'meeting' THEN 1 ELSE 0 END) AS meeting_acts
            FROM sales_activities
            WHERE lead_id IS NOT NULL
            GROUP BY lead_id
        ) a ON a.lead_id = l.id
        {where_clause}
    """
    df = pd.read_sql(query, db.bind)
    if len(df) == 0:
        return df

    created_dt = pd.to_datetime(df["created_at"], utc=True, errors="coerce")
    now_ts = pd.Timestamp.now(tz="UTC")
    df["lead_age_days"] = (now_ts - created_dt).dt.total_seconds().div(86400.0).clip(lower=0.0).fillna(15.0)
    df["assigned_rep_id"] = df["assigned_rep_id"].astype(str)
    return df


def _build_preprocessor() -> ColumnTransformer:
    num_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    cat_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        [
            ("num", num_pipe, NUMERIC_FEATURES),
            ("cat", cat_pipe, CATEGORICAL_FEATURES),
        ]
    )


def _evaluate_binary_classifier(y_true: np.ndarray, y_prob: np.ndarray) -> dict[str, Any]:
    y_pred = (y_prob >= 0.5).astype(int)
    prec_curve, rec_curve, _ = precision_recall_curve(y_true, y_prob)
    # Downsample PR curve to <= 12 clean points for UI plotting
    idx = np.linspace(0, len(prec_curve) - 1, min(12, len(prec_curve)), dtype=int)
    pr_points = [
        {"recall": round(float(rec_curve[i]), 3), "precision": round(float(prec_curve[i]), 3)}
        for i in idx
    ]
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
    return {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4) if len(np.unique(y_true)) > 1 else 0.5,
        "confusion_matrix": cm,
        "pr_curve": pr_points,
    }


def _extract_top_factors(pipeline: Pipeline, top_n: int = 5) -> list[dict[str, Any]]:
    pre: ColumnTransformer = pipeline.named_steps["preprocessor"]
    clf = pipeline.named_steps["classifier"]
    names = list(pre.get_feature_names_out())
    if hasattr(clf, "feature_importances_"):
        weights = clf.feature_importances_
    elif hasattr(clf, "coef_"):
        weights = np.abs(clf.coef_[0])
    else:
        return []
    pairs = sorted(zip(names, weights), key=lambda x: float(x[1]), reverse=True)[:top_n]
    return [
        {"feature": n.replace("num__", "").replace("cat__", ""), "importance": round(float(w), 4)}
        for n, w in pairs
    ]


def train_lead_scoring_models(db: Session, *, created_by_id: Optional[int] = None) -> dict[str, Any]:
    """Train Logistic Regression, Random Forest, and XGBoost on historical Converted vs Lost/Aged leads."""
    df = build_lead_feature_frame(db)
    # Train only on resolved outcomes or aged leads (>30 days) to prevent ambiguous target noise
    train_df = df[df["status"].isin(["Converted", "Lost"]) | (df["lead_age_days"] >= 30)].copy()
    if len(train_df) < 40:
        train_df = df.copy()
    if len(train_df) < 20:
        raise ValueError("Not enough lead records to train lead scoring models.")

    y = (train_df["status"] == "Converted").astype(int).to_numpy()
    if len(np.unique(y)) < 2:
        raise ValueError("Lead training set requires both Converted and non-converted examples.")

    X = train_df[ALL_LEAD_FEATURES].copy()

    # Split strictly BEFORE fitting any imputation, scaling, or encoding
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    candidates = {
        "LogisticRegression": LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42),
        "RandomForest": RandomForestClassifier(
            n_estimators=160, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1
        ),
        "XGBoost": XGBClassifier(
            n_estimators=160,
            max_depth=5,
            learning_rate=0.08,
            subsample=0.85,
            colsample_bytree=0.85,
            eval_metric="logloss",
            random_state=42,
        ),
    }

    trained_results: list[dict[str, Any]] = []
    best_algo = ""
    best_auc = -1.0
    best_pipeline = None
    best_metrics: dict[str, Any] = {}

    for algo_name, estimator in candidates.items():
        pipe = Pipeline(
            [
                ("preprocessor", _build_preprocessor()),
                ("classifier", estimator),
            ]
        )
        pipe.fit(X_train, y_train)
        probs = pipe.predict_proba(X_test)[:, 1]
        metrics = _evaluate_binary_classifier(y_test, probs)
        metrics["top_factors"] = _extract_top_factors(pipe)
        trained_results.append({"algorithm": algo_name, "metrics": metrics, "pipeline": pipe})
        if metrics["roc_auc"] > best_auc:
            best_auc = metrics["roc_auc"]
            best_algo = algo_name
            best_pipeline = pipe
            best_metrics = metrics

    comparison = []
    active_registry = None
    for item in trained_results:
        is_best = item["algorithm"] == best_algo
        reg = save_model_artifact(
            db,
            model_obj=item["pipeline"],
            domain_dir="lead_scoring",
            model_name="lead_scoring",
            model_type="classification",
            algorithm=item["algorithm"],
            metrics=item["metrics"],
            feature_names=ALL_LEAD_FEATURES,
            training_rows=len(X_train),
            activate=is_best,
            created_by_id=created_by_id,
        )
        if is_best:
            active_registry = reg
        comparison.append(
            {
                "registry_id": reg.id,
                "algorithm": item["algorithm"],
                "version": reg.version,
                "is_active": is_best,
                **item["metrics"],
            }
        )

    assert active_registry is not None and best_pipeline is not None
    return {
        "active_model": best_algo,
        "version": active_registry.version,
        "training_rows": len(X_train),
        "test_rows": len(X_test),
        "comparison": comparison,
        "best_metrics": best_metrics,
    }


def _lead_category(score_pct: float) -> str:
    if score_pct >= 70.0:
        return "Hot"
    if score_pct >= 40.0:
        return "Warm"
    return "Cold"


def score_leads(db: Session, lead_ids: Optional[list[int]] = None) -> dict[str, Any]:
    """Score leads using the active serialized lead scoring model (never trains on API request)."""
    reg, pipeline = load_active_model(db, "lead_scoring")
    df = build_lead_feature_frame(db, lead_ids=lead_ids)
    if len(df) == 0:
        return {"scored": 0, "predictions": []}

    probs = pipeline.predict_proba(df[ALL_LEAD_FEATURES])[:, 1] * 100.0
    top_factors = reg.metrics_json.get("top_factors", [])

    if lead_ids:
        db.execute(delete(LeadPrediction).where(LeadPrediction.lead_id.in_(lead_ids)))
    else:
        db.execute(delete(LeadPrediction))

    pred_objs: list[LeadPrediction] = []
    preview: list[dict[str, Any]] = []
    for idx, row in enumerate(df.itertuples(index=False)):
        prob = round(float(probs[idx]), 2)
        cat = _lead_category(prob)
        pred_objs.append(
            LeadPrediction(
                lead_id=int(row.lead_id),
                model_version_id=reg.id,
                conversion_probability=prob,
                lead_category=cat,
                top_factors_json=top_factors,
            )
        )
        if len(preview) < 25:
            preview.append(
                {
                    "lead_id": int(row.lead_id),
                    "conversion_probability": prob,
                    "lead_category": cat,
                    "top_factors": top_factors,
                }
            )

    db.add_all(pred_objs)
    db.commit()
    return {
        "model_version": reg.version,
        "algorithm": reg.algorithm,
        "scored": len(pred_objs),
        "summary": {
            "Hot": int(sum(1 for p in pred_objs if p.lead_category == "Hot")),
            "Warm": int(sum(1 for p in pred_objs if p.lead_category == "Warm")),
            "Cold": int(sum(1 for p in pred_objs if p.lead_category == "Cold")),
        },
        "predictions": preview,
    }
