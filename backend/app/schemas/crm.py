"""Pydantic v2 schemas for all CRM entities, pagination, pipeline, and dashboard."""

from datetime import date, datetime
from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field

T = TypeVar("T")

LEAD_STATUSES = ("New", "Contacted", "Qualified", "Proposal", "Negotiation", "Converted", "Lost")
DEAL_STAGES = ("New Lead", "Qualified", "Proposal Sent", "Negotiation", "Closed Won", "Closed Lost")
TICKET_STATUSES = ("Open", "In Progress", "Resolved", "Closed")
ACTIVITY_TYPES = ("call", "meeting", "email", "follow_up", "note", "interaction")


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


# --- Products ---
class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sku: str
    name: str
    category: str
    unit_price: float
    is_recurring: bool
    billing_cycle: str


# --- Customers ---
class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone: Optional[str] = None
    company: str = Field(..., min_length=1, max_length=180)
    industry: str = Field(..., min_length=2, max_length=80)
    location: Optional[str] = None
    customer_type: str = "SMB"
    signup_date: Optional[date] = None
    status: str = "active"
    assigned_rep_id: Optional[int] = None


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    industry: Optional[str] = None
    location: Optional[str] = None
    customer_type: Optional[str] = None
    status: Optional[str] = None
    assigned_rep_id: Optional[int] = None


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_code: str
    name: str
    email: str
    phone: Optional[str] = None
    company: str
    industry: str
    location: Optional[str] = None
    customer_type: str
    signup_date: date
    status: str
    total_revenue: float
    clv_predicted: Optional[float] = None
    clv_tier: Optional[str] = None
    assigned_rep_id: Optional[int] = None
    is_synthetic: bool
    created_at: datetime
    segment_name: Optional[str] = None
    churn_probability: Optional[float] = None
    churn_risk_category: Optional[str] = None


# --- Leads ---
class LeadCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    company_name: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None
    lead_source: str = Field(..., min_length=2, max_length=64)
    location: Optional[str] = None
    budget: Optional[float] = Field(default=None, ge=0)
    status: str = "New"
    assigned_rep_id: Optional[int] = None


class LeadUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    company_name: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None
    lead_source: Optional[str] = None
    location: Optional[str] = None
    budget: Optional[float] = Field(default=None, ge=0)
    status: Optional[str] = None
    assigned_rep_id: Optional[int] = None


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    lead_code: str
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    company_name: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None
    lead_source: str
    location: Optional[str] = None
    budget: Optional[float] = None
    status: str
    assigned_rep_id: Optional[int] = None
    converted_customer_id: Optional[int] = None
    converted_at: Optional[datetime] = None
    is_synthetic: bool
    created_at: datetime
    conversion_probability: Optional[float] = None
    lead_category: Optional[str] = None


# --- Deals ---
class DealCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    customer_id: Optional[int] = None
    lead_id: Optional[int] = None
    product_id: Optional[int] = None
    stage: str = "New Lead"
    value: float = Field(..., ge=0)
    probability: Optional[int] = Field(default=None, ge=0, le=100)
    expected_close_date: Optional[date] = None
    assigned_rep_id: Optional[int] = None


class DealUpdate(BaseModel):
    title: Optional[str] = None
    customer_id: Optional[int] = None
    product_id: Optional[int] = None
    stage: Optional[str] = None
    value: Optional[float] = Field(default=None, ge=0)
    probability: Optional[int] = Field(default=None, ge=0, le=100)
    expected_close_date: Optional[date] = None
    assigned_rep_id: Optional[int] = None


class DealStageMove(BaseModel):
    stage: str
    note: Optional[str] = None


class DealOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    deal_code: str
    title: str
    customer_id: Optional[int] = None
    lead_id: Optional[int] = None
    product_id: Optional[int] = None
    stage: str
    value: float
    probability: int
    expected_close_date: Optional[date] = None
    actual_close_date: Optional[date] = None
    assigned_rep_id: Optional[int] = None
    stage_history_json: Optional[list[dict[str, Any]]] = None
    is_synthetic: bool
    created_at: datetime


# --- Activities & Tasks ---
class ActivityCreate(BaseModel):
    activity_type: str
    subject: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None
    outcome: Optional[str] = None
    customer_id: Optional[int] = None
    lead_id: Optional[int] = None
    deal_id: Optional[int] = None
    occurred_at: Optional[datetime] = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    activity_type: str
    subject: str
    description: Optional[str] = None
    outcome: Optional[str] = None
    customer_id: Optional[int] = None
    lead_id: Optional[int] = None
    deal_id: Optional[int] = None
    owner_id: Optional[int] = None
    occurred_at: datetime
    created_at: datetime


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None
    due_date: Optional[datetime] = None
    reminder_at: Optional[datetime] = None
    priority: str = "medium"
    assigned_to_id: Optional[int] = None
    customer_id: Optional[int] = None
    lead_id: Optional[int] = None
    deal_id: Optional[int] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    due_date: Optional[datetime] = None
    reminder_at: Optional[datetime] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    assigned_to_id: Optional[int] = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: Optional[str] = None
    due_date: Optional[datetime] = None
    reminder_at: Optional[datetime] = None
    priority: str
    status: str
    assigned_to_id: Optional[int] = None
    customer_id: Optional[int] = None
    lead_id: Optional[int] = None
    deal_id: Optional[int] = None
    created_at: datetime


# --- Support Tickets ---
class TicketCreate(BaseModel):
    subject: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None
    priority: str = "medium"
    category: str = "General"
    customer_id: int
    assigned_to_id: Optional[int] = None


class TicketUpdate(BaseModel):
    subject: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    category: Optional[str] = None
    assigned_to_id: Optional[int] = None
    csat_score: Optional[int] = Field(default=None, ge=1, le=5)


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ticket_code: str
    subject: str
    description: Optional[str] = None
    priority: str
    status: str
    category: str
    customer_id: int
    assigned_to_id: Optional[int] = None
    opened_at: datetime
    resolved_at: Optional[datetime] = None
    resolution_hours: Optional[float] = None
    csat_score: Optional[int] = None
    is_synthetic: bool
    created_at: datetime


# --- Transactions & Feedback ---
class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    transaction_code: str
    customer_id: int
    deal_id: Optional[int] = None
    product_id: Optional[int] = None
    amount: float
    currency: str
    status: str
    transaction_date: datetime
    payment_method: Optional[str] = None


class FeedbackCreate(BaseModel):
    customer_id: int
    ticket_id: Optional[int] = None
    channel: str = "portal"
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    comment: str = Field(..., min_length=3)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_id: int
    ticket_id: Optional[int] = None
    channel: str
    rating: Optional[int] = None
    comment: str
    sentiment_label: Optional[str] = None
    sentiment_score: Optional[float] = None
    complaint_category: Optional[str] = None
    submitted_at: datetime


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: Optional[int] = None
    title: str
    message: str
    severity: str
    category: str
    is_read: bool
    link_url: Optional[str] = None
    created_at: datetime
