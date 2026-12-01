"""Unit tests for the 19-table schema, RBAC seed, and 6 analytical SQL views."""

from datetime import date, datetime, timezone
import sys
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.session import Base, build_engine
from app.database.views import VIEW_NAMES, create_views, drop_views
from app.database.seed_rbac import seed_roles_and_permissions
from app.models import (
    Customer,
    Deal,
    Lead,
    Product,
    SupportTicket,
    Task,
    Transaction,
    User,
)
from app.core.security import hash_password


EXPECTED_TABLES = {
    "users",
    "roles",
    "permissions",
    "customers",
    "leads",
    "deals",
    "sales_activities",
    "support_tickets",
    "transactions",
    "customer_feedback",
    "products",
    "tasks",
    "notifications",
    "customer_segments",
    "lead_predictions",
    "churn_predictions",
    "sales_forecasts",
    "model_registry",
    "audit_logs",
}


def test_schema_tables_views_and_rbac_seed(tmp_path):
    db_file = tmp_path / "schema_test.db"
    engine = build_engine(f"sqlite:///{db_file}")

    Base.metadata.create_all(bind=engine)
    create_views(engine)

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables), f"Missing tables: {EXPECTED_TABLES - tables}"

    views = set(inspector.get_view_names())
    assert set(VIEW_NAMES).issubset(views), f"Missing views: {set(VIEW_NAMES) - views}"

    with Session(engine) as db:
        role_map = seed_roles_and_permissions(db)
        assert len(role_map) == 6

        rep = User(
            email="rep@nexuscrm.ai",
            full_name="Alex Mercer",
            hashed_password=hash_password("StrongPass123!"),
            role_id=role_map["Sales Representative"].id,
        )
        db.add(rep)
        db.flush()

        prod = Product(
            sku="NX-PRO-01",
            name="Nexus Enterprise",
            category="SaaS",
            unit_price=1200.0,
        )
        cust = Customer(
            customer_code="CUST-0001",
            name="Acme Buyer",
            email="buyer@acme.test",
            company="Acme Corp",
            industry="Technology",
            signup_date=date(2025, 1, 15),
            total_revenue=2400.0,
            assigned_rep_id=rep.id,
        )
        db.add_all([prod, cust])
        db.flush()

        lead = Lead(
            lead_code="LEAD-0001",
            full_name="Jordan Blake",
            lead_source="Inbound",
            industry="Technology",
            budget=5000.0,
            status="Converted",
            assigned_rep_id=rep.id,
            converted_customer_id=cust.id,
        )
        deal = Deal(
            deal_code="DEAL-0001",
            title="Acme Annual License",
            customer_id=cust.id,
            product_id=prod.id,
            stage="Closed Won",
            value=2400.0,
            probability=100,
            assigned_rep_id=rep.id,
        )
        tx = Transaction(
            transaction_code="TX-0001",
            customer_id=cust.id,
            product_id=prod.id,
            amount=2400.0,
            status="completed",
            transaction_date=datetime(2026, 2, 10, tzinfo=timezone.utc),
        )
        ticket = SupportTicket(
            ticket_code="TCK-0001",
            subject="SSO Setup",
            priority="high",
            status="Open",
            category="Integration",
            customer_id=cust.id,
        )
        task = Task(
            title="Quarterly check-in",
            assigned_to_id=rep.id,
            customer_id=cust.id,
            status="pending",
        )
        db.add_all([lead, deal, tx, ticket, task])
        db.commit()

    with engine.connect() as conn:
        kpi = conn.execute(text("SELECT * FROM v_executive_kpis")).mappings().one()
        assert kpi["total_customers"] == 1
        assert kpi["total_leads"] == 1
        assert kpi["total_deals"] == 1
        assert float(kpi["total_revenue"]) == 2400.0
        assert float(kpi["conversion_rate_pct"]) == 100.0
        assert kpi["open_support_tickets"] == 1
        assert kpi["pending_follow_ups"] == 1

        for view_name in VIEW_NAMES:
            rows = conn.execute(text(f"SELECT * FROM {view_name}")).fetchall()
            assert len(rows) >= 1, f"View {view_name} returned no rows"

    drop_views(engine)
    engine.dispose()
