"""RAG AI Business Assistant, Recommendations, and Ingestion API routes."""

from collections import deque

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.database.session import get_db
from app.models.auth import User
from app.rag.assistant import answer_business_question
from app.rag.vector_store import ingest_crm_documents
from app.services.recommendations import generate_business_recommendations

router = APIRouter(tags=["AI Assistant & Recommendations"])

# Bounded per-user conversation history buffer
_CHAT_HISTORY: dict[int, deque[dict]] = {}


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)


@router.post("/ai/chat")
def ai_chat(
    payload: ChatRequest,
    current_user: User = Depends(require_permission("ai", "read")),
    db: Session = Depends(get_db),
):
    """Ask natural-language business questions backed by scoped SQL analytics + ChromaDB RAG."""
    result = answer_business_question(db, question=payload.question, current_user=current_user)
    buf = _CHAT_HISTORY.setdefault(current_user.id, deque(maxlen=30))
    buf.append({"question": payload.question, "response": result})
    return result


@router.post("/ai/ingest")
def ai_ingest_knowledge(
    max_records_per_source: int = 500,
    current_user: User = Depends(require_permission("ml", "train")),
    db: Session = Depends(get_db),
):
    """Index CRM customer profiles, feedback, support tickets, activity notes, and playbooks into ChromaDB."""
    return ingest_crm_documents(db, max_records_per_source=max_records_per_source)


@router.get("/ai/history")
def ai_chat_history(
    current_user: User = Depends(require_permission("ai", "read")),
):
    return {"history": list(_CHAT_HISTORY.get(current_user.id, []))}


@router.get("/recommendations")
def get_recommendations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return prioritized AI & analytics business recommendations."""
    return {"recommendations": generate_business_recommendations(db)}
