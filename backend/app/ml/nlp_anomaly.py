"""Customer Sentiment NLP & Isolation Forest Business Anomaly Detection."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from app.models.crm import CustomerFeedback

_POSITIVE_WORDS = {"great", "love", "seamless", "reliable", "impressive", "resolved", "fast", "good", "helpful"}
_NEGATIVE_WORDS = {"slow", "bug", "bugs", "error", "discrepancies", "steep", "latency", "delay", "delays", "timed out", "alternatives", "unresolved"}

_COMPLAINT_KEYWORDS = {
    "Billing": ("billing", "invoice", "pricing", "charge", "renewal", "refund"),
    "Support Speed": ("slow", "turnaround", "wait", "response", "support"),
    "Reliability": ("bug", "bugs", "timed out", "outage", "crash", "error"),
    "Integration": ("api", "sso", "sync", "latency", "webhook", "integration"),
}


def analyze_feedback_sentiment(db: Session, *, use_transformer: bool = False) -> dict[str, Any]:
    """Classify customer feedback sentiment and complaint categories using HF Transformers or fast lexicon+rating."""
    rows = db.query(CustomerFeedback).all()
    if not rows:
        return {"analyzed": 0, "sentiment_counts": {}, "top_complaints": {}}

    hf_pipe = None
    if use_transformer:
        try:
            from transformers import pipeline as hf_pipeline

            hf_pipe = hf_pipeline("sentiment-analysis", model="distilbert-base-uncased-finetuned-sst-2-english")
        except Exception:
            hf_pipe = None

    counts = {"positive": 0, "neutral": 0, "negative": 0}
    complaints: dict[str, int] = {}

    for fb in rows:
        text_lower = fb.comment.lower()
        if hf_pipe is not None:
            res = hf_pipe(fb.comment[:512])[0]
            label = "positive" if res["label"].upper().startswith("POS") else "negative"
            score = float(res["score"]) if label == "positive" else 1.0 - float(res["score"])
        else:
            pos_hits = sum(1 for w in _POSITIVE_WORDS if w in text_lower)
            neg_hits = sum(1 for w in _NEGATIVE_WORDS if w in text_lower)
            rating_bias = ((fb.rating or 3) - 3) * 0.35
            raw = pos_hits - neg_hits + rating_bias
            if raw >= 0.4:
                label = "positive"
                score = min(0.98, 0.65 + 0.1 * raw)
            elif raw <= -0.3:
                label = "negative"
                score = max(0.02, 0.35 + 0.1 * raw)
            else:
                label = "neutral"
                score = 0.50

        fb.sentiment_label = label
        fb.sentiment_score = round(score, 4)
        counts[label] += 1

        if label == "negative":
            matched_cat = "General"
            for cat, kws in _COMPLAINT_KEYWORDS.items():
                if any(k in text_lower for k in kws):
                    matched_cat = cat
                    break
            fb.complaint_category = matched_cat
            complaints[matched_cat] = complaints.get(matched_cat, 0) + 1

    db.commit()
    return {
        "analyzed": len(rows),
        "engine": "huggingface-distilbert" if hf_pipe else "lexicon-rating-nlp",
        "sentiment_counts": counts,
        "top_complaints": dict(sorted(complaints.items(), key=lambda x: x[1], reverse=True)),
    }


def detect_business_anomalies(db: Session) -> dict[str, Any]:
    """Run Isolation Forest on transaction amounts and daily CRM operational metrics."""
    anomalies: list[dict[str, Any]] = []

    # 1. Abnormal transaction amounts via Isolation Forest
    tx_df = pd.read_sql(
        """
        SELECT t.id, t.transaction_code, t.customer_id, c.company, t.amount, t.transaction_date
        FROM transactions t
        JOIN customers c ON c.id = t.customer_id
        WHERE t.status = 'completed'
        """,
        db.bind,
    )
    if len(tx_df) >= 20:
        X_tx = StandardScaler().fit_transform(tx_df[["amount"]].to_numpy(dtype=float))
        iso_tx = IsolationForest(contamination=0.015, random_state=42)
        tx_df["is_anomaly"] = iso_tx.fit_predict(X_tx)
        tx_df["score"] = iso_tx.decision_function(X_tx)
        median_amt = float(tx_df["amount"].median())
        flagged_tx = tx_df[tx_df["is_anomaly"] == -1].sort_values("amount", ascending=False).head(10)
        for _, row in flagged_tx.iterrows():
            ratio = round(float(row["amount"]) / max(median_amt, 1.0), 1)
            anomalies.append(
                {
                    "type": "Abnormal Transaction Amount",
                    "severity": "high" if ratio >= 5 else "medium",
                    "entity": f"{row['transaction_code']} ({row['company']})",
                    "value": round(float(row["amount"]), 2),
                    "explanation": f"Transaction amount (${row['amount']:,.2f}) is {ratio}x the median completed transaction (${median_amt:,.2f}).",
                    "detected_at": str(row["transaction_date"]),
                }
            )

    # 2. Daily operational anomalies (revenue drops, support ticket spikes)
    daily_tx = pd.read_sql(
        "SELECT DATE(transaction_date) AS day, SUM(amount) AS daily_rev, COUNT(*) AS tx_cnt FROM transactions WHERE status='completed' GROUP BY DATE(transaction_date)",
        db.bind,
    )
    daily_tck = pd.read_sql(
        "SELECT DATE(opened_at) AS day, COUNT(*) AS ticket_cnt FROM support_tickets GROUP BY DATE(opened_at)",
        db.bind,
    )
    if len(daily_tx) >= 20:
        merged = pd.merge(daily_tx, daily_tck, on="day", how="left").fillna(0.0)
        feats = merged[["daily_rev", "tx_cnt", "ticket_cnt"]].to_numpy(dtype=float)
        X_day = StandardScaler().fit_transform(feats)
        iso_day = IsolationForest(contamination=0.03, random_state=42)
        merged["is_anomaly"] = iso_day.fit_predict(X_day)
        avg_rev = float(merged["daily_rev"].mean())
        avg_tck = float(merged["ticket_cnt"].mean())
        for _, row in merged[merged["is_anomaly"] == -1].tail(8).iterrows():
            reasons = []
            if row["daily_rev"] < avg_rev * 0.45:
                reasons.append(f"unusual revenue drop (${row['daily_rev']:,.0f} vs ${avg_rev:,.0f} avg)")
            if row["ticket_cnt"] > max(avg_tck * 2.0, 3):
                reasons.append(f"support ticket spike ({int(row['ticket_cnt'])} vs {avg_tck:.1f} avg)")
            if not reasons:
                reasons.append(f"unusual daily revenue/activity combination (${row['daily_rev']:,.0f}, {int(row['tx_cnt'])} tx)")
            anomalies.append(
                {
                    "type": "Operational / Revenue Anomaly",
                    "severity": "high" if row["ticket_cnt"] > avg_tck * 2.5 else "medium",
                    "entity": f"Date {row['day']}",
                    "value": round(float(row["daily_rev"]), 2),
                    "explanation": "; ".join(reasons).capitalize() + ".",
                    "detected_at": str(row["day"]),
                }
            )

    return {
        "total_anomalies": len(anomalies),
        "anomalies": anomalies,
    }
