"""Customer CRUD, profile, purchase history, segmentation, CLV, and churn indicators."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_user_scope, require_permission
from app.database.session import get_db
from app.models.auth import User
from app.models.crm import Customer, CustomerFeedback, SalesActivity, SupportTicket, Transaction
from app.models.ml import ChurnPrediction, CustomerSegment
from app.schemas.crm import (
    ActivityOut,
    CustomerCreate,
    CustomerOut,
    CustomerUpdate,
    FeedbackOut,
    PaginatedResponse,
    TicketOut,
    TransactionOut,
)
from app.services.audit_service import record_audit_log
from app.utils.pagination import generate_code, paginate_query

router = APIRouter(prefix="/customers", tags=["Customers"])


def _enrich_customer(db: Session, customer: Customer) -> CustomerOut:
    out = CustomerOut.model_validate(customer)
    seg = db.scalar(
        select(CustomerSegment)
        .where(CustomerSegment.customer_id == customer.id)
        .order_by(CustomerSegment.assigned_at.desc())
    )
    if seg:
        out.segment_name = seg.segment_name

    churn = db.scalar(
        select(ChurnPrediction)
        .where(ChurnPrediction.customer_id == customer.id)
        .order_by(ChurnPrediction.predicted_at.desc())
    )
    if churn:
        out.churn_probability = round(float(churn.churn_probability), 4)
        out.churn_risk_category = churn.risk_category
    return out


@router.get("", response_model=PaginatedResponse[CustomerOut])
def list_customers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    industry: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    customer_type: Optional[str] = None,
    current_user: User = Depends(require_permission("customers", "read")),
    db: Session = Depends(get_db),
):
    stmt = select(Customer).order_by(Customer.id.desc())
    scope = get_user_scope(current_user, "customers", "read")
    if scope == "assigned":
        stmt = stmt.where(Customer.assigned_rep_id == current_user.id)

    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.name.ilike(pattern),
                Customer.email.ilike(pattern),
                Customer.company.ilike(pattern),
                Customer.customer_code.ilike(pattern),
            )
        )
    if industry:
        stmt = stmt.where(Customer.industry == industry)
    if status_filter:
        stmt = stmt.where(Customer.status == status_filter)
    if customer_type:
        stmt = stmt.where(Customer.customer_type == customer_type)

    rows, total, total_pages = paginate_query(db, stmt, page, page_size)
    return PaginatedResponse(
        items=[_enrich_customer(db, row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    request: Request,
    current_user: User = Depends(require_permission("customers", "write")),
    db: Session = Depends(get_db),
):
    customer = Customer(
        customer_code=generate_code("CUST"),
        name=payload.name.strip(),
        email=payload.email.lower(),
        phone=payload.phone,
        company=payload.company.strip(),
        industry=payload.industry.strip(),
        location=payload.location,
        customer_type=payload.customer_type,
        signup_date=payload.signup_date or date.today(),
        status=payload.status,
        assigned_rep_id=payload.assigned_rep_id or current_user.id,
        is_synthetic=False,
    )
    db.add(customer)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        action="CUSTOMER_CREATED",
        resource_type="customer",
        resource_id=customer.id,
        details={"company": customer.company},
        request=request,
    )
    db.commit()
    db.refresh(customer)
    return _enrich_customer(db, customer)


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(
    customer_id: int,
    current_user: User = Depends(require_permission("customers", "read")),
    db: Session = Depends(get_db),
):
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found.")
    if (
        get_user_scope(current_user, "customers", "read") == "assigned"
        and customer.assigned_rep_id != current_user.id
    ):
        raise HTTPException(status_code=403, detail="Access denied for unassigned customer.")
    return _enrich_customer(db, customer)


@router.get("/{customer_id}/profile")
def get_customer_profile(
    customer_id: int,
    current_user: User = Depends(require_permission("customers", "read")),
    db: Session = Depends(get_db),
):
    """Return full 360-degree customer profile: purchases, activities, tickets, feedback, segment, churn."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found.")
    if (
        get_user_scope(current_user, "customers", "read") == "assigned"
        and customer.assigned_rep_id != current_user.id
    ):
        raise HTTPException(status_code=403, detail="Access denied for unassigned customer.")

    transactions = db.scalars(
        select(Transaction)
        .where(Transaction.customer_id == customer_id)
        .order_by(Transaction.transaction_date.desc())
        .limit(50)
    ).all()
    activities = db.scalars(
        select(SalesActivity)
        .where(SalesActivity.customer_id == customer_id)
        .order_by(SalesActivity.occurred_at.desc())
        .limit(50)
    ).all()
    tickets = db.scalars(
        select(SupportTicket)
        .where(SupportTicket.customer_id == customer_id)
        .order_by(SupportTicket.opened_at.desc())
        .limit(50)
    ).all()
    feedback = db.scalars(
        select(CustomerFeedback)
        .where(CustomerFeedback.customer_id == customer_id)
        .order_by(CustomerFeedback.submitted_at.desc())
        .limit(20)
    ).all()
    latest_churn = db.scalar(
        select(ChurnPrediction)
        .where(ChurnPrediction.customer_id == customer_id)
        .order_by(ChurnPrediction.predicted_at.desc())
    )
    latest_segment = db.scalar(
        select(CustomerSegment)
        .where(CustomerSegment.customer_id == customer_id)
        .order_by(CustomerSegment.assigned_at.desc())
    )

    return {
        "customer": _enrich_customer(db, customer),
        "transactions": [TransactionOut.model_validate(t) for t in transactions],
        "activities": [ActivityOut.model_validate(a) for a in activities],
        "tickets": [TicketOut.model_validate(t) for t in tickets],
        "feedback": [FeedbackOut.model_validate(f) for f in feedback],
        "segment": {
            "segment_name": latest_segment.segment_name,
            "recency_days": latest_segment.recency_days,
            "frequency": latest_segment.frequency,
            "monetary_value": latest_segment.monetary_value,
        }
        if latest_segment
        else None,
        "churn_prediction": {
            "churn_probability": latest_churn.churn_probability,
            "risk_category": latest_churn.risk_category,
            "is_confirmed_churn": customer.status == "churned_confirmed",
            "contributing_factors": latest_churn.contributing_factors_json,
            "recommended_actions": latest_churn.recommended_actions_json,
        }
        if latest_churn
        else None,
    }


@router.put("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    request: Request,
    current_user: User = Depends(require_permission("customers", "write")),
    db: Session = Depends(get_db),
):
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found.")
    if (
        get_user_scope(current_user, "customers", "write") == "assigned"
        and customer.assigned_rep_id != current_user.id
    ):
        raise HTTPException(status_code=403, detail="Cannot edit unassigned customer.")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(customer, field, value.lower() if field == "email" and value else value)

    record_audit_log(
        db,
        user_id=current_user.id,
        action="CUSTOMER_UPDATED",
        resource_type="customer",
        resource_id=customer.id,
        request=request,
    )
    db.commit()
    db.refresh(customer)
    return _enrich_customer(db, customer)


@router.delete("/{customer_id}")
def delete_customer(
    customer_id: int,
    request: Request,
    current_user: User = Depends(require_permission("customers", "delete")),
    db: Session = Depends(get_db),
):
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found.")
    db.delete(customer)
    record_audit_log(
        db,
        user_id=current_user.id,
        action="CUSTOMER_DELETED",
        resource_type="customer",
        resource_id=customer_id,
        request=request,
    )
    db.commit()
    return {"message": "Customer deleted successfully."}
