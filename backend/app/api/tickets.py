"""Support Ticket Management & Customer Feedback routes."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_user_scope, require_permission
from app.database.session import get_db
from app.models.auth import User
from app.models.crm import CustomerFeedback, SupportTicket
from app.schemas.crm import (
    FeedbackCreate,
    FeedbackOut,
    PaginatedResponse,
    TICKET_STATUSES,
    TicketCreate,
    TicketOut,
    TicketUpdate,
)
from app.services.audit_service import record_audit_log
from app.utils.pagination import generate_code, paginate_query

router = APIRouter(tags=["Support & Feedback"])


@router.get("/tickets", response_model=PaginatedResponse[TicketOut])
def list_tickets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    priority: Optional[str] = None,
    category: Optional[str] = None,
    current_user: User = Depends(require_permission("tickets", "read")),
    db: Session = Depends(get_db),
):
    stmt = select(SupportTicket).order_by(SupportTicket.opened_at.desc())
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                SupportTicket.subject.ilike(pattern),
                SupportTicket.ticket_code.ilike(pattern),
            )
        )
    if status_filter:
        stmt = stmt.where(SupportTicket.status == status_filter)
    if priority:
        stmt = stmt.where(SupportTicket.priority == priority)
    if category:
        stmt = stmt.where(SupportTicket.category == category)

    rows, total, total_pages = paginate_query(db, stmt, page, page_size)
    return PaginatedResponse(
        items=[TicketOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/tickets", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreate,
    request: Request,
    current_user: User = Depends(require_permission("tickets", "write")),
    db: Session = Depends(get_db),
):
    ticket = SupportTicket(
        ticket_code=generate_code("TCK"),
        subject=payload.subject.strip(),
        description=payload.description,
        priority=payload.priority,
        status="Open",
        category=payload.category,
        customer_id=payload.customer_id,
        assigned_to_id=payload.assigned_to_id or current_user.id,
        opened_at=datetime.now(timezone.utc),
    )
    db.add(ticket)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        action="TICKET_CREATED",
        resource_type="support_ticket",
        resource_id=ticket.id,
        request=request,
    )
    db.commit()
    db.refresh(ticket)
    return TicketOut.model_validate(ticket)


@router.put("/tickets/{ticket_id}", response_model=TicketOut)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    request: Request,
    current_user: User = Depends(require_permission("tickets", "write")),
    db: Session = Depends(get_db),
):
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] not in TICKET_STATUSES:
        raise HTTPException(
            status_code=400, detail=f"Invalid ticket status. Must be one of {TICKET_STATUSES}"
        )

    for k, v in updates.items():
        setattr(ticket, k, v)

    if updates.get("status") in ("Resolved", "Closed") and ticket.resolved_at is None:
        now = datetime.now(timezone.utc)
        opened = ticket.opened_at
        if opened.tzinfo is None:
            opened = opened.replace(tzinfo=timezone.utc)
        ticket.resolved_at = now
        ticket.resolution_hours = round((now - opened).total_seconds() / 3600.0, 2)

    record_audit_log(
        db,
        user_id=current_user.id,
        action="TICKET_UPDATED",
        resource_type="support_ticket",
        resource_id=ticket.id,
        request=request,
    )
    db.commit()
    db.refresh(ticket)
    return TicketOut.model_validate(ticket)


@router.get("/feedback", response_model=PaginatedResponse[FeedbackOut])
def list_feedback(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sentiment_label: Optional[str] = None,
    current_user: User = Depends(require_permission("tickets", "read")),
    db: Session = Depends(get_db),
):
    stmt = select(CustomerFeedback).order_by(CustomerFeedback.submitted_at.desc())
    if sentiment_label:
        stmt = stmt.where(CustomerFeedback.sentiment_label == sentiment_label)
    rows, total, total_pages = paginate_query(db, stmt, page, page_size)
    return PaginatedResponse(
        items=[FeedbackOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/feedback", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
def create_feedback(
    payload: FeedbackCreate,
    current_user: User = Depends(require_permission("tickets", "write")),
    db: Session = Depends(get_db),
):
    fb = CustomerFeedback(
        customer_id=payload.customer_id,
        ticket_id=payload.ticket_id,
        channel=payload.channel,
        rating=payload.rating,
        comment=payload.comment.strip(),
        submitted_at=datetime.now(timezone.utc),
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return FeedbackOut.model_validate(fb)
