"""K-Means Customer Segmentation on RFM + CLV features with silhouette evaluation."""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ml.registry import save_model_artifact
from app.models.ml import CustomerSegment

SEGMENT_FEATURES = ["recency_days", "frequency", "monetary_value", "avg_transaction_value"]


def _assign_business_segment_names(centers_df: pd.DataFrame) -> dict[int, str]:
    """Map numeric K-Means cluster centroids deterministically to the 6 CRM segment labels."""
    # Rank clusters by composite health score: high monetary & frequency, low recency
    ranked = centers_df.copy()
    m_norm = (ranked["monetary_value"] - ranked["monetary_value"].min()) / (
        ranked["monetary_value"].max() - ranked["monetary_value"].min() + 1e-9
    )
    f_norm = (ranked["frequency"] - ranked["frequency"].min()) / (
        ranked["frequency"].max() - ranked["frequency"].min() + 1e-9
    )
    r_norm = 1.0 - (ranked["recency_days"] - ranked["recency_days"].min()) / (
        ranked["recency_days"].max() - ranked["recency_days"].min() + 1e-9
    )
    ranked["value_score"] = 0.45 * m_norm + 0.30 * f_norm + 0.25 * r_norm
    ordered_clusters = ranked.sort_values("value_score", ascending=False).index.tolist()

    labels = [
        "High-Value Customers",
        "Loyal Customers",
        "Potential Customers",
        "New Customers",
        "At-Risk Customers",
        "Low-Engagement Customers",
    ]
    mapping: dict[int, str] = {}
    for idx, cid in enumerate(ordered_clusters):
        mapping[int(cid)] = labels[idx] if idx < len(labels) else f"Segment {idx+1}"
    return mapping


def train_and_assign_customer_segments(
    db: Session,
    *,
    n_clusters: int = 6,
    created_by_id: Optional[int] = None,
) -> dict[str, Any]:
    """Fit K-Means RFM clustering, evaluate silhouette score, persist model and assignments."""
    df = pd.read_sql(
        "SELECT customer_id, recency_days, frequency, monetary_value, avg_transaction_value FROM v_customer_rfm",
        db.bind,
    )
    if len(df) < max(n_clusters, 12):
        raise ValueError("Not enough customer records to perform 6-cluster K-Means segmentation.")

    X = df[SEGMENT_FEATURES].fillna(0.0).to_numpy(dtype=float)
    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("kmeans", KMeans(n_clusters=n_clusters, random_state=42, n_init=10)),
        ]
    )
    labels = pipeline.fit_predict(X)
    X_scaled = pipeline.named_steps["scaler"].transform(X)
    # Sample for silhouette if dataset is huge to keep evaluation responsive
    if len(X_scaled) > 3000:
        rng = np.random.default_rng(42)
        sample_idx = rng.choice(len(X_scaled), size=3000, replace=False)
        sil = float(silhouette_score(X_scaled[sample_idx], labels[sample_idx]))
    else:
        sil = float(silhouette_score(X_scaled, labels))

    df["cluster_id"] = labels
    centers_df = df.groupby("cluster_id")[SEGMENT_FEATURES].mean()
    cluster_name_map = _assign_business_segment_names(centers_df)
    df["segment_name"] = df["cluster_id"].map(cluster_name_map)

    artifact = {
        "pipeline": pipeline,
        "cluster_name_map": cluster_name_map,
        "features": SEGMENT_FEATURES,
        "silhouette_score": round(sil, 4),
    }

    profile_rows = []
    for cid, row in centers_df.iterrows():
        seg_name = cluster_name_map[int(cid)]
        count = int((df["cluster_id"] == cid).sum())
        profile_rows.append(
            {
                "cluster_id": int(cid),
                "segment_name": seg_name,
                "customer_count": count,
                "avg_recency_days": round(float(row["recency_days"]), 1),
                "avg_frequency": round(float(row["frequency"]), 2),
                "avg_monetary_value": round(float(row["monetary_value"]), 2),
            }
        )

    reg = save_model_artifact(
        db,
        model_obj=artifact,
        domain_dir="segmentation",
        model_name="customer_segmentation",
        model_type="clustering",
        algorithm="KMeans",
        metrics={
            "silhouette_score": round(sil, 4),
            "inertia": round(float(pipeline.named_steps["kmeans"].inertia_), 2),
            "n_clusters": n_clusters,
            "profiles": profile_rows,
        },
        feature_names=SEGMENT_FEATURES,
        training_rows=len(df),
        activate=True,
        created_by_id=created_by_id,
    )

    # Replace active segment table snapshot cleanly
    db.execute(delete(CustomerSegment))
    segment_objs = [
        CustomerSegment(
            customer_id=int(r.customer_id),
            model_version_id=reg.id,
            cluster_id=int(r.cluster_id),
            segment_name=str(r.segment_name),
            recency_days=round(float(r.recency_days), 2),
            frequency=int(r.frequency),
            monetary_value=round(float(r.monetary_value), 2),
            silhouette_score=round(sil, 4),
        )
        for r in df.itertuples(index=False)
    ]
    db.add_all(segment_objs)
    db.commit()

    return {
        "model_version": reg.version,
        "silhouette_score": round(sil, 4),
        "total_customers_segmented": len(df),
        "segments": profile_rows,
    }
