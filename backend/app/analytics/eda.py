"""Exploratory Data Analysis (EDA) and Executive Business Intelligence computations using real DB data."""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd
from scipy import stats
from sqlalchemy import text
from sqlalchemy.orm import Session


def _safe_float(val: Any) -> float:
    try:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return 0.0
        return round(float(val), 4)
    except (TypeError, ValueError):
        return 0.0


def compute_eda_summary(db: Session) -> dict[str, Any]:
    """Run live EDA across Customers, Leads, Deals, Transactions, and Support Tickets."""
    cust_df = pd.read_sql(
        "SELECT id, email, phone, company, industry, location, customer_type, signup_date, status, total_revenue FROM customers",
        db.bind,
    )
    lead_df = pd.read_sql(
        "SELECT id, full_name, email, industry, company_size, lead_source, budget, status, created_at FROM leads",
        db.bind,
    )
    tx_df = pd.read_sql(
        "SELECT id, customer_id, amount, status, transaction_date FROM transactions",
        db.bind,
    )
    tck_df = pd.read_sql(
        "SELECT id, customer_id, priority, status, category, resolution_hours, csat_score FROM support_tickets",
        db.bind,
    )

    # 1. Missing value analysis across tables
    missing_report = []
    for name, df in [("customers", cust_df), ("leads", lead_df), ("transactions", tx_df), ("support_tickets", tck_df)]:
        if len(df) == 0:
            continue
        nulls = df.isna().sum()
        for col, cnt in nulls.items():
            if int(cnt) > 0:
                missing_report.append(
                    {
                        "table": name,
                        "column": col,
                        "missing_count": int(cnt),
                        "missing_pct": round(100.0 * int(cnt) / len(df), 2),
                    }
                )

    # 2. Duplicate detection
    duplicates_report = {
        "customer_duplicate_emails": int(cust_df["email"].dropna().duplicated().sum()) if len(cust_df) else 0,
        "lead_duplicate_emails": int(lead_df["email"].dropna().duplicated().sum()) if len(lead_df) else 0,
    }

    # 3. Outlier detection (IQR + Z-score > 3) on completed transactions & lead budgets
    outliers_report: list[dict[str, Any]] = []
    comp_tx = tx_df[tx_df["status"] == "completed"]["amount"].dropna()
    if len(comp_tx) >= 10:
        q1, q3 = float(comp_tx.quantile(0.25)), float(comp_tx.quantile(0.75))
        iqr = q3 - q1
        upper = q3 + 1.5 * iqr
        iqr_outliers = int((comp_tx > upper).sum())
        zscores = np.abs(stats.zscore(comp_tx, nan_policy="omit"))
        z_outliers = int((zscores > 3.0).sum())
        outliers_report.append(
            {
                "metric": "transaction_amount",
                "q1": round(q1, 2),
                "median": round(float(comp_tx.median()), 2),
                "q3": round(q3, 2),
                "iqr_upper_fence": round(upper, 2),
                "iqr_outlier_count": iqr_outliers,
                "zscore_gt3_count": z_outliers,
            }
        )

    budgets = lead_df["budget"].dropna()
    if len(budgets) >= 10:
        q1, q3 = float(budgets.quantile(0.25)), float(budgets.quantile(0.75))
        iqr = q3 - q1
        upper = q3 + 1.5 * iqr
        outliers_report.append(
            {
                "metric": "lead_budget",
                "q1": round(q1, 2),
                "median": round(float(budgets.median()), 2),
                "q3": round(q3, 2),
                "iqr_upper_fence": round(upper, 2),
                "iqr_outlier_count": int((budgets > upper).sum()),
                "zscore_gt3_count": int((np.abs(stats.zscore(budgets)) > 3.0).sum()),
            }
        )

    # 4. Revenue distribution histogram bins
    revenue_dist: list[dict[str, Any]] = []
    if len(cust_df) > 0:
        vals = cust_df["total_revenue"].fillna(0.0).to_numpy()
        counts, edges = np.histogram(vals, bins=8)
        for i in range(len(counts)):
            revenue_dist.append(
                {
                    "range": f"${int(edges[i]):,}-${int(edges[i+1]):,}",
                    "customers": int(counts[i]),
                }
            )

    # 5. Correlation matrix on customer RFM + tickets + revenue
    rfm_df = pd.read_sql(
        "SELECT recency_days, frequency, monetary_value, avg_transaction_value, total_tickets FROM v_customer_rfm",
        db.bind,
    )
    correlation_matrix: dict[str, dict[str, float]] = {}
    if len(rfm_df) >= 5:
        corr = rfm_df.corr(numeric_only=True).fillna(0.0)
        correlation_matrix = {
            col: {row: round(float(corr.loc[row, col]), 3) for row in corr.index}
            for col in corr.columns
        }

    # 6. Lead conversion by source
    lead_conversion_by_source: list[dict[str, Any]] = []
    if len(lead_df) > 0:
        grp = (
            lead_df.assign(is_converted=(lead_df["status"] == "Converted").astype(int))
            .groupby("lead_source", dropna=False)
            .agg(total_leads=("id", "count"), converted=("is_converted", "sum"), avg_budget=("budget", "mean"))
            .reset_index()
        )
        for _, row in grp.iterrows():
            total_l = int(row["total_leads"])
            conv = int(row["converted"])
            lead_conversion_by_source.append(
                {
                    "lead_source": str(row["lead_source"]),
                    "total_leads": total_l,
                    "converted": conv,
                    "conversion_rate_pct": round(100.0 * conv / total_l, 2) if total_l else 0.0,
                    "avg_budget": _safe_float(row["avg_budget"]),
                }
            )
        lead_conversion_by_source.sort(key=lambda x: x["conversion_rate_pct"], reverse=True)

    # 7. Customer behaviour by industry
    industry_breakdown: list[dict[str, Any]] = []
    if len(cust_df) > 0:
        igrp = (
            cust_df.groupby("industry", dropna=False)
            .agg(
                customers=("id", "count"),
                total_revenue=("total_revenue", "sum"),
                avg_revenue=("total_revenue", "mean"),
                churned=("status", lambda s: int((s == "churned_confirmed").sum())),
            )
            .reset_index()
        )
        for _, row in igrp.iterrows():
            industry_breakdown.append(
                {
                    "industry": str(row["industry"]),
                    "customers": int(row["customers"]),
                    "total_revenue": round(float(row["total_revenue"]), 2),
                    "avg_revenue": round(float(row["avg_revenue"]), 2),
                    "confirmed_churn_count": int(row["churned"]),
                }
            )

    return {
        "row_counts": {
            "customers": len(cust_df),
            "leads": len(lead_df),
            "transactions": len(tx_df),
            "support_tickets": len(tck_df),
        },
        "missing_values": missing_report,
        "duplicates": duplicates_report,
        "outliers": outliers_report,
        "revenue_distribution": revenue_dist,
        "correlation_matrix": correlation_matrix,
        "lead_conversion_by_source": lead_conversion_by_source,
        "industry_breakdown": industry_breakdown,
    }


def compute_filtered_bi_analytics(
    db: Session,
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    industry: Optional[str] = None,
    sales_rep_id: Optional[int] = None,
    lead_source: Optional[str] = None,
    segment_name: Optional[str] = None,
) -> dict[str, Any]:
    """Compute Executive BI metrics across Revenue, Customers, Sales, and Support with optional filters."""
    # Filter customers first when industry, rep, or segment is specified
    cust_query = """
        SELECT c.id, c.industry, c.status, c.signup_date, c.total_revenue, c.clv_predicted, c.assigned_rep_id
        FROM customers c
        WHERE 1=1
    """
    params: dict[str, Any] = {}
    if industry:
        cust_query += " AND c.industry = :industry"
        params["industry"] = industry
    if sales_rep_id is not None:
        cust_query += " AND c.assigned_rep_id = :sales_rep_id"
        params["sales_rep_id"] = sales_rep_id
    if segment_name:
        cust_query += """
            AND EXISTS (
                SELECT 1 FROM customer_segments cs
                WHERE cs.customer_id = c.id AND cs.segment_name = :segment_name
            )
        """
        params["segment_name"] = segment_name

    cust_df = pd.read_sql(text(cust_query), db.bind, params=params)
    cust_ids = set(cust_df["id"].tolist()) if len(cust_df) else set()

    # Transactions filtered by date and customer filter
    tx_query = """
        SELECT id, customer_id, amount, status, transaction_date
        FROM transactions
        WHERE status = 'completed'
    """
    tx_params: dict[str, Any] = {}
    if start_date:
        tx_query += " AND transaction_date >= :start_date"
        tx_params["start_date"] = start_date
    if end_date:
        tx_query += " AND transaction_date <= :end_date"
        tx_params["end_date"] = end_date

    tx_df = pd.read_sql(text(tx_query), db.bind, params=tx_params)
    if industry or sales_rep_id is not None or segment_name:
        tx_df = tx_df[tx_df["customer_id"].isin(cust_ids)]

    monthly_revenue: list[dict[str, Any]] = []
    quarterly_revenue: list[dict[str, Any]] = []
    revenue_growth_pct = 0.0
    total_revenue = 0.0
    if len(tx_df) > 0:
        tx_df["dt"] = pd.to_datetime(tx_df["transaction_date"])
        total_revenue = round(float(tx_df["amount"].sum()), 2)
        m_grp = tx_df.assign(month=tx_df["dt"].dt.to_period("M").astype(str)).groupby("month")["amount"].sum().sort_index()
        monthly_revenue = [{"month": m, "revenue": round(float(v), 2)} for m, v in m_grp.items()]
        q_grp = tx_df.assign(quarter=tx_df["dt"].dt.to_period("Q").astype(str)).groupby("quarter")["amount"].sum().sort_index()
        quarterly_revenue = [{"quarter": q, "revenue": round(float(v), 2)} for q, v in q_grp.items()]
        if len(m_grp) >= 2 and float(m_grp.iloc[-2]) > 0:
            revenue_growth_pct = round(100.0 * (float(m_grp.iloc[-1]) - float(m_grp.iloc[-2])) / float(m_grp.iloc[-2]), 2)

    # Leads filtered
    lead_query = "SELECT id, status, lead_source, industry, assigned_rep_id, created_at FROM leads WHERE 1=1"
    l_params: dict[str, Any] = {}
    if industry:
        lead_query += " AND industry = :industry"
        l_params["industry"] = industry
    if sales_rep_id is not None:
        lead_query += " AND assigned_rep_id = :sales_rep_id"
        l_params["sales_rep_id"] = sales_rep_id
    if lead_source:
        lead_query += " AND lead_source = :lead_source"
        l_params["lead_source"] = lead_source
    lead_df = pd.read_sql(text(lead_query), db.bind, params=l_params)

    total_leads = len(lead_df)
    converted_leads = int((lead_df["status"] == "Converted").sum()) if total_leads else 0
    conversion_rate = round(100.0 * converted_leads / total_leads, 2) if total_leads else 0.0

    # Deals & Rep Performance
    deals_df = pd.read_sql("SELECT id, stage, value, assigned_rep_id FROM deals", db.bind)
    if sales_rep_id is not None:
        deals_df = deals_df[deals_df["assigned_rep_id"] == sales_rep_id]
    won_deals = int((deals_df["stage"] == "Closed Won").sum()) if len(deals_df) else 0
    lost_deals = int((deals_df["stage"] == "Closed Lost").sum()) if len(deals_df) else 0
    win_rate = round(100.0 * won_deals / (won_deals + lost_deals), 2) if (won_deals + lost_deals) else 0.0

    rep_perf = [dict(r) for r in db.execute(text("SELECT * FROM v_sales_rep_performance")).mappings().all()]
    support_metrics = [dict(r) for r in db.execute(text("SELECT * FROM v_support_metrics")).mappings().all()]

    # Sentiment breakdown
    fb_df = pd.read_sql(
        "SELECT sentiment_label, complaint_category, rating FROM customer_feedback",
        db.bind,
    )
    sentiment_dist = (
        fb_df["sentiment_label"].fillna("unknown").value_counts().to_dict() if len(fb_df) else {}
    )
    top_complaints = (
        fb_df["complaint_category"].dropna().value_counts().head(6).to_dict() if len(fb_df) else {}
    )

    total_customers = len(cust_df)
    confirmed_churn = int((cust_df["status"] == "churned_confirmed").sum()) if total_customers else 0
    retention_rate = round(100.0 * (total_customers - confirmed_churn) / total_customers, 2) if total_customers else 0.0

    return {
        "revenue": {
            "total_revenue": total_revenue,
            "mom_growth_pct": revenue_growth_pct,
            "monthly_revenue": monthly_revenue[-24:],
            "quarterly_revenue": quarterly_revenue[-8:],
        },
        "customers": {
            "total_customers": total_customers,
            "confirmed_churn_count": confirmed_churn,
            "retention_rate_pct": retention_rate,
            "avg_clv_predicted": round(float(cust_df["clv_predicted"].dropna().mean()), 2)
            if len(cust_df) and cust_df["clv_predicted"].notna().any()
            else round(float(cust_df["total_revenue"].mean()), 2)
            if total_customers
            else 0.0,
        },
        "sales": {
            "total_leads": total_leads,
            "converted_leads": converted_leads,
            "conversion_rate_pct": conversion_rate,
            "won_deals": won_deals,
            "lost_deals": lost_deals,
            "win_rate_pct": win_rate,
            "rep_performance": rep_perf,
        },
        "support": {
            "breakdown": support_metrics,
            "sentiment_distribution": sentiment_dist,
            "top_complaints": top_complaints,
        },
    }
