"""Export all 19 SQLAlchemy ORM models for metadata discovery and Alembic."""

from app.models.auth import AuditLog, Permission, Role, User
from app.models.crm import (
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
)
from app.models.ml import (
    ChurnPrediction,
    CustomerSegment,
    LeadPrediction,
    ModelRegistry,
    SalesForecast,
)

__all__ = [
    "AuditLog",
    "ChurnPrediction",
    "Customer",
    "CustomerFeedback",
    "CustomerSegment",
    "Deal",
    "Lead",
    "LeadPrediction",
    "ModelRegistry",
    "Notification",
    "Permission",
    "Product",
    "Role",
    "SalesActivity",
    "SalesForecast",
    "SupportTicket",
    "Task",
    "Transaction",
    "User",
]
