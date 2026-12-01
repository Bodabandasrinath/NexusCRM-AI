"""FastAPI application entrypoint with CORS, rate limiting, and modular routers."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.api import activities, ai, analytics, auth, customers, dashboard, deals, leads, ml, tickets
from app.core.config import get_settings
from app.database.seed_rbac import seed_roles_and_permissions
from app.database.session import Base, SessionLocal, engine
from app.database.views import create_views
import app.models  # noqa: F401 - register all ORM models

settings = get_settings()
limiter = Limiter(key_func=get_remote_address, default_limits=[f"{settings.RATE_LIMIT_PER_MINUTE}/minute"])


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize schema views and seed RBAC roles safely at startup."""
    Base.metadata.create_all(bind=engine)
    create_views(engine)
    with SessionLocal() as db:
        seed_roles_and_permissions(db)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Intelligent Customer Relationship Management & Predictive Business Intelligence Platform",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc) if settings.DEBUG else "Unexpected error"},
    )


@app.get("/health", tags=["System"])
def health_check():
    return {"status": "ok", "service": settings.APP_NAME, "environment": settings.ENVIRONMENT}


prefix = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)
app.include_router(customers.router, prefix=prefix)
app.include_router(leads.router, prefix=prefix)
app.include_router(deals.router, prefix=prefix)
app.include_router(activities.router, prefix=prefix)
app.include_router(tickets.router, prefix=prefix)
app.include_router(analytics.router, prefix=prefix)
app.include_router(ml.router, prefix=prefix)
app.include_router(ai.router, prefix=prefix)
