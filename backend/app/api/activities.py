"""Sales activities, interaction timeline, and task reminder management routes."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_user_scope, require_permission
from app.database.session import get_db
from app.models.auth import User
from app.models.crm import SalesActivity, Task
from app.schemas.crm import (
    ACTIVITY_TYPES,
    ActivityCreate,
    ActivityOut,
    PaginatedResponse,
    TaskCreate,
    TaskOut,
    TaskUpdate,
)
from app.utils.pagination import paginate_query

router = APIRouter(tags=["Activities & Tasks"])


@router.get("/activities", response_model=PaginatedResponse[ActivityOut])
def list_activities(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    activity_type: Optional[str] = None,
    customer_id: Optional[int] = None,
    lead_id: Optional[int] = None,
    deal_id: Optional[int] = None,
    current_user: User = Depends(require_permission("activities", "read")),
    db: Session = Depends(get_db),
):
    stmt = select(SalesActivity).order_by(SalesActivity.occurred_at.desc())
    if get_user_scope(current_user, "activities", "read") == "own":
        stmt = stmt.where(SalesActivity.owner_id == current_user.id)
    if activity_type:
        stmt = stmt.where(SalesActivity.activity_type == activity_type)
    if customer_id is not None:
        stmt = stmt.where(SalesActivity.customer_id == customer_id)
    if lead_id is not None:
        stmt = stmt.where(SalesActivity.lead_id == lead_id)
    if deal_id is not None:
        stmt = stmt.where(SalesActivity.deal_id == deal_id)

    rows, total, total_pages = paginate_query(db, stmt, page, page_size)
    return PaginatedResponse(
        items=[ActivityOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/activities", response_model=ActivityOut, status_code=status.HTTP_201_CREATED)
def create_activity(
    payload: ActivityCreate,
    current_user: User = Depends(require_permission("activities", "write")),
    db: Session = Depends(get_db),
):
    if payload.activity_type not in ACTIVITY_TYPES:
        raise HTTPException(
            status_code=400, detail=f"Invalid activity_type. Must be one of {ACTIVITY_TYPES}"
        )

    activity = SalesActivity(
        activity_type=payload.activity_type,
        subject=payload.subject.strip(),
        description=payload.description,
        outcome=payload.outcome,
        customer_id=payload.customer_id,
        lead_id=payload.lead_id,
        deal_id=payload.deal_id,
        owner_id=current_user.id,
        occurred_at=payload.occurred_at or datetime.now(timezone.utc),
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return ActivityOut.model_validate(activity)


@router.get("/tasks", response_model=PaginatedResponse[TaskOut])
def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    priority: Optional[str] = None,
    current_user: User = Depends(require_permission("tasks", "read")),
    db: Session = Depends(get_db),
):
    stmt = select(Task).order_by(Task.due_date.asc(), Task.id.desc())
    if get_user_scope(current_user, "tasks", "read") == "own":
        stmt = stmt.where(Task.assigned_to_id == current_user.id)
    if status_filter:
        stmt = stmt.where(Task.status == status_filter)
    if priority:
        stmt = stmt.where(Task.priority == priority)

    rows, total, total_pages = paginate_query(db, stmt, page, page_size)
    return PaginatedResponse(
        items=[TaskOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(require_permission("tasks", "write")),
    db: Session = Depends(get_db),
):
    task = Task(
        title=payload.title.strip(),
        description=payload.description,
        due_date=payload.due_date,
        reminder_at=payload.reminder_at,
        priority=payload.priority,
        status="pending",
        assigned_to_id=payload.assigned_to_id or current_user.id,
        customer_id=payload.customer_id,
        lead_id=payload.lead_id,
        deal_id=payload.deal_id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return TaskOut.model_validate(task)


@router.put("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: User = Depends(require_permission("tasks", "write")),
    db: Session = Depends(get_db),
):
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    if (
        get_user_scope(current_user, "tasks", "write") == "own"
        and task.assigned_to_id != current_user.id
    ):
        raise HTTPException(status_code=403, detail="Cannot edit another user's task.")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(task, k, v)
    db.commit()
    db.refresh(task)
    return TaskOut.model_validate(task)
