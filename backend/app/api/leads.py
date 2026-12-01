"""Lead management CRUD, CSV import/export, assignment, activity tracking, and conversion."""

import csv
from datetime import date, datetime, timezone
import io
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_user_scope, require_permission
from app.database.session import get_db
from app.models.auth import User
from app.models.crm import Customer, Deal, Lead, SalesActivity
from app.models.ml import LeadPrediction
from app.schemas.crm import (
    LEAD_STATUSES,
    LeadCreate,
    LeadOut,
    LeadUpdate,
    PaginatedResponse,
)
from app.services.audit_service import record_audit_log
from app.utils.pagination import generate_code, paginate_query

router = APIRouter(prefix="/leads", tags=["Leads"])


def _enrich_lead(db: Session, lead: Lead) -> LeadOut:
    out = LeadOut.model_validate(lead)
    pred = db.scalar(
        select(LeadPrediction)
        .where(LeadPrediction.lead_id == lead.id)
        .order_by(LeadPrediction.predicted_at.desc())
    )
    if pred:
        out.conversion_probability = round(float(pred.conversion_probability), 2)
        out.lead_category = pred.lead_category
    return out


@router.get("", response_model=PaginatedResponse[LeadOut])
def list_leads(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    lead_source: Optional[str] = None,
    industry: Optional[str] = None,
    assigned_rep_id: Optional[int] = None,
    current_user: User = Depends(require_permission("leads", "read")),
    db: Session = Depends(get_db),
):
    stmt = select(Lead).order_by(Lead.id.desc())
    if get_user_scope(current_user, "leads", "read") == "assigned":
        stmt = stmt.where(Lead.assigned_rep_id == current_user.id)
    elif assigned_rep_id is not None:
        stmt = stmt.where(Lead.assigned_rep_id == assigned_rep_id)

    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Lead.full_name.ilike(pattern),
                Lead.email.ilike(pattern),
                Lead.company_name.ilike(pattern),
                Lead.lead_code.ilike(pattern),
            )
        )
    if status_filter:
        stmt = stmt.where(Lead.status == status_filter)
    if lead_source:
        stmt = stmt.where(Lead.lead_source == lead_source)
    if industry:
        stmt = stmt.where(Lead.industry == industry)

    rows, total, total_pages = paginate_query(db, stmt, page, page_size)
    return PaginatedResponse(
        items=[_enrich_lead(db, row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("", response_model=LeadOut, status_code=status.HTTP_201_CREATED)
def create_lead(
    payload: LeadCreate,
    request: Request,
    current_user: User = Depends(require_permission("leads", "write")),
    db: Session = Depends(get_db),
):
    if payload.status not in LEAD_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid lead status. Must be one of {LEAD_STATUSES}")

    lead = Lead(
        lead_code=generate_code("LEAD"),
        full_name=payload.full_name.strip(),
        email=payload.email.lower() if payload.email else None,
        phone=payload.phone,
        company_name=payload.company_name,
        industry=payload.industry,
        company_size=payload.company_size,
        lead_source=payload.lead_source,
        location=payload.location,
        budget=payload.budget,
        status=payload.status,
        assigned_rep_id=payload.assigned_rep_id or current_user.id,
        is_synthetic=False,
    )
    db.add(lead)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        action="LEAD_CREATED",
        resource_type="lead",
        resource_id=lead.id,
        request=request,
    )
    db.commit()
    db.refresh(lead)
    return _enrich_lead(db, lead)


@router.get("/export")
def export_leads_csv(
    current_user: User = Depends(require_permission("leads", "read")),
    db: Session = Depends(get_db),
):
    """Export accessible leads as CSV."""
    stmt = select(Lead).order_by(Lead.id.desc())
    if get_user_scope(current_user, "leads", "read") == "assigned":
        stmt = stmt.where(Lead.assigned_rep_id == current_user.id)
    leads = db.scalars(stmt.limit(10000)).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "lead_code",
            "full_name",
            "email",
            "phone",
            "company_name",
            "industry",
            "company_size",
            "lead_source",
            "location",
            "budget",
            "status",
            "assigned_rep_id",
            "created_at",
        ]
    )
    for l in leads:
        writer.writerow(
            [
                l.lead_code,
                l.full_name,
                l.email or "",
                l.phone or "",
                l.company_name or "",
                l.industry or "",
                l.company_size or "",
                l.lead_source,
                l.location or "",
                l.budget or 0.0,
                l.status,
                l.assigned_rep_id or "",
                l.created_at.isoformat(),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nexuscrm_leads.csv"},
    )


@router.post("/import")
async def import_leads_csv(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("leads", "write")),
    db: Session = Depends(get_db),
):
    """Bulk import leads from a UTF-8 CSV file."""
    content = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    created = 0
    errors: list[str] = []

    for idx, row in enumerate(reader, start=2):
        full_name = (row.get("full_name") or "").strip()
        lead_source = (row.get("lead_source") or "Import").strip()
        if not full_name:
            errors.append(f"Row {idx}: missing full_name")
            continue
        raw_status = (row.get("status") or "New").strip()
        status_val = raw_status if raw_status in LEAD_STATUSES else "New"
        budget_val = None
        if row.get("budget"):
            try:
                budget_val = float(row["budget"])
            except ValueError:
                budget_val = None

        db.add(
            Lead(
                lead_code=generate_code("LEAD"),
                full_name=full_name,
                email=(row.get("email") or "").strip().lower() or None,
                phone=(row.get("phone") or "").strip() or None,
                company_name=(row.get("company_name") or "").strip() or None,
                industry=(row.get("industry") or "").strip() or None,
                company_size=(row.get("company_size") or "").strip() or None,
                lead_source=lead_source,
                location=(row.get("location") or "").strip() or None,
                budget=budget_val,
                status=status_val,
                assigned_rep_id=current_user.id,
                is_synthetic=False,
            )
        )
        created += 1

    record_audit_log(
        db,
        user_id=current_user.id,
        action="LEADS_CSV_IMPORTED",
        resource_type="lead",
        details={"created": created, "errors": len(errors)},
        request=request,
    )
    db.commit()
    return {"imported": created, "errors": errors}


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(
    lead_id: int,
    current_user: User = Depends(require_permission("leads", "read")),
    db: Session = Depends(get_db),
):
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    if (
        get_user_scope(current_user, "leads", "read") == "assigned"
        and lead.assigned_rep_id != current_user.id
    ):
        raise HTTPException(status_code=403, detail="Access denied for unassigned lead.")
    return _enrich_lead(db, lead)


@router.put("/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: int,
    payload: LeadUpdate,
    request: Request,
    current_user: User = Depends(require_permission("leads", "write")),
    db: Session = Depends(get_db),
):
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    if (
        get_user_scope(current_user, "leads", "write") == "assigned"
        and lead.assigned_rep_id != current_user.id
    ):
        raise HTTPException(status_code=403, detail="Cannot edit unassigned lead.")

    updates = payload.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] not in LEAD_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid lead status. Must be one of {LEAD_STATUSES}")
    for field, val in updates.items():
        setattr(lead, field, val.lower() if field == "email" and val else val)

    record_audit_log(
        db,
        user_id=current_user.id,
        action="LEAD_UPDATED",
        resource_type="lead",
        resource_id=lead.id,
        request=request,
    )
    db.commit()
    db.refresh(lead)
    return _enrich_lead(db, lead)


@router.post("/{lead_id}/convert")
def convert_lead_to_customer(
    lead_id: int,
    request: Request,
    create_deal: bool = True,
    current_user: User = Depends(require_permission("leads", "write")),
    db: Session = Depends(get_db),
):
    """Convert a qualified lead into a Customer and optionally open a Pipeline Deal."""
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    if lead.converted_customer_id is not None:
        raise HTTPException(status_code=400, detail="Lead has already been converted.")

    customer = Customer(
        customer_code=generate_code("CUST"),
        name=lead.full_name,
        email=lead.email or f"{lead.lead_code.lower()}@placeholder.crm",
        phone=lead.phone,
        company=lead.company_name or lead.full_name,
        industry=lead.industry or "Technology",
        location=lead.location,
        customer_type="Enterprise" if (lead.budget or 0) >= 25000 else "SMB",
        signup_date=date.today(),
        status="active",
        assigned_rep_id=lead.assigned_rep_id or current_user.id,
        is_synthetic=lead.is_synthetic,
    )
    db.add(customer)
    db.flush()

    lead.status = "Converted"
    lead.converted_customer_id = customer.id
    lead.converted_at = datetime.now(timezone.utc)

    deal = None
    if create_deal:
        deal = Deal(
            deal_code=generate_code("DEAL"),
            title=f"{customer.company} — Initial Opportunity",
            customer_id=customer.id,
            lead_id=lead.id,
            stage="Qualified",
            value=float(lead.budget or 5000.0),
            probability=40,
            assigned_rep_id=lead.assigned_rep_id or current_user.id,
            stage_history_json=[
                {
                    "stage": "Qualified",
                    "changed_at": datetime.now(timezone.utc).isoformat(),
                    "changed_by": current_user.id,
                    "note": "Created from lead conversion",
                }
            ],
        )
        db.add(deal)
        db.flush()

    db.add(
        SalesActivity(
            activity_type="interaction",
            subject=f"Lead {lead.lead_code} converted to Customer {customer.customer_code}",
            lead_id=lead.id,
            customer_id=customer.id,
            deal_id=deal.id if deal else None,
            owner_id=current_user.id,
        )
    )
    record_audit_log(
        db,
        user_id=current_user.id,
        action="LEAD_CONVERTED",
        resource_type="lead",
        resource_id=lead.id,
        details={"customer_id": customer.id, "deal_id": deal.id if deal else None},
        request=request,
    )
    db.commit()
    return {
        "lead_id": lead.id,
        "customer_id": customer.id,
        "deal_id": deal.id if deal else None,
        "status": "Converted",
    }


@router.delete("/{lead_id}")
def delete_lead(
    lead_id: int,
    request: Request,
    current_user: User = Depends(require_permission("leads", "delete")),
    db: Session = Depends(get_db),
):
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    db.delete(lead)
    record_audit_log(
        db,
        user_id=current_user.id,
        action="LEAD_DELETED",
        resource_type="lead",
        resource_id=lead_id,
        request=request,
    )
    db.commit()
    return {"message": "Lead deleted successfully."}
