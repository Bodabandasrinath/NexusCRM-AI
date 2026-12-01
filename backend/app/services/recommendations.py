"""Intelligent Business Recommendation Engine powered by live PostgreSQL & ML tables."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.ml.nlp_anomaly import detect_business_anomalies
from app.models.crm import Customer, Deal, Lead
from app.models.ml import ChurnPrediction, CustomerSegment, LeadPrediction


def generate_business_recommendations(db: Session) -> list[dict[str, Any]]:
    """Derive prioritized executive & operational recommendations from real CRM and ML findings."""
    recommendations: list[dict[str, Any]] = []

    # 1. Hot unconverted leads awaiting immediate outreach
    hot_leads_count = db.scalar(
        select(func.count(LeadPrediction.id))
        .join(Lead, Lead.id == LeadPrediction.lead_id)
        .where(LeadPrediction.lead_category == "Hot", Lead.status.notin_(["Converted", "Lost"]))
    ) or 0
    if hot_leads_count > 0:
        recommendations.append(
            {
                "id": "rec-hot-leads",
                "priority": "high",
                "category": "Sales Acceleration",
                "title": f"Prioritize {hot_leads_count} Hot-Scored Open Leads",
                "finding": f"Predictive lead scoring flagged {hot_leads_count} open leads with >=70% conversion probability.",
                "recommended_action": "Assign immediate discovery calls and personalized proposals to Hot leads before competitor engagement.",
                "action_route": "/leads",
            }
        )

    # 2. High-risk churn customers (excluding confirmed churn)
    high_risk_churn = db.execute(
        select(
            func.count(ChurnPrediction.id).label("cnt"),
            func.coalesce(func.sum(Customer.total_revenue), 0.0).label("rev_at_risk"),
        )
        .join(Customer, Customer.id == ChurnPrediction.customer_id)
        .where(ChurnPrediction.is_confirmed_churn.is_(False), ChurnPrediction.risk_category == "High Risk")
    ).one()
    if int(high_risk_churn.cnt or 0) > 0:
        recommendations.append(
            {
                "id": "rec-churn-risk",
                "priority": "critical",
                "category": "Retention & Churn Prevention",
                "title": f"Intervene on {int(high_risk_churn.cnt)} High-Risk Active Accounts",
                "finding": f"${float(high_risk_churn.rev_at_risk):,.2f} in historical customer revenue belongs to active accounts predicted at High Churn Risk.",
                "recommended_action": "Launch Customer Success executive outreach, resolve open tickets, and offer proactive value reviews.",
                "action_route": "/ml",
            }
        )

    # 3. High-Value & At-Risk segments
    at_risk_seg = db.scalar(
        select(func.count(CustomerSegment.id)).where(CustomerSegment.segment_name == "At-Risk Customers")
    ) or 0
    high_val_seg = db.scalar(
        select(func.count(CustomerSegment.id)).where(CustomerSegment.segment_name == "High-Value Customers")
    ) or 0
    if at_risk_seg > 0:
        recommendations.append(
            {
                "id": "rec-inactive-segment",
                "priority": "high",
                "category": "Lifecycle Marketing",
                "title": f"Re-engage {at_risk_seg} At-Risk & Inactive Customers",
                "finding": f"RFM clustering identifies {at_risk_seg} customers with rising recency gaps alongside {high_val_seg} High-Value accounts.",
                "recommended_action": "Run targeted win-back campaigns for At-Risk accounts and VIP expansion briefings for High-Value customers.",
                "action_route": "/customers",
            }
        )

    # 4. Stalled pipeline stages
    stage_rows = db.execute(
        select(Deal.stage, func.count(Deal.id).label("cnt"), func.coalesce(func.sum(Deal.value), 0.0).label("val"))
        .where(Deal.stage.in_(["Proposal Sent", "Negotiation"]))
        .group_by(Deal.stage)
    ).all()
    for st in stage_rows:
        if int(st.cnt) > 0:
            recommendations.append(
                {
                    "id": f"rec-pipeline-{st.stage.lower().replace(' ', '-')}",
                    "priority": "medium",
                    "category": "Pipeline Velocity",
                    "title": f"Accelerate {int(st.cnt)} Deals in '{st.stage}' (${float(st.val):,.0f})",
                    "finding": f"${float(st.val):,.2f} in active pipeline value is currently sitting in {st.stage}.",
                    "recommended_action": "Review blocker objections with sales reps and schedule decision-maker closing calls.",
                    "action_route": "/pipeline",
                }
            )

    # 5. MoM revenue drop or Isolation Forest anomalies
    rev_rows = db.execute(text("SELECT month, revenue FROM v_monthly_revenue ORDER BY month DESC LIMIT 2")).all()
    if len(rev_rows) == 2:
        curr_rev, prev_rev = float(rev_rows[0].revenue), float(rev_rows[1].revenue)
        if prev_rev > 0 and curr_rev < prev_rev * 0.9:
            drop_pct = round(100.0 * (prev_rev - curr_rev) / prev_rev, 1)
            recommendations.append(
                {
                    "id": "rec-rev-decline",
                    "priority": "critical",
                    "category": "Revenue Protection",
                    "title": f"Investigate {drop_pct}% Month-over-Month Revenue Decline",
                    "finding": f"Revenue moved from ${prev_rev:,.2f} ({rev_rows[1].month}) to ${curr_rev:,.2f} ({rev_rows[0].month}).",
                    "recommended_action": "Inspect regional/industry contraction in Executive BI and audit lost deals.",
                    "action_route": "/analytics",
                }
            )

    try:
        anomaly_res = detect_business_anomalies(db)
        if anomaly_res["total_anomalies"] > 0:
            top_anom = anomaly_res["anomalies"][0]
            recommendations.append(
                {
                    "id": "rec-anomaly-iforest",
                    "priority": "high",
                    "category": "Anomaly Alert",
                    "title": f"{anomaly_res['total_anomalies']} Operational/Transaction Anomalies Flagged",
                    "finding": top_anom["explanation"],
                    "recommended_action": "Audit flagged transactions and daily support spikes in Machine Learning -> Anomaly Detection.",
                    "action_route": "/ml",
                }
            )
    except Exception:
        pass

    return recommendations
