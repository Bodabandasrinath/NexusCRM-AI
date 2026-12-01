"""Sales Pipeline Kanban & Deal Management API."""

from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_user_scope, require_permission
from app.database.session import get_db
from app.models.auth import User
from app.models.crm import Deal
from app.schemas.crm import (
    DEAL_STAGES,
    DealCreate,
    DealOut,
    DealStageMove,
    DealUpdate,
    PaginatedResponse,
)
from app.services.audit_service import record_audit_log
from app.utils.pagination import generate_code, paginate_query

router = APIRouter(prefix="/deals", tags=["Sales Pipeline & Deals"])

STAGE_DEFAULT_PROBABILITY = {
    "New Lead": 15,
    "Qualified": 35,
    "Proposal Sent": 60,
    "Negotiation": 80,
    "Closed Won": 100,
    "Closed Lost": 0,
}


@router.get("", response_model=PaginatedResponse[DealOut])
def list_deals(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    stage: Optional[str] = None,
    assigned_rep_id: Optional[int] = None,
    current_user: User = Depends(require_permission("deals", "read")),
    db: Session = Depends(get_db),
):
    stmt = select(Deal).order_by(Deal.id.desc())
    if get_user_scope(current_user, "deals", "read") == "assigned":
        stmt = stmt.where(Deal.assigned_rep_id == current_user.id)
    elif assigned_rep_id is not None:
        stmt = stmt.where(Deal.assigned_rep_id == assigned_rep_id)

    if stage:
        stmt = stmt.where(Deal.stage == stage)

    rows, total, total_pages = paginate_query(db, stmt, page, page_size)
    return PaginatedResponse(
        items=[DealOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/pipeline-summary")
def pipeline_summary(
    current_user: User = Depends(require_permission("deals", "read")),
    db: Session = Depends(get_db),
):
    """Return deal counts, total value, and weighted revenue per Kanban stage."""
    stmt = select(
        Deal.stage,
        func.count(Deal.id).label("deal_count"),
        func.coalesce(func.sum(Deal.value), 0.0).label("total_value"),
        func.coalesce(func.sum(Deal.value * Deal.probability / 100.0), 0.0).label("weighted_value"),
    ).group_by(Deal.stage)

    if get_user_scope(current_user, "deals", "read") == "assigned":
        stmt = stmt.where(Deal.assigned_rep_id == current_user.id)

    rows = {r.stage: r for r in db.execute(stmt).all()}
    summary = []
    for stage_name in DEAL_STAGES:
        r = rows.get(stage_name)
        summary.append(
            {
                "stage": stage_name,
                "deal_count": int(r.deal_count) if r else 0,
                "total_value": round(float(r.total_value), 2) if r else 0.0,
                "weighted_value": round(float(r.weighted_value), 2) if r else 0.0,
            }
        )
    return {"stages": summary}


@router.post("", response_model=DealOut, status_code=status.HTTP_201_CREATED)
def create_deal(
    payload: DealCreate,
    request: Request,
    current_user: User = Depends(require_permission("deals", "write")),
    db: Session = Depends(get_db),
):
    if payload.stage not in DEAL_STAGES:
        raise HTTPException(status_code=400, detail=f"Invalid deal stage. Must be one of {DEAL_STAGES}")

    prob = (
        payload.probability
        if payload.probability is not None
        else STAGE_DEFAULT_PROBABILITY[payload.stage]
    )
    deal = Deal(
        deal_code=generate_code("DEAL"),
        title=payload.title.strip(),
        customer_id=payload.customer_id,
        lead_id=payload.lead_id,
        product_id=payload.product_id,
        stage=payload.stage,
        value=payload.value,
        probability=prob,
        expected_close_date=payload.expected_close_date,
        actual_close_date=date.today() if payload.stage in ("Closed Won", "Closed Lost") else None,
        assigned_rep_id=payload.assigned_rep_id or current_user.id,
        stage_history_json=[
            {
                "stage": payload.stage,
                "changed_at": datetime.now(timezone.utc).isoformat(),
                "changed_by": current_user.id,
                "note": "Deal created",
            }
        ],
    )
    db.add(deal)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        action="DEAL_CREATED",
        resource_type="deal",
        resource_id=deal.id,
        request=request,
    )
    db.commit()
    db.refresh(deal)
    return DealOut.model_validate(deal)


@router.patch("/{deal_id}/stage", response_model=DealOut)
def move_deal_stage(
    deal_id: int,
    payload: DealStageMove,
    request: Request,
    current_user: User = Depends(require_permission("deals", "write")),
    db: Session = Depends(get_db),
):
    """Move a deal across Kanban pipeline stages and record stage history."""
    if payload.stage not in DEAL_STAGES:
        raise HTTPException(status_code=400, detail=f"Invalid deal stage. Must be one of {DEAL_STAGES}")

    deal = db.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(status_code=404, detail="Deal not found.")
    if (
        get_user_scope(current_user, "deals", "write") == "assigned"
        and deal.assigned_rep_id != current_user.id
    ):
        raise HTTPException(status_code=403, detail="Cannot move unassigned deal.")

    prev_stage = deal.stage
    deal.stage = payload.stage
    deal.probability = STAGE_DEFAULT_PROBABILITY[payload.stage]
    if payload.stage in ("Closed Won", "Closed Lost"):
        deal.actual_close_date = date.today()
    else:
        deal.actual_close_date = None

    history = list(deal.stage_history_json or [])
    history.append(
        {
            "from_stage": prev_stage,
            "stage": payload.stage,
            "changed_at": datetime.now(timezone.utc).isoformat(),
            "changed_by": current_user.id,
            "note": payload.note,
        }
    )
    deal.stage_history_json = history

    record_audit_log(
        db,
        user_id=current_user.id,
        action="DEAL_STAGE_MOVED",
        resource_type="deal",
        resource_id=deal.id,
        details={"from": prev_stage, "to": payload.stage},
        request=request,
    )
    db.commit()
    db.refresh(deal)
    return DealOut.model_validate(deal)


@router.put("/{deal_id}", response_model=DealOut)
def update_deal(
    deal_id: int,
    payload: DealUpdate,
    request: Request,
    current_user: User = Depends(require_permission("deals", "write")),
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(status_code=404, detail="Deal not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "stage" in updates and updates["stage"] not in DEAL_STAGES:
        raise HTTPException(status_code=400, detail=f"Invalid stage. Must be one of {DEAL_STAGES}")
    for k, v in updates.items():
        setattr(deal, k, v)
    record_audit_log(
        db,
        user_id=current_user.id,
        action="DEAL_UPDATED",
        resource_type="deal",
        resource_id=deal.id,
        request=request,
    )
    db.commit()
    db.refresh(deal)
    return DealOut.model_validate(deal)
