"""Synthetic CRM dataset generator with realistic business drivers, seasonality, and raw data anomalies.

Generates:
- Raw CSV exports in data/raw/ (with realistic missing values, duplicates, casing drift, and outliers)
- Clean, referentially intact records in the database marked is_synthetic=True
  Default volumes (scale=1.0):
    10,000 customers | 15,000 leads | 8,000 deals | 30,000 activities
    12,000 support tickets | 20,000 transactions | 10,000 feedback records
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.core.security import (
    ROLE_ADMIN,
    ROLE_DATA_ANALYST,
    ROLE_SALES_MANAGER,
    ROLE_SALES_REP,
    ROLE_SUPER_ADMIN,
    ROLE_SUPPORT_EXEC,
    hash_password,
)
from app.database.seed_rbac import seed_roles_and_permissions
from app.database.session import Base, build_engine
from app.database.views import create_views
from app.models import (
    Customer,
    CustomerFeedback,
    Deal,
    Lead,
    Notification,
    Product,
    SalesActivity,
    SupportTicket,
    Task,
    Transaction,
    User,
)

INDUSTRIES = ["Technology", "FinTech", "Healthcare", "E-Commerce", "Manufacturing", "Logistics", "Education"]
LEAD_SOURCES = ["Inbound", "Referral", "Partner", "Webinar", "Paid Search", "LinkedIn", "Cold Outreach"]
COMPANY_SIZES = ["1-10", "11-50", "51-200", "201-500", "501-1000", "1000+"]
LOCATIONS = ["New York, US", "San Francisco, US", "Austin, US", "London, UK", "Toronto, CA", "Berlin, DE", "Bengaluru, IN", "Singapore, SG"]
CUSTOMER_TYPES = ["Enterprise", "Mid-Market", "SMB", "Startup"]
TICKET_CATEGORIES = ["Billing", "Integration", "Performance", "Account Access", "Feature Request", "Bug Report"]
PAYMENT_METHODS = ["Credit Card", "ACH Transfer", "Wire", "Invoice"]

POSITIVE_COMMENTS = [
    "Onboarding was seamless and the analytics dashboard saved our team hours every week.",
    "Support resolved our SSO integration in under an hour. Very reliable platform.",
    "Great ROI since upgrading to the Enterprise tier; forecasting accuracy has been impressive.",
    "Our sales reps love the pipeline tracking and lead prioritization.",
]
NEUTRAL_COMMENTS = [
    "Platform works as expected overall, though CSV export formatting could be cleaner.",
    "Good core CRM features; waiting on a few custom report filters.",
    "Solid uptime this quarter, standard support response time.",
]
NEGATIVE_COMMENTS = [
    "Frequent billing invoice discrepancies and slow support turnaround on urgent tickets.",
    "API sync latency caused delays in our CRM workflow this week.",
    "Pricing feels steep after renewal and two critical bugs remain unresolved.",
    "Dashboard reports timed out during end-of-quarter review; considering alternatives.",
]


def _seed_users_and_products(db: Session) -> tuple[list[int], list[int], list[tuple[int, float]]]:
    role_map = seed_roles_and_permissions(db)
    demo_users = [
        ("superadmin@nexuscrm.ai", "Elena Vance", ROLE_SUPER_ADMIN),
        ("admin@nexuscrm.ai", "Marcus Sterling", ROLE_ADMIN),
        ("manager@nexuscrm.ai", "Sophia Chen", ROLE_SALES_MANAGER),
        ("rep1@nexuscrm.ai", "Liam Brooks", ROLE_SALES_REP),
        ("rep2@nexuscrm.ai", "Aria Patel", ROLE_SALES_REP),
        ("rep3@nexuscrm.ai", "Noah Kim", ROLE_SALES_REP),
        ("rep4@nexuscrm.ai", "Chloe Rivera", ROLE_SALES_REP),
        ("support1@nexuscrm.ai", "Ethan Wright", ROLE_SUPPORT_EXEC),
        ("support2@nexuscrm.ai", "Maya Lin", ROLE_SUPPORT_EXEC),
        ("analyst@nexuscrm.ai", "Dr. Aris Thorne", ROLE_DATA_ANALYST),
    ]
    default_pw = hash_password("NexusDemo123!")
    rep_ids: list[int] = []
    support_ids: list[int] = []

    for email, name, role_name in demo_users:
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            user = User(
                email=email,
                full_name=name,
                hashed_password=default_pw,
                role_id=role_map[role_name].id,
                is_active=True,
            )
            db.add(user)
            db.flush()
        if role_name in (ROLE_SALES_REP, ROLE_SALES_MANAGER):
            rep_ids.append(user.id)
        if role_name == ROLE_SUPPORT_EXEC:
            support_ids.append(user.id)

    products_spec = [
        ("NX-START", "Nexus Starter CRM", "Core CRM", 149.0, True, "monthly"),
        ("NX-GROWTH", "Nexus Growth Suite", "CRM + Analytics", 499.0, True, "monthly"),
        ("NX-ENT", "Nexus Enterprise AI", "Full AI Platform", 1499.0, True, "monthly"),
        ("NX-IMP", "Enterprise Onboarding Pack", "Services", 3500.0, False, "one_time"),
        ("NX-RAG", "Nexus RAG Knowledge Add-on", "Generative AI", 799.0, True, "monthly"),
    ]
    product_rows: list[tuple[int, float]] = []
    for sku, name, cat, price, rec, cycle in products_spec:
        prod = db.query(Product).filter(Product.sku == sku).first()
        if prod is None:
            prod = Product(
                sku=sku,
                name=name,
                category=cat,
                unit_price=price,
                is_recurring=rec,
                billing_cycle=cycle,
            )
            db.add(prod)
            db.flush()
        product_rows.append((prod.id, prod.unit_price))

    db.commit()
    return rep_ids, support_ids, product_rows


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -20, 20)))


def generate_synthetic_crm(
    *,
    database_url: str | None = None,
    scale: float = 1.0,
    seed: int = 42,
    raw_dir: Path | None = None,
    reset_synthetic: bool = True,
) -> dict[str, int]:
    """Generate interconnected synthetic CRM datasets (raw CSVs + database tables)."""
    rng = np.random.default_rng(seed)
    n_customers = max(100, int(10_000 * scale))
    n_leads = max(150, int(15_000 * scale))
    n_deals = max(80, int(8_000 * scale))
    n_activities = max(300, int(30_000 * scale))
    n_tickets = max(120, int(12_000 * scale))
    n_transactions = max(200, int(20_000 * scale))
    n_feedback = max(100, int(10_000 * scale))

    out_raw = raw_dir or (PROJECT_ROOT / "data" / "raw")
    out_synth = PROJECT_ROOT / "data" / "synthetic"
    out_raw.mkdir(parents=True, exist_ok=True)
    out_synth.mkdir(parents=True, exist_ok=True)

    eng = build_engine(database_url)
    Base.metadata.create_all(bind=eng)
    create_views(eng)

    now = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    start_date = date(2024, 1, 1)
    total_days = (now.date() - start_date).days

    with Session(eng) as db:
        rep_ids, support_ids, product_rows = _seed_users_and_products(db)
        if reset_synthetic:
            for model in (
                CustomerFeedback,
                Transaction,
                SupportTicket,
                SalesActivity,
                Task,
                Deal,
                Lead,
                Customer,
            ):
                if hasattr(model, "is_synthetic"):
                    db.query(model).filter(model.is_synthetic.is_(True)).delete(synchronize_session=False)
            db.commit()

        # 1. Generate Customers with latent health/engagement propensity
        cust_industries = rng.choice(INDUSTRIES, size=n_customers, p=[0.24, 0.18, 0.14, 0.16, 0.12, 0.08, 0.08])
        cust_types = rng.choice(CUSTOMER_TYPES, size=n_customers, p=[0.18, 0.27, 0.38, 0.17])
        cust_locations = rng.choice(LOCATIONS, size=n_customers)
        cust_reps = rng.choice(rep_ids, size=n_customers)
        signup_offsets = rng.integers(0, total_days - 15, size=n_customers)
        signup_dates = [start_date + timedelta(days=int(d)) for d in signup_offsets]

        # Latent customer engagement score drives tx frequency, ticket complaints, and churn
        latent_satisfaction = rng.normal(loc=0.5, scale=1.0, size=n_customers)

        customers_objs: list[Customer] = []
        for i in range(n_customers):
            code = f"SYN-C-{i+1:05d}"
            customers_objs.append(
                Customer(
                    customer_code=code,
                    name=f"Customer Contact {i+1}",
                    email=f"contact{i+1}@company{i+1}.demo",
                    phone=f"+1-555-{1000 + (i % 9000):04d}",
                    company=f"{cust_industries[i]} Systems #{i+1}",
                    industry=str(cust_industries[i]),
                    location=str(cust_locations[i]),
                    customer_type=str(cust_types[i]),
                    signup_date=signup_dates[i],
                    status="active",
                    total_revenue=0.0,
                    assigned_rep_id=int(cust_reps[i]),
                    is_synthetic=True,
                )
            )
        db.add_all(customers_objs)
        db.flush()
        customer_ids = [c.id for c in customers_objs]

        # 2. Generate Transactions with seasonal monthly weights (Q4 surge + growth trend)
        months_grid = pd.date_range("2024-01-01", "2026-11-30", freq="D")
        day_weights = np.array(
            [
                (1.0 + 0.35 * (d.month in (11, 12)) + 0.15 * (d.month in (6, 9)) - 0.12 * (d.month == 1))
                * (1.0 + 0.012 * ((d.year - 2024) * 12 + d.month))
                for d in months_grid
            ]
        )
        day_weights /= day_weights.sum()

        # Assign transactions weighted by customer satisfaction & type
        type_mult = np.array([2.2 if t == "Enterprise" else 1.5 if t == "Mid-Market" else 1.0 if t == "SMB" else 0.7 for t in cust_types])
        cust_tx_probs = np.clip(type_mult * np.exp(0.45 * latent_satisfaction), 0.05, None)
        cust_tx_probs /= cust_tx_probs.sum()

        tx_cust_indices = rng.choice(n_customers, size=n_transactions, p=cust_tx_probs)
        tx_day_indices = rng.choice(len(months_grid), size=n_transactions, p=day_weights)
        prod_indices = rng.integers(0, len(product_rows), size=n_transactions)

        tx_objs: list[Transaction] = []
        cust_revenue = np.zeros(n_customers, dtype=float)
        cust_tx_counts = np.zeros(n_customers, dtype=int)
        cust_last_tx_day = np.full(n_customers, -1, dtype=int)

        for i in range(n_transactions):
            c_idx = int(tx_cust_indices[i])
            p_id, base_price = product_rows[int(prod_indices[i])]
            tx_dt = months_grid[int(tx_day_indices[i])].to_pydatetime().replace(tzinfo=timezone.utc)
            if tx_dt.date() < signup_dates[c_idx]:
                tx_dt = datetime.combine(signup_dates[c_idx], datetime.min.time(), tzinfo=timezone.utc) + timedelta(days=int(rng.integers(1, 20)))
            if tx_dt > now:
                tx_dt = now - timedelta(days=int(rng.integers(1, 10)))

            mult = 1.6 if cust_types[c_idx] == "Enterprise" else 1.2 if cust_types[c_idx] == "Mid-Market" else 1.0
            amount = round(float(base_price * mult * rng.uniform(0.85, 1.35)), 2)
            # Inject ~0.8% realistic high-value outliers for Isolation Forest anomaly detection
            if rng.random() < 0.008:
                amount = round(amount * rng.uniform(6.0, 12.0), 2)

            status_val = "completed" if rng.random() < 0.94 else rng.choice(["refunded", "failed"])
            if status_val == "completed":
                cust_revenue[c_idx] += amount
                cust_tx_counts[c_idx] += 1
                day_num = (tx_dt.date() - start_date).days
                if day_num > cust_last_tx_day[c_idx]:
                    cust_last_tx_day[c_idx] = day_num

            tx_objs.append(
                Transaction(
                    transaction_code=f"SYN-TX-{i+1:06d}",
                    customer_id=customer_ids[c_idx],
                    product_id=p_id,
                    amount=amount,
                    currency="USD",
                    status=status_val,
                    transaction_date=tx_dt,
                    payment_method=str(rng.choice(PAYMENT_METHODS)),
                    is_synthetic=True,
                )
            )
        db.add_all(tx_objs)

        # 3. Generate Support Tickets (inversely correlated with latent satisfaction)
        complaint_probs = np.clip(np.exp(-0.65 * latent_satisfaction), 0.05, None)
        complaint_probs /= complaint_probs.sum()
        tck_cust_indices = rng.choice(n_customers, size=n_tickets, p=complaint_probs)
        cust_ticket_counts = np.bincount(tck_cust_indices, minlength=n_customers)

        ticket_objs: list[SupportTicket] = []
        for i in range(n_tickets):
            c_idx = int(tck_cust_indices[i])
            opened = now - timedelta(days=int(rng.integers(1, 540)))
            prio = str(rng.choice(["low", "medium", "high", "urgent"], p=[0.28, 0.42, 0.21, 0.09]))
            is_open = rng.random() < 0.16
            status_val = str(rng.choice(["Open", "In Progress"])) if is_open else str(rng.choice(["Resolved", "Closed"]))
            res_hours = None
            resolved_at = None
            csat = None
            if not is_open:
                base_h = 4.0 if prio == "urgent" else 10.0 if prio == "high" else 22.0
                res_hours = round(float(max(0.5, rng.exponential(base_h) * (1.3 - 0.2 * np.clip(latent_satisfaction[c_idx], -1, 1)))), 2)
                resolved_at = opened + timedelta(hours=res_hours)
                csat_raw = int(np.clip(round(3.6 + 0.9 * latent_satisfaction[c_idx] - 0.02 * res_hours + rng.normal(0, 0.7)), 1, 5))
                csat = csat_raw

            ticket_objs.append(
                SupportTicket(
                    ticket_code=f"SYN-TCK-{i+1:06d}",
                    subject=f"{rng.choice(TICKET_CATEGORIES)} assistance needed",
                    description="Synthetic demonstration support request.",
                    priority=prio,
                    status=status_val,
                    category=str(rng.choice(TICKET_CATEGORIES)),
                    customer_id=customer_ids[c_idx],
                    assigned_to_id=int(rng.choice(support_ids)),
                    opened_at=opened,
                    resolved_at=resolved_at,
                    resolution_hours=res_hours,
                    csat_score=csat,
                    is_synthetic=True,
                )
            )
        db.add_all(ticket_objs)

        # Update customer total_revenue & realistic confirmed churn labels
        current_day = (now.date() - start_date).days
        for i, c in enumerate(customers_objs):
            c.total_revenue = round(float(cust_revenue[i]), 2)
            recency = current_day - cust_last_tx_day[i] if cust_last_tx_day[i] >= 0 else (current_day - int(signup_offsets[i]))
            churn_logit = (
                -2.6
                + 0.012 * recency
                + 0.35 * cust_ticket_counts[i]
                - 0.28 * cust_tx_counts[i]
                - 0.95 * latent_satisfaction[i]
            )
            churn_p = float(_sigmoid(np.array([churn_logit]))[0])
            if rng.random() < churn_p * 0.75:
                c.status = "churned_confirmed"
            elif recency > 180:
                c.status = "inactive"
            else:
                c.status = "active"

        # 4. Generate Leads with realistic conversion drivers
        lead_sources = rng.choice(LEAD_SOURCES, size=n_leads, p=[0.24, 0.14, 0.10, 0.14, 0.15, 0.13, 0.10])
        lead_industries = rng.choice(INDUSTRIES, size=n_leads)
        lead_sizes = rng.choice(COMPANY_SIZES, size=n_leads)
        lead_budgets = np.round(rng.lognormal(mean=9.4, sigma=0.85, size=n_leads), 2)
        lead_reps = rng.choice(rep_ids, size=n_leads)
        lead_ages = rng.integers(2, 360, size=n_leads)
        lead_interactions = rng.poisson(lam=3.5, size=n_leads)

        source_lift = np.array(
            [
                1.1 if s == "Referral" else 0.8 if s == "Inbound" else 0.55 if s == "Partner" else 0.3 if s == "Webinar" else -0.6 if s == "Cold Outreach" else 0.0
                for s in lead_sources
            ]
        )
        size_lift = np.array([0.45 if sz in ("201-500", "501-1000", "1000+") else -0.15 if sz == "1-10" else 0.1 for sz in lead_sizes])
        conv_logits = (
            -2.1
            + source_lift
            + size_lift
            + 0.32 * np.log1p(lead_budgets / 1000.0)
            + 0.38 * lead_interactions
            - 0.003 * lead_ages
        )
        conv_probs = _sigmoid(conv_logits)
        is_converted = rng.random(size=n_leads) < conv_probs

        lead_objs: list[Lead] = []
        for i in range(n_leads):
            created = now - timedelta(days=int(lead_ages[i]))
            if is_converted[i]:
                st = "Converted"
                conv_cust = customer_ids[i % n_customers]
                conv_at = created + timedelta(days=int(rng.integers(3, 30)))
            else:
                st = str(rng.choice(["New", "Contacted", "Qualified", "Proposal", "Negotiation", "Lost"], p=[0.22, 0.20, 0.18, 0.12, 0.08, 0.20]))
                conv_cust = None
                conv_at = None

            lead_objs.append(
                Lead(
                    lead_code=f"SYN-L-{i+1:05d}",
                    full_name=f"Prospect Lead {i+1}",
                    email=f"lead{i+1}@prospect{i+1}.demo",
                    phone=f"+1-415-{1000 + (i % 9000):04d}",
                    company_name=f"{lead_industries[i]} Prospect {i+1}",
                    industry=str(lead_industries[i]),
                    company_size=str(lead_sizes[i]),
                    lead_source=str(lead_sources[i]),
                    location=str(rng.choice(LOCATIONS)),
                    budget=float(lead_budgets[i]),
                    status=st,
                    assigned_rep_id=int(lead_reps[i]),
                    converted_customer_id=conv_cust,
                    converted_at=conv_at,
                    is_synthetic=True,
                    created_at=created,
                )
            )
        db.add_all(lead_objs)
        db.flush()
        lead_ids = [l.id for l in lead_objs]

        # 5. Generate Deals across Kanban stages
        stages = ["New Lead", "Qualified", "Proposal Sent", "Negotiation", "Closed Won", "Closed Lost"]
        stage_probs = [0.14, 0.16, 0.14, 0.11, 0.30, 0.15]
        prob_map = {"New Lead": 15, "Qualified": 35, "Proposal Sent": 60, "Negotiation": 80, "Closed Won": 100, "Closed Lost": 0}
        deal_objs: list[Deal] = []
        for i in range(n_deals):
            st = str(rng.choice(stages, p=stage_probs))
            c_idx = int(rng.integers(0, n_customers))
            p_id, base_p = product_rows[int(rng.integers(0, len(product_rows)))]
            val = round(float(base_p * rng.uniform(2.0, 24.0)), 2)
            exp_close = (now + timedelta(days=int(rng.integers(-180, 90)))).date()
            act_close = exp_close if st in ("Closed Won", "Closed Lost") else None
            deal_objs.append(
                Deal(
                    deal_code=f"SYN-D-{i+1:05d}",
                    title=f"Expansion Deal #{i+1}",
                    customer_id=customer_ids[c_idx],
                    lead_id=lead_ids[i % n_leads],
                    product_id=p_id,
                    stage=st,
                    value=val,
                    probability=prob_map[st],
                    expected_close_date=exp_close,
                    actual_close_date=act_close,
                    assigned_rep_id=int(rng.choice(rep_ids)),
                    is_synthetic=True,
                )
            )
        db.add_all(deal_objs)

        # 6. Generate Sales Activities (correlated with lead_interactions for ML feature consistency)
        act_types = ["call", "meeting", "email", "follow_up", "note", "interaction"]
        act_objs: list[SalesActivity] = []
        for i in range(n_activities):
            l_idx = i % n_leads
            c_idx = i % n_customers
            atype = str(rng.choice(act_types))
            act_objs.append(
                SalesActivity(
                    activity_type=atype,
                    subject=f"{atype.replace('_', ' ').title()} touchpoint #{i+1}",
                    description="Logged CRM outreach and discovery notes.",
                    outcome=str(rng.choice(["Positive", "Follow-up Needed", "No Answer", "Demo Scheduled"])),
                    customer_id=customer_ids[c_idx] if i % 2 == 0 else None,
                    lead_id=lead_ids[l_idx],
                    owner_id=int(lead_reps[l_idx]),
                    occurred_at=now - timedelta(days=int(rng.integers(0, 360))),
                    is_synthetic=True,
                )
            )
        db.add_all(act_objs)

        # 7. Generate Customer Feedback (sentiment aligned with latent satisfaction & ticket load)
        fb_objs: list[CustomerFeedback] = []
        for i in range(n_feedback):
            c_idx = int(rng.integers(0, n_customers))
            score = float(latent_satisfaction[c_idx] + rng.normal(0, 0.5))
            if score >= 0.45:
                s_label = "positive"
                rating = int(rng.choice([4, 5]))
                comment = str(rng.choice(POSITIVE_COMMENTS))
                comp_cat = None
            elif score <= -0.35:
                s_label = "negative"
                rating = int(rng.choice([1, 2]))
                comment = str(rng.choice(NEGATIVE_COMMENTS))
                comp_cat = str(rng.choice(["Billing", "Support Speed", "Reliability", "Pricing"]))
            else:
                s_label = "neutral"
                rating = 3
                comment = str(rng.choice(NEUTRAL_COMMENTS))
                comp_cat = None

            fb_objs.append(
                CustomerFeedback(
                    customer_id=customer_ids[c_idx],
                    channel=str(rng.choice(["survey", "email", "portal", "in_app"])),
                    rating=rating,
                    comment=comment,
                    sentiment_label=s_label,
                    sentiment_score=round(float(_sigmoid(np.array([score]))[0]), 4),
                    complaint_category=comp_cat,
                    submitted_at=now - timedelta(days=int(rng.integers(1, 450))),
                    is_synthetic=True,
                )
            )
        db.add_all(fb_objs)

        # Seed sample tasks & synthetic demo banner notification
        db.add(
            Task(
                title="Review Q4 enterprise renewal pipeline",
                description="Prioritize accounts with upcoming renewal dates.",
                due_date=now + timedelta(days=2),
                priority="high",
                status="pending",
                assigned_to_id=rep_ids[0],
                customer_id=customer_ids[0],
            )
        )
        db.add(
            Notification(
                title="Synthetic Demonstration Dataset Loaded",
                message=f"Generated {n_customers:,} synthetic customers, {n_leads:,} leads, and {n_transactions:,} transactions for demonstration.",
                severity="info",
                category="system",
                link_url="/analytics",
            )
        )
        db.commit()

        # Export raw CSVs WITH realistic imperfections (missing values, duplicates, casing drift)
        cust_df = pd.DataFrame(
            [
                {
                    "customer_code": c.customer_code,
                    "name": c.name,
                    "email": c.email if idx % 37 != 0 else None,
                    "phone": c.phone if idx % 29 != 0 else None,
                    "company": c.company,
                    "industry": c.industry.lower() if idx % 23 == 0 else c.industry,
                    "location": c.location if idx % 41 != 0 else None,
                    "customer_type": c.customer_type,
                    "signup_date": c.signup_date.isoformat(),
                    "status": c.status,
                    "total_revenue": c.total_revenue,
                }
                for idx, c in enumerate(customers_objs)
            ]
        )
        # Inject ~1.5% duplicate rows into raw CSV export for the cleaning pipeline to catch
        dup_slice = cust_df.sample(frac=0.015, random_state=seed)
        pd.concat([cust_df, dup_slice], ignore_index=True).to_csv(out_raw / "customers_raw.csv", index=False)

        lead_df = pd.DataFrame(
            [
                {
                    "lead_code": l.lead_code,
                    "full_name": l.full_name,
                    "email": l.email if idx % 31 != 0 else None,
                    "company_name": l.company_name,
                    "industry": f" {l.industry} " if idx % 19 == 0 else l.industry,
                    "company_size": l.company_size,
                    "lead_source": l.lead_source,
                    "budget": l.budget if idx % 43 != 0 else None,
                    "status": l.status,
                    "created_at": l.created_at.isoformat(),
                }
                for idx, l in enumerate(lead_objs)
            ]
        )
        lead_dup = lead_df.sample(frac=0.015, random_state=seed)
        pd.concat([lead_df, lead_dup], ignore_index=True).to_csv(out_raw / "leads_raw.csv", index=False)

        tx_df = pd.DataFrame(
            [
                {
                    "transaction_code": t.transaction_code,
                    "customer_id": t.customer_id,
                    "amount": t.amount,
                    "status": t.status,
                    "transaction_date": t.transaction_date.isoformat(),
                    "payment_method": t.payment_method,
                }
                for t in tx_objs
            ]
        )
        tx_df.to_csv(out_raw / "transactions_raw.csv", index=False)

        manifest = {
            "is_synthetic_demonstration_data": True,
            "customers": n_customers,
            "leads": n_leads,
            "deals": n_deals,
            "activities": n_activities,
            "tickets": n_tickets,
            "transactions": n_transactions,
            "feedback": n_feedback,
        }
        pd.Series(manifest).to_json(out_synth / "manifest.json", indent=2)

    eng.dispose()
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic CRM data for NexusCRM AI.")
    parser.add_argument("--scale", type=float, default=1.0, help="Dataset scale multiplier (1.0 = full 10k customers / 15k leads).")
    parser.add_argument("--database-url", type=str, default=None, help="Optional database URL override.")
    args = parser.parse_args()
    counts = generate_synthetic_crm(database_url=args.database_url, scale=args.scale)
    print("Synthetic CRM data generated:", counts)
