"""Analytical SQL views for Executive BI, RFM, Funnel, Rep Performance, and Support KPIs."""

from sqlalchemy import text
from sqlalchemy.engine import Engine

VIEW_NAMES = [
    "v_executive_kpis",
    "v_monthly_revenue",
    "v_lead_funnel",
    "v_customer_rfm",
    "v_sales_rep_performance",
    "v_support_metrics",
]


def _postgres_views() -> dict[str, str]:
    return {
        "v_executive_kpis": """
        CREATE OR REPLACE VIEW v_executive_kpis AS
        SELECT
            (SELECT COUNT(*) FROM customers) AS total_customers,
            (SELECT COUNT(*) FROM leads) AS total_leads,
            (SELECT COUNT(*) FROM deals) AS total_deals,
            COALESCE((SELECT SUM(amount) FROM transactions WHERE status = 'completed'), 0.0) AS total_revenue,
            (SELECT COUNT(*) FROM deals WHERE stage NOT IN ('Closed Won', 'Closed Lost')) AS active_opportunities,
            CASE
                WHEN (SELECT COUNT(*) FROM leads) = 0 THEN 0.0
                ELSE ROUND(
                    100.0 * (SELECT COUNT(*) FROM leads WHERE status = 'Converted')::numeric
                    / (SELECT COUNT(*) FROM leads)::numeric,
                    2
                )
            END AS conversion_rate_pct,
            (SELECT COUNT(*) FROM tasks WHERE status IN ('pending', 'in_progress')) AS pending_follow_ups,
            (SELECT COUNT(*) FROM support_tickets WHERE status IN ('Open', 'In Progress')) AS open_support_tickets
        """,
        "v_monthly_revenue": """
        CREATE OR REPLACE VIEW v_monthly_revenue AS
        SELECT
            TO_CHAR(DATE_TRUNC('month', transaction_date), 'YYYY-MM') AS month,
            COUNT(*) AS transaction_count,
            COUNT(DISTINCT customer_id) AS unique_customers,
            COALESCE(SUM(amount), 0.0) AS revenue,
            COALESCE(AVG(amount), 0.0) AS avg_transaction_value
        FROM transactions
        WHERE status = 'completed'
        GROUP BY DATE_TRUNC('month', transaction_date)
        ORDER BY month
        """,
        "v_lead_funnel": """
        CREATE OR REPLACE VIEW v_lead_funnel AS
        SELECT
            status,
            lead_source,
            COALESCE(industry, 'Unknown') AS industry,
            COUNT(*) AS lead_count,
            COALESCE(AVG(budget), 0.0) AS avg_budget,
            SUM(CASE WHEN status = 'Converted' THEN 1 ELSE 0 END) AS converted_count
        FROM leads
        GROUP BY status, lead_source, COALESCE(industry, 'Unknown')
        """,
        "v_customer_rfm": """
        CREATE OR REPLACE VIEW v_customer_rfm AS
        SELECT
            c.id AS customer_id,
            c.customer_code,
            c.name,
            c.company,
            c.industry,
            c.status,
            c.signup_date,
            COALESCE(
                EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - MAX(t.transaction_date))) / 86400.0,
                EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - c.signup_date::timestamp)) / 86400.0
            ) AS recency_days,
            COUNT(t.id) AS frequency,
            COALESCE(SUM(t.amount), 0.0) AS monetary_value,
            COALESCE(AVG(t.amount), 0.0) AS avg_transaction_value,
            (SELECT COUNT(*) FROM support_tickets st WHERE st.customer_id = c.id) AS total_tickets,
            (SELECT COUNT(*) FROM support_tickets st WHERE st.customer_id = c.id AND st.status IN ('Open', 'In Progress')) AS open_tickets
        FROM customers c
        LEFT JOIN transactions t ON t.customer_id = c.id AND t.status = 'completed'
        GROUP BY c.id, c.customer_code, c.name, c.company, c.industry, c.status, c.signup_date
        """,
        "v_sales_rep_performance": """
        CREATE OR REPLACE VIEW v_sales_rep_performance AS
        SELECT
            u.id AS rep_id,
            u.full_name AS rep_name,
            u.email AS rep_email,
            (SELECT COUNT(*) FROM leads l WHERE l.assigned_rep_id = u.id) AS total_leads,
            (SELECT COUNT(*) FROM leads l WHERE l.assigned_rep_id = u.id AND l.status = 'Converted') AS converted_leads,
            (SELECT COUNT(*) FROM deals d WHERE d.assigned_rep_id = u.id) AS total_deals,
            (SELECT COUNT(*) FROM deals d WHERE d.assigned_rep_id = u.id AND d.stage = 'Closed Won') AS won_deals,
            (SELECT COUNT(*) FROM deals d WHERE d.assigned_rep_id = u.id AND d.stage = 'Closed Lost') AS lost_deals,
            COALESCE((SELECT SUM(d.value) FROM deals d WHERE d.assigned_rep_id = u.id AND d.stage = 'Closed Won'), 0.0) AS won_revenue
        FROM users u
        JOIN roles r ON r.id = u.role_id
        WHERE r.name IN ('Sales Manager', 'Sales Representative', 'Admin', 'Super Admin')
        """,
        "v_support_metrics": """
        CREATE OR REPLACE VIEW v_support_metrics AS
        SELECT
            status,
            priority,
            category,
            COUNT(*) AS ticket_count,
            COALESCE(AVG(resolution_hours), 0.0) AS avg_resolution_hours,
            COALESCE(AVG(csat_score), 0.0) AS avg_csat_score
        FROM support_tickets
        GROUP BY status, priority, category
        """,
    }


def _sqlite_views() -> dict[str, str]:
    return {
        "v_executive_kpis": """
        CREATE VIEW v_executive_kpis AS
        SELECT
            (SELECT COUNT(*) FROM customers) AS total_customers,
            (SELECT COUNT(*) FROM leads) AS total_leads,
            (SELECT COUNT(*) FROM deals) AS total_deals,
            COALESCE((SELECT SUM(amount) FROM transactions WHERE status = 'completed'), 0.0) AS total_revenue,
            (SELECT COUNT(*) FROM deals WHERE stage NOT IN ('Closed Won', 'Closed Lost')) AS active_opportunities,
            CASE
                WHEN (SELECT COUNT(*) FROM leads) = 0 THEN 0.0
                ELSE ROUND(
                    100.0 * CAST((SELECT COUNT(*) FROM leads WHERE status = 'Converted') AS REAL)
                    / CAST((SELECT COUNT(*) FROM leads) AS REAL),
                    2
                )
            END AS conversion_rate_pct,
            (SELECT COUNT(*) FROM tasks WHERE status IN ('pending', 'in_progress')) AS pending_follow_ups,
            (SELECT COUNT(*) FROM support_tickets WHERE status IN ('Open', 'In Progress')) AS open_support_tickets
        """,
        "v_monthly_revenue": """
        CREATE VIEW v_monthly_revenue AS
        SELECT
            strftime('%Y-%m', transaction_date) AS month,
            COUNT(*) AS transaction_count,
            COUNT(DISTINCT customer_id) AS unique_customers,
            COALESCE(SUM(amount), 0.0) AS revenue,
            COALESCE(AVG(amount), 0.0) AS avg_transaction_value
        FROM transactions
        WHERE status = 'completed'
        GROUP BY strftime('%Y-%m', transaction_date)
        ORDER BY month
        """,
        "v_lead_funnel": """
        CREATE VIEW v_lead_funnel AS
        SELECT
            status,
            lead_source,
            COALESCE(industry, 'Unknown') AS industry,
            COUNT(*) AS lead_count,
            COALESCE(AVG(budget), 0.0) AS avg_budget,
            SUM(CASE WHEN status = 'Converted' THEN 1 ELSE 0 END) AS converted_count
        FROM leads
        GROUP BY status, lead_source, COALESCE(industry, 'Unknown')
        """,
        "v_customer_rfm": """
        CREATE VIEW v_customer_rfm AS
        SELECT
            c.id AS customer_id,
            c.customer_code,
            c.name,
            c.company,
            c.industry,
            c.status,
            c.signup_date,
            COALESCE(
                julianday('now') - julianday(MAX(t.transaction_date)),
                julianday('now') - julianday(c.signup_date)
            ) AS recency_days,
            COUNT(t.id) AS frequency,
            COALESCE(SUM(t.amount), 0.0) AS monetary_value,
            COALESCE(AVG(t.amount), 0.0) AS avg_transaction_value,
            (SELECT COUNT(*) FROM support_tickets st WHERE st.customer_id = c.id) AS total_tickets,
            (SELECT COUNT(*) FROM support_tickets st WHERE st.customer_id = c.id AND st.status IN ('Open', 'In Progress')) AS open_tickets
        FROM customers c
        LEFT JOIN transactions t ON t.customer_id = c.id AND t.status = 'completed'
        GROUP BY c.id, c.customer_code, c.name, c.company, c.industry, c.status, c.signup_date
        """,
        "v_sales_rep_performance": """
        CREATE VIEW v_sales_rep_performance AS
        SELECT
            u.id AS rep_id,
            u.full_name AS rep_name,
            u.email AS rep_email,
            (SELECT COUNT(*) FROM leads l WHERE l.assigned_rep_id = u.id) AS total_leads,
            (SELECT COUNT(*) FROM leads l WHERE l.assigned_rep_id = u.id AND l.status = 'Converted') AS converted_leads,
            (SELECT COUNT(*) FROM deals d WHERE d.assigned_rep_id = u.id) AS total_deals,
            (SELECT COUNT(*) FROM deals d WHERE d.assigned_rep_id = u.id AND d.stage = 'Closed Won') AS won_deals,
            (SELECT COUNT(*) FROM deals d WHERE d.assigned_rep_id = u.id AND d.stage = 'Closed Lost') AS lost_deals,
            COALESCE((SELECT SUM(d.value) FROM deals d WHERE d.assigned_rep_id = u.id AND d.stage = 'Closed Won'), 0.0) AS won_revenue
        FROM users u
        JOIN roles r ON r.id = u.role_id
        WHERE r.name IN ('Sales Manager', 'Sales Representative', 'Admin', 'Super Admin')
        """,
        "v_support_metrics": """
        CREATE VIEW v_support_metrics AS
        SELECT
            status,
            priority,
            category,
            COUNT(*) AS ticket_count,
            COALESCE(AVG(resolution_hours), 0.0) AS avg_resolution_hours,
            COALESCE(AVG(csat_score), 0.0) AS avg_csat_score
        FROM support_tickets
        GROUP BY status, priority, category
        """,
    }


def create_views(engine: Engine) -> None:
    """Create or replace all analytical SQL views for the active database dialect."""
    is_sqlite = engine.dialect.name == "sqlite"
    views = _sqlite_views() if is_sqlite else _postgres_views()
    with engine.begin() as conn:
        for name, ddl in views.items():
            if is_sqlite:
                conn.execute(text(f"DROP VIEW IF EXISTS {name}"))
            conn.execute(text(ddl))


def drop_views(engine: Engine) -> None:
    """Drop all analytical SQL views."""
    with engine.begin() as conn:
        for name in reversed(VIEW_NAMES):
            conn.execute(text(f"DROP VIEW IF EXISTS {name}"))
