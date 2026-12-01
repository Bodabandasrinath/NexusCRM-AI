"""Live CRM Dashboard & Notification routes backed by PostgreSQL views & queries."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.auth import User
from app.models.crm import Customer, Deal, Lead, Notification, SalesActivity, Task
from app.schemas.crm import ActivityOut, NotificationOut, TaskOut

router = APIRouter(tags=["Dashboard & Notifications"])


@router.get("/dashboard/overview")
def dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return real database-driven KPIs, charts, recent activities, tasks, and alerts."""
    kpi_row = db.execute(text("SELECT * FROM v_executive_kpis")).mappings().first()
    monthly_rev = [
        dict(r)
        for r in db.execute(
            text("SELECT month, revenue, transaction_count FROM v_monthly_revenue ORDER BY month DESC LIMIT 12")
        ).mappings().all()
    ]
    monthly_rev.reverse()

    lead_funnel = [
        {"status": r.status, "count": int(r.cnt)}
        for r in db.execute(
            select(Lead.status, func.count(Lead.id).label("cnt")).group_by(Lead.status)
        ).all()
    ]

    pipeline = [
        {
            "stage": r.stage,
            "count": int(r.cnt),
            "value": round(float(r.val), 2),
        }
        for r in db.execute(
            select(
                Deal.stage,
                func.count(Deal.id).label("cnt"),
                func.coalesce(func.sum(Deal.value), 0.0).label("val"),
            ).group_by(Deal.stage)
        ).all()
    ]

    # Customer growth by signup month (last 12 months present in DB)
    if db.bind and db.bind.dialect.name == "sqlite":
        growth_sql = """
            SELECT strftime('%Y-%m', signup_date) AS month, COUNT(*) AS new_customers
            FROM customers
            GROUP BY strftime('%Y-%m', signup_date)
            ORDER BY month DESC
            LIMIT 12
        """
    else:
        growth_sql = """
            SELECT TO_CHAR(DATE_TRUNC('month', signup_date), 'YYYY-MM') AS month, COUNT(*) AS new_customers
            FROM customers
            GROUP BY DATE_TRUNC('month', signup_date)
            ORDER BY month DESC
            LIMIT 12
        """
    customer_growth = [dict(r) for r in db.execute(text(growth_sql)).mappings().all()]
    customer_growth.reverse()

    recent_activities = db.scalars(
        select(SalesActivity).order_by(SalesActivity.occurred_at.desc()).limit(10)
    ).all()
    upcoming_tasks = db.scalars(
        select(Task)
        .where(Task.status.in_(["pending", "in_progress"]))
        .order_by(Task.due_date.asc())
        .limit(10)
    ).all()
    notifications = db.scalars(
        select(Notification)
        .where((Notification.user_id == current_user.id) | (Notification.user_id.is_(None)))
        .order_by(Notification.created_at.desc())
        .limit(10)
    ).all()

    return {
        "kpis": dict(kpi_row) if kpi_row else {},
        "charts": {
            "monthly_revenue": monthly_rev,
            "lead_conversion": lead_funnel,
            "sales_pipeline": pipeline,
            "customer_growth": customer_growth,
        },
        "recent_activities": [ActivityOut.model_validate(a) for a in recent_activities],
        "upcoming_tasks": [TaskOut.model_validate(t) for t in upcoming_tasks],
        "notifications": [NotificationOut.model_validate(n) for n in notifications],
    }


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if notif.user_id is not None and notif.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot modify another user's notification.")
    notif.is_read = True
    db.commit()
    return {"id": notif.id, "is_read": True}
