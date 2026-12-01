"""Customer Churn Prediction (Logistic Regression, Random Forest, XGBoost) clearly separated from confirmed churn."""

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
from app.models.ml import ChurnPrediction

CHURN_CAT_FEATURES = ["industry", "customer_type"]
CHURN_NUM_FEATURES = [
    "purchase_frequency",
    "days_since_last_purchase",
    "engagement_activities",
    "support_ticket_frequency",
    "negative_feedback_count",
    "purchase_decline_ratio",
    "account_age_days",
    "avg_csat",
]
ALL_CHURN_FEATURES = CHURN_CAT_FEATURES + CHURN_NUM_FEATURES


def build_churn_feature_frame(db: Session, customer_ids: Optional[list[int]] = None) -> pd.DataFrame:
    """Build per-customer churn feature matrix from transactions, activities, tickets, and feedback."""
    where_clause = ""
    if customer_ids:
        ids = ",".join(str(int(i)) for i in customer_ids)
        where_clause = f"WHERE c.id IN ({ids})"

    query = f"""
        SELECT
            c.id AS customer_id,
            c.name,
            c.company,
            c.industry,
            c.customer_type,
            c.signup_date,
            c.status,
            COALESCE(rfm.frequency, 0) AS purchase_frequency,
            COALESCE(rfm.recency_days, 180.0) AS days_since_last_purchase,
            COALESCE(act.act_count, 0) AS engagement_activities,
            COALESCE(rfm.total_tickets, 0) AS support_ticket_frequency,
            COALESCE(fb.neg_count, 0) AS negative_feedback_count,
            COALESCE(tck.avg_csat, 3.5) AS avg_csat,
            COALESCE(tx_recent.recent_rev, 0.0) AS recent_90d_rev,
            COALESCE(tx_prev.prev_rev, 0.0) AS prev_90d_rev
        FROM customers c
        LEFT JOIN v_customer_rfm rfm ON rfm.customer_id = c.id
        LEFT JOIN (
            SELECT customer_id, COUNT(*) AS act_count
            FROM sales_activities
            WHERE customer_id IS NOT NULL
            GROUP BY customer_id
        ) act ON act.customer_id = c.id
        LEFT JOIN (
            SELECT customer_id, SUM(CASE WHEN sentiment_label = 'negative' THEN 1 ELSE 0 END) AS neg_count
            FROM customer_feedback
            GROUP BY customer_id
        ) fb ON fb.customer_id = c.id
        LEFT JOIN (
            SELECT customer_id, AVG(csat_score) AS avg_csat
            FROM support_tickets
            WHERE csat_score IS NOT NULL
            GROUP BY customer_id
        ) tck ON tck.customer_id = c.id
        LEFT JOIN (
            SELECT customer_id, SUM(amount) AS recent_rev
            FROM transactions
            WHERE status = 'completed' AND transaction_date >= '2026-08-01'
            GROUP BY customer_id
        ) tx_recent ON tx_recent.customer_id = c.id
        LEFT JOIN (
            SELECT customer_id, SUM(amount) AS prev_rev
            FROM transactions
            WHERE status = 'completed' AND transaction_date >= '2026-04-01' AND transaction_date < '2026-08-01'
            GROUP BY customer_id
        ) tx_prev ON tx_prev.customer_id = c.id
        {where_clause}
    """
    df = pd.read_sql(query, db.bind)
    if len(df) == 0:
        return df

    signup_dt = pd.to_datetime(df["signup_date"], errors="coerce")
    df["account_age_days"] = (pd.Timestamp.now() - signup_dt).dt.days.clip(lower=1).fillna(90)
    df["purchase_decline_ratio"] = np.where(
        df["prev_90d_rev"] > 0,
        np.clip((df["prev_90d_rev"] - df["recent_90d_rev"]) / df["prev_90d_rev"], -1.0, 1.0),
        0.0,
    )
    return df


def _build_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        [
            (
                "num",
                Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]),
                CHURN_NUM_FEATURES,
            ),
            (
                "cat",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                CHURN_CAT_FEATURES,
            ),
        ]
    )


def _churn_metrics(y_true: np.ndarray, y_prob: np.ndarray) -> dict[str, Any]:
    y_pred = (y_prob >= 0.5).astype(int)
    return {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4) if len(np.unique(y_true)) > 1 else 0.5,
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
    }


def train_churn_models(db: Session, *, created_by_id: Optional[int] = None) -> dict[str, Any]:
    """Train Logistic Regression, Random Forest, and XGBoost on confirmed churn ground truth."""
    df = build_churn_feature_frame(db)
    if len(df) < 30:
        raise ValueError("Not enough customer records to train churn models.")

    y = (df["status"] == "churned_confirmed").astype(int).to_numpy()
    if len(np.unique(y)) < 2:
        raise ValueError("Churn training requires both retained and confirmed churned customers.")

    X = df[ALL_CHURN_FEATURES].copy()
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

    results = []
    best_algo = ""
    best_auc = -1.0
    best_metrics: dict[str, Any] = {}

    for algo, est in candidates.items():
        pipe = Pipeline([("preprocessor", _build_preprocessor()), ("classifier", est)])
        pipe.fit(X_train, y_train)
        probs = pipe.predict_proba(X_test)[:, 1]
        metrics = _churn_metrics(y_test, probs)
        pre = pipe.named_steps["preprocessor"]
        clf = pipe.named_steps["classifier"]
        names = list(pre.get_feature_names_out())
        weights = clf.feature_importances_ if hasattr(clf, "feature_importances_") else np.abs(clf.coef_[0])
        metrics["top_factors"] = [
            {"feature": n.replace("num__", "").replace("cat__", ""), "importance": round(float(w), 4)}
            for n, w in sorted(zip(names, weights), key=lambda p: float(p[1]), reverse=True)[:5]
        ]
        results.append({"algorithm": algo, "pipeline": pipe, "metrics": metrics})
        if metrics["roc_auc"] > best_auc:
            best_auc = metrics["roc_auc"]
            best_algo = algo
            best_metrics = metrics

    comparison = []
    active_reg = None
    for item in results:
        is_best = item["algorithm"] == best_algo
        reg = save_model_artifact(
            db,
            model_obj=item["pipeline"],
            domain_dir="churn_prediction",
            model_name="churn_prediction",
            model_type="classification",
            algorithm=item["algorithm"],
            metrics=item["metrics"],
            feature_names=ALL_CHURN_FEATURES,
            training_rows=len(X_train),
            activate=is_best,
            created_by_id=created_by_id,
        )
        if is_best:
            active_reg = reg
        comparison.append(
            {
                "registry_id": reg.id,
                "algorithm": item["algorithm"],
                "version": reg.version,
                "is_active": is_best,
                **item["metrics"],
            }
        )

    assert active_reg is not None
    return {
        "active_model": best_algo,
        "version": active_reg.version,
        "training_rows": len(X_train),
        "test_rows": len(X_test),
        "comparison": comparison,
        "best_metrics": best_metrics,
    }


def _risk_category(prob: float) -> str:
    if prob >= 0.65:
        return "High Risk"
    if prob >= 0.35:
        return "Medium Risk"
    return "Low Risk"


def _customer_retention_actions(row: Any, prob: float) -> tuple[list[dict[str, Any]], list[str]]:
    factors: list[dict[str, Any]] = []
    actions: list[str] = []

    if row.days_since_last_purchase > 90:
        factors.append({"factor": "Inactivity / Recency", "value": f"{int(row.days_since_last_purchase)} days since purchase"})
        actions.append("Schedule executive check-in and share personalized product adoption review.")
    if row.support_ticket_frequency >= 2:
        factors.append({"factor": "Elevated Support Load", "value": f"{int(row.support_ticket_frequency)} tickets"})
        actions.append("Audit open/recent support tickets and assign dedicated technical success specialist.")
    if row.negative_feedback_count >= 1 or row.avg_csat < 3.0:
        factors.append({"factor": "Low Satisfaction / Negative Feedback", "value": f"Avg CSAT {row.avg_csat:.1f}"})
        actions.append("Escalate account to Customer Success Manager for recovery call.")
    if row.purchase_decline_ratio > 0.25:
        factors.append({"factor": "Spend Contraction", "value": f"{int(row.purchase_decline_ratio * 100)}% QoQ drop"})
        actions.append("Offer flexible renewal terms or targeted value-tier optimization.")
    if not actions and prob >= 0.35:
        actions.append("Send proactive account health check and loyalty incentive.")
    return factors, actions


def predict_customer_churn(db: Session, customer_ids: Optional[list[int]] = None) -> dict[str, Any]:
    """Score customers with active churn model. Confirmed churn is flagged separately from risk predictions."""
    reg, pipeline = load_active_model(db, "churn_prediction")
    df = build_churn_feature_frame(db, customer_ids=customer_ids)
    if len(df) == 0:
        return {"scored": 0, "predictions": []}

    probs = pipeline.predict_proba(df[ALL_CHURN_FEATURES])[:, 1]

    if customer_ids:
        db.execute(delete(ChurnPrediction).where(ChurnPrediction.customer_id.in_(customer_ids)))
    else:
        db.execute(delete(ChurnPrediction))

    objs: list[ChurnPrediction] = []
    high_risk_preview: list[dict[str, Any]] = []

    for idx, row in enumerate(df.itertuples(index=False)):
        prob = round(float(probs[idx]), 4)
        confirmed = row.status == "churned_confirmed"
        risk = _risk_category(prob)
        factors, actions = _customer_retention_actions(row, prob)
        objs.append(
            ChurnPrediction(
                customer_id=int(row.customer_id),
                model_version_id=reg.id,
                churn_probability=prob,
                risk_category=risk,
                is_confirmed_churn=confirmed,
                contributing_factors_json=factors,
                recommended_actions_json=actions,
            )
        )
        if not confirmed and risk == "High Risk" and len(high_risk_preview) < 25:
            high_risk_preview.append(
                {
                    "customer_id": int(row.customer_id),
                    "name": row.name,
                    "company": row.company,
                    "churn_probability": prob,
                    "risk_category": risk,
                    "is_confirmed_churn": False,
                    "contributing_factors": factors,
                    "recommended_actions": actions,
                }
            )

    db.add_all(objs)
    db.commit()

    active_preds = [o for o in objs if not o.is_confirmed_churn]
    return {
        "model_version": reg.version,
        "algorithm": reg.algorithm,
        "total_evaluated": len(objs),
        "confirmed_churn_count": sum(1 for o in objs if o.is_confirmed_churn),
        "predicted_risk_breakdown": {
            "High Risk": sum(1 for o in active_preds if o.risk_category == "High Risk"),
            "Medium Risk": sum(1 for o in active_preds if o.risk_category == "Medium Risk"),
            "Low Risk": sum(1 for o in active_preds if o.risk_category == "Low Risk"),
        },
        "high_risk_customers": sorted(high_risk_preview, key=lambda x: x["churn_probability"], reverse=True),
    }
