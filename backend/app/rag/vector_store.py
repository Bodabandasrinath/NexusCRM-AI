"""ChromaDB vector store ingestion and semantic retrieval for CRM documents."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Optional

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.crm import Customer, CustomerFeedback, SalesActivity, SupportTicket

CRM_PLAYBOOK_DOCS = [
    {
        "id": "playbook-churn-retention",
        "title": "Customer Retention Playbook",
        "text": (
            "High-risk churn accounts require executive outreach within 48 hours. "
            "Focus first on resolving open urgent/high support tickets, reviewing negative feedback themes "
            "(billing, support speed, integration latency), and scheduling a product adoption QBR."
        ),
    },
    {
        "id": "playbook-lead-qualification",
        "title": "Lead Qualification & Conversion Policy",
        "text": (
            "Hot leads (conversion probability >= 70%) should receive personalized outreach within 2 hours. "
            "Inbound and Referral leads historically convert fastest when paired with a discovery meeting and ROI proposal."
        ),
    },
    {
        "id": "playbook-pipeline-hygiene",
        "title": "Sales Pipeline Velocity Standards",
        "text": (
            "Deals in Proposal Sent and Negotiation stages require documented decision-maker next steps "
            "and updated expected close dates weekly to maintain forecast accuracy."
        ),
    },
]


class DeterministicHashEmbedding(EmbeddingFunction[Documents]):
    """Lightweight offline-safe character+word n-gram embedding for ChromaDB when external APIs are unavailable."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    @staticmethod
    def name() -> str:
        return "deterministic_hash_384"

    def __call__(self, input: Documents) -> Embeddings:
        vectors: list[list[float]] = []
        for doc in input:
            vec = np.zeros(self.dim, dtype=np.float32)
            tokens = doc.lower().split()
            for tok in tokens:
                idx = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16) % self.dim
                vec[idx] += 1.0
            # Character 3-grams for fuzzy phrase similarity
            cleaned = doc.lower()
            for i in range(max(0, len(cleaned) - 2)):
                tri = cleaned[i : i + 3]
                idx = int(hashlib.md5(tri.encode("utf-8")).hexdigest(), 16) % self.dim
                vec[idx] += 0.25
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec /= norm
            vectors.append(vec.tolist())
        return vectors


def _get_chroma_collection():
    settings = get_settings()
    persist_dir = Path(settings.CHROMA_PERSIST_DIR)
    persist_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(persist_dir))
    emb_fn = DeterministicHashEmbedding(dim=384)
    return client.get_or_create_collection(
        name="nexuscrm_knowledge",
        embedding_function=emb_fn,
        metadata={"hnsw:space": "cosine"},
    )


def ingest_crm_documents(db: Session, *, max_records_per_source: int = 500) -> dict[str, Any]:
    """Extract CRM feedback, tickets, activity notes, customer summaries, and playbooks into ChromaDB."""
    collection = _get_chroma_collection()
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=60)

    docs_to_index: list[tuple[str, str, dict[str, Any]]] = []

    for pb in CRM_PLAYBOOK_DOCS:
        docs_to_index.append(
            (pb["id"], f"{pb['title']}: {pb['text']}", {"source_type": "playbook", "title": pb["title"], "owner_id": 0})
        )

    # Customer summaries (bounded for responsiveness)
    customers = db.scalars(
        select(Customer).order_by(Customer.total_revenue.desc()).limit(max_records_per_source)
    ).all()
    for c in customers:
        text_body = (
            f"Customer {c.customer_code} ({c.name}) at {c.company} in {c.industry} ({c.customer_type}). "
            f"Location: {c.location or 'Unknown'}. Status: {c.status}. Total Revenue: ${c.total_revenue:,.2f}."
        )
        docs_to_index.append(
            (
                f"cust-{c.id}",
                text_body,
                {
                    "source_type": "customer",
                    "entity_id": c.id,
                    "industry": c.industry,
                    "owner_id": int(c.assigned_rep_id or 0),
                },
            )
        )

    # Customer feedback comments
    feedbacks = db.scalars(
        select(CustomerFeedback).order_by(CustomerFeedback.submitted_at.desc()).limit(max_records_per_source)
    ).all()
    for fb in feedbacks:
        text_body = (
            f"Customer #{fb.customer_id} feedback (rating={fb.rating}, sentiment={fb.sentiment_label}, "
            f"complaint={fb.complaint_category or 'none'}): {fb.comment}"
        )
        docs_to_index.append(
            (
                f"fb-{fb.id}",
                text_body,
                {
                    "source_type": "feedback",
                    "entity_id": fb.customer_id,
                    "sentiment": fb.sentiment_label or "unknown",
                    "owner_id": 0,
                },
            )
        )

    # Support tickets
    tickets = db.scalars(
        select(SupportTicket).order_by(SupportTicket.opened_at.desc()).limit(max_records_per_source)
    ).all()
    for t in tickets:
        text_body = (
            f"Ticket {t.ticket_code} [{t.priority}/{t.status}] Category: {t.category}. "
            f"Subject: {t.subject}. Details: {t.description or 'N/A'}."
        )
        docs_to_index.append(
            (
                f"tck-{t.id}",
                text_body,
                {
                    "source_type": "ticket",
                    "entity_id": t.customer_id,
                    "priority": t.priority,
                    "owner_id": int(t.assigned_to_id or 0),
                },
            )
        )

    # Sales activity notes
    activities = db.scalars(
        select(SalesActivity).order_by(SalesActivity.occurred_at.desc()).limit(max_records_per_source)
    ).all()
    for a in activities:
        text_body = (
            f"Sales {a.activity_type}: {a.subject}. Outcome: {a.outcome or 'N/A'}. "
            f"Notes: {a.description or ''}"
        )
        docs_to_index.append(
            (
                f"act-{a.id}",
                text_body,
                {
                    "source_type": "activity",
                    "entity_id": int(a.customer_id or a.lead_id or 0),
                    "owner_id": int(a.owner_id or 0),
                },
            )
        )

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []
    for base_id, raw_text, meta in docs_to_index:
        chunks = splitter.split_text(raw_text)
        for idx, chunk in enumerate(chunks):
            ids.append(f"{base_id}-c{idx}")
            documents.append(chunk)
            metadatas.append(meta)

    batch_size = 250
    for start in range(0, len(ids), batch_size):
        collection.upsert(
            ids=ids[start : start + batch_size],
            documents=documents[start : start + batch_size],
            metadatas=metadatas[start : start + batch_size],
        )

    return {
        "source_documents": len(docs_to_index),
        "chunks_indexed": len(ids),
        "collection_count": collection.count(),
    }


def retrieve_relevant_chunks(
    query: str,
    *,
    top_k: int = 5,
    owner_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Retrieve relevant ChromaDB chunks, optionally scoped to an assigned owner or shared docs."""
    collection = _get_chroma_collection()
    if collection.count() == 0:
        return []

    where_filter = None
    if owner_id is not None:
        where_filter = {"$or": [{"owner_id": owner_id}, {"owner_id": 0}]}

    res = collection.query(
        query_texts=[query],
        n_results=min(top_k, max(1, collection.count())),
        where=where_filter,
    )
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]

    items: list[dict[str, Any]] = []
    for doc, meta, dist in zip(docs, metas, dists):
        items.append(
            {
                "content": doc,
                "metadata": meta,
                "similarity": round(max(0.0, 1.0 - float(dist)), 4),
            }
        )
    return items
