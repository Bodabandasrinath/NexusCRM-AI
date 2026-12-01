"""Core operational CRM ORM models."""

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import Boolean, Date, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.auth import utcnow
from app.models.types import JSONType, TimestampTZ


class Product(Base):
    """Products and subscription plans sold to customers."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(32), default="monthly", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)


class Customer(Base):
    """Customer accounts and lifecycle revenue metrics."""

    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_industry_status", "industry", "status"),
        Index("ix_customers_signup_date", "signup_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40))
    company: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    industry: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    location: Mapped[Optional[str]] = mapped_column(String(120))
    customer_type: Mapped[str] = mapped_column(String(40), default="SMB", nullable=False)
    signup_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    total_revenue: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    clv_predicted: Mapped[Optional[float]] = mapped_column(Float)
    clv_tier: Mapped[Optional[str]] = mapped_column(String(32))
    assigned_rep_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TimestampTZ, default=utcnow, onupdate=utcnow, nullable=False
    )

    assigned_rep = relationship("User", foreign_keys=[assigned_rep_id])


class Lead(Base):
    """Prospective leads tracked from capture through conversion or loss."""

    __tablename__ = "leads"
    __table_args__ = (
        Index("ix_leads_status_source", "status", "lead_source"),
        Index("ix_leads_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40))
    company_name: Mapped[Optional[str]] = mapped_column(String(180), index=True)
    industry: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    company_size: Mapped[Optional[str]] = mapped_column(String(40))
    lead_source: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    location: Mapped[Optional[str]] = mapped_column(String(120))
    budget: Mapped[Optional[float]] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(32), default="New", nullable=False, index=True)
    assigned_rep_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    converted_customer_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="SET NULL"), index=True
    )
    converted_at: Mapped[Optional[datetime]] = mapped_column(TimestampTZ)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TimestampTZ, default=utcnow, onupdate=utcnow, nullable=False
    )

    assigned_rep = relationship("User", foreign_keys=[assigned_rep_id])
    converted_customer = relationship("Customer", foreign_keys=[converted_customer_id])


class Deal(Base):
    """Sales pipeline opportunities and stage transition history."""

    __tablename__ = "deals"
    __table_args__ = (
        Index("ix_deals_stage_close_date", "stage", "expected_close_date"),
        Index("ix_deals_actual_close_date", "actual_close_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deal_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="SET NULL"), index=True
    )
    lead_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="SET NULL"), index=True
    )
    product_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="SET NULL"), index=True
    )
    stage: Mapped[str] = mapped_column(String(40), default="New Lead", nullable=False, index=True)
    value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    probability: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    expected_close_date: Mapped[Optional[date]] = mapped_column(Date)
    actual_close_date: Mapped[Optional[date]] = mapped_column(Date)
    assigned_rep_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    stage_history_json: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSONType)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TimestampTZ, default=utcnow, onupdate=utcnow, nullable=False
    )

    customer = relationship("Customer", foreign_keys=[customer_id])
    lead = relationship("Lead", foreign_keys=[lead_id])
    product = relationship("Product", foreign_keys=[product_id])
    assigned_rep = relationship("User", foreign_keys=[assigned_rep_id])


class SalesActivity(Base):
    """Calls, meetings, emails, follow-ups, notes, and interactions."""

    __tablename__ = "sales_activities"
    __table_args__ = (
        Index("ix_activities_occurred_at", "occurred_at"),
        Index("ix_activities_type", "activity_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    activity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    outcome: Mapped[Optional[str]] = mapped_column(String(80))
    customer_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), index=True
    )
    lead_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), index=True
    )
    deal_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("deals.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    occurred_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)


class Task(Base):
    """Follow-up tasks and reminders assigned to CRM staff."""

    __tablename__ = "tasks"
    __table_args__ = (Index("ix_tasks_status_due_date", "status", "due_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    due_date: Mapped[Optional[datetime]] = mapped_column(TimestampTZ)
    reminder_at: Mapped[Optional[datetime]] = mapped_column(TimestampTZ)
    priority: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    assigned_to_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    customer_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="SET NULL"), index=True
    )
    lead_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="SET NULL"), index=True
    )
    deal_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("deals.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TimestampTZ, default=utcnow, onupdate=utcnow, nullable=False
    )


class SupportTicket(Base):
    """Customer support tickets, SLAs, and resolution tracking."""

    __tablename__ = "support_tickets"
    __table_args__ = (
        Index("ix_tickets_status_priority", "status", "priority"),
        Index("ix_tickets_opened_at", "opened_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Open", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="General", nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_to_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    opened_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(TimestampTZ)
    resolution_hours: Mapped[Optional[float]] = mapped_column(Float)
    csat_score: Mapped[Optional[int]] = mapped_column(Integer)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TimestampTZ, default=utcnow, onupdate=utcnow, nullable=False
    )


class Transaction(Base):
    """Monetary transactions used for revenue analytics, RFM, CLV, and forecasting."""

    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_date_status", "transaction_date", "status"),
        Index("ix_transactions_customer_date", "customer_id", "transaction_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    deal_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("deals.id", ondelete="SET NULL"), index=True
    )
    product_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="SET NULL"), index=True
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    transaction_date: Mapped[datetime] = mapped_column(TimestampTZ, nullable=False)
    payment_method: Mapped[Optional[str]] = mapped_column(String(40))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)


class CustomerFeedback(Base):
    """Customer qualitative feedback, ratings, and NLP sentiment annotations."""

    __tablename__ = "customer_feedback"
    __table_args__ = (
        Index("ix_feedback_sentiment", "sentiment_label"),
        Index("ix_feedback_submitted_at", "submitted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ticket_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("support_tickets.id", ondelete="SET NULL"), index=True
    )
    channel: Mapped[str] = mapped_column(String(40), default="survey", nullable=False)
    rating: Mapped[Optional[int]] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    sentiment_label: Mapped[Optional[str]] = mapped_column(String(24))
    sentiment_score: Mapped[Optional[float]] = mapped_column(Float)
    complaint_category: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    submitted_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)


class Notification(Base):
    """Priority alerts for tasks, anomalies, high-risk churn, and hot leads."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "is_read"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), default="info", nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="system", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    link_url: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
