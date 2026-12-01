"""Hybrid SQL Analytics + ChromaDB RAG Business Assistant."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import desc, func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_user_scope
from app.core.config import get_settings
from app.models.auth import User
from app.models.crm import Customer, CustomerFeedback, Deal, Lead
from app.models.ml import ChurnPrediction, CustomerSegment, LeadPrediction, SalesForecast
from app.rag.vector_store import retrieve_relevant_chunks
from app.services.recommendations import generate_business_recommendations


def _build_llm_answer(question: str, context_payload: dict[str, Any], base_answer: str) -> tuple[str, str]:
    """Optionally refine grounded answer with LangChain ChatOpenAI when API key is configured."""
    settings = get_settings()
    if not settings.OPENAI_API_KEY:
        return base_answer, "deterministic-sql-chromadb"

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(
            model=settings.LLM_MODEL,
            api_key=settings.OPENAI_API_KEY,
            temperature=0.1,
        )
        system_prompt = (
            "You are NexusCRM AI Business Assistant. Answer ONLY using the verified SQL metrics, "
            "records, and retrieved CRM documents provided below. NEVER invent customer names, IDs, or numbers. "
            "If data is missing, state that limitation clearly."
        )
        user_msg = f"Question: {question}\n\nVerified Context:\n{context_payload}"
        resp = llm.invoke([SystemMessage(content=system_prompt), HumanMessage(content=user_msg)])
        return str(resp.content), f"langchain-{settings.LLM_MODEL}"
    except Exception:
        return base_answer, "deterministic-sql-chromadb-fallback"


def answer_business_question(
    db: Session,
    *,
    question: str,
    current_user: User,
) -> dict[str, Any]:
    """Route natural-language CRM/BI questions to permission-scoped SQL analytics + ChromaDB RAG."""
    q = question.strip().lower()
    customer_scope = get_user_scope(current_user, "customers", "read")
    lead_scope = get_user_scope(current_user, "leads", "read")
    is_rep_scoped = customer_scope == "assigned" or lead_scope == "assigned"
    owner_filter = current_user.id if is_rep_scoped else None

    rag_chunks = retrieve_relevant_chunks(question, top_k=5, owner_id=owner_filter)

    metrics: dict[str, Any] = {}
    records: list[dict[str, Any]] = []
    chart: Optional[dict[str, Any]] = None
    recommended_actions: list[str] = []
    explanation_parts: list[str] = []
    answer = ""

    # 1. Highest-value customers
    if any(k in q for k in ("highest-value", "highest value", "top customer", "best customer")):
        stmt = select(Customer).order_by(Customer.total_revenue.desc()).limit(10)
        if is_rep_scoped:
            stmt = stmt.where(Customer.assigned_rep_id == current_user.id)
        top_custs = db.scalars(stmt).all()
        if not top_custs:
            answer = "No customer records are available within your permission scope."
        else:
            records = [
                {
                    "customer_code": c.customer_code,
                    "name": c.name,
                    "company": c.company,
                    "industry": c.industry,
                    "total_revenue": round(c.total_revenue, 2),
                    "clv_predicted": c.clv_predicted,
                    "status": c.status,
                }
                for c in top_custs
            ]
            total_top = sum(r["total_revenue"] for r in records)
            metrics = {"top_10_revenue": round(total_top, 2), "top_customer": records[0]["company"]}
            chart = {
                "type": "bar",
                "title": "Top Customers by Total Revenue",
                "xKey": "company",
                "yKey": "total_revenue",
                "data": records[:8],
            }
            answer = (
                f"Your highest-value accessible customer is {records[0]['company']} "
                f"(${records[0]['total_revenue']:,.2f} total revenue). The top {len(records)} customers account for ${total_top:,.2f}."
            )
            recommended_actions = [
                "Schedule executive QBRs for top 5 accounts to lock in multi-year renewals.",
                "Identify cross-sell opportunities for Nexus RAG Knowledge Add-on among Platinum accounts.",
            ]
        explanation_parts.append("Queried `customers` table ordered by `total_revenue DESC` with RBAC scope filtering.")

    # 2. Inactive customers / not purchased recently
    elif any(k in q for k in ("not purchased recently", "inactive", "dormant")):
        sql = "SELECT customer_id, customer_code, name, company, recency_days, monetary_value, status FROM v_customer_rfm ORDER BY recency_days DESC LIMIT 12"
        rows = [dict(r) for r in db.execute(text(sql)).mappings().all()]
        if is_rep_scoped:
            allowed_ids = {
                c.id for c in db.scalars(select(Customer).where(Customer.assigned_rep_id == current_user.id)).all()
            }
            rows = [r for r in rows if r["customer_id"] in allowed_ids]
        records = [
            {
                "customer_code": r["customer_code"],
                "company": r["company"],
                "recency_days": round(float(r["recency_days"]), 1),
                "monetary_value": round(float(r["monetary_value"]), 2),
                "status": r["status"],
            }
            for r in rows
        ]
        metrics = {"inactive_accounts_listed": len(records)}
        answer = (
            f"Identified {len(records)} accounts with the longest time since last purchase "
            f"(up to {records[0]['recency_days']} days at {records[0]['company']})."
            if records
            else "No inactive customer records found in your scope."
        )
        recommended_actions = ["Launch automated win-back outreach with adoption check-ins for accounts >90 days dormant."]
        explanation_parts.append("Computed recency in days from `v_customer_rfm` analytical SQL view.")

    # 3. High churn risk customers
    elif "churn" in q:
        stmt = (
            select(ChurnPrediction, Customer)
            .join(Customer, Customer.id == ChurnPrediction.customer_id)
            .where(ChurnPrediction.is_confirmed_churn.is_(False), ChurnPrediction.risk_category == "High Risk")
            .order_by(ChurnPrediction.churn_probability.desc())
            .limit(12)
        )
        if is_rep_scoped:
            stmt = stmt.where(Customer.assigned_rep_id == current_user.id)
        rows = db.execute(stmt).all()
        if not rows:
            answer = "No high-risk churn predictions are currently stored. Run the Churn Prediction model in the Machine Learning module first."
        else:
            records = [
                {
                    "customer_code": cust.customer_code,
                    "company": cust.company,
                    "churn_probability": round(float(pred.churn_probability) * 100, 1),
                    "risk_category": pred.risk_category,
                    "total_revenue": cust.total_revenue,
                }
                for pred, cust in rows
            ]
            metrics = {
                "high_risk_listed": len(records),
                "revenue_at_risk": round(sum(r["total_revenue"] for r in records), 2),
            }
            chart = {
                "type": "bar",
                "title": "Top High-Risk Accounts (Predicted Churn %)",
                "xKey": "company",
                "yKey": "churn_probability",
                "data": records[:8],
            }
            answer = (
                f"Found {len(records)} active accounts flagged as High Churn Risk (distinct from confirmed churn), "
                f"representing ${metrics['revenue_at_risk']:,.2f} in historical revenue."
            )
            recommended_actions = [
                "Escalate High-Risk accounts with open support tickets to Customer Success immediately.",
                "Review contributing factors in Customer 360 profiles before renewal calls.",
            ]
        explanation_parts.append("Queried `churn_predictions` joined with `customers` (`is_confirmed_churn = FALSE`).")

    # 4. Common customer complaints / sentiment
    elif any(k in q for k in ("complaint", "feedback", "sentiment")):
        comp_rows = db.execute(
            select(CustomerFeedback.complaint_category, func.count(CustomerFeedback.id).label("cnt"))
            .where(CustomerFeedback.complaint_category.is_not(None))
            .group_by(CustomerFeedback.complaint_category)
            .order_by(desc("cnt"))
        ).all()
        records = [{"category": r.complaint_category, "count": int(r.cnt)} for r in comp_rows]
        metrics = {"total_categorized_complaints": sum(r["count"] for r in records)}
        if records:
            chart = {
                "type": "bar",
                "title": "Customer Complaints by Category",
                "xKey": "category",
                "yKey": "count",
                "data": records,
            }
            answer = (
                f"The most frequent customer complaint category is '{records[0]['category']}' "
                f"({records[0]['count']} complaints), out of {metrics['total_categorized_complaints']} categorized negative feedback items."
            )
        else:
            answer = "No categorized negative complaints are present in `customer_feedback` yet."
        recommended_actions = [
            "Audit support SLAs and root causes for the top complaint category.",
            "Run NLP Sentiment Analysis in ML tools if newly added feedback needs classification.",
        ]
        explanation_parts.append("Aggregated `customer_feedback.complaint_category` and retrieved matching ChromaDB feedback snippets.")

    # 5. Highest conversion probability leads
    elif any(k in q for k in ("lead", "conversion probability", "hot lead")):
        stmt = (
            select(LeadPrediction, Lead)
            .join(Lead, Lead.id == LeadPrediction.lead_id)
            .where(Lead.status.notin_(["Converted", "Lost"]))
            .order_by(LeadPrediction.conversion_probability.desc())
            .limit(12)
        )
        if is_rep_scoped:
            stmt = stmt.where(Lead.assigned_rep_id == current_user.id)
        rows = db.execute(stmt).all()
        if not rows:
            answer = "No lead conversion scores are stored yet. Trigger Lead Scoring in the Machine Learning module first."
        else:
            records = [
                {
                    "lead_code": lead.lead_code,
                    "full_name": lead.full_name,
                    "company_name": lead.company_name,
                    "lead_source": lead.lead_source,
                    "budget": lead.budget,
                    "conversion_probability": round(float(pred.conversion_probability), 1),
                    "lead_category": pred.lead_category,
                }
                for pred, lead in rows
            ]
            metrics = {"top_lead_probability_pct": records[0]["conversion_probability"], "leads_returned": len(records)}
            answer = (
                f"Top open lead is {records[0]['full_name']} ({records[0]['company_name'] or 'N/A'}) "
                f"with {records[0]['conversion_probability']}% predicted conversion probability ({records[0]['lead_category']})."
            )
            recommended_actions = ["Assign immediate follow-up tasks on all Hot leads (>=70% probability)."]
        explanation_parts.append("Queried `lead_predictions` joined with open `leads` ordered by conversion probability.")

    # 6. Best sales representative
    elif any(k in q for k in ("sales rep", "representative", "performs best", "top rep")):
        rows = [
            dict(r)
            for r in db.execute(
                text("SELECT * FROM v_sales_rep_performance ORDER BY won_revenue DESC")
            ).mappings().all()
        ]
        records = [
            {
                "rep_name": r["rep_name"],
                "won_deals": int(r["won_deals"]),
                "lost_deals": int(r["lost_deals"]),
                "won_revenue": round(float(r["won_revenue"]), 2),
                "converted_leads": int(r["converted_leads"]),
            }
            for r in rows
        ]
        if records:
            metrics = {"top_rep": records[0]["rep_name"], "top_won_revenue": records[0]["won_revenue"]}
            chart = {
                "type": "bar",
                "title": "Sales Representative Won Revenue",
                "xKey": "rep_name",
                "yKey": "won_revenue",
                "data": records,
            }
            answer = (
                f"{records[0]['rep_name']} leads all sales representatives with "
                f"${records[0]['won_revenue']:,.2f} in Closed Won deal revenue across {records[0]['won_deals']} deals."
            )
        else:
            answer = "No sales representative performance records found."
        recommended_actions = ["Share top-performing rep playbooks (touchpoint cadence & qualification criteria) with the team."]
        explanation_parts.append("Queried `v_sales_rep_performance` SQL view.")

    # 7. Next month predicted revenue / forecast
    elif any(k in q for k in ("predicted revenue", "next month", "forecast")):
        fc_rows = db.scalars(
            select(SalesForecast)
            .where(SalesForecast.actual_revenue.is_(None))
            .order_by(SalesForecast.period_start.asc())
        ).all()
        if not fc_rows:
            answer = "No sales forecast has been generated yet. Run Sales Forecasting in the Machine Learning module."
        else:
            records = [
                {
                    "period": f.period_start.strftime("%Y-%m"),
                    "predicted_revenue": round(float(f.predicted_revenue), 2),
                    "lower_ci": round(float(f.lower_ci or 0), 2),
                    "upper_ci": round(float(f.upper_ci or 0), 2),
                }
                for f in fc_rows
            ]
            metrics = {
                "algorithm": fc_rows[0].algorithm,
                "next_month_predicted": records[0]["predicted_revenue"],
                "rmse": fc_rows[0].rmse,
                "mape_pct": fc_rows[0].mape,
            }
            answer = (
                f"Using {fc_rows[0].algorithm}, predicted revenue for {records[0]['period']} is "
                f"${records[0]['predicted_revenue']:,.2f} (95% CI: ${records[0]['lower_ci']:,.2f}–${records[0]['upper_ci']:,.2f})."
            )
            recommended_actions = ["Compare predicted monthly target against weighted open pipeline in Negotiation stage."]
        explanation_parts.append("Queried `sales_forecasts` table generated by the time-series forecasting pipeline.")

    # 8. Customer segments revenue
    elif "segment" in q:
        seg_rows = db.execute(
            select(
                CustomerSegment.segment_name,
                func.count(CustomerSegment.id).label("customers"),
                func.sum(CustomerSegment.monetary_value).label("total_revenue"),
            )
            .group_by(CustomerSegment.segment_name)
            .order_by(desc("total_revenue"))
        ).all()
        if not seg_rows:
            answer = "Customer segmentation has not been executed yet. Run K-Means Segmentation in Machine Learning."
        else:
            records = [
                {
                    "segment_name": r.segment_name,
                    "customers": int(r.customers),
                    "total_revenue": round(float(r.total_revenue or 0), 2),
                }
                for r in seg_rows
            ]
            chart = {
                "type": "bar",
                "title": "Revenue by Customer Segment",
                "xKey": "segment_name",
                "yKey": "total_revenue",
                "data": records,
            }
            metrics = {"top_segment": records[0]["segment_name"], "top_segment_revenue": records[0]["total_revenue"]}
            answer = (
                f"'{records[0]['segment_name']}' generates the highest revenue at "
                f"${records[0]['total_revenue']:,.2f} across {records[0]['customers']} customers."
            )
            recommended_actions = ["Tailor retention incentives for At-Risk Customers and expansion offers for High-Value Customers."]
        explanation_parts.append("Aggregated `customer_segments` cluster revenue totals.")

    # 9. Month-over-month revenue comparison or sales decline
    elif any(k in q for k in ("compare", "last month", "declining", "decline")):
        rev_rows = [
            dict(r)
            for r in db.execute(
                text("SELECT month, revenue, transaction_count FROM v_monthly_revenue ORDER BY month DESC LIMIT 6")
            ).mappings().all()
        ]
        rev_rows.reverse()
        if len(rev_rows) < 2:
            answer = "Insufficient monthly transaction history (need at least 2 months) to compare month-over-month revenue."
        else:
            prev_m, curr_m = rev_rows[-2], rev_rows[-1]
            diff = float(curr_m["revenue"]) - float(prev_m["revenue"])
            pct = (100.0 * diff / float(prev_m["revenue"])) if float(prev_m["revenue"]) > 0 else 0.0
            records = rev_rows
            metrics = {
                "current_month": curr_m["month"],
                "current_revenue": round(float(curr_m["revenue"]), 2),
                "previous_month": prev_m["month"],
                "previous_revenue": round(float(prev_m["revenue"]), 2),
                "mom_change_pct": round(pct, 2),
            }
            chart = {
                "type": "line",
                "title": "Recent Monthly Revenue Trend",
                "xKey": "month",
                "yKey": "revenue",
                "data": rev_rows,
            }
            direction = "increased" if diff >= 0 else "declined"
            answer = (
                f"Revenue {direction} by {abs(pct):.2f}% from ${prev_m['revenue']:,.2f} ({prev_m['month']}) "
                f"to ${curr_m['revenue']:,.2f} ({curr_m['month']})."
            )
            recommended_actions = [
                "Inspect Closed Lost deals and seasonal patterns in Executive BI.",
                "Accelerate late-stage Negotiation deals to close monthly variance.",
            ]
        explanation_parts.append("Compared consecutive periods in `v_monthly_revenue`.")

    # 10. Biggest risks / areas needing improvement / general hybrid fallback
    else:
        recs = generate_business_recommendations(db)
        records = recs
        metrics = {"active_recommendations": len(recs)}
        if recs:
            top_titles = "; ".join(r["title"] for r in recs[:3])
            answer = f"Key business risks and improvement priorities identified from live CRM analytics: {top_titles}."
            recommended_actions = [r["recommended_action"] for r in recs[:4]]
        else:
            answer = "No critical business anomalies or high-risk flags detected in the current database state."
        explanation_parts.append("Synthesized live CRM KPIs, ML predictions, Isolation Forest anomalies, and ChromaDB knowledge retrieval.")

    final_answer, engine_used = _build_llm_answer(
        question,
        {"metrics": metrics, "records": records[:8], "rag_snippets": rag_chunks[:3]},
        answer,
    )

    return {
        "question": question,
        "answer": final_answer,
        "engine": engine_used,
        "metrics": metrics,
        "records": records,
        "chart": chart,
        "explanation": " ".join(explanation_parts),
        "recommended_actions": recommended_actions,
        "sources": rag_chunks,
    }
